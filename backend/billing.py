"""Server-side OPCPay operations and AI usage history."""
import asyncio
import json
import logging
import subprocess
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger(__name__)

BRIDGE = Path(__file__).with_name('opcpay') / 'bridge.mjs'
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS billing_operations (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
        action TEXT NOT NULL, kind TEXT NOT NULL, target TEXT NOT NULL,
        state TEXT NOT NULL, payload TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, kind, action))""",
    """CREATE TABLE IF NOT EXISTS ai_usage (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
        kind TEXT NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL,
        input_tokens INTEGER, output_tokens INTEGER,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
)


def checkout_link(value, *, native=True):
    if not isinstance(value, str) or any(char.isspace() for char in value):
        return False
    try:
        url = urlsplit(value)
        if url.username or url.password:
            return False
        if url.scheme == 'https':
            host = url.hostname or ''
            return url.port in (None, 443) and (host == 'alipay.com' or host.endswith('.alipay.com'))
        return native and url.scheme == 'alipays' and url.netloc == 'platformapi' and url.path == '/startapp'
    except ValueError:
        return False


class PurchaseInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: uuid.UUID
    sku_id: str = Field(min_length=1, max_length=100)


class Billing:
    def __init__(self, database, *, enabled=False):
        self.database = database
        self.enabled = enabled
        with database() as db:
            for statement in SCHEMA:
                db.execute(statement)

    async def call(self, operation, **input):
        if not self.enabled:
            raise HTTPException(503, '一人付尚未配置')
        try:
            process = await asyncio.to_thread(
                subprocess.run, ['node', str(BRIDGE)],
                input=json.dumps({'operation': operation, 'input': input}).encode(),
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=65, check=True,
            )
            response = json.loads(process.stdout)
            if isinstance(response.get('data'), dict):
                return response['data']
            if response.get('status') == 404 and operation == 'consumption':
                return {}
            logger.warning('OPCPay %s failed (HTTP %s)', operation, response.get('status', 0))
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            logger.warning('OPCPay %s bridge failed (%s)', operation, type(error).__name__)
        raise HTTPException(503, '暂时无法核验一人付结果，请稍后使用原记录重试')

    def reserve(self, uid, kind, action, target):
        with self.database() as db:
            db.execute(
                'INSERT INTO billing_operations(id,user_id,action,kind,target,state) VALUES(?,?,?,?,?,?) '
                'ON CONFLICT(user_id,kind,action) DO NOTHING',
                (uuid.uuid4().hex, uid, action, kind, target, 'new'),
            )
            row = db.execute(
                'SELECT * FROM billing_operations WHERE user_id=? AND kind=? AND action=?',
                (uid, kind, action),
            ).fetchone()
        if row['target'] != target:
            raise HTTPException(409, '此业务编号已关联其他内容')
        return dict(row)

    def update_operation(self, db, operation, state, payload=None):
        db.execute('UPDATE billing_operations SET state=?, payload=? WHERE id=?',
                   (state, json.dumps(payload, ensure_ascii=False) if payload is not None else None, operation['id']))

    async def require_access(self, uid):
        access = await self.call('access', userId=uid)
        decision = access.get('decision')
        count_pack = access.get('requires_consumption') is True and access.get('quota_unit') == 'COUNT'
        if (decision == 'PURCHASE_REQUIRED' or
                (decision is None and count_pack and access.get('access_granted') is False
                 and access.get('remaining') == 0)):
            raise HTTPException(409, '点评次数不足，请到「我的 → AI 用量与购买」购买')
        if not count_pack or access.get('access_granted') is not True or decision not in (None, 'ALLOW'):
            raise HTTPException(503, '一人付未确认可用点评次数')

    async def consume(self, operation):
        arguments = {'userId': operation['user_id'], 'idempotencyKey': operation['id']}
        # Always use the same identifier and reason, including after a lost response.
        result = await self.call('consumption', **arguments)
        if result.get('status') not in ('SUCCEEDED', 'PROCESSING'):
            result = await self.call('consume', **arguments, amount=1, reason='AI面试点评')
        if (result.get('status') != 'SUCCEEDED' or result.get('confirmed') is not True
                or result.get('idempotency_key') != operation['id']
                or result.get('quota_unit') != 'COUNT' or result.get('consumed') != 1):
            raise HTTPException(409, '次数核销尚未确认，请使用原点评操作重试')

    async def entry_expired(self, operation):
        try:
            result = await self.call('purchase_entry', userId=operation['user_id'],
                                     idempotencyKey=operation['id'])
        except HTTPException:
            return False
        return (result.get('status') == 'EXPIRED' and result.get('user_id') == operation['user_id']
                and result.get('idempotency_key') == operation['id'])

    def start_usage(self, uid, kind, model):
        usage_id = uuid.uuid4().hex
        with self.database() as db:
            db.execute('INSERT INTO ai_usage(id,user_id,kind,model,status) VALUES(?,?,?,?,?)',
                       (usage_id, uid, kind, model, 'started'))
        return usage_id

    def record_usage(self, usage_id, status, usage=None):
        def count(key):
            value = (usage or {}).get(key)
            return value if type(value) is int and 0 <= value <= 2147483647 else None
        with self.database() as db:
            db.execute('UPDATE ai_usage SET status=?,input_tokens=?,output_tokens=? WHERE id=?',
                       (status, count('prompt_tokens'), count('completion_tokens'), usage_id))

    def usage_totals(self, db, uid):
        return dict(db.execute(
            'SELECT count(*) AS calls, coalesce(sum(input_tokens),0) AS input_tokens, '
            'coalesce(sum(output_tokens),0) AS output_tokens FROM ai_usage WHERE user_id=?', (uid,),
        ).fetchone())

    def usage_rows(self, db, uid, limit, offset=0):
        return [dict(row) for row in db.execute(
            'SELECT id,kind,model,status,input_tokens,output_tokens,created_at FROM ai_usage '
            'WHERE user_id=? ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?', (uid, limit, offset),
        ).fetchall()]

    def router(self, current_session, is_exempt):
        routes = APIRouter(prefix='/api/billing')

        @routes.get('/usage')
        def usage_history(request: Request, page: int = Query(1, ge=1, le=1000000)):
            uid = current_session(request).user['id']
            page_size = 20
            with self.database() as db:
                totals = self.usage_totals(db, uid)
                rows = self.usage_rows(db, uid, page_size + 1, (page - 1) * page_size)
            return {'usage': rows[:page_size], 'totals': totals, 'has_more': len(rows) > page_size}

        @routes.get('')
        async def overview(request: Request, include_usage: bool = True):
            user = current_session(request).user
            uid = user['id']
            with self.database() as db:
                usage_data = {'usage': self.usage_rows(db, uid, 100),
                              'totals': self.usage_totals(db, uid)} if include_usage else {}
                purchases = db.execute("SELECT id,action,target,created_at,payload FROM billing_operations "
                                       "WHERE user_id=? AND kind='purchase' ORDER BY created_at DESC LIMIT 30", (uid,)).fetchall()
            purchase_history = []
            for row in purchases:
                entry = dict(row)
                entry['verification'] = json.loads(entry.pop('payload') or 'null')
                purchase_history.append(entry)
            result = {'enabled': self.enabled, 'exempt': is_exempt(user), 'purchases': purchase_history, **usage_data}
            if self.enabled:
                try:
                    caps, product, access = await asyncio.gather(
                        self.call('capabilities'), self.call('product'), self.call('access', userId=uid))
                    if (product.get('capability_status') != 'ENABLED' or product.get('billing_mode') != 'QUANTITY'
                            or product.get('quota_unit') != 'COUNT'):
                        raise HTTPException(503, '一人付次数套餐暂未上架')
                    options = product.get('charging_options', [])
                    result.update(plans=[{key: plan.get(key) for key in (
                        'sku_id', 'display_name', 'price', 'currency', 'quota_amount')}
                        for plan in options if plan.get('quota_unit') == 'COUNT'],
                        remaining=access.get('remaining'), transaction_query=caps.get('capabilities', {}).get('transaction_query') is True)
                except HTTPException as error:
                    result['payment_error'] = error.detail
            return result

        @routes.post('/purchase')
        async def purchase(request: Request, body: PurchaseInput):
            uid = current_session(request).user['id']
            product = await self.call('product')
            if (product.get('capability_status') != 'ENABLED' or product.get('billing_mode') != 'QUANTITY'
                    or product.get('quota_unit') != 'COUNT'):
                raise HTTPException(503, '一人付次数套餐暂不可购买')
            plans = product.get('charging_options', [])
            if not any(p.get('sku_id') == body.sku_id and p.get('quota_unit') == 'COUNT' for p in plans):
                raise HTTPException(422, '该套餐当前不可购买')
            operation = self.reserve(uid, 'purchase', body.action.hex, body.sku_id)
            try:
                response = await self.call('purchase', userId=uid, idempotencyKey=operation['id'], skuId=operation['target'])
            except HTTPException:
                if await self.entry_expired(operation):
                    raise HTTPException(410, '原购买入口已过期，请再次点击获取新入口') from None
                raise
            url = response.get('purchase_url')
            qr_link = response.get('purchase_qr_code')
            if (response.get('status') != 'READY' or response.get('idempotency_key') != operation['id']
                    or not checkout_link(url)):
                if await self.entry_expired(operation):
                    raise HTTPException(410, '原购买入口已过期，请再次点击获取新入口')
                raise HTTPException(503, '购次数入口尚未确认，请重试原操作')
            return {'id': operation['id'], 'purchase_url': url,
                    'browser_url': qr_link if checkout_link(qr_link, native=False) else None}

        @routes.get('/purchase/{purchase_id}')
        async def purchase_status(purchase_id: str, request: Request):
            uid = current_session(request).user['id']
            with self.database() as db:
                row = db.execute("SELECT * FROM billing_operations WHERE id=? AND user_id=? AND kind='purchase'",
                                 (purchase_id, uid)).fetchone()
            if not row:
                raise HTTPException(404, '购买记录不存在')
            capabilities = await self.call('capabilities')
            if capabilities.get('capabilities', {}).get('transaction_query') is not True:
                raise HTTPException(503, '商户尚未开放订单状态查询')
            result = await self.call('transaction', user_id=uid, idempotency_key=purchase_id)
            if result.get('user_id') != uid or result.get('idempotency_key') != purchase_id:
                raise HTTPException(503, '平台返回的订单与查询不一致')
            verification = {'status': result.get('status'), 'checked_at': result.get('checked_at')}
            if verification['status'] in ('PENDING', 'UNKNOWN'):
                verification['entry_expired'] = await self.entry_expired(row)
            with self.database() as db:
                self.update_operation(db, row, 'verified', verification)
            return verification

        return routes
