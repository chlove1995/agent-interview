"""Build reviewable answer artifacts and a transactional Supabase update."""
import hashlib
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('cards', ROOT / 'content/answer_cards.py')
cards = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cards)


def load():
    return json.loads((ROOT / 'backend/data/questions.json').read_text(encoding='utf-8'))


if __name__ == '__main__':
    questions = load()
    assigned = {}
    for name, card in cards.CARDS.items():
        for index in card['ids']:
            if index in assigned:
                raise ValueError(f'duplicate question {index}')
            assigned[index] = (name, card)
    assert set(assigned) == set(range(len(questions)))
    glossary_path = ROOT / 'content/glossary.json'
    glossary = json.loads(glossary_path.read_text(encoding='utf-8')) if glossary_path.exists() else {}
    terms = set()
    for index, question in enumerate(questions):
        _, card = assigned[index]
        text = question['q'] + '\n' + cards.FOCUSED.get(index, card['text']) + '\n' + cards.NOTES.get(index, '')
        terms.update(re.findall(r'[A-Za-z][A-Za-z0-9]*(?:[-_.+][A-Za-z0-9]+)*', text))
    missing = sorted(term for term in terms if term.casefold() not in {key.casefold() for key in glossary})
    (ROOT / 'output/untranslated-terms.json').write_text(json.dumps(missing, indent=2, ensure_ascii=False), encoding='utf-8')
    print('Untranslated terms:', len(missing))
    if missing:
        print(json.dumps(missing, ensure_ascii=False))
        raise SystemExit(1)
    normalized = {key.casefold(): value for key, value in glossary.items()}
    phrases = {
        'context window': '上下文窗口', 'hallucination rate': '幻觉率',
        'Function Calling': '函数调用', 'Function Call': '函数调用',
        'Prompt Engineering': '提示词工程', 'Context Engineering': '上下文工程',
        'Harness Engineering': '运行支撑工程', 'Lost in the Middle': '中间信息利用不足',
        'Prompt Injection': '提示词注入', 'Indirect Prompt Injection': '间接提示词注入',
        'Agent Card': '智能体能力卡片', 'Durable Execution': '持久化执行',
        'Prompt Cache': '提示前缀缓存', 'Prefix Cache': '前缀缓存',
        'KV Cache': '键值缓存', 'Streamable HTTP': '可流式超文本传输',
        'tool selection quality': '工具选择质量', 'action advancement': '动作推进程度',
        'context adherence': '上下文遵循程度', 'learning rate scheduler': '学习率调度器',
        'batch size': '批量大小', 'Deep Research': '深度研究',
        'Claude Code': '克劳德编程助手', 'Codex CLI': '编程智能体命令行工具',
        'Code Review': '代码审查', 'Vibe Coding': '自然语言探索式编程',
        'Wide & Deep': '宽深联合模型',
    }
    pattern = '|'.join(re.escape(term) for term in sorted(phrases, key=len, reverse=True)) + r'|[A-Za-z][A-Za-z0-9]*(?:[-_.+][A-Za-z0-9]+)*'
    phrase_lookup = {key.casefold(): value for key, value in phrases.items()}
    def annotate(text):
        def replace(match):
            term = match[0]
            if text[match.end():].startswith('（'):
                return term
            chinese = phrase_lookup.get(term.casefold()) or glossary.get(term) or normalized[term.casefold()]
            return term + '（' + chinese + '）'
        return re.sub(pattern, replace, text, flags=re.IGNORECASE)
    outputs = []
    sql = ['-- Generated reference answers; review before running. No notes or users modified.', 'begin;',
           'create table if not exists public.question_answer_backups (batch_id text not null, question_id text not null, reference_answer text, answer_sources jsonb, payload jsonb, primary key(batch_id,question_id));',
           'alter table public.question_answer_backups enable row level security;',
           'revoke all on public.question_answer_backups from anon, authenticated;',
           "insert into public.question_answer_backups select 'reference-v1', id, reference_answer, answer_sources, payload from public.questions on conflict do nothing;"]
    def literal(value):
        return "'" + value.replace("'", "''") + "'"
    for index, question in enumerate(questions):
        name, card = assigned[index]
        text = cards.FOCUSED.get(index, card['text'])
        if index in cards.NOTES:
            text += '\n\n针对本题：' + cards.NOTES[index]
        answer = annotate(text)
        original = question.get('original_question', question['q'])
        question['original_question'] = original
        question['q'] = annotate(original)
        question['reference_answer'] = answer
        question['answer_sources'] = card['sources']
        question['answer_revision'] = 'reference-v1'
        question['answer_review'] = 'editorial_reference_not_certified'
        if question.get('f'):
            question['original_follow_up'] = question.get('original_follow_up', question['f'])
            question['f'] = annotate(question['original_follow_up'])
        if index in cards.CODE:
            question['pre'] = cards.CODE[index]
        elif question.get('pre'):
            # Legacy examples stay in the original HTML; keep only reviewed samples here.
            question.pop('pre')
        outputs.append({'id': question['id'], 'original_question': original, 'question': question['q'], 'card': name, 'answer': answer, 'sources': card['sources']})
        payload = {key: value for key, value in question.items() if key not in ('reference_answer', 'answer_sources')}
        sql.append('update public.questions set reference_answer=' + literal(answer) + ', answer_sources=' + literal(json.dumps(card['sources'], ensure_ascii=False)) + '::jsonb, payload=' + literal(json.dumps(payload, ensure_ascii=False)) + '::jsonb where id=' + literal(question['id']) + ';')
    sql += ["do $$ begin if (select count(*) from public.questions where id in (" + ','.join(literal(q['id']) for q in questions) + ")) <> 877 then raise exception 'Expected 877 matching question IDs; transaction aborted'; end if; end $$;", 'commit;']
    (ROOT / 'backend/data/questions.json').write_text(json.dumps(questions, ensure_ascii=False, indent=2), encoding='utf-8')
    (ROOT / 'content/answers-review.json').write_text(json.dumps(outputs, ensure_ascii=False, indent=2), encoding='utf-8')
    (ROOT / 'supabase/04-reference-answers.sql').write_text('\n'.join(sql) + '\n', encoding='utf-8')
    (ROOT / 'supabase/05-rollback-reference-answers.sql').write_text("-- Optional: restore answers and question payloads from the first pre-update snapshot.\nbegin;\nupdate public.questions q set reference_answer=b.reference_answer, answer_sources=b.answer_sources, payload=b.payload from public.question_answer_backups b where b.batch_id='reference-v1' and b.question_id=q.id;\ncommit;\n", encoding='utf-8')
    md = ['# 877 道面试题参考回答', '> 这是教学参考，不是认证标准答案。个人经历须填真实事实；不完整原题明确说明信息缺失。代码标识符与链接保留原文，正文英文术语附中文解释。']
    for index, row in enumerate(outputs):
        md.extend([f"\n## {index + 1}. {row['question']}\n", row['answer'], '\n参考：' + ' · '.join(row['sources'])])
        if index in cards.CODE:
            md.append('\n```python\n' + cards.CODE[index] + '\n```')
    (ROOT / 'content/面试题参考回答.md').write_text('\n\n'.join(md), encoding='utf-8')
    print('Built', len(outputs), 'answers; cards:', len(cards.CARDS))
