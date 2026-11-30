# Supabase 接入说明（Vue 3 + Python 版）

新版运行方式见 [README.md](README.md)。原单 HTML 版本只保留作参考，新版不读取 `supabase-config.js`。

## 1. 首次建表

在 Supabase 左侧 **SQL Editor → New query**：

1. 执行 `supabase/01-schema.sql`，创建 `questions` 和 `question_notes`，启用 RLS 和权限策略。只需执行一次。
2. 执行 `supabase/02-seed.sql`，导入 877 道题。可以重复执行，不覆盖人工维护的参考答案和个人备注。
3. 执行 `supabase/03-test-isolation.sql`，验证本人读写、跨用户读取/修改/删除拒绝、伪造所有者拒绝、匿名访问拒绝，以及普通用户不能修改公共题库。测试在事务中运行，最后回滚测试数据；成功显示 Success。

**已建过表无需重建。** Vue/Python 版本继续使用原表和题目 ID，已有备注不会丢失。

## 2. 配置 Python 后端

将 `.env.example` 复制为 `.env`，填写：

```dotenv
SUPABASE_URL=https://你的项目标识.supabase.co
SUPABASE_PUBLISHABLE_KEY=sb_publishable_你的可发布密钥
COOKIE_SECURE=false
```

Project URL 和 Publishable key 可在 Supabase 的 Connect 或 Project Settings → API / API Keys 中找到。旧版 anon key 也可以使用。不要使用 service_role、sb_secret 或数据库密码。

`.env` 已加入 Git 忽略，不能提交凭据。前端不直接保存 Supabase 配置和令牌。部署 HTTPS 后改为 `COOKIE_SECURE=true`。修改配置后重启 Python 服务。

## 3. 邮箱登录

在 **Authentication → Sign In / Providers → Email** 启用邮箱登录和注册。建议保留 Confirm email。注册后先在邮箱完成确认，再回页面登录。

在 **Authentication → URL Configuration**，将 Site URL 设为 `http://127.0.0.1:8000/` 或你的正式 HTTPS 地址，并按需添加 Redirect URLs。正式上线请配置 SMTP；默认邮件服务有额度限制。

## 4. 管理公共解释和参考回答

在 **Table Editor → questions** 中维护：

- `reference_answer`：经资料核验的解释、参考回答，使用纯文本换行。
- `answer_sources`：支持答案的 HTTPS 官方文档链接数组。
- `payload`：原题目及原有骨架，一般无需修改。

刷新网页后优先展示公共参考答案。原有骨架没有逐题核验，不会被包装为标准答案。普通账号只能读取公共题库，不能修改它。

## 5. 个人备注与隔离验收

登录后，在任意题的“我的私人备注”中点击“查看 / 编辑我的备注”，输入并保存。仅点击保存后才同步到 Supabase。退出立即清空本页私人内容。

使用两个独立浏览器/隐身窗口登录 A、B：A 在某题写的备注不应出现在 B 页面中；B 可以在同题写自己的备注。配合第 1 步数据库 SQL 验证，不能仅凭页面隐藏认定权限正确。

Python API 不接受客户端指定 user_id，始终用当前服务端会话用户；向 Supabase 发请求仍携带该用户 JWT。RLS 的 `auth.uid() = user_id` 提供数据库隔离。未启用个人备注 Realtime 广播。项目管理员仍具有后台访问权限。

刷新网页保留登录；Python 服务重启后需要重新登录。私人备注不进入 localStorage、导出和打印。“已掌握”状态为按账号隔离的本机缓存，未接入云同步。
