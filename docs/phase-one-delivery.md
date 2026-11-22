# LoopMate 第一阶段交付记录

日期：2026-11-15。工作目录 D:\Projects\loopmate。未提交或推送。

## 已完成
- 邮箱注册、登录、退出、当前用户、7 天持久会话，注册自动创建私人工作空间。
- scrypt 密码哈希；HttpOnly Cookie；服务端会话撤销、权限验证；写请求 Origin / 自定义头校验；精确 CORS；基础单进程认证限流。
- 项目创建、列表、详情、编辑、状态/优先级/日期、归档与恢复。归档保留任务，进度由非取消任务计算。
- 任务创建、详情、编辑、删除、六种状态、优先级、开始/截止时间、关联项目、完成/重新打开、搜索和筛选、分页、活动记录。
- Dashboard 查询真实 PostgreSQL：今日、进行中、逾期、即将到期、活跃项目、最近完成、最近已确认成果。
- 中文响应式界面、侧边栏、表单、加载/空/错误状态与重试；成果列表只读。
- README 文档索引中的字面换行错误、目录树和实现状态已修复；原 PRD、数据库设计和技术架构文件未改。

## 数据库变更
原四张表不改列；新增 auth_accounts、auth_sessions、projects、tasks、achievements、task_events、audit_logs。复合外键拒绝跨空间项目/任务/成果关联。

迁移链：7c1e8d4620e1 → 6451dfb1a860 → f784ee6e3ca9（head）。Alembic check 无差异。完整列信息见 docs/database-schema-actual.md。

变更前备份：D:\Program\MigrationBackups\LoopMate\before-product-phase-20261115.dump（8801 字节）。未重建数据库。

## 测试
- pytest：15 passed，1 条上游 Starlette TestClient 的 httpx 弃用提示。
- Next.js 生产构建通过，TypeScript 检查通过。
- Playwright + 本机 Edge：2 passed（16.2 秒），覆盖桌面注册、项目/任务 CRUD、真实关联和进度、工作台、归档、退出、错误密码、重载后会话持久化；移动端空状态、断网错误及重试、创建任务。
- 后端事务回滚；浏览器测试只清理本次创建的两个测试账号。截图为测试账号的真实数据库记录，不是用户成果。
- 验收时 /login HTTP 200，/health/db 返回真实连接 ok。
- 本次发现并修复：异步项目选项导致任务默认项目丢失；测试错误地假设数据库为空；Next 新版 usePathname 需要 Suspense。

## 启动
先启动 Docker Desktop。三个终端依次执行：

```powershell
cd D:\Projects\loopmate
docker compose up -d --wait
```

```powershell
conda activate loopmate
cd D:\Projects\loopmate\services\api
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

```powershell
cd D:\Projects\loopmate\apps\web
npm run dev -- --hostname 127.0.0.1
```

访问 http://localhost:3000/login 注册自己的账号；API 文档 http://localhost:8001/docs。

当前已运行前端生产预览和后端，不要重复占用 3000/8001 端口。后台日志为各目录 server.stdout.log / server.stderr.log，均被 Git 忽略。

## API

|方法|路径|
|---|---|
|GET|`/health`|
|GET|`/health/db`|
|POST|`/api/auth/register`|
|POST|`/api/auth/login`|
|GET|`/api/auth/me`|
|POST|`/api/auth/logout`|
|GET|`/api/projects`|
|POST|`/api/projects`|
|GET|`/api/projects/{project_id}`|
|PATCH|`/api/projects/{project_id}`|
|DELETE|`/api/projects/{project_id}`|
|GET|`/api/tasks`|
|POST|`/api/tasks`|
|GET|`/api/tasks/{task_id}`|
|PATCH|`/api/tasks/{task_id}`|
|DELETE|`/api/tasks/{task_id}`|
|GET|`/api/tasks/{task_id}/events`|
|GET|`/api/dashboard`|
|GET|`/api/achievements`|

DELETE /api/projects/{id} 执行归档，不硬删除项目；PATCH 可恢复。所有 /api 业务接口均有服务端身份和空间校验，只有注册/登录公开。

## 边界和后续
- 成果录入、附件与证据管理未开发；当前最近成果来自真实表，仅已确认成果进入工作台。
- 目标、任务依赖、计时、共享邀请、密码找回和邮箱验证未开发；AI Agent、复杂自动化、成长分析按要求未开发。
- 正式上线前需 HTTPS、COOKIE_SECURE=true、共享限流和账号恢复流程。目前适用于本机开发验收。
- npm audit 仍有 12 项历史依赖提示（2 low、10 moderate）；未强制降级/升级破坏既有依赖。后续独立处理并验证。
- 测试覆盖本机 Edge 桌面与移动尺寸，未宣称 Safari/Firefox 全部兼容。

## 截图
- dashboard.png：桌面真实工作台。
- project-detail.png：真实项目详情与任务完成进度。
- dashboard-mobile.png、tasks-mobile.png、login-mobile.png：移动端。

安全设计依据记录在 docs/phase-one-review.md（OWASP 密码存储及 CSRF 官方指引）；浏览器测试使用 Playwright 官方支持的 msedge channel。
