> Current authentication: username + password. See [username account guide](docs/username-auth.md). Email/SMTP instructions below describe the legacy version.

# Agent 面试题库 · Vue 3 + Python

Vue 3 + Vite 前端，FastAPI 后端，Supabase Auth/PostgreSQL 提供账号和持久化存储。保留 877 道题、分类筛选、搜索、排序分页、答题骨架、备考笔记、资料出处、导出、主题/密度和个人备注。

## 运行

要求：Python 3.11+、Node.js 22.12+。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.lock.txt
npm.cmd --prefix frontend ci --ignore-scripts
npm.cmd --prefix frontend run build
Copy-Item .env.example .env
# 编辑 .env，填写你的 Supabase URL 和 publishable key
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

已有 `.env` 时不要覆盖。打开 **http://127.0.0.1:8000**，Python 会同时提供编译后的 Vue 页面和 API。未配置 Supabase 也能浏览内置题库。API 文档位于 `/docs`。

开发模式：后端使用相同命令，可加 `--reload`；另开终端运行 `npm.cmd --prefix frontend run dev`，访问 Vite 输出的地址（通常是 `http://127.0.0.1:5173`）。Vite 将 `/api` 代理给 Python，无须放宽 CORS。修改前端后，开发模式自动更新；在 8000 端口查看需重新 build。

本次启动的后台进程 PID 记录在忽略的 `output/server.pid`，日志位于 `output/server.log` 和 `output/server-error.log`。后续运行可直接使用前台启动命令，按 Ctrl+C 停止。

## Supabase

首次建表和权限验证见 [接入说明](SUPABASE-接入说明.md)。已经执行过 `01-schema.sql` 和 `02-seed.sql` 的项目无需重复建表；本次重构保留题目 ID、表结构和原有备注。

只配置 `SUPABASE_URL`、`SUPABASE_PUBLISHABLE_KEY`。不使用 service_role 或数据库管理员密码。浏览器通过 Python API 访问，Python 携带当前用户 JWT 查询 Supabase，数据库 RLS 继续限制只能读写本人备注。

登录凭据保存在 Python 内存，浏览器只有随机 HttpOnly / SameSite=Strict 会话 Cookie。刷新网页可保持登录，服务重启需重新登录。部署 HTTPS 时设置 `COOKIE_SECURE=true`；当前会话存储适合单个进程，多 worker/多实例需先改用 Redis 等共享会话存储。部署时外部地址和代理应保持正确的 Host / scheme，否则写请求会被来源校验拒绝。

私人备注只在登录后读取，不存入 localStorage，不进入 Markdown 导出和打印。未保存草稿只留在当前页面，刷新或退出将丢失。掌握标记按账号隔离存于本机，未做云同步。项目管理员拥有数据库后台权限，“本人可见”不等于端到端加密。

公共答案在 `questions.reference_answer` 和 `answer_sources` 中维护，后者为 HTTPS 链接数组。未维护的题继续展示“答题骨架（待核验）”，不视为标准答案。

## 验证

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
node --test --test-isolation=none tests/backend.test.cjs
```

后端测试使用可控的 Supabase HTTP 响应，覆盖真实 FastAPI 路由、HttpOnly Cookie、令牌刷新、未登录拒绝、所有者伪造拒绝、来源校验和失败回退。前端测试覆盖组合筛选、进度迁移和导出隐私。真实数据库 RLS 请执行 `supabase/03-test-isolation.sql`，并用两个真实账号完成备注验收。

## 目录

- `frontend/src/App.vue`：题库页面和筛选状态。
- `frontend/src/components/`：账号和题目/私人备注组件。
- `backend/app.py`：FastAPI、服务端会话、Supabase 请求与静态页面。
- `backend/data/`：内置题目、分类、资料出处。
- `supabase/`：建表、导入、权限隔离 SQL。
- `docs/refactor-spec.md`：重构约束和 API 契约。

根目录原 `agent-interview-bank.html`、`supabase-client.js` 和 `supabase-config.js` 是旧单文件版本，保留供对照；新版入口为 Vue，不再读取旧配置。原题库 Markdown 继续保留。
