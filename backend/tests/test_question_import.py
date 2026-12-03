import base64
import json

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app import Settings, create_app
from backend.question_import import canonical, validate_image

HEADERS = {'X-Requested-With': 'InterviewBank'}
PNG = 'data:image/png;base64,' + base64.b64encode(b'\x89PNG\r\n\x1a\n' + b'test').decode()


def register(client, username):
    response = client.post('/api/auth/signup', headers=HEADERS, json={'username': username, 'password': 'test-password-123'})
    assert response.status_code == 200


def test_image_validation_and_duplicate_normalization():
    assert validate_image(PNG) == PNG
    with pytest.raises(HTTPException):
        validate_image('data:image/png;base64,' + base64.b64encode(b'not an image').decode())
    assert canonical('Agent（智能体）是什么？') == canonical('Agent 是什么?')


def test_admin_preview_commit_retry_and_no_overwrite(tmp_path, monkeypatch):
    monkeypatch.setenv('IMPORT_ADMIN_USERNAMES', 'owner')
    monkeypatch.setenv('LLM_API_KEY', 'test-key')
    monkeypatch.setenv('LLM_MODEL', 'vision-test')
    monkeypatch.setenv('SUPABASE_SECRET_KEY', 'sb_secret_test')
    remote, writes, model_calls = [], [], []
    entry = {'question': 'How do tools work?', 'answer': '这是一份用来验证入库功能的足够长的参考回答，实际内容需要用户自行校对后确认，不作为事实准确性的测试。', 'category': 'tool'}
    def handler(request):
        if request.url.path.endswith('/chat/completions'):
            model_calls.append(request)
            assert json.loads(request.content)['messages'][1]['content'][1]['image_url']['url'] == PNG
            return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps({'entries': [entry]})}}]})
        if request.method == 'GET':
            return httpx.Response(200, json=remote)
        rows = json.loads(request.content)
        writes.append(rows)
        remote.extend(rows)
        return httpx.Response(201, json=rows)
    settings = Settings('https://project.supabase.co', 'publishable', database_path=str(tmp_path / 'users.sqlite3'))
    with TestClient(create_app(settings, httpx.MockTransport(handler))) as client:
        assert client.get('/api/import/status').status_code == 401
        register(client, 'other')
        assert client.get('/api/import/status').json()['visibility'] == 'private'
        client.post('/api/auth/logout', headers=HEADERS)
        register(client, 'owner')
        assert client.get('/api/import/status').json()['visibility'] == 'public'
        response = client.post('/api/import/preview', headers=HEADERS, json={'image': PNG})
        assert response.status_code == 200, response.text
        draft = response.json()
        assert len(model_calls) == 1 and not writes
        path = '/api/import/' + draft['draft_id'] + '/commit'
        response = client.post(path, headers=HEADERS, json={'entries': [entry]})
        assert response.status_code == 200, response.text
        assert response.json()['inserted'] == 1
        assert len(writes) == 1
        assert writes[0][0]['payload']['answer_review'] == 'ai_generated_user_confirmed'
        assert client.post(path, headers=HEADERS, json={'entries': [entry]}).json()['inserted'] == 1
        assert len(writes) == 1, 'successful retry must not write again'
        # A second draft containing the same question must skip it, even if answer differs.
        with __import__('sqlite3').connect(settings.database_path) as db:
            db.execute("insert into question_import_drafts select 'second',user_id,entries,null,created_at from question_import_drafts limit 1")
        response = client.post('/api/import/second/commit', headers=HEADERS, json={'entries': [{**entry, 'answer': entry['answer'] + 'edited'}]})
        assert response.json()['skipped'] == 1
        assert len(writes) == 1


def test_invalid_model_response_never_writes(tmp_path, monkeypatch):
    monkeypatch.setenv('IMPORT_ADMIN_USERNAMES', 'owner')
    monkeypatch.setenv('LLM_API_KEY', 'test-key')
    monkeypatch.setenv('LLM_MODEL', 'vision-test')
    def handler(request):
        assert '/chat/completions' in str(request.url)
        return httpx.Response(200, json={'choices': [{'message': {'content': 'not json'}}]})
    with TestClient(create_app(Settings(database_path=str(tmp_path / 'users.sqlite3')), httpx.MockTransport(handler))) as client:
        register(client, 'owner')
        response = client.post('/api/import/preview', headers=HEADERS, json={'image': PNG})
        assert response.status_code == 502


def test_personal_import_is_private_and_idempotent(tmp_path, monkeypatch):
    monkeypatch.setenv('IMPORT_ADMIN_USERNAMES', 'owner')
    monkeypatch.setenv('LLM_API_KEY', 'test-key')
    monkeypatch.setenv('LLM_MODEL', 'vision-test')
    entry = {'question': 'How can users import a private interview question?',
             'answer': 'This reference answer is only meant to verify that a private question remains visible to its account owner.',
             'category': 'tool'}

    def gateway(request):
        assert request.url.path.endswith('/chat/completions')
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps({'entries': [entry]})}}]})

    settings = Settings(database_path=str(tmp_path / 'private.sqlite3'))
    with TestClient(create_app(settings, httpx.MockTransport(gateway))) as client:
        assert client.get('/api/import/private-questions').status_code == 401
        register(client, 'alice')
        assert client.get('/api/import/status').json()['visibility'] == 'private'
        preview = client.post('/api/import/preview', headers=HEADERS, json={'image': PNG})
        path = f"/api/import/{preview.json()['draft_id']}/commit"
        result = client.post(path, headers=HEADERS, json={'entries': [entry]}).json()
        assert result['inserted'] == 1
        assert client.post(path, headers=HEADERS, json={'entries': [entry]}).json() == result
        assert client.get('/api/import/private-questions').json()['questions'][0]['id'] == result['ids'][0]
        assert result['ids'][0] not in {q['id'] for q in client.get('/api/questions').json()['questions']}
        register(client, 'bobby')
        assert client.post(path, headers=HEADERS, json={'entries': [entry]}).status_code == 404
        assert client.get('/api/import/private-questions').json()['questions'] == []
