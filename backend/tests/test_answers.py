import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_complete_answer_coverage_and_translations():
    questions = json.loads((ROOT / 'backend/data/questions.json').read_text(encoding='utf-8'))
    assert len(questions) == 877
    assert len({q['id'] for q in questions}) == 877
    for q in questions:
        assert len(q['reference_answer']) >= 100
        assert q['answer_sources'] and all(s.startswith('https://') for s in q['answer_sources'])
        for text in [q['q'], q['reference_answer']]:
            # English phrases may share a single Chinese explanation.
            stripped = re.sub(r'[A-Za-z][A-Za-z0-9 ._+&/\-]*（', '（', text)
            assert not re.search(r'[A-Za-z]', stripped), q['id']


def test_generated_sql_preserves_notes_and_guards_question_ids():
    sql = (ROOT / 'supabase/04-reference-answers.sql').read_text(encoding='utf-8')
    assert sql.count('update public.questions set ') == 877
    assert 'question_answer_backups' in sql
    assert 'Expected 877 matching question IDs' in sql
    assert 'question_notes' not in sql and 'auth.users' not in sql
    assert sql.rstrip().endswith('commit;')


def examples():
    spec = importlib.util.spec_from_file_location('cards', ROOT / 'content/answer_cards.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.CODE


def test_executable_examples_cover_boundaries():
    code = examples()
    for index, snippet in code.items():
        compile(snippet, f'question-{index}', 'exec')
    ns = {}
    exec(code[196], ns)
    calls = [{'tool': 'read', 'args': {'b': 2, 'a': 1}}, {'tool': 'read', 'args': {'a': 1, 'b': 2}}]
    assert ns['repeated_call'](calls, 2, 2)
    assert not ns['repeated_call'](calls, 1, 2)
    exec(code[411], ns)
    assert sorted(ns['shuffle_copy']([1, 1, 2, 3])) == [1, 1, 2, 3]
    assert ns['shuffle_copy']([]) == []
    exec(code[413], ns)
    assert ns['quicksort']([3, 1, 2, 1, -1]) == [-1, 1, 1, 2, 3]
    exec(code[528], ns)
    stack = ns['MinStack']()
    stack.push(2); stack.push(1); stack.push(1)
    assert stack.minimum() == 1
    stack.pop(); stack.pop()
    assert stack.minimum() == 2
    exec(code[627], ns)
    assert ns['knapsack_01']([2, 3, 4], [3, 4, 5], 5) == 7
    exec(code[630], ns)
    assert ns['topological_order'](3, [(0, 1), (1, 2)]) == [0, 1, 2]
    exec(code[195], ns)
    assert ns['run_agent'](lambda _: {'type': 'final', 'text': 'ok'}, None, [])['answer'] == 'ok'
    assert ns['run_agent'](lambda _: {}, None, [], 2)['status'] == 'stopped'
