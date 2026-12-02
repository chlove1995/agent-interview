# Render 部署 Vue + Python

## 本次错误

`failed to read dockerfile: open Dockerfile: no such file or directory` 表示服务选择了 Docker，但部署的提交里没有 Dockerfile。根目录已补 Dockerfile 和 .dockerignore，必须把它们推送到 GitHub 后部署最新提交。

## 已有 Render 服务

在 Settings 中确认：

| 设置 | 值 |
| --- | --- |
| Runtime | Docker |
| Branch | main（或你的部署分支） |
| Root Directory | 留空，使用仓库根目录 |
| Dockerfile Path | `./Dockerfile` |
| Docker Build Context | `.` |
| Docker Command | 留空，使用 Dockerfile 的默认启动命令 |
| Health Check Path | `/api/health` |

不再填写 Windows 的 `.venv/Scripts/python.exe` 或 `npm.cmd` 命令。镜像先构建 Vue，再由 Python 提供页面和 API，监听 `0.0.0.0:$PORT`。无需单独部署前端，也不要把 backend 设置成根目录，否则构建无法读取 frontend。

## Environment 环境变量

本地 `.env` 不会且不应推送到 GitHub。将其需要的值复制到 Render → Environment：

| 变量 | 内容 |
| --- | --- |
| `SUPABASE_URL` | 项目 HTTPS URL |
| `SUPABASE_PUBLISHABLE_KEY` | 可发布密钥 |
| `COOKIE_SECURE` | `true` |
| `ACCOUNT_DATABASE_URL` | Supabase 的 PostgreSQL 连接串，保存在 Render 环境变量中 |
| `SUPABASE_SECRET_KEY` | 图片入库所需服务器密钥，仅后端 |
| `IMPORT_ADMIN_USERNAMES` | 管理账号名，例如 `chenhao` |
| `LLM_BASE_URL` | 当前模型兼容接口地址，含 `/v1` |
| `LLM_MODEL` | 支持图片的模型名称 |
| `LLM_API_KEY` | 模型密钥；阿里云也支持 `DASHSCOPE_API_KEY` |

密钥不要写入 Dockerfile、render.yaml 或前端。没有模型配置仍可浏览、注册和备注，图片识别不可用。新环境需先注册配置中的管理用户名。

## 账号与备注的持久化

Render 上的账号、理解、点评、答题历史及导入草稿使用 Supabase PostgreSQL 的 `app_private` schema。本地开发未设置 `ACCOUNT_DATABASE_URL` 时使用 SQLite。线上缺少连接串或表无法访问时，应用会在启动时报错，避免注册数据写入临时磁盘。

1. 在 Supabase 的 SQL Editor 确认 `app_private` 中已有 `users`、`notes`、`question_feedback`、`answer_history` 和 `question_import_drafts` 五张表。该 schema 不需要加入 Data API 的 Exposed schemas。
2. 点击 Supabase 顶部 **Connect**，选择 **Session pooler**，复制 PostgreSQL URI，用 Supabase 数据库密码替换占位值。连接串包含密码，直接填写到 Render，不提交到仓库。
3. 在现有 Render 服务中打开 **Environment → Add variable**，键填 `ACCOUNT_DATABASE_URL`，值填上一步的连接串，选 **Save only**。
4. 上传包含 PostgreSQL 支持的代码后，让 Render 构建并部署最新版本。查看 **Logs**，确认应用启动。空库切换时需要首次重新注册，之后可通过重启服务再登录一次来验证账号持久化。

如已有独立的持久磁盘，可继续保留旧文件供备份。现有 Render 免费服务无需为此升级或添加 Render 磁盘。
