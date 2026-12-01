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
| `DATABASE_PATH` | `/var/data/accounts.sqlite3`（需挂载持久磁盘） |
| `SUPABASE_SECRET_KEY` | 图片入库所需服务器密钥，仅后端 |
| `IMPORT_ADMIN_USERNAMES` | 管理账号名，例如 `chenhao` |
| `LLM_BASE_URL` | 当前模型兼容接口地址，含 `/v1` |
| `LLM_MODEL` | 支持图片的模型名称 |
| `LLM_API_KEY` | 模型密钥；阿里云也支持 `DASHSCOPE_API_KEY` |

密钥不要写入 Dockerfile、render.yaml 或前端。没有模型配置仍可浏览、注册和备注，图片识别不可用。新环境需先注册配置中的管理用户名。

## 账号与备注的持久化

当前账号、备注和识别草稿存于 SQLite，而非 Supabase。Render 免费服务的本地文件不能作为持久存储，重启或重新部署可能丢失。正式使用需在支持持久磁盘的实例上挂载 `/var/data`，并设置 DATABASE_PATH。仓库内 render.yaml 的 Starter + 1 GB 磁盘方案会产生费用，不会自动为你开通；确认费用后再用 Blueprint，或在现有服务手动配置。

只试跑免费实例可以不设置 DATABASE_PATH，但注册数据不保证保留。若必须全免费且长期保留账号备注，需要另行迁移到持久的外部数据库；仅修构建配置不能解决文件系统丢失。

本机 SQLite 不会自动上传。要保留本机账号和备注，先停止本机写入并备份 `backend/storage/accounts.sqlite3`，再通过受控方式迁移到持久磁盘；不要将数据库提交到 GitHub。没有迁移就需在线上重新注册。已有 Supabase 公共题库不受影响。

当前使用单进程内存会话，部署后需重新登录，不使用多 worker 或多实例。公开部署还应留意注册防滥用、模型调用费用及管理用户名预先注册。

## 重新部署

把本次修改提交并推送，再到 Render → Manual Deploy → Deploy latest commit。若仍失败，提供最新日志里第一条错误，避免只截最后的 exit status 1。

部署完成后访问 `/api/health`，应返回 `status: ok`；再检查首页、注册登录、保存备注及入库配置。免费实例休眠后的冷启动较慢，是另一问题，不是本次缺文件错误。

本机当前没有 Docker，无法宣称已完成 Linux 镜像构建。前端生产构建与后端测试可在本地验证，最终以 Render 最新构建日志为准。
