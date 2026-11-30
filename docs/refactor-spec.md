# Vue 3 / Python 重构

目标：保留 877 道题、分类/来源/标签/关键词筛选、排序分页、展开答案、备考笔记、出处、Markdown 导出、掌握标记、主题和密度，以及 Supabase 登录和私人备注。

前端使用 Vue 3 Composition API、单文件组件和 Vite。后端使用 FastAPI + httpx。数据继续使用 Supabase，不创建另一套用户表；既有 SQL 和题目 ID 保持兼容。

浏览器仅持有 HttpOnly、SameSite=Strict 会话 Cookie。Supabase 访问令牌和刷新令牌存储在 Python 服务内存；重启服务需要重新登录。生产环境需 HTTPS 和 COOKIE_SECURE=true。单进程运行；如扩展多实例，需将会话迁移到共享服务端存储。

API 契约：GET /api/health、GET /api/questions、GET /api/session；POST /api/auth/login、/signup、/logout；GET/PUT/DELETE /api/questions/{id}/note。写请求须携带 X-Requested-With: InterviewBank，并校验 Origin。备注所有者由服务端会话决定，不接受客户端 user_id；调用 Supabase 时仍使用该用户 JWT，保留 RLS 保护。

公共题库读取失败时回退到版本化 JSON 并展示提示；备注绝不使用公共回退。题目和答案使用文本渲染，链接仅允许 HTTPS。私人备注不进入导出和打印。掌握状态按账号隔离本机缓存，游客使用独立缓存。

先完成后端和安全测试，再完成 Vue 页面和构建验证，最后运行、验收并 Git 提交。测试使用 pytest + httpx MockTransport 验证真实路由、会话、上游转发和拒绝越权；前端用 Node 测试过滤、导出与旧进度兼容，浏览器检查关键交互。

目录：backend/app.py、backend/tests、backend/data；frontend/src/components、frontend/src/api.js、frontend/src/bank.js；supabase 保留原建表和隔离测试脚本。

代码约定：Python snake_case，前端 camelCase，组件 PascalCase；接口统一错误 detail 字段，不输出凭据或上游敏感错误。配置仅进入忽略的 .env，示例使用占位符。

命令见根目录 README.md。参考文档：https://vuejs.org/guide/essentials/application.html 、https://fastapi.tiangolo.com/tutorial/cookie-params/ 、https://www.python-httpx.org/advanced/transports/ 、https://supabase.com/docs/guides/database/postgres/row-level-security 。
