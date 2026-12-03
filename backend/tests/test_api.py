import sqlite3
import httpx
import pytest
from fastapi.testclient import TestClient
from backend.app import Settings, create_app, read_data

WRITE = {'X-Requested-With': 'InterviewBank'}
QID = 'q_' + 'a' * 64

@pytest.fixture
def app(tmp_path):
    return create_app(Settings(database_path=str(tmp_path / 'accounts.sqlite3')))

def signup(client, username='Alice'):
    return client.post('/api/auth/signup', headers=WRITE, json={'username': username, 'password': 'test-password-123'})

def test_register_login_and_hash(app):
    with TestClient(app) as client:
        result = signup(client)
        assert result.status_code == 200
        assert result.json()['user']['username'] == 'Alice'
        assert 'httponly' in result.headers['set-cookie'].lower()
        assert 'password' not in result.json()['user']
        assert signup(client, 'alice').status_code == 409
        assert client.post('/api/auth/logout', headers=WRITE).status_code == 204
        assert client.get('/api/session').json()['user'] is None
        assert client.post('/api/auth/login', headers=WRITE, json={'username': 'ALICE', 'password': 'test-password-123'}).status_code == 200
        assert client.post('/api/auth/login', headers=WRITE, json={'username': 'Alice', 'password': 'wrong-password'}).status_code == 401

def test_two_users_cannot_read_modify_delete_others_notes(app):
    with TestClient(app) as a, TestClient(app) as b:
        signup(a, 'Alice'); signup(b, 'Bobby')
        path = f'/api/questions/{QID}/note'
        assert a.put(path, headers=WRITE, json={'content': 'A private'}).status_code == 200
        assert b.get(path).json()['content'] == ''
        assert b.put(path, headers=WRITE, json={'content': 'attack', 'user_id': 'victim'}).status_code == 422
        b.put(path, headers=WRITE, json={'content': 'B private'})
        b.delete(path, headers=WRITE)
        assert a.get(path).json()['content'] == 'A private'
        a.post('/api/auth/logout', headers=WRITE)
        assert a.get(path).status_code == 401

def test_persistence_and_no_plaintext(tmp_path):
    filename = tmp_path / 'accounts.sqlite3'
    settings = Settings(database_path=str(filename))
    with TestClient(create_app(settings)) as client:
        signup(client)
        client.put(f'/api/questions/{QID}/note', headers=WRITE, json={'content': 'saved'})
    with sqlite3.connect(filename) as db:
        password_hash, salt = db.execute('select password_hash,salt from users').fetchone()
        assert password_hash != 'test-password-123'
        assert len(salt) == 32
    with TestClient(create_app(settings)) as client:
        assert client.get('/api/session').json()['user'] is None
        client.post('/api/auth/login', headers=WRITE, json={'username':'Alice','password':'test-password-123'})
        assert client.get(f'/api/questions/{QID}/note').json()['content'] == 'saved'

def test_validation_and_csrf(app):
    with TestClient(app) as client:
        assert client.post('/api/auth/signup', json={}).status_code == 403
        assert client.post('/api/auth/signup', headers={**WRITE,'Origin':'https://evil.test'}, json={}).status_code == 403
        for username in ['a', 'user@example.com', "bad name", "x' OR 1=1"]:
            assert signup(client, username).status_code == 422
        signup(client)
        assert client.put(f'/api/questions/{QID}/note', headers=WRITE, json={'content':'x'*10001}).status_code == 422
        assert client.get('/api/questions/invalid/note').status_code == 422

def test_rate_limit(app):
    with TestClient(app) as client:
        for _ in range(20):
            assert client.post('/api/auth/login',headers=WRITE,json={'username':'missing','password':'wrong-password'}).status_code == 401
        assert signup(client).status_code == 429

def test_offline_public_bank(app):
    with TestClient(app) as client:
        data = client.get('/api/questions').json()
        assert len(data['questions']) == 877
        assert data['source'] == 'local'


def test_feedback_is_private_per_user_and_question(tmp_path, monkeypatch):
    monkeypatch.setenv('LLM_API_KEY', 'mock-key')
    monkeypatch.setenv('LLM_MODEL', 'mock-model')
    monkeypatch.setenv('LLM_BASE_URL', 'https://model.example/v1')
    first, second = [q for q in read_data('questions') if q.get('reference_answer')][:2]
    path = f'/api/questions/{first["id"]}'
    calls = []

    def model(request):
        import json
        inputs = json.loads(json.loads(request.content)['messages'][1]['content'])
        calls.append(inputs)
        return httpx.Response(200, json={'choices': [{'message': {'content': '评分：60/100\n遗漏重点：任务状态'}}]})

    settings = Settings(database_path=str(tmp_path / 'feedback.sqlite3'))
    with TestClient(create_app(settings, httpx.MockTransport(model))) as client:
        assert client.get(path + '/feedback').status_code == 401
        assert signup(client).status_code == 200
        assert client.post(path + '/feedback', headers=WRITE).status_code == 422
        assert client.put(path + '/note', headers=WRITE, json={'content': '我的理解'}).status_code == 200
        result = client.post(path + '/feedback', headers=WRITE)
        assert result.status_code == 200
        assert calls == [{'题目': first['q'], '参考答案': first['reference_answer'], '我的理解': '我的理解'}]
        assert client.get(f'/api/questions/{second["id"]}/feedback').json()['content'] == ''
        assert client.put(path + '/note', headers=WRITE, json={'content': '修改后的理解'}).status_code == 200
        assert client.get(path + '/feedback').json()['stale'] is True
        assert client.post('/api/auth/logout', headers=WRITE).status_code == 204
        assert signup(client, 'Bobby').status_code == 200
        assert client.get(path + '/feedback').json()['content'] == ''

    with TestClient(create_app(settings)) as client:
        assert client.post('/api/auth/login', headers=WRITE, json={'username': 'Alice', 'password': 'test-password-123'}).status_code == 200
        assert client.get(path + '/feedback').json()['content'] == '评分：60/100\n遗漏重点：任务状态'

def test_paid_feedback_recovers_after_lost_consumption_response(tmp_path, monkeypatch):
    import uuid
    from fastapi import HTTPException
    from backend.billing import Billing

    monkeypatch.setenv('LLM_API_KEY', 'mock-key')
    monkeypatch.setenv('LLM_MODEL', 'mock-model')
    monkeypatch.setenv('LLM_BASE_URL', 'https://model.example/v1')
    question = next(q for q in read_data('questions') if q.get('reference_answer'))
    path = f'/api/questions/{question["id"]}'
    debit_ids = []
    model_calls = []
    entitled = False

    async def payment(self, operation, **data):
        if operation == 'access':
            return {'access_granted': entitled, 'remaining': int(entitled),
                    'requires_consumption': True, 'quota_unit': 'COUNT'}
        if operation in ('product', 'capabilities'):
            return {}
        key = data['idempotencyKey']
        if operation == 'consume':
            debit_ids.append(key)
            raise HTTPException(503, 'Payment response lost')
        assert operation == 'consumption'
        if key not in debit_ids:
            return {}
        return {'status': 'SUCCEEDED', 'confirmed': True, 'idempotency_key': key,
                'quota_unit': 'COUNT', 'consumed': 1}

    def model(request):
        model_calls.append(request)
        return httpx.Response(200, json={
            'choices': [{'message': {'content': '评分：60/100\n遗漏重点：任务状态'}}],
            'usage': {'prompt_tokens': 20, 'completion_tokens': 10},
        })

    monkeypatch.setattr(Billing, 'call', payment)
    settings = Settings(database_path=str(tmp_path / 'paid.sqlite3'), billing_enabled=True)
    with TestClient(create_app(settings, httpx.MockTransport(model))) as client:
        assert signup(client).status_code == 200
        assert client.put(path + '/note', headers=WRITE, json={'content': '我的理解'}).status_code == 200
        headers = {**WRITE, 'X-AI-Action': str(uuid.uuid4())}
        assert client.post(path + '/feedback', headers=headers).status_code == 409
        assert not model_calls and not debit_ids
        entitled = True
        assert client.post(path + '/feedback', headers=headers).status_code == 503
        assert client.get(path + '/feedback').json()['content'] == ''
        retry = client.post(path + '/feedback', headers=headers)
        assert retry.status_code == 200
        assert client.post(path + '/feedback', headers=headers).json() == retry.json()
        assert len(model_calls) == len(debit_ids) == 1
        assert client.get('/api/billing').json()['totals'] == {'calls': 1, 'input_tokens': 20, 'output_tokens': 10}
        assert signup(client, 'Bobby').status_code == 200
        assert client.get('/api/billing').json()['usage'] == []


def test_signup_avatar_persists_and_is_private(tmp_path):
    from base64 import b64encode
    from io import BytesIO
    from PIL import Image

    source = BytesIO()
    Image.new('RGB', (256, 128), 'blue').save(source, 'PNG')
    settings = Settings(database_path=str(tmp_path / 'avatars.sqlite3'))
    with TestClient(create_app(settings)) as client:
        credentials = {'username': 'Alice', 'password': 'test-password-123'}
        response = client.post('/api/auth/signup', headers=WRITE, json={
            **credentials, 'avatar': b64encode(source.getvalue()).decode(),
        })
        avatar_url = response.json()['user']['avatar_url']
        assert response.status_code == 200
        avatar = client.get(avatar_url)
        assert avatar.headers['content-type'] == 'image/jpeg'
        assert Image.open(BytesIO(avatar.content)).size == (192, 192)
    with TestClient(create_app(settings)) as client:
        assert client.get(avatar_url).status_code == 401
        assert client.post('/api/auth/signup', headers=WRITE, json={
            'username': 'Bob', 'password': 'test-password-123', 'avatar': 'PGh0bWw+',
        }).status_code == 422
        assert signup(client, 'Bob').status_code == 200
        assert client.get(avatar_url).status_code == 404
        response = client.post('/api/auth/login', headers=WRITE, json=credentials)
        assert response.json()['user']['avatar_url'] == avatar_url
        assert client.get(avatar_url).content == avatar.content


def test_alipay_checkout_link_formats():
    from backend.billing import checkout_link

    assert checkout_link('alipays://platformapi/startapp?appId=123')
    assert checkout_link('https://mobilecodec.alipay.com/example', native=False)
    assert not checkout_link('alipays://platformapi/otherapp')
    assert not checkout_link('https://mobilecodec.alipay.com.example.com')
    assert not checkout_link('javascript:alert(1)')
