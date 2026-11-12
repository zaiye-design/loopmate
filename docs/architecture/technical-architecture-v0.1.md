# LoopMate 技术架构建议 v0.1

- 设计日期：2026-11-12
- 状态：建议方案，尚未开始实现
- 目标：支持 V0–V3 的完整产品规划，同时让初学者可以用 Codex 分阶段完成
- 原则：先模块化单体，避免微服务；先跑通核心闭环，再增加异步 Agent 和集成

## 1. 推荐架构

建议沿用仓库 README 中的候选方向，并把职责明确下来：

| 层 | 推荐技术 | 主要职责 |
|---|---|---|
| Web 前端 | Next.js + React + TypeScript | 页面、表单、交互、工作台和可视化 |
| UI | Tailwind CSS + shadcn/ui | 统一组件和响应式界面 |
| 后端 API | Python + FastAPI | 认证、业务规则、数据校验、AI 调用 |
| 数据库 | PostgreSQL | 用户、工作空间、项目、任务、成果、证据 |
| ORM / Migration | SQLAlchemy 2.x + Alembic | 数据模型、查询和版本化迁移 |
| 文件存储 | S3 兼容对象存储 | 原始文档和成果附件；本地开发先使用本地存储 |
| AI 模型 | Provider Adapter，初期评估 DeepSeek 等兼容 API | 文本提取、任务拆解、复盘和成长洞察 |
| 异步任务 | V2 引入 Redis + Celery（或经验证后选择其他队列） | 文件解析、长耗时 AI 任务、定时工作流 |
| Agent 编排 | V2 评估 LangGraph Python | 有状态多步骤流程、人工审批、恢复与重试 |
| 本地开发 | Docker Compose | 统一启动 Web、API、PostgreSQL 和 Redis |

以上是建议，不代表这些技术已经安装或部署。开始编码前，需要先验证开发环境、模型 API 可用性和部署成本。

## 2. 系统结构

```mermaid
flowchart TD
    U[用户浏览器] --> WEB[Next.js Web]
    WEB --> API[FastAPI API]
    API --> AUTH[认证与权限]
    API --> DB[(PostgreSQL)]
    API --> FILES[S3 兼容文件存储]
    API --> AI[AI Provider Adapter]
    AI --> MODEL[DeepSeek / 其他模型]
    API --> QUEUE[Redis 队列 - V2]
    QUEUE --> WORKER[后台 Worker - V2]
    WORKER --> AGENT[LangGraph Agent - V2]
    AGENT --> API
```

**重要边界：**
- 浏览器只访问前端和后端 API，不直接连接 PostgreSQL。
- 模型 API Key 只保存在后端环境变量或密钥管理服务中。
- 原始文件先存入文件存储，再把路径、元数据和解析文本写入数据库。
- AI 只能提交候选结果；正式写入业务数据前必须经过服务端校验和用户确认。
- V2 Agent 的外部操作必须经过权限检查、审批和审计。

## 3. 后端模块划分

建议使用一个 FastAPI 应用，但按业务边界拆分模块：

```text
services/api/
├── app/
│   ├── main.py
│   ├── api/v1/
│   │   ├── auth.py
│   │   ├── workspaces.py
│   │   ├── sources.py
│   │   ├── projects.py
│   │   ├── tasks.py
│   │   ├── artifacts.py
│   │   ├── achievements.py
│   │   └── reviews.py
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   └── permissions.py
│   ├── models/
│   ├── schemas/
│   ├── repositories/
│   ├── services/
│   ├── ai/
│   │   ├── providers/
│   │   ├── prompts/
│   │   └── validators/
│   └── workers/              # V2
├── alembic/
├── tests/
└── pyproject.toml
```

前端建议按页面和业务模块组织：

```text
apps/web/
├── app/
├── components/
│   ├── ui/
│   └── shared/
├── features/
│   ├── dashboard/
│   ├── inbox/
│   ├── projects/
│   ├── tasks/
│   ├── achievements/
│   └── growth/
├── lib/
└── types/
```

Codex 应先建立最小可运行结构，再逐个模块扩展，不要一次生成整套应用后才开始调试。

## 4. AI 处理流程

以“导入工作要求并提取任务”为例：

1. API 接收文本或文件。
2. 保存原始来源，生成 source_item。
3. 对文件做类型检查、解析和文本提取。
4. 调用模型适配层，使用固定 JSON Schema / Pydantic schema 要求结构化输出。
5. 服务端校验字段、日期和引用证据。
6. 将结果写入 extraction_candidates，而不是直接写入 tasks。
7. 前端展示候选任务、原文依据和不确定字段。
8. 用户修改并确认。
9. 服务端在事务中创建正式任务和 task_sources 关系。
10. 记录操作事件，方便追溯。

失败时保留失败状态和可读错误；对可重试任务使用幂等键，避免重复创建。

## 5. AI 模型适配层

不要把业务代码写死为某一个模型供应商。

建议定义统一接口：
- extract_work_context()
- propose_tasks()
- summarize_feedback()
- generate_review()
- analyze_skill_evidence()

每个 Provider 负责：
- 模型调用。
- 超时和重试。
- Token 用量统计。
- 错误转换。
- 结构化输出兼容处理。

初期可以只接入一个实际可用、成本可控的模型。切换模型时不应要求重写业务逻辑。

**密钥规则：** API Key 不写入 Git、前端代码、README、截图或日志；使用本地 .env 文件，并提供不含真实密钥的 .env.example。

## 6. V0–V3 的架构落地顺序

| 版本 | 重点 | 架构实现 |
|---|---|---|
| V0 基础平台 | 登录、工作空间、项目、任务、文件 | Web + FastAPI + PostgreSQL + 文件存储 |
| V1 智能工作闭环 | 来源解析、AI 提取、用户确认、成果、反馈、复盘 | AI Adapter、结构化输出、证据关联、事务写入 |
| V2 主动 Agent | 定时触发、条件触发、多步骤执行、第三方连接 | Redis、Worker、LangGraph、审批、审计 |
| V3 成果与成长智能 | 能力证据、趋势、成长计划、职业成果导出 | 证据聚合、可解释分析、报告生成 |

虽然架构从一开始考虑 V0–V3，但实现时仍要按端到端工作流逐步交付。不要在 V0 就搭建复杂 Agent 平台。

## 7. 安全与可靠性要求

- 用户数据按 workspace_id 隔离；每个 API 请求都必须检查成员权限。
- 认证和授权在后端完成，不能只依赖前端隐藏按钮。
- 文件上传限制文件类型、大小和解析资源，防止恶意文件。
- 不在日志中输出密码、Token、API Key 或不必要的原始敏感内容。
- 对重要修改保存 audit log。
- 外部写操作需要用户确认；未授权时只允许读取。
- AI 输出先校验结构和证据，再进入候选状态。
- 对重复请求、任务重试和 Agent 重跑设计幂等策略。
- 支持用户导出和删除自己的数据。

## 8. 测试策略

- 后端：pytest，覆盖权限、业务规则、AI schema 校验和数据关系。
- 前端：Vitest（组件/工具函数）和 Playwright（关键用户流程）。
- 数据库：Alembic migration 在干净数据库上可重复初始化。
- AI：维护一组人工标注的测试样例，评估任务提取、日期提取和证据定位准确率。
- E2E：至少覆盖“导入来源 → 审核任务 → 创建任务 → 完成任务 → 添加成果 → 生成复盘”。

## 9. 当前不做的技术决策

在真实开发环境和用户需求验证之前，不提前决定：
- 是否必须使用 Kubernetes 或微服务。
- 是否需要向量数据库；只有在跨来源语义检索有真实需求后再评估。
- 是否要自建模型或微调模型。
- 是否接入所有邮箱、日历和协作平台。
- 是否需要实时协作和复杂权限矩阵。

**下一步：** 确认该技术方向后，使用 Codex 建立最小项目骨架，启动前后端和 PostgreSQL，再根据数据库设计生成第一批 Alembic migrations。
