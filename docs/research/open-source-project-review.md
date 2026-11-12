# LoopMate 开源项目调研与复用策略

- 调研日期：2026-11-12
- 目的：选择可借鉴的成熟项目，降低开发成本，同时避免直接复制大型产品或误用许可证
- 结论：当前不建议直接 Fork 一个完整项目作为 LoopMate 的代码底座。建议自建业务代码，参考成熟项目的交互、数据模型和 Agent 设计。

## 1. 候选项目评估

| 项目 | 主要价值 | 许可证 | 对 LoopMate 的建议 | 是否作为主代码底座 |
|---|---|---|---|---|
| Super Productivity | 个人任务、时间盒、时间追踪、离线优先 | MIT | 重点参考任务交互、计时、项目和个人工作流 | 否：成熟应用代码量大，技术架构不等于 LoopMate |
| Plane | Issue、项目、迭代、文档、需求分流 | AGPL-3.0 | 参考项目、任务、迭代和工作流设计 | 否：体量大，AGPL 义务需评估 |
| Leantime | 目标、项目、任务、知识管理、复盘 | AGPL-3.0 | 重点研究目标与项目关联、非项目经理友好设计 | 否：PHP 技术栈与建议的新应用不一致 |
| AppFlowy | AI 工作空间、文档、数据库、项目协作 | AGPL-3.0 | 参考工作空间、文档与数据库交互 | 否：Flutter/Rust 大型应用，迁移成本高 |
| Vikunja | 任务、清单、项目管理和 API | AGPL-3.0-or-later | 参考任务字段、依赖和 API 组织 | 否：Go/Vue 技术栈，且 AGPL 需审查 |
| LangGraph | 有状态、多步骤、可持久化的 Agent 工作流 | MIT | V2 需要复杂状态流、人工审批时评估使用 | 暂不引入，先实现简单可靠的 AI 流程 |
| n8n | 工作流自动化和大量第三方集成 | Sustainable Use License（fair-code） | 研究节点式工作流、重试、日志和集成思路 | 不直接嵌入面向客户的可配置自动化产品 |
| Dify | LLM 应用、RAG、Agent 工作流和模型接入 | Dify Open Source License：Apache 2.0 基础上有附加条件 | 参考提示词管理、模型接入和工作流调试 | 不作为 LoopMate 多租户 SaaS 的代码底座 |

## 2. 重点项目与链接

### 2.1 Super Productivity

- 仓库：https://github.com/super-productivity/super-productivity
- 官网：https://super-productivity.com/
- 许可证：MIT
- README 将其描述为个人待办、时间盒和时间追踪应用，并支持 Jira、GitLab、GitHub、OpenProject 等集成。

**值得借鉴：**
- 快速添加任务。
- 项目与任务分组。
- 时间估算和实际耗时。
- 日计划与时间盒。
- 离线和隐私优先的产品思路。

**不建议直接复制：**
- 它本身是成熟的个人效率工具，不具备 LoopMate 所需的来源证据、成果、反馈和能力证据关系。
- 直接在成熟应用上改造，容易陷入理解既有架构和维护大量无关功能的工作。

### 2.2 Plane

- 仓库：https://github.com/makeplane/plane
- 许可证：AGPL-3.0

适合研究项目管理、任务分流、迭代和文档之间的关系。其功能范围较大，不适合初学者直接 Fork 后大规模改造。若复制、修改或网络提供其代码，需要先评估 AGPL 的适用义务。

### 2.3 Leantime

- 仓库：https://github.com/Leantime/leantime
- 许可证：AGPL-3.0

值得研究其目标导向项目管理方式，以及面向非专业项目管理人员的交互。它覆盖目标、项目、任务、文档、复盘和风险分析。主要技术栈是 PHP，与建议的 TypeScript 应用不同。

### 2.4 AppFlowy

- 仓库：https://github.com/AppFlowy-IO/AppFlowy
- 许可证：AGPL-3.0

值得研究其工作空间、文档、数据库和 AI 工作区体验。其 Flutter/Rust 技术栈和大型产品架构不适合作为 LoopMate 的直接开发起点。

### 2.5 Vikunja

- 仓库：https://github.com/go-vikunja/vikunja
- 许可证：AGPL-3.0-or-later

可研究其任务管理 API、任务状态和项目组织。不要把它直接当作 LoopMate 的底座，尤其要先评估许可证和二次开发义务。

### 2.6 LangGraph

- 仓库：https://github.com/langchain-ai/langgraph
- 许可证：MIT
- 文档：https://docs.langchain.com/oss/javascript/langgraph/overview

适合构建有状态、可恢复的多步骤 Agent 流程。LoopMate 的 V2 可能需要：
- 定时触发。
- 条件触发。
- 多步骤任务执行。
- 人工审批节点。
- 失败重试和执行状态持久化。

但 V1 的文本提取、结构化输出和用户确认，不需要一开始就引入复杂 Agent 框架。

### 2.7 n8n

- 仓库：https://github.com/n8n-io/n8n
- 许可证：Sustainable Use License，不是标准 MIT/Apache 开源许可证。

n8n 官方说明：组织内部使用以及为客户构建和运行工作流在特定条件下允许；如果产品让外部客户创建或配置工作流，或将 n8n 作为服务托管，则可能需要商业许可。

参考：
- https://support.n8n.io/article/can-i-use-your-license-for-my-use-case
- https://docs.n8n.io/sustainable-use-license/

### 2.8 Dify

- 仓库：https://github.com/langgenius/dify
- 许可证：Dify Open Source License，基于 Apache 2.0 并附加限制。

官方许可说明包含多租户服务和前端标识等附加条件。不能简单把它当作 Apache 2.0 项目直接嵌入商业多租户产品。

参考：
- https://github.com/langgenius/dify/blob/main/LICENSE

## 3. 最终技术复用决策

### 采用“自建业务产品 + 借鉴成熟项目”的方式

| LoopMate 模块 | 参考项目 | 复用方式 |
|---|---|---|
| 项目与任务 | Super Productivity、Plane、Leantime、Vikunja | 参考交互和数据模型，自己实现核心业务 |
| 工作空间与文档 | Notion、AppFlowy | 参考信息架构和编辑体验，不复制整套应用 |
| AI 工作流 | LangGraph | V2 复杂工作流时再引入 |
| 模型提示词和流程调试 | Dify | 作为独立调试工具或设计参考，注意许可证 |
| 自动化节点和集成 | n8n | 参考节点、重试、执行日志；商业化集成前审查许可 |

### 为什么不直接改造 Plane 或 AppFlowy？

1. 代码规模远超当前学习和开发需要。
2. 大型应用的技术栈、数据模型和产品边界已被原产品决定。
3. LoopMate 最重要的差异化是工作来源、执行、交付、反馈和成长证据之间的关系，现成项目不一定有这个模型。
4. AGPL 等许可证可能影响后续商业化和代码分发方式。
5. 面试时需要讲清楚自己做了什么产品决策，而不只是换皮或拼接开源项目。

## 4. 开源代码使用规范

正式复用任何代码前：
- 检查目标仓库当前分支和具体目录的许可证。
- 检查依赖包、字体、图标、图片和示例数据的独立许可证。
- 保留要求的版权和许可证声明。
- 不复制品牌、商标和受保护的产品素材。
- 将复用来源和修改内容记录在第三方声明文件中。
- 对 AGPL、Sustainable Use License、Dify 附加条款等情况，在商业化部署前寻求专业许可审查。

**当前决定：** LoopMate 暂不 Fork 上述完整应用。先确定自己的业务模型和技术架构，再挑选小而明确、许可证兼容的组件。

## 5. 下一步

1. 完成数据库 ER 设计。
2. 确定前端、数据库、文件存储和模型接入方式。
3. 用 Codex 建立自己的项目骨架。
4. 先完成一条端到端工作闭环。
5. 当 V2 需要多步骤 Agent 时，再评估 LangGraph。
