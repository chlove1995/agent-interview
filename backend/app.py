"""Same-origin API: user sessions stay server-side; Supabase RLS stays enabled."""
import asyncio
import json
import logging
import os
import re
import secrets
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Path as PathParam, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'backend' / 'data'
COOKIE = 'interview_session'
SESSION_TTL = 7 * 24 * 3600
logger = logging.getLogger('interview_bank')
QuestionId = Annotated[str, PathParam(pattern=r'^q_[a-f0-9]{64}$')]


@dataclass
class Settings:
    supabase_url: str = ''
    publishable_key: str = ''
    cookie_secure: bool = False

    @property
    def configured(self):
        return bool(re.fullmatch(r'https://[a-z0-9-]+\.supabase\.co', self.supabase_url) and self.publishable_key)

    @classmethod
    def from_env(cls):
        load_dotenv(ROOT / '.env')
        return cls(os.getenv('SUPABASE_URL', '').rstrip('/'), os.getenv('SUPABASE_PUBLISHABLE_KEY', ''), os.getenv('COOKIE_SECURE', 'false').lower() == 'true')


class Credentials(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: str = Field(min_length=3, max_length=254, pattern=r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
    password: str = Field(min_length=8, max_length=128)


class NoteInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    content: str = Field(max_length=10000)


@dataclass
class Session:
    user: dict
    access_token: str
    refresh_token: str
    expires_at: float
    deadline: float = field(default_factory=lambda: time.time() + SESSION_TTL)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


def read_data(name):
    return json.loads((DATA / f'{name}.json').read_text(encoding='utf-8'))


def create_app(settings=None, transport=None):
    settings = settings or Settings.from_env()
    sessions: dict[str, Session] = {}

    @asynccontextmanager
    async def lifespan(app):
        async with httpx.AsyncClient(timeout=15, transport=transport) as client:
            app.state.http = client
            yield
        sessions.clear()

    app = FastAPI(title='Agent Interview Bank', version='1.0.0', lifespan=lifespan)
    local_questions = read_data('questions')
    categories, sources = read_data('categories'), read_data('sources')

    @app.middleware('http')
    async def security_headers(request: Request, call_next):
        if request.url.path.startswith('/api/') and request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}:
            origin = request.headers.get('origin')
            expected = f'{request.url.scheme}://{request.headers.get("host", "")}'
            if request.headers.get('x-requested-with') != 'InterviewBank' or (origin and origin != expected):
                return JSONResponse({'detail': '请求来源校验失败'}, status_code=403)
        response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'same-origin'
        if request.url.path == '/':
            response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
        if request.url.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    async def supabase(method, path, *, token=None, params=None, body=None, prefer=None):
        if not settings.configured:
            raise HTTPException(503, '尚未配置 Supabase，请检查根目录 .env')
        headers = {'apikey': settings.publishable_key}
        if token:
            headers['Authorization'] = f'Bearer {token}'
        if prefer:
            headers['Prefer'] = prefer
        try:
            result = await app.state.http.request(method, settings.supabase_url + path, headers=headers, params=params, json=body)
        except httpx.RequestError:
            logger.warning('Supabase request unavailable: %s %s', method, path)
            raise HTTPException(502, '云端服务连接失败，请稍后重试') from None
        if result.is_error:
            if path.startswith('/auth/'):
                try:
                    error_code = result.json().get('code', '')
                except (ValueError, AttributeError):
                    error_code = ''
                messages = {
                    'email_not_confirmed': '邮箱尚未确认，请打开注册确认邮件并点击链接，再回来登录。',
                    'invalid_credentials': '邮箱或密码错误。首次使用请先点击注册；登录不会发送确认邮件。',
                    'email_address_not_authorized': '当前邮件服务不允许向此邮箱发信。请在 Supabase 配置自定义 SMTP 后重试注册。',
                    'signup_disabled': 'Supabase 关闭了新用户注册，请在 Authentication 中开启。',
                    'email_provider_disabled': 'Supabase 未开启邮箱登录，请在 Authentication 中启用 Email。',
                    'over_email_send_rate_limit': '确认邮件发送过于频繁或邮件额度已用完，请稍后重试，或配置自定义 SMTP。',
                    'email_address_invalid': '邮箱地址无效，请检查完整地址和域名后重试。',
                    'weak_password': '密码强度不足，请按 Supabase 的密码要求设置更强的密码。',
                    'user_already_exists': '该邮箱已注册，请确认邮箱后使用原密码登录。',
                }
                if error_code in messages:
                    raise HTTPException(429 if result.status_code == 429 else 400, messages[error_code])
            if result.status_code in (400, 401, 403, 422) and path.startswith('/auth/'):
                raise HTTPException(401, '认证失败，请检查邮箱、密码和邮件确认状态；首次使用请先注册。')
            if result.status_code == 429:
                raise HTTPException(429, '请求过于频繁，请稍后重试')
            logger.warning('Supabase rejected request: %s %s status=%s', method, path, result.status_code)
            raise HTTPException(502, '云端操作失败，请检查建表和权限配置')
        try:
            return result.json() if result.content else None
        except ValueError:
            raise HTTPException(502, '云端返回了无法识别的数据') from None

    def current_session(request):
        now = time.time()
        for sid in [sid for sid, item in sessions.items() if item.deadline <= now]:
            sessions.pop(sid, None)
        session = sessions.get(request.cookies.get(COOKIE, ''))
        if not session:
            raise HTTPException(401, '请先登录')
        return session

    async def authenticated(request):
        session = current_session(request)
        async with session.lock:
            if session.expires_at <= time.time() + 30:
                try:
                    fresh = await supabase('POST', '/auth/v1/token', params={'grant_type': 'refresh_token'}, body={'refresh_token': session.refresh_token})
                except HTTPException as error:
                    if error.status_code == 401:
                        sessions.pop(request.cookies.get(COOKIE, ''), None)
                    raise
                if fresh['user']['id'] != session.user['id']:
                    sessions.pop(request.cookies.get(COOKIE, ''), None)
                    raise HTTPException(401, '会话无效，请重新登录')
                session.access_token = fresh['access_token']
                session.refresh_token = fresh['refresh_token']
                session.expires_at = time.time() + fresh['expires_in']
        return session

    def establish_session(request, response, data):
        sessions.pop(request.cookies.get(COOKIE, ''), None)
        sid = secrets.token_urlsafe(32)
        user = {'id': data['user']['id'], 'email': data['user'].get('email', '')}
        sessions[sid] = Session(user, data['access_token'], data['refresh_token'], time.time() + data['expires_in'])
        response.set_cookie(COOKIE, sid, max_age=SESSION_TTL, httponly=True, secure=settings.cookie_secure, samesite='strict', path='/')
        return user

    @app.get('/api/health')
    async def health():
        return {'status': 'ok', 'supabase_configured': settings.configured}

    @app.get('/api/questions')
    async def questions():
        bank, source, warning = local_questions, 'local', ''
        if settings.configured:
            try:
                rows, offset = [], 0
                while True:
                    batch = await supabase('GET', '/rest/v1/questions', params={'select': 'id,payload,reference_answer,answer_sources', 'order': 'position.asc,id.asc', 'limit': 500, 'offset': offset})
                    if not isinstance(batch, list):
                        raise HTTPException(502, '题库格式错误')
                    rows.extend(batch)
                    if len(batch) < 500:
                        break
                    offset += len(batch)
                if not rows:
                    raise HTTPException(502, '云端题库为空')
                bank = [{**row['payload'], 'id': row['id'], 'reference_answer': row['reference_answer'], 'answer_sources': row['answer_sources']} for row in rows]
                source = 'supabase'
            except (HTTPException, KeyError, TypeError):
                warning = '云端题库暂不可用，正在展示内置题库。请检查网络和 SQL 建表/导入步骤。'
        else:
            warning = '正在使用内置题库。配置 Supabase 后可登录并保存私人备注。'
        return {'questions': bank, 'categories': categories, 'sources': sources, 'source': source, 'warning': warning}

    @app.get('/api/session')
    async def session_info(request: Request):
        try:
            return {'user': current_session(request).user}
        except HTTPException:
            return {'user': None}

    @app.post('/api/auth/login')
    async def login(credentials: Credentials, request: Request, response: Response):
        data = await supabase('POST', '/auth/v1/token', params={'grant_type': 'password'}, body=credentials.model_dump())
        return {'user': establish_session(request, response, data)}

    @app.post('/api/auth/signup')
    async def signup(credentials: Credentials, request: Request, response: Response):
        data = await supabase('POST', '/auth/v1/signup', body=credentials.model_dump())
        if data.get('access_token'):
            return {'user': establish_session(request, response, data), 'message': '注册并登录成功'}
        return {'user': None, 'message': '注册请求已提交。请检查确认邮件，确认后回来登录。'}

    @app.post('/api/auth/logout', status_code=204)
    async def logout(request: Request):
        # Remove the server session before attempting the network request.
        session = sessions.pop(request.cookies.get(COOKIE, ''), None)
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, path='/', secure=settings.cookie_secure, httponly=True, samesite='strict')
        if session:
            try:
                await supabase('POST', '/auth/v1/logout', token=session.access_token, params={'scope': 'local'})
            except HTTPException:
                pass
        return response

    @app.get('/api/questions/{question_id}/note')
    async def get_note(question_id: QuestionId, request: Request):
        session = await authenticated(request)
        rows = await supabase('GET', '/rest/v1/question_notes', token=session.access_token, params={'select': 'content,updated_at', 'user_id': f'eq.{session.user["id"]}', 'question_id': f'eq.{question_id}'})
        return rows[0] if rows else {'content': '', 'updated_at': None}

    @app.put('/api/questions/{question_id}/note')
    async def save_note(question_id: QuestionId, note: NoteInput, request: Request):
        session = await authenticated(request)
        await supabase('POST', '/rest/v1/question_notes', token=session.access_token, params={'on_conflict': 'user_id,question_id'}, body={'user_id': session.user['id'], 'question_id': question_id, 'content': note.content}, prefer='resolution=merge-duplicates,return=minimal')
        return {'saved': True}

    @app.delete('/api/questions/{question_id}/note', status_code=204)
    async def delete_note(question_id: QuestionId, request: Request):
        session = await authenticated(request)
        await supabase('DELETE', '/rest/v1/question_notes', token=session.access_token, params={'user_id': f'eq.{session.user["id"]}', 'question_id': f'eq.{question_id}'}, prefer='return=minimal')
        return Response(status_code=204)

    dist = ROOT / 'frontend' / 'dist'
    if (dist / 'assets').exists():
        app.mount('/assets', StaticFiles(directory=dist / 'assets'), name='assets')

    @app.get('/')
    async def index():
        if not (dist / 'index.html').exists():
            raise HTTPException(503, '请先运行 frontend 的 npm run build')
        return FileResponse(dist / 'index.html')

    return app


app = create_app()
