-- Optional: restore answers and question payloads from the first pre-update snapshot.
begin;
update public.questions q set reference_answer=b.reference_answer, answer_sources=b.answer_sources, payload=b.payload from public.question_answer_backups b where b.batch_id='reference-v1' and b.question_id=q.id;
commit;
