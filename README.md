# LoopMate

**AI 个人工作与成长操作系统**

LoopMate 面向年轻职场人、应届毕业生及初级专业人士，帮助用户理解工作信息、推进任务执行、沉淀真实成果，并基于可追溯证据进行工作复盘与成长分析。

> 核心闭环：目标 → 任务 → 执行 → 交付 → 反馈 → 成长

## 项目状态

- 当前阶段：用户系统、项目、任务、真实工作台、成果档案 V1 与文本智能收件箱
- 产品目标：规划完整的 V0–V3 产品能力，并采用模块化方式逐步实现
- 当前优先级：验证真实模型的提取质量，完善任务归档和证据定位
- 仓库可见性：Private

## 核心产品模块（规划中）

1. **工作台**：汇总项目、目标、任务、风险和近期成果。
2. **AI 智能收件箱**：导入文本和文件，提取工作背景、目标、任务与时间信息。
3. **项目与任务管理**：管理目标、项目、任务、依赖关系和进度。
4. **AI Agent 中心**：通过定时、条件触发和多步骤工作流协助推进任务。
5. **成果档案**：关联任务、交付物、原始要求和反馈，沉淀可追溯成果。
6. **成长分析**：基于真实工作证据分析阶段进展、能力发展和改进方向。
7. **日历与提醒**：管理截止日期、周期事项和后续跟进。
8. **个人设置与集成**：管理个人资料、职业模板、权限和第三方连接。

以上为产品规划，不代表所有功能已经实现。具体范围以 PRD 和后续验证结果为准。

## 文档

- [产品需求文档 PRD V1.0](docs/PRD/PRD-v1.0.md)
- [竞品研究（2026-11）](docs/research/competitor-analysis-2026-11.md)
- [开源项目调研与复用策略](docs/research/open-source-project-review.md)
- [数据库设计 v0.1](docs/architecture/database-design-v0.1.md)
- [技术架构建议 v0.1](docs/architecture/technical-architecture-v0.1.md)

## 技术栈与规划

已使用 Next.js、React、TypeScript、FastAPI、SQLAlchemy、Alembic 与 PostgreSQL。文本收件箱通过服务端 Chat Completions 接口调用配置的模型。Redis 和对象存储属于后续规划。

- 前端：Next.js、React、TypeScript
- 后端：Python、FastAPI
- 数据库：PostgreSQL
- 缓存与异步任务：Redis 及任务队列
- 文件存储：S3 兼容对象存储
- AI：通过模型适配层接入 DeepSeek 等模型
- 开发协作：GitHub、Codex、Docker

## 开发原则

- 先验证用户问题，再决定功能优先级。
- 统一设计核心数据模型，避免版本演进时推翻架构。
- 模块化实现，逐项测试，不以“能运行”代替“可用”。
- AI 结论应尽可能提供原始证据和不确定性说明。
- 重要外部操作必须经过授权和必要的用户确认。
- 不虚构用户成果、数据或能力评价。
- 保护用户数据、凭据和隐私。

## 项目文档结构

```text
loopmate/
├── apps/web/                 # Next.js 页面、组件、features 与 Playwright 测试
├── services/api/             # FastAPI、SQLAlchemy、Alembic 与 pytest
├── docs/
│   ├── PRD/
│   ├── architecture/
│   ├── research/
│   ├── local-development.md
│   └── phase-one-review.md
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

## 免责声明

LoopMate 处于分阶段开发中。PRD 描述的是完整规划；本轮实现范围与限制以交付报告和测试结果为准。

## 本地运行与实现范围

参见 [本地开发](docs/local-development.md)、[实施前审查与设计约定](docs/phase-one-review.md)。

当前已实现注册、登录、退出、私人工作空间，项目管理与归档，任务管理、搜索和筛选，以及真实数据库工作台。成果档案 V1 支持 CRUD、多任务关联、人工确认与私有附件；AI Agent、复杂自动化和成长分析未实现。

成果档案 V1：见 [实施说明](docs/achievements-v1-design.md)。

文本收件箱支持保存原文、提示重复输入、提取带引文的建议、修改与逐条接受或拒绝。接受候选任务后可从任务详情回看原文。模型配置和运行方式见[本地开发](docs/local-development.md)，功能核对与验证范围见[开发进度](docs/progress-20261122.md)。
