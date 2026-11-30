import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import Settings, create_app

WRITE = {'X-Requested-With': 'InterviewBank'}
QID = 'q_' + 'a' * 64


@pytest.mark.parametrize('code,status,expected', [
    ('email_not_confirmed', 400, '邮箱尚未确认'),
    ('invalid_credentials', 400, '邮箱或密码错误'),
    ('email_address_not_authorized', 403, 'SMTP'),
    ('signup_disabled', 422, '关闭了新用户注册'),
    ('over_email_send_rate_limit', 429, '发送过于频繁'),
])
def test_actionable_auth_errors(code, status, expected):
    def handler(request):
        return httpx.Response(status, json={'code': code, 'msg': 'sensitive upstream message'})
    with make_client(handler) as client:
        response = client.post('/api/auth/signup', json={'email': 'a@test.local', 'password': 'password123'}, headers=WRITE)
        assert expected in response.json()['detail']
        assert 'sensitive' not in response.text


def make_client(handler=None, configured=True):
    settings = Settings('https://project.supabase.co' if configured else '', 'public-key' if configured else '')
    return TestClient(create_app(settings, httpx.MockTransport(handler) if handler else None))


def upstream(request):
    if request.url.path.endswith('/token'):
        return httpx.Response(200, json={'access_token': 'jwt-a', 'refresh_token': 'refresh-a', 'expires_in': 3600, 'user': {'id': 'user-a', 'email': 'a@test.local'}})
    if request.url.path.endswith('/question_notes'):
        assert request.headers['authorization'] == 'Bearer jwt-a'
        if request.method == 'GET':
            assert request.url.params['user_id'] == 'eq.user-a'
            return httpx.Response(200, json=[{'content': 'only A', 'updated_at': '2026-11-30T00:00:00Z'}])
        if request.method == 'POST':
            assert json.loads(request.content)['user_id'] == 'user-a'
            return httpx.Response(201)
        return httpx.Response(204)
    return httpx.Response(200, json={})


def login(client):
    result = client.post('/api/auth/login', json={'email': 'a@test.local', 'password': 'password123'}, headers=WRITE)
    assert result.status_code == 200
    assert 'httponly' in result.headers['set-cookie'].lower()
    assert 'access_token' not in result.text


def test_offline_bank_and_anonymous_note_rejected():
    with make_client(configured=False) as client:
        result = client.get('/api/questions').json()
        assert result['source'] == 'local'
        assert len(result['questions']) == 877
        assert len({q['id'] for q in result['questions']}) == 877
        assert client.get(f'/api/questions/{QID}/note').status_code == 401


def test_login_notes_and_logout():
    with make_client(upstream) as client:
        login(client)
        assert client.get('/api/session').json()['user']['id'] == 'user-a'
        assert client.get(f'/api/questions/{QID}/note').json()['content'] == 'only A'
        assert client.put(f'/api/questions/{QID}/note', json={'content': 'private'}, headers=WRITE).status_code == 200
        assert client.delete(f'/api/questions/{QID}/note', headers=WRITE).status_code == 204
        assert client.post('/api/auth/logout', headers=WRITE).status_code == 204
        assert client.get(f'/api/questions/{QID}/note').status_code == 401


def test_csrf_and_client_owner_injection_rejected():
    with make_client(upstream) as client:
        assert client.post('/api/auth/login', json={}).status_code == 403
        assert client.post('/api/auth/login', json={}, headers={**WRITE, 'Origin': 'https://evil.test'}).status_code == 403
        login(client)
        assert client.put(f'/api/questions/{QID}/note', json={'content': 'x', 'user_id': 'victim'}, headers=WRITE).status_code == 422
        assert client.put(f'/api/questions/{QID}/note', json={'content': 'x' * 10001}, headers=WRITE).status_code == 422
        assert client.get('/api/questions/invalid/note').status_code == 422


def test_different_browser_cannot_reuse_session():
    app = create_app(Settings('https://project.supabase.co', 'public-key'), httpx.MockTransport(upstream))
    with TestClient(app) as a, TestClient(app) as b:
        login(a)
        assert b.get(f'/api/questions/{QID}/note').status_code == 401
        assert a.get(f'/api/questions/{QID}/note').status_code == 200


def test_upstream_failure_keeps_private_data_out_of_error():
    def handler(request):
        if request.url.path.endswith('/token'):
            return upstream(request)
        return httpx.Response(500, text='secret upstream details')
    with make_client(handler) as client:
        login(client)
        response = client.get(f'/api/questions/{QID}/note')
        assert response.status_code == 502
        assert 'secret' not in response.text
        assert client.get('/api/questions').json()['source'] == 'local'


def test_expired_session_refreshes_server_side():
    tokens = []
    def handler(request):
        if request.url.path.endswith('/token'):
            tokens.append(request.url.params.get('grant_type'))
            data = upstream(request).json()
            if len(tokens) == 1:
                data['expires_in'] = 0
            return httpx.Response(200, json=data)
        return upstream(request)
    with make_client(handler) as client:
        login(client)
        assert client.get(f'/api/questions/{QID}/note').status_code == 200
        assert tokens == ['password', 'refresh_token']


def test_two_authenticated_accounts_have_separate_notes():
    notes = {}
    def handler(request):
        if request.url.path.endswith('/token'):
            user_id = json.loads(request.content)['email'].split('@')[0]
            return httpx.Response(200, json={'access_token': user_id, 'refresh_token': 'refresh', 'expires_in': 3600, 'user': {'id': user_id}})
        user_id = request.headers.get('authorization', '').removeprefix('Bearer ')
        if request.method == 'POST':
            payload = json.loads(request.content)
            assert payload['user_id'] == user_id
            notes[user_id] = payload['content']
            return httpx.Response(201)
        assert request.url.params['user_id'] == f'eq.{user_id}'
        if request.method == 'DELETE':
            notes.pop(user_id, None)
            return httpx.Response(204)
        return httpx.Response(200, json=[{'content': notes[user_id]}] if user_id in notes else [])
    app = create_app(Settings('https://project.supabase.co', 'public-key'), httpx.MockTransport(handler))
    with TestClient(app) as a, TestClient(app) as b:
        for client, email in [(a, 'a@test.local'), (b, 'b@test.local')]:
            assert client.post('/api/auth/login', json={'email': email, 'password': 'password123'}, headers=WRITE).status_code == 200
        assert a.put(f'/api/questions/{QID}/note', json={'content': 'A private'}, headers=WRITE).status_code == 200
        assert b.get(f'/api/questions/{QID}/note').json()['content'] == ''
        b.put(f'/api/questions/{QID}/note', json={'content': 'B private'}, headers=WRITE)
        assert a.get(f'/api/questions/{QID}/note').json()['content'] == 'A private'
        assert b.get(f'/api/questions/{QID}/note').json()['content'] == 'B private'
        b.delete(f'/api/questions/{QID}/note', headers=WRITE)
        assert a.get(f'/api/questions/{QID}/note').json()['content'] == 'A private'


def test_cloud_question_answer_and_sources_are_preserved():
    def handler(request):
        return httpx.Response(200, json=[{'id': QID, 'payload': {'q': 'Cloud question'}, 'reference_answer': 'Verified answer', 'answer_sources': ['https://docs.test']}])
    with make_client(handler) as client:
        data = client.get('/api/questions').json()
        assert data['source'] == 'supabase'
        assert data['questions'][0]['reference_answer'] == 'Verified answer'
        assert data['questions'][0]['answer_sources'] == ['https://docs.test']
