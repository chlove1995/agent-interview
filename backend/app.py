"""Username accounts and private notes in SQLite; public questions in Supabase."""
import sqlite3
import hashlib
import hmac
import uuid
import unicodedata
import json
import logging
import os
import re
import secrets
import time
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Path as PathParam, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from backend.question_import import router as import_router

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
    database_path: str = str(ROOT / 'backend' / 'storage' / 'accounts.sqlite3')

    @property
    def configured(self):
        return bool(re.fullmatch(r'https://[a-z0-9-]+\.supabase\.co', self.supabase_url) and self.publishable_key)

    @classmethod
    def from_env(cls):
        load_dotenv(ROOT / '.env')
        return cls(os.getenv('SUPABASE_URL', '').rstrip('/'), os.getenv('SUPABASE_PUBLISHABLE_KEY', ''),
                   os.getenv('COOKIE_SECURE', 'false').lower() == 'true',
                   os.getenv('DATABASE_PATH', str(ROOT / 'backend' / 'storage' / 'accounts.sqlite3')))


class Credentials(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=3, max_length=32, pattern=r'^[a-zA-Z0-9_\u4e00-\u9fff]+$')
    password: str = Field(min_length=8, max_length=128)


class NoteInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    content: str = Field(max_length=10000)


@dataclass
class Session:
    user: dict
    deadline: float = field(default_factory=lambda: time.time() + SESSION_TTL)


def read_data(name):
    return json.loads((DATA / f'{name}.json').read_text(encoding='utf-8'))


def create_app(settings=None, transport=None):
    settings = settings or Settings.from_env()
    sessions: dict[str, Session] = {}
    db_path = Path(settings.database_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def database():
        connection = sqlite3.connect(db_path, timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys=ON')
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    with database() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
          id TEXT PRIMARY KEY, username TEXT NOT NULL, username_key TEXT NOT NULL UNIQUE,
          password_hash TEXT NOT NULL, salt TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 1,
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS notes (
          user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          question_id TEXT NOT NULL, content TEXT NOT NULL CHECK(length(content)<=10000),
          updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(user_id,question_id)
        );
        """)


    @asynccontextmanager
    async def lifespan(app):
        async with httpx.AsyncClient(timeout=15, transport=transport) as client:
            app.state.http = client
            yield
        sessions.clear()

    app = FastAPI(title='Agent Interview Bank', version='1.0.0', lifespan=lifespan)
    local_questions = read_data('questions')
    local_answers = {question['id']: question for question in local_questions if question.get('answer_revision')}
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

    def establish_session(request, response, user):
        sessions.pop(request.cookies.get(COOKIE, ''), None)
        sid = secrets.token_urlsafe(32)
        sessions[sid] = Session(user)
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
                # Until the SQL content update is applied, serve the reviewed local revision.
                # Once the cloud carries the revision, future administrator edits take priority.
                for question in bank:
                    local = local_answers.get(question['id'])
                    if local and not question.get('answer_revision'):
                        for key in ('q', 'original_question', 'f', 'reference_answer', 'answer_sources', 'answer_revision', 'answer_review', 'pre'):
                            if key in local:
                                question[key] = local[key]
                            elif key == 'pre':
                                question.pop(key, None)
                source = 'supabase'
            except (HTTPException, KeyError, TypeError):
                warning = '云端题库暂不可用，正在展示内置题库。请检查网络和 SQL 建表/导入步骤。'
        else:
            warning = '正在使用内置题库。注册用户名账号后即可保存私人备注。'
        return {'questions': bank, 'categories': categories, 'sources': sources, 'source': source, 'warning': warning}

    @app.get('/api/session')
    async def session_info(request: Request):
        try:
            return {'user': current_session(request).user}
        except HTTPException:
            return {'user': None}

    attempts = {}

    def throttle(request):
        now = time.monotonic()
        key = request.client.host if request.client else 'local'
        for item in list(attempts):
            attempts[item] = [stamp for stamp in attempts[item] if now - stamp < 300]
            if not attempts[item]:
                del attempts[item]
        entries = attempts.setdefault(key, [])
        if len(entries) >= 20:
            raise HTTPException(429, '尝试次数过多，请 5 分钟后重试')
        entries.append(now)

    def username_key(value):
        return unicodedata.normalize('NFKC', value).casefold()

    @app.post('/api/auth/signup')
    def signup(credentials: Credentials, request: Request, response: Response):
        throttle(request)
        user = {'id': str(uuid.uuid4()), 'username': credentials.username}
        salt = secrets.token_bytes(16)
        digest = hashlib.scrypt(credentials.password.encode(), salt=salt, n=32768, r=8, p=1, maxmem=64*1024*1024).hex()
        try:
            with database() as db:
                db.execute('INSERT INTO users(id,username,username_key,password_hash,salt) VALUES(?,?,?,?,?)',
                           (user['id'], user['username'], username_key(user['username']), digest, salt.hex()))
        except sqlite3.IntegrityError:
            raise HTTPException(409, '用户名已被使用，请选择其他用户名') from None
        return {'user': establish_session(request, response, user), 'message': '注册成功，已自动登录'}

    @app.post('/api/auth/login')
    def login(credentials: Credentials, request: Request, response: Response):
        throttle(request)
        with database() as db:
            row = db.execute('SELECT * FROM users WHERE username_key=?', (username_key(credentials.username),)).fetchone()
        salt = bytes.fromhex(row['salt']) if row else bytes(16)
        digest = hashlib.scrypt(credentials.password.encode(), salt=salt, n=32768, r=8, p=1, maxmem=64*1024*1024).hex()
        if not row or not hmac.compare_digest(digest, row['password_hash']) or not row['is_active']:
            raise HTTPException(401, '用户名或密码错误')
        user = {'id': row['id'], 'username': row['username']}
        return {'user': establish_session(request, response, user)}

    @app.post('/api/auth/logout', status_code=204)
    def logout(request: Request):
        sessions.pop(request.cookies.get(COOKIE, ''), None)
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, path='/', secure=settings.cookie_secure, httponly=True, samesite='strict')
        return response

    @app.get('/api/questions/{question_id}/note')
    def get_note(question_id: QuestionId, request: Request):
        session = current_session(request)
        with database() as db:
            row = db.execute('SELECT content,updated_at FROM notes WHERE user_id=? AND question_id=?', (session.user['id'], question_id)).fetchone()
        return dict(row) if row else {'content': '', 'updated_at': None}

    @app.put('/api/questions/{question_id}/note')
    def save_note(question_id: QuestionId, note: NoteInput, request: Request):
        session = current_session(request)
        with database() as db:
            db.execute("INSERT INTO notes(user_id,question_id,content) VALUES(?,?,?) ON CONFLICT(user_id,question_id) DO UPDATE SET content=excluded.content, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')", (session.user['id'], question_id, note.content))
        return {'saved': True}

    @app.delete('/api/questions/{question_id}/note', status_code=204)
    def delete_note(question_id: QuestionId, request: Request):
        session = current_session(request)
        with database() as db:
            db.execute('DELETE FROM notes WHERE user_id=? AND question_id=?', (session.user['id'], question_id))
        return Response(status_code=204)

    app.include_router(import_router(database, current_session, settings, categories, transport))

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
