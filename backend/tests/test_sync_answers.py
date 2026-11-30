import importlib.util
import json
from pathlib import Path

import httpx
import pytest

spec = importlib.util.spec_from_file_location('sync_answers', Path(__file__).resolve().parents[2] / 'scripts/sync_answers.py')
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


def test_missing_remote_id_prevents_mutation():
    with pytest.raises(ValueError):
        sync.desired_rows([{'id': 'missing'}], [])


def test_dry_run_backup_batch_verify_and_resume(tmp_path):
    remote = [{'id': str(i), 'position': i, 'payload': {'q': 'old', 'admin_field': 'preserved'},
               'reference_answer': '', 'answer_sources': []} for i in range(3)]
    desired = [{'id': str(i), 'q': 'new', 'reference_answer': 'answer', 'answer_sources': ['https://docs.test']} for i in range(3)]
    writes = []
    def handler(request):
        if request.method == 'GET':
            return httpx.Response(200, json=remote)
        assert list(tmp_path.glob('*/questions-before.json')), 'backup required before mutation'
        rows = json.loads(request.content)
        writes.append(len(rows))
        for row in rows:
            remote[int(row['id'])].update(row)
        return httpx.Response(200, json=rows)
    with httpx.Client(base_url='https://project.test', transport=httpx.MockTransport(handler)) as client:
        assert sync.synchronize(client, desired, tmp_path)['pending'] == 3
        assert not writes
        result = sync.synchronize(client, desired, tmp_path, batch_size=2, apply=True)
        assert result['applied'] and writes == [2, 1]
        assert all(row['payload']['admin_field'] == 'preserved' for row in remote)
        manifest = json.loads((Path(result['backup']) / 'manifest.json').read_text())
        assert manifest['verified']
        assert sync.synchronize(client, desired, tmp_path, apply=True)['pending'] == 0
        assert writes == [2, 1]
