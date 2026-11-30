-- 在 Supabase SQL Editor 中执行；仅用于本项目首次安装。
begin;
create table public.questions (
  id text primary key,
  position integer not null,
  payload jsonb not null,
  reference_answer text not null default '',
  answer_sources jsonb not null default '[]'::jsonb,
  constraint sources_array check (jsonb_typeof(answer_sources) = 'array')
);
create table public.question_notes (
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  question_id text not null references public.questions(id) on delete cascade,
  content text not null default '' check (char_length(content) <= 10000),
  updated_at timestamptz not null default now(),
  primary key (user_id, question_id)
);
alter table public.questions enable row level security;
alter table public.question_notes enable row level security;
revoke all on public.questions, public.question_notes from anon, authenticated;
grant select on public.questions to anon, authenticated;
grant select, insert, update, delete on public.question_notes to authenticated;
create policy questions_read on public.questions for select to anon, authenticated using (true);
create policy notes_read on public.question_notes for select to authenticated using ((select auth.uid()) = user_id);
create policy notes_insert on public.question_notes for insert to authenticated with check ((select auth.uid()) = user_id);
create policy notes_update on public.question_notes for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy notes_delete on public.question_notes for delete to authenticated using ((select auth.uid()) = user_id);
create function public.touch_question_note() returns trigger language plpgsql set search_path = '' as $$
begin new.updated_at = now(); return new; end;
$$;
create trigger question_note_updated before update on public.question_notes for each row execute function public.touch_question_note();
-- 不启用 Realtime，不将个人备注加入 publication。
commit;
