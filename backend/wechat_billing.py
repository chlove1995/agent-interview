"""微信支付订单、本地额度账本与 Native 支付路由。

独立模块：不 import billing.py，不触碰 OPCPay 链路；仅在 app.py 注册路由。
"""
import json
import logging
import os
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from backend.wechat_pay import WechatPayError

logger = logging.getLogger(__name__)

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS wechat_orders (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
        sku_id TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'NOTPAY',
        amount_fen INTEGER NOT NULL, credits INTEGER NOT NULL,
        code_url TEXT, transaction_id TEXT, paid_at TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE INDEX IF NOT EXISTS wechat_orders_user_idx
        ON wechat_orders(user_id, created_at DESC)""",
    """CREATE TABLE IF NOT EXISTS user_credits (
        user_id TEXT PRIMARY KEY REFERENCES users(id),
        balance INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS credit_ledger (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
        order_id TEXT NOT NULL UNIQUE REFERENCES wechat_orders(id),
        delta INTEGER NOT NULL, balance_after INTEGER NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS credit_usage (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
        operation_id TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
)


def utc_iso(value):
    return value.astimezone(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def load_plans():
    """从 WECHAT_PLANS 读取 sku_id → {fen, credits} 映射。"""
    raw = os.getenv('WECHAT_PLANS', '').strip()
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except ValueError:
        logger.warning('WECHAT_PLANS 不是合法 JSON')
        return {}
    if not isinstance(value, dict):
        return {}
    plans = {}
    for sku, item in value.items():
        if not isinstance(sku, str) or not isinstance(item, dict):
            continue
        fen, credits = item.get('fen'), item.get('credits')
        if (type(fen) is int and 0 < fen <= 10000000 and
                type(credits) is int and 0 < credits <= 10000):
            plans[sku] = {'fen': fen, 'credits': credits}
    return plans


class OrderInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    sku_id: str = Field(min_length=1, max_length=100)


class WechatBilling:
    def __init__(self, database, client):
        self.database = database
        self.client = client
        self.plans = load_plans()
        with database() as db:
            for statement in SCHEMA:
                db.execute(statement)

    @property
    def enabled(self):
        return self.client is not None and bool(self.plans)

    def balance(self, uid):
        with self.database() as db:
            row = db.execute('SELECT balance FROM user_credits WHERE user_id=?', (uid,)).fetchone()
        return int(row['balance']) if row else 0

    def has_credit(self, uid):
        return self.balance(uid) > 0

    def reserve_local(self, uid, kind, action, target):
        """在 OPCPay 的 billing_operations 表里预约本地业务记录，复用现有 state 流转。

        仅在本地额度可用时由 app.py 调用；OPCPay 侧的 reserve/consume 一行不改。
        """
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

    def consume_local(self, uid, operation_id):
        """扣本地额度；返回 True 表示已扣，False 表示无本地额度。"""
        with self.database() as db:
            # 幂等先于扣减：同一 operation 重复请求直接返回，不重复扣次数。
            existing = db.execute('SELECT id FROM credit_usage WHERE operation_id=?',
                                  (operation_id,)).fetchone()
            if existing:
                return True
            row = db.execute('SELECT balance FROM user_credits WHERE user_id=?', (uid,)).fetchone()
            if not row or int(row['balance']) <= 0:
                return False
            recorded = db.execute(
                'INSERT OR IGNORE INTO credit_usage(id,user_id,operation_id) VALUES(?,?,?)',
                (uuid.uuid4().hex, uid, operation_id),
            )
            if recorded.rowcount != 1:
                return True
            updated = db.execute(
                'UPDATE user_credits SET balance=balance-1, updated_at=? '
                'WHERE user_id=? AND balance>0',
                (utc_iso(datetime.now(timezone.utc)), uid),
            )
            if updated.rowcount != 1:
                # 余额并发扣完，回滚本次流水。
                db.execute('DELETE FROM credit_usage WHERE operation_id=?', (operation_id,))
                return False
        return True

    def mark_paid(self, out_trade_no, transaction_id, expected_fen):
        """支付回调发货。返回 True 表示本次新发货，False 表示重复回调。"""
        with self.database() as db:
            order = db.execute('SELECT * FROM wechat_orders WHERE id=?', (out_trade_no,)).fetchone()
            if not order:
                raise WechatPayError('回调订单不存在')
            if int(order['amount_fen']) != expected_fen:
                raise WechatPayError('回调金额与订单不一致')
            if order['state'] == 'PAID':
                return False
            claimed = db.execute(
                "UPDATE wechat_orders SET state='PAID', transaction_id=?, paid_at=? "
                "WHERE id=? AND state='NOTPAY'",
                (transaction_id or '', utc_iso(datetime.now(timezone.utc)), out_trade_no),
            )
            if claimed.rowcount != 1:
                return False
            current = db.execute('SELECT balance FROM user_credits WHERE user_id=?',
                                 (order['user_id'],)).fetchone()
            previous = int(current['balance']) if current else 0
            db.execute(
                'INSERT INTO user_credits(user_id,balance,updated_at) VALUES(?,?,?) '
                'ON CONFLICT(user_id) DO UPDATE SET balance=balance+excluded.balance, '
                'updated_at=excluded.updated_at',
                (order['user_id'], int(order['credits']), utc_iso(datetime.now(timezone.utc))),
            )
            db.execute(
                'INSERT OR IGNORE INTO credit_ledger(id,user_id,order_id,delta,balance_after) '
                'VALUES(?,?,?,?,?)',
                (uuid.uuid4().hex, order['user_id'], out_trade_no,
                 int(order['credits']), previous + int(order['credits'])),
            )
        return True

    async def sync_order(self, client, out_trade_no):
        """主动向微信查询订单状态（补单兜底）。"""
        with self.database() as db:
            order = db.execute('SELECT * FROM wechat_orders WHERE id=?', (out_trade_no,)).fetchone()
        if not order or order['state'] != 'NOTPAY':
            return {'state': order['state'] if order else 'NOTFOUND'}
        result = await self.client.query_order(client, out_trade_no)
        trade_state = result.get('trade_state', 'UNKNOWN')
        if trade_state == 'SUCCESS':
            transaction_id = result.get('transaction_id', '')
            total = (result.get('amount') or {}).get('total')
            if type(total) is not int:
                raise WechatPayError('微信订单金额格式异常')
            self.mark_paid(out_trade_no, transaction_id, total)
        elif trade_state in ('CLOSED', 'PAYERROR', 'REVOKED'):
            with self.database() as db:
                db.execute("UPDATE wechat_orders SET state='CLOSED' WHERE id=? AND state='NOTPAY'",
                           (out_trade_no,))
        return {'state': 'PAID' if trade_state == 'SUCCESS' else trade_state}

    def router(self, current_session):
        routes = APIRouter(prefix='/api/pay/wechat')

        @routes.post('/orders')
        async def create_order(request: Request, body: OrderInput):
            uid = current_session(request).user['id']
            if not self.enabled:
                raise HTTPException(503, '微信支付尚未配置或套餐未上架')
            plan = self.plans.get(body.sku_id)
            if not plan:
                raise HTTPException(422, '该套餐暂不支持微信支付')
            out_trade_no = uuid.uuid4().hex
            with self.database() as db:
                db.execute(
                    'INSERT INTO wechat_orders(id,user_id,sku_id,amount_fen,credits) VALUES(?,?,?,?,?)',
                    (out_trade_no, uid, body.sku_id, plan['fen'], plan['credits']),
                )
            label = f"AI点评 {plan['credits']} 次"
            try:
                code_url = await self.client.native_order(
                    request.app.state.http, out_trade_no=out_trade_no,
                    description=label, amount_fen=plan['fen'])
            except WechatPayError as error:
                with self.database() as db:
                    db.execute("UPDATE wechat_orders SET state='CLOSED' WHERE id=?", (out_trade_no,))
                logger.warning('微信 Native 下单失败：%s', error)
                raise HTTPException(503, '微信支付下单失败，请稍后重试') from None
            with self.database() as db:
                db.execute('UPDATE wechat_orders SET code_url=? WHERE id=?', (code_url, out_trade_no))
            return {'id': out_trade_no, 'state': 'NOTPAY', 'code_url': code_url,
                    'amount_fen': plan['fen'], 'credits': plan['credits']}

        @routes.get('/orders/{order_id}')
        async def order_status(order_id: str, request: Request):
            uid = current_session(request).user['id']
            with self.database() as db:
                row = db.execute('SELECT id,state,paid_at,credits,amount_fen FROM wechat_orders '
                                 'WHERE id=? AND user_id=?', (order_id, uid)).fetchone()
            if not row:
                raise HTTPException(404, '订单不存在')
            return dict(row)

        @routes.post('/orders/{order_id}/sync')
        async def sync_order_status(order_id: str, request: Request):
            uid = current_session(request).user['id']
            with self.database() as db:
                row = db.execute('SELECT id FROM wechat_orders WHERE id=? AND user_id=?',
                                 (order_id, uid)).fetchone()
            if not row:
                raise HTTPException(404, '订单不存在')
            if not self.enabled:
                raise HTTPException(503, '微信支付尚未配置')
            try:
                return await self.sync_order(request.app.state.http, order_id)
            except WechatPayError as error:
                raise HTTPException(502, str(error)) from None

        @routes.get('/credits')
        def credits(request: Request):
            uid = current_session(request).user['id']
            return {'balance': self.balance(uid), 'enabled': self.enabled}

        @routes.post('/notify')
        async def notify(request: Request):
            body = (await request.body()).decode('utf-8')
            if not self.client:
                raise HTTPException(503, '微信支付未配置')
            try:
                result = self.client.verify_notification(dict(request.headers), body)
            except WechatPayError as error:
                logger.warning('微信回调验签失败：%s', error)
                raise HTTPException(401, '回调签名无效') from None
            if result.get('trade_state') != 'SUCCESS':
                return {'code': 'SUCCESS', 'message': '成功'}
            out_trade_no = result.get('out_trade_no', '')
            total = (result.get('amount') or {}).get('total')
            if not isinstance(out_trade_no, str) or type(total) is not int:
                raise HTTPException(400, '回调数据不完整')
            try:
                self.mark_paid(out_trade_no, result.get('transaction_id', ''), total)
            except WechatPayError as error:
                logger.warning('微信回调处理失败：%s', error)
                raise HTTPException(400, str(error)) from None
            return {'code': 'SUCCESS', 'message': '成功'}

        return routes
