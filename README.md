# LoopMate

LoopMate 帮助个人把会议记录和工作消息整理成可执行任务，再把交付物归档为有依据的成果。从一段中文要求出发，可以追溯一项任务为何创建、采用了哪些约束、由谁确认。成长智能模块进一步把已确认的成果和反馈作为岗位能力对比的依据。

[演示脚本与实测报告](docs/delivery/v3/acceptance.md) · [产品说明](docs/PRD/PRD-v1.0.md) · [架构、ER 与审核流程图](docs/delivery/v3/architecture.md)

V3 产品说明和架构图记录收件箱发布基线。整合版新增的三张成长模块表、API 和证据规则见[Growth MVP 数据与接口](docs/delivery/growth-mvp/acceptance.md#数据与接口)。

## 可演示的功能

- 邮箱注册、登录与退出，每位用户拥有私人工作空间。
- 项目、任务、工作台和成果档案。成果支持 STAR 字段、标签、关联任务、私有附件和最近确认记录。
- 智能收件箱保存原文和提取版本，分别审核候选事项与关联。共享约束可独立采用，日期归属和具体时刻分别确认。创建后可从任务详情回到原文、引文及当时的审核记录。
- 重复引文由用户选择原文位置；系统保留审核记录，建单前复核任务采用的事实、关联及澄清答复。
- 自动冲突检查针对同一任务的强制交付时间上下界。内容、保密、交付范围等非时间要求由用户对照原文审核。
- 成长智能 MVP 将工作反馈、能力画像和目标岗位对比串成一条链。人工采纳的反馈可以和实际成果共同支持岗位要求，改进建议经确认后可创建正式任务。[演示、运行方法与验收记录](docs/delivery/growth-mvp/acceptance.md)
- AI Agent、周期性自动复盘、职业成长预测和文件内容提取属于后续规划。

## 安装与启动

本地基线为 Python 3.12、PostgreSQL 17、Node.js 和 npm。以下 PowerShell 命令用于一套新建的本地演示环境。在项目根目录操作。已有配置时沿用现有文件。

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path apps/web/.env.local)) { Copy-Item apps/web/.env.example apps/web/.env.local }
python -m venv .venv
.\.venv\Scripts\python -m pip install -r services/api/requirements-lock.txt
npm ci --prefix apps/web
```

根目录 `.env` 中填写专用数据库的 `POSTGRES_DB`、`POSTGRES_USER`、`POSTGRES_PASSWORD`、`POSTGRES_HOST` 和 `POSTGRES_PORT`。仓库 Compose 使用回环端口 5432；已有实例占用该端口时，请为演示库单独映射端口，并同步修改 API 配置。将实际浏览器来源写入 `CORS_ORIGINS` 的 JSON 数组。前端的 `NEXT_PUBLIC_API_URL` 指向 API，例如 `http://127.0.0.1:8001`。

真实提取另外需要服务端的 `AI_CHAT_URL`、`AI_MODEL` 和 `AI_API_KEY`。本轮验证使用 DeepSeek Chat Completions 和 `deepseek-flash`。用户点击提取时才发送原文。仅浏览项目或保存原文时可以留空模型配置。

```powershell
# 仅适用于确认目标为新建演示库，且默认端口可用的环境
docker compose up -d --wait
Push-Location services/api
..\..\.venv\Scripts\python -m alembic upgrade head
..\..\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

另开终端，从根目录运行 `npm --prefix apps/web run dev -- --hostname 127.0.0.1`，在浏览器打开 `http://127.0.0.1:3000`。模型或来源配置变化后重启 API。更多端口、PowerShell 与时区说明见[本地开发](docs/local-development.md)。

## 测试

| 范围 | 目录和命令 | 条件 |
|---|---|---|
| V2 离线契约 | `services/api` 下 `python -m pytest -q tests/test_inbox_v2_contract.py` | 已安装锁定依赖、配置项可加载 |
| 后端全量（契约另计） | `services/api` 下 `python -m pytest -q --ignore=tests/test_inbox_v2_contract.py` | 只在已核验身份且已迁移的独立测试库执行 |
| 前端 | `apps/web` 下依次运行 `npm run lint`、`npm run build -- --webpack`、`npx tsc --noEmit` | 构建使用当前前端 API 地址 |
| 收件箱浏览器回归 | `apps/web` 下 `npx playwright test inbox-v2.spec.ts` | Edge、隔离前后端、显式开启 E2E；模型替身和真实调用分开运行 |

运行数据库测试前，在新终端完整覆盖五个 `POSTGRES_*` 参数，设置独立 `UPLOAD_ROOT`。从独立容器核对映射端口及 `pg_control_system().system_identifier`，再在应用连接中核对集群标识、库名、非超级用户角色和版本。将核对值提供给 `LOOPMATE_TEST_CLUSTER`、`LOOPMATE_TEST_DATABASE`；并发用例会实际提交测试记录。自动化测试使用隔离模型，清除真实模型凭据并将模型地址指向不可用的回环端口。日常库和生产库均不用于测试。[本次测试环境和浏览器演示步骤](docs/delivery/v3/acceptance.md)

## 项目资料

[竞品研究](docs/research/competitor-analysis-2026-11.md) · [开源项目调研](docs/research/open-source-project-review.md) · [原始架构方案](docs/architecture/technical-architecture-v0.1.md) · [成果档案说明](docs/achievements-v1-design.md) · [智能收件箱设计](docs/ai-inbox-v2-design.md)
