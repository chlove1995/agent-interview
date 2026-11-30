"""CLI-only Supabase content update. Never expose this through a public API."""
import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ('reference_answer', 'answer_sources', 'payload')


def desired_rows(questions, remote):
    lookup = {row['id']: row for row in remote}
    ids = [q['id'] for q in questions]
    if len(ids) != len(set(ids)) or not set(ids).issubset(lookup):
        raise ValueError('Duplicate local IDs or missing remote IDs; no writes performed.')
    result = []
    for question in questions:
        if not question.get('reference_answer') or not question.get('answer_sources'):
            raise ValueError('Incomplete reference answer; no writes performed.')
        original = lookup[question['id']]
        payload = dict(original['payload'])
        payload.update({key: value for key, value in question.items() if key not in ('reference_answer', 'answer_sources')})
        if 'pre' not in question:
            payload.pop('pre', None)
        result.append({'id': question['id'], 'position': original['position'], 'payload': payload,
                       'reference_answer': question['reference_answer'], 'answer_sources': question['answer_sources']})
    return result


def fetch_rows(client):
    rows = []
    while True:
        response = client.get('/rest/v1/questions', params={
            'select': 'id,position,payload,reference_answer,answer_sources',
            'order': 'id.asc', 'limit': 500, 'offset': len(rows)})
        response.raise_for_status()
        batch = response.json()
        if not isinstance(batch, list):
            raise ValueError('Unexpected response format.')
        rows.extend(batch)
        if len(batch) < 500:
            return rows


def matches(actual, desired):
    return all(actual.get(key) == desired[key] for key in FIELDS)


def synchronize(client, questions, backup_root, batch_size=25, apply=False):
    if not 1 <= batch_size <= 100:
        raise ValueError('Batch size must be between 1 and 100.')
    remote = fetch_rows(client)
    rows = desired_rows(questions, remote)
    by_id = {row['id']: row for row in remote}
    pending = [row for row in rows if not matches(by_id[row['id']], row)]
    print(f'Validated {len(rows)} questions; {len(pending)} need updates.')
    if not apply or not pending:
        return {'total': len(rows), 'pending': len(pending), 'applied': False}
    # Write the full remote snapshot before the first mutation. Never replace old backups.
    folder = backup_root / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    folder.mkdir(parents=True, exist_ok=False)
    snapshot = json.dumps(remote, ensure_ascii=False, indent=2)
    (folder / 'questions-before.json').write_text(snapshot, encoding='utf-8')
    manifest = {'backup_sha256': hashlib.sha256(snapshot.encode()).hexdigest(), 'total': len(rows),
                'pending': len(pending), 'completed_ids': [], 'verified': False}
    manifest_file = folder / 'manifest.json'
    def save_manifest():
        temporary = folder / 'manifest.tmp'
        temporary.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        temporary.replace(manifest_file)
    save_manifest()
    print(f'Backup saved: {folder}')
    for start in range(0, len(pending), batch_size):
        batch = pending[start:start + batch_size]
        # All IDs were verified to exist. Include position so required insert fields remain valid.
        response = client.post('/rest/v1/questions', params={'on_conflict': 'id'},
                               headers={'Prefer': 'resolution=merge-duplicates,return=representation'}, json=batch)
        response.raise_for_status()
        written = {row['id']: row for row in response.json()}
        if any(row['id'] not in written or not matches(written[row['id']], row) for row in batch):
            raise ValueError('Batch verification failed. Backup preserved; rerun to resume.')
        manifest['completed_ids'].extend(row['id'] for row in batch)
        save_manifest()
        print(f'Updated {len(manifest["completed_ids"])}/{len(pending)}')
    final = {row['id']: row for row in fetch_rows(client)}
    if any(row['id'] not in final or not matches(final[row['id']], row) for row in rows):
        raise ValueError('Final verification failed; inspect backup and rerun.')
    manifest['verified'] = True
    save_manifest()
    return {'total': len(rows), 'pending': 0, 'applied': True, 'backup': str(folder)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Write updates; default only checks local data.')
    parser.add_argument('--check-remote', action='store_true', help='Read cloud data and compare; no writes.')
    parser.add_argument('--batch-size', type=int, default=25)
    args = parser.parse_args()
    load_dotenv(ROOT / '.env')
    questions = json.loads((ROOT / 'backend/data/questions.json').read_text(encoding='utf-8'))
    if not args.apply and not args.check_remote:
        assert len(questions) == 877 and all(q.get('reference_answer') for q in questions)
        print('Local validation passed: 877 answers. Use --check-remote or --apply.')
        return
    url = os.getenv('SUPABASE_URL', '').rstrip('/')
    key = os.getenv('SUPABASE_SECRET_KEY') or os.getenv('SUPABASE_SERVICE_ROLE_KEY')
    if args.apply and not key:
        parser.exit(2, 'Missing server-only write credential. Set SUPABASE_SECRET_KEY in local .env. Never paste it into chat or frontend code.\n')
    key = key or os.getenv('SUPABASE_PUBLISHABLE_KEY', '')
    if not url.startswith('https://') or not key:
        parser.exit(2, 'Missing Supabase URL or API key.\n')
    headers = {'apikey': key}
    if key.startswith('eyJ'):
        headers['Authorization'] = f'Bearer {key}'
    try:
        with httpx.Client(base_url=url, headers=headers, timeout=60) as client:
            result = synchronize(client, questions, ROOT / 'output' / 'supabase-backups', args.batch_size, args.apply)
        print(json.dumps(result))
    except httpx.HTTPStatusError as error:
        # Do not print request headers, credentials, or full response payloads.
        parser.exit(1, f'Cloud request rejected (HTTP {error.response.status_code}). Check write credentials and table permissions; backups retained.\n')
    except (httpx.RequestError, ValueError, OSError) as error:
        parser.exit(1, f'Update stopped: {type(error).__name__}. No automatic rollback. Inspect backup manifest and rerun to resume.\n')


if __name__ == '__main__':
    main()
