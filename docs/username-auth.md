# 用户名账号

当前版本使用用户名和密码注册，无需邮箱、SMTP 或 Supabase Auth 设置。用户名 3–32 位字母、数字、下划线或中文；大小写不敏感。密码 8–128 位。

Python 在首次启动时自动创建 `backend/storage/accounts.sqlite3`：`users` 用户表和 `notes` 私人备注表。密码使用随机盐和 scrypt 哈希。所有备注查询均由服务端会话限定 user_id，不接受客户端所有者字段；SQL 使用参数绑定。随机会话 Cookie 为 HttpOnly / SameSite=Strict，写接口校验来源；注册登录每个来源 IP 每 5 分钟最多尝试 20 次。

账号和备注在服务重启后保留，登录会话需要重新建立。数据库已加入 Git 忽略，部署时必须为 backend/storage 配置持久磁盘并备份数据库。请勿删除该目录或直接覆盖数据库。当前适合单实例运行，扩容需共享数据库和会话存储。

Supabase 仅继续提供公共题库。新账号和备注不显示在 Supabase 控制台，SQLite 的访问控制由 Python API 实施，不使用原先的 Supabase RLS。旧 auth.users 和 question_notes 未被改动；不会自动把旧邮箱账号的备注绑定到同名新用户，若需迁移须核验账号归属后单独处理。

目前没有自助找回密码功能，也不会发送邮件。忘记密码需由服务器管理员通过受控的管理流程重设，不应直接修改 password_hash 或向聊天发送密码。

运行方法沿用根目录 README 的安装、构建、uvicorn 启动命令。其他旧文档里的邮箱登录/SMTP/云端备注说明仅适用于旧版，以本说明为准。
