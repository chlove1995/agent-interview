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

        replacement = BytesIO()
        Image.new('RGB', (128, 256), 'red').save(replacement, 'PNG')
        changed = {'avatar': b64encode(replacement.getvalue()).decode()}
        assert client.put(avatar_url, headers=WRITE, json={'avatar': 'PGh0bWw+'}).status_code == 422
        assert client.get(avatar_url).content == avatar.content
        assert client.put(avatar_url, headers=WRITE, json={**changed, 'user_id': 'Bob'}).status_code == 422
        updated = client.put(avatar_url, headers=WRITE, json=changed)
        assert updated.status_code == 200
        assert client.get('/api/session').json()['user']['avatar_url'] == updated.json()['user']['avatar_url']
        new_image = client.get(updated.json()['user']['avatar_url']).content
        assert new_image != avatar.content
        assert client.post('/api/auth/logout', headers=WRITE).status_code == 204
        assert client.put(avatar_url, headers=WRITE, json=changed).status_code == 401
        assert client.post('/api/auth/login', headers=WRITE, json=credentials).status_code == 200
        assert client.get(avatar_url).content == new_image


def test_alipay_checkout_link_formats():
    from backend.billing import checkout_link

    assert checkout_link('alipays://platformapi/startapp?appId=123')
    assert checkout_link('https://mobilecodec.alipay.com/example', native=False)
    assert not checkout_link('alipays://platformapi/otherapp')
    assert not checkout_link('https://mobilecodec.alipay.com.example.com')
    assert not checkout_link('javascript:alert(1)')


def test_expired_checkout_keeps_order_and_requires_new_action(tmp_path, monkeypatch):
    import uuid
    from fastapi import HTTPException
    from backend.billing import Billing

    purchase_ids = []

    async def provider(self, operation, **data):
        if operation == 'product':
            return {'capability_status': 'ENABLED', 'billing_mode': 'QUANTITY', 'quota_unit': 'COUNT',
                    'charging_options': [{'sku_id': 'count-100', 'quota_unit': 'COUNT'}]}
        if operation == 'capabilities':
            return {'capabilities': {'transaction_query': True}}
        if operation == 'transaction':
            return {'status': 'PENDING', **data}
        order_id = data['idempotencyKey']
        if operation == 'purchase_entry':
            return {'status': 'EXPIRED', 'user_id': data['userId'], 'idempotency_key': order_id}
        assert operation == 'purchase'
        purchase_ids.append(order_id)
        if len(set(purchase_ids)) == 1:
            raise HTTPException(503, 'Provider did not return an entry')
        return {'status': 'READY', 'idempotency_key': order_id,
                'purchase_url': 'alipays://platformapi/startapp?appId=123'}

    monkeypatch.setattr(Billing, 'call', provider)
    settings = Settings(database_path=str(tmp_path / 'purchase.sqlite3'), billing_enabled=True)
    with TestClient(create_app(settings)) as client:
        assert signup(client).status_code == 200
        path = '/api/billing/purchase'
        body = {'action': str(uuid.uuid4()), 'sku_id': 'count-100'}
        assert client.post(path, headers=WRITE, json=body).status_code == 410
        assert client.post(path, headers=WRITE, json=body).status_code == 410
        assert purchase_ids[0] == purchase_ids[1]
        status = client.get(f'{path}/{purchase_ids[0]}').json()
        assert status['status'] == 'PENDING'
        assert status['entry_expired'] is True
        body['action'] = str(uuid.uuid4())
        checkout = client.post(path, headers=WRITE, json=body)
        assert checkout.status_code == 200
        assert checkout.json()['id'] != purchase_ids[0]


def test_password_recovery_rotates_and_redeems_once(tmp_path):
    settings = Settings(database_path=str(tmp_path / 'recovery.sqlite3'))
    recovery = '/api/auth/recovery-code'
    reset = '/api/auth/reset-password'
    old_password = 'test-password-123'
    with TestClient(create_app(settings)) as client:
        assert client.post(recovery, headers=WRITE, json={'password': old_password}).status_code == 401
        assert signup(client).status_code == 200
        assert client.post(recovery, headers=WRITE, json={'password': 'wrong-password'}).status_code == 403
        old_code = client.post(recovery, headers=WRITE, json={'password': old_password}).json()['code']
        code = client.post(recovery, headers=WRITE, json={'password': old_password}).json()['code']
        with sqlite3.connect(settings.database_path) as db:
            stored = db.execute('SELECT code_hash FROM password_recovery').fetchone()[0]
            assert code != stored and len(stored) == 64
    app = create_app(settings)
    with TestClient(app) as current, TestClient(app) as recovery_client:
        credentials = {'username': 'ALICE', 'password': old_password}
        assert current.post('/api/auth/login', headers=WRITE, json=credentials).status_code == 200
        body = {'username': 'ALICE', 'password': 'new-test-password-456', 'recovery_code': old_code}
        assert recovery_client.post(reset, headers=WRITE, json=body).status_code == 400
        body['recovery_code'] = code
        assert recovery_client.post(reset, headers=WRITE, json=body).status_code == 200
        assert current.get('/api/session').json()['user'] is None
        assert recovery_client.post(reset, headers=WRITE, json=body).status_code == 400
        assert current.post('/api/auth/login', headers=WRITE, json=credentials).status_code == 401
        credentials['password'] = body['password']
        assert current.post('/api/auth/login', headers=WRITE, json=credentials).status_code == 200


def test_billing_usage_history_pages_only_current_user(tmp_path):
    filename = str(tmp_path / 'usage.sqlite3')
    with TestClient(create_app(Settings(database_path=filename))) as client:
        assert client.get('/api/billing/usage').status_code == 401
        uid = signup(client).json()['user']['id']
        other = signup(client, 'Bobby').json()['user']['id']
        with sqlite3.connect(filename) as db:
            db.executemany(
                'INSERT INTO ai_usage(id,user_id,kind,model,status) VALUES(?,?,?,?,?)',
                [(f'usage-{i:02}', uid if i < 21 else other, 'feedback', 'test', 'completed') for i in range(22)],
            )
        assert client.get('/api/billing/usage').json()['totals']['calls'] == 1
        client.post('/api/auth/login', headers=WRITE, json={'username': 'Alice', 'password': 'test-password-123'})
        first = client.get('/api/billing/usage').json()
        second = client.get('/api/billing/usage?page=2').json()
        assert first['has_more'] and len(first['usage']) == 20
        assert not second['has_more'] and [item['id'] for item in second['usage']] == ['usage-00']
        assert first['totals']['calls'] == second['totals']['calls'] == 21
        assert 'usage' not in client.get('/api/billing?include_usage=false').json()


def test_reading_position_is_persisted_and_account_scoped(tmp_path):
    settings = Settings(database_path=str(tmp_path / 'reading.sqlite3'))
    path = '/api/reading-position'
    position = {'id': 'q_' + 'a' * 64, 'favorites': False,
                'filters': {'cat': 'tool', 'src': 'all', 'tags': [], 'kw': '', 'sort': 'default'}}
    with TestClient(create_app(settings)) as client:
        assert client.get(path).status_code == 401
        signup(client)
        assert client.get(path).json() == {'position': None}
        assert client.put(path, headers=WRITE, json=position).status_code == 204
        assert client.put(path, headers=WRITE, json={**position, 'user_id': 'someone-else'}).status_code == 422
        signup(client, 'Bobby')
        assert client.get(path).json() == {'position': None}
    with TestClient(create_app(settings)) as client:
        client.post('/api/auth/login', headers=WRITE, json={'username': 'Alice', 'password': 'test-password-123'})
        assert client.get(path).json() == {'position': position}


def test_configured_accounts_can_generate_feedback_without_charging(tmp_path, monkeypatch):
    from backend.billing import Billing
    from backend.wechat_billing import WechatBilling

    monkeypatch.setenv('IMPORT_ADMIN_USERNAMES', 'chenhao, qingchi')
    monkeypatch.setenv('LLM_API_KEY', 'mock-key')
    monkeypatch.setenv('LLM_MODEL', 'mock-model')
    monkeypatch.setenv('LLM_BASE_URL', 'https://model.example/v1')
    question = next(q for q in read_data('questions') if q.get('reference_answer'))
    path = f'/api/questions/{question["id"]}'

    async def gateway(self, operation, **data):
        assert operation == 'access'
        return {'decision': 'PURCHASE_REQUIRED'}

    def has_credit(self, uid):
        return False

    def model(request):
        return httpx.Response(200, json={'choices': [{'message': {'content': '评分：60/100'}}]})

    monkeypatch.setattr(Billing, 'call', gateway)
    monkeypatch.setattr(WechatBilling, 'has_credit', has_credit)
    settings = Settings(database_path=str(tmp_path / 'whitelist.sqlite3'), billing_enabled=True)
    with TestClient(create_app(settings, httpx.MockTransport(model))) as client:
        for username in ('chenhao', 'qingchi', 'qingch'):
            assert signup(client, username).status_code == 200
            assert client.put(path + '/note', headers=WRITE, json={'content': 'test answer'}).status_code == 200
            headers = {**WRITE, 'X-AI-Action': '9446b2cd-a930-47cd-8d64-cb6543167abc'}
            expected = 409 if username == 'qingch' else 200
            assert client.post(path + '/feedback', headers=headers).status_code == expected
            assert client.get('/api/billing/usage').json()['totals']['calls'] == int(expected == 200)
