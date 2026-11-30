-- 先执行 01 和 02。本测试在事务里创建临时测试用户和备注，最终回滚。
-- 在 SQL Editor 以默认 postgres 身份运行；成功时显示 Success，任何断言失败会报错。
begin;
insert into auth.users (id, email) values
 ('10000000-0000-4000-8000-000000000001','rls-test-a@example.invalid'),
 ('10000000-0000-4000-8000-000000000002','rls-test-b@example.invalid');
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000001',true);
set local role authenticated;
insert into public.question_notes(question_id, content) select id, 'A 的私人备注' from public.questions order by position limit 1;
do $$ begin
 if (select count(*) from public.question_notes) <> 1 then raise exception 'A 无法读取自己的备注'; end if;
 update public.question_notes set content = 'A 已更新';
 if not found then raise exception 'A 无法更新自己的备注'; end if;
end $$;
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000002',true);
do $$ begin
 if exists(select 1 from public.question_notes) then raise exception 'B 读到了 A 的备注'; end if;
 update public.question_notes set content = '越权修改';
 if found then raise exception 'B 修改了 A 的备注'; end if;
 delete from public.question_notes;
 if found then raise exception 'B 删除了 A 的备注'; end if;
 begin
  insert into public.question_notes(user_id,question_id,content)
  select '10000000-0000-4000-8000-000000000001', id, '伪造 A' from public.questions order by position desc limit 1;
  raise exception 'B 伪造所有者成功';
 exception when insufficient_privilege then null;
 end;
 insert into public.question_notes(question_id, content) select id, 'B 的私人备注' from public.questions order by position limit 1;
 if (select count(*) from public.question_notes) <> 1 then raise exception 'B 的隔离失败'; end if;
 begin
  update public.questions set reference_answer = '越权改题';
  raise exception '普通用户可修改公共题库';
 exception when insufficient_privilege then null;
 end;
 delete from public.question_notes;
 if not found then raise exception 'B 无法删除自己的备注'; end if;
end $$;
set local role anon;
do $$ begin
 begin
  perform content from public.question_notes;
  raise exception '匿名用户可访问备注';
 exception when insufficient_privilege then null;
 end;
end $$;
rollback;
