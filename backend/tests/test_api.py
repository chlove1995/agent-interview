import sqlite3
import httpx
import pytest
from fastapi.testclient import TestClient
from backend.app import Settings, create_app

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
