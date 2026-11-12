# LoopMate 数据库设计 v0.1

- 设计日期：2026-11-12
- 状态：概念设计初稿，待技术栈确认和原型验证
- 目标：支持 V0–V3 的业务演进，同时避免首版过度设计
- 设计原则：可追溯、可确认、可扩展、用户数据隔离

## 1. 核心数据模型

LoopMate 的核心不是孤立的任务表，而是以下业务关系：

**工作来源 → AI 提取候选项 → 用户确认 → 项目/目标/任务 → 交付物/反馈 → 成果 → 能力证据 → 复盘**

需要区分：
- 原始来源：用户导入的文本、文档或链接，尽量保留原始内容。
- AI 候选结果：AI 从来源中提取出的任务、日期、背景等，尚未成为正式业务数据。
- 已确认业务数据：用户审核后正式创建的项目、任务和成果。
- 证据：支持成果和能力观察的来源片段、交付物或反馈。
- AI 洞察：可编辑、可追溯的建议，不是客观事实或绩效裁决。

## 2. ER 关系图

```mermaid
erDiagram
    AUTH_USER ||--o{ WORKSPACE_MEMBER : joins
    WORKSPACE ||--o{ WORKSPACE_MEMBER : has
    WORKSPACE ||--o{ SOURCE_ITEM : stores
    WORKSPACE ||--o{ PROJECT : contains
    WORKSPACE ||--o{ GOAL : defines
    WORKSPACE ||--o{ TASK : owns
    SOURCE_ITEM ||--o{ EXTRACTION_RUN : analyzed_by
    EXTRACTION_RUN ||--o{ EXTRACTION_CANDIDATE : produces
    PROJECT ||--o{ TASK : contains
    PROJECT }o--o{ GOAL : supports
    TASK ||--o{ TASK : parent_of
    TASK ||--o{ TASK_DEPENDENCY : predecessor
    TASK ||--o{ TASK_SOURCE : grounded_by
    SOURCE_ITEM ||--o{ TASK_SOURCE : supports
    TASK ||--o{ TASK_EVENT : changes
    TASK ||--o{ TASK_ARTIFACT : delivers
    ARTIFACT ||--o{ TASK_ARTIFACT : attached_to
    TASK ||--o{ FEEDBACK_ITEM : receives
    TASK ||--o{ ACHIEVEMENT : contributes_to
    PROJECT ||--o{ ACHIEVEMENT : groups
    ACHIEVEMENT ||--o{ ACHIEVEMENT_EVIDENCE : supported_by
    SOURCE_ITEM ||--o{ ACHIEVEMENT_EVIDENCE : source
    ARTIFACT ||--o{ ACHIEVEMENT_EVIDENCE : artifact
    FEEDBACK_ITEM ||--o{ ACHIEVEMENT_EVIDENCE : feedback
    ACHIEVEMENT ||--o{ ACHIEVEMENT_SKILL : demonstrates
    SKILL ||--o{ ACHIEVEMENT_SKILL : evidenced_by
    REVIEW ||--o{ REVIEW_ITEM : includes
    ACHIEVEMENT ||--o{ REVIEW_ITEM : achievement
    TASK ||--o{ REVIEW_ITEM : task
    AGENT_WORKFLOW ||--o{ AGENT_RUN : executes
    AGENT_RUN ||--o{ AGENT_RUN_STEP : contains
    AGENT_RUN ||--o{ APPROVAL : requires
```

图中多对多关系通过关联表实现。ER 图是概念关系，不代表所有表都要在第一天创建。

## 3. 表设计

### 3.1 用户与工作空间

#### profiles
用户资料表。用户认证由 FastAPI 认证模块或选定的身份提供商负责；浏览器不直接访问数据库。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | uuid PK | 对应认证用户 ID |
| display_name | text | 显示名称 |
| avatar_url | text nullable | 头像 |
| timezone | text | 用户时区 |
| created_at | timestamptz | 创建时间 |
| updated_at | timestamptz | 更新时间 |

#### workspaces
初期每个用户默认一个私人工作空间，未来可扩展共享工作空间。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | uuid PK | 工作空间 ID |
| name | text | 名称 |
| owner_id | uuid FK | 创建者 |
| created_at | timestamptz | 创建时间 |
| updated_at | timestamptz | 更新时间 |

#### workspace_members
工作空间成员与权限。

| 字段 | 类型 | 说明 |
|---|---|---|
| workspace_id | uuid FK | 工作空间 |
| user_id | uuid FK | 用户 |
| role | text | owner / member |
| joined_at | timestamptz | 加入时间 |

唯一约束：workspace_id + user_id。

### 3.2 原始工作来源与 AI 提取

#### source_items

| 字段 | 类型 | 说明 |
|---|---|---|
| id | uuid PK | 来源 ID |
| workspace_id | uuid FK | 所属空间 |
| source_type | text | text / file / link / meeting_note |
| title | text | 标题 |
| raw_text | text nullable | 提取或粘贴的原文 |
| storage_path | text nullable | 文件存储路径 |
| source_url | text nullable | 原始链接 |
| content_hash | text nullable | 去重辅助 |
| processing_status | text | pending / processing / completed / failed |
| created_by | uuid FK | 创建者 |
| created_at | timestamptz | 导入时间 |

文件二进制存放在 S3 兼容对象存储中（本地开发可先用本地存储），数据库只保存路径和元数据。敏感原文应按最小必要原则保存，并提供删除能力。

#### extraction_runs

| 字段 | 类型 | 说明 |
|---|---|---|
| id | uuid PK | 提取运行 ID |
| source_item_id | uuid FK | 原始来源 |
| provider | text | 模型服务商 |
| model | text | 模型名称 |
| prompt_version | text | 提示词版本 |
| status | text | queued / running / succeeded / failed |
| result_json | jsonb | 原始结构化结果 |
| token_usage | jsonb nullable | 用量 |
| error_message | text nullable | 错误信息 |
| created_at | timestamptz | 开始时间 |

#### extraction_candidates

| 字段 | 类型 | 说明 |
|---|---|---|
| id | uuid PK | 候选项 ID |
| extraction_run_id | uuid FK | 对应提取运行 |
| candidate_type | text | project / goal / task / date / person 等 |
| payload | jsonb | 候选字段 |
| evidence_quote | text | 原文证据 |
| evidence_start | integer nullable | 原文起始位置 |
| evidence_end | integer nullable | 原文结束位置 |
| confidence | numeric nullable | 模型置信度，仅作辅助 |
| review_status | text | pending / accepted / rejected / edited |
| reviewed_by | uuid nullable | 审核者 |
| reviewed_at | timestamptz nullable | 审核时间 |

关键规则：AI 结果先进入候选表，用户确认后才创建正式项目或任务。confidence 不能代替人工确认。

### 3.3 项目、目标与任务

#### projects

字段建议：id、workspace_id、name、description、status、priority、start_date、due_date、archived_at、created_by、created_at、updated_at。

#### goals

字段建议：id、workspace_id、title、description、success_criteria、status、start_date、target_date、created_at、updated_at。

#### project_goals

项目与目标的多对多关联表：project_id、goal_id、created_at。联合唯一约束 project_id + goal_id。

#### tasks

| 字段 | 类型 | 说明 |
|---|---|---|
| id | uuid PK | 任务 ID |
| workspace_id | uuid FK | 所属空间 |
| project_id | uuid nullable FK | 所属项目 |
| parent_task_id | uuid nullable FK | 父任务 |
| title | text | 标题 |
| description | text nullable | 描述 |
| status | text | todo / in_progress / waiting / blocked / done / cancelled |
| priority | text | low / medium / high / urgent |
| start_at | timestamptz nullable | 开始时间 |
| due_at | timestamptz nullable | 截止时间 |
| estimate_minutes | integer nullable | 预计耗时 |
| actual_minutes | integer nullable | 实际耗时 |
| sort_order | integer | 排序 |
| created_by | uuid FK | 创建者 |
| completed_at | timestamptz nullable | 完成时间 |
| created_at | timestamptz | 创建时间 |
| updated_at | timestamptz | 更新时间 |

#### task_dependencies

字段：task_id、depends_on_task_id、created_at。两个任务不能相同，联合唯一，避免重复依赖；后端需要检测循环依赖。

#### task_sources

字段：task_id、source_item_id、evidence_quote、created_at。支持一个任务由多个原始来源支持，并保存来源证据。

#### task_events

字段：id、task_id、actor_id、event_type、old_value、new_value、note、created_at。用于任务状态、截止日期和优先级变化记录。

### 3.4 交付物、反馈与成果

#### artifacts
交付物元数据：id、workspace_id、title、artifact_type、storage_path、external_url、description、created_by、created_at。

#### task_artifacts
关联任务和交付物：task_id、artifact_id、relation_type、created_at。

#### feedback_items
字段建议：id、workspace_id、task_id nullable、project_id nullable、source_item_id nullable、feedback_text、feedback_type、from_person nullable、received_at nullable、created_at。

feedback_type 可以包括 praise、suggestion、issue、review、other。类型应允许后续扩展。

#### achievements
成果档案核心表：

| 字段 | 类型 | 说明 |
|---|---|---|
| id | uuid PK | 成果 ID |
| workspace_id | uuid FK | 所属空间 |
| project_id | uuid nullable FK | 相关项目 |
| task_id | uuid nullable FK | 相关任务 |
| title | text | 成果标题 |
| situation | text nullable | STAR：背景 |
| responsibility | text nullable | STAR：任务/职责 |
| action | text nullable | STAR：行动 |
| result | text nullable | STAR：结果 |
| impact_summary | text nullable | 影响描述 |
| metrics_json | jsonb nullable | 有证据的量化指标 |
| status | text | draft / confirmed / archived |
| confirmed_by | uuid nullable | 用户确认者 |
| confirmed_at | timestamptz nullable | 确认时间 |
| created_at | timestamptz | 创建时间 |
| updated_at | timestamptz | 更新时间 |

#### achievement_evidence
每条成果证据可以指向一个来源、一个交付物或一条反馈。

字段：id、achievement_id、source_item_id nullable、artifact_id nullable、feedback_item_id nullable、quote、location_json、created_at。

约束：source_item_id、artifact_id、feedback_item_id 三者必须且只能有一个非空，确保每条证据指向一个明确对象。

### 3.5 能力与复盘

#### skills
能力词典：id、workspace_id、name、description、category、created_at。初期允许用户自定义能力标签，避免预设过度细分的职业能力体系。

#### achievement_skills
字段：achievement_id、skill_id、evidence_strength、ai_confidence、review_status、confirmed_by、confirmed_at。联合唯一 achievement_id + skill_id。

AI 可以建议某项成果体现了某个能力，但必须保留证据并允许用户确认或删除。

#### reviews
字段：id、workspace_id、review_type、period_start、period_end、summary、status、generated_at、confirmed_at、created_at。

review_type：daily / weekly / monthly / custom。

#### review_items
将复盘与具体任务、成果或反馈关联。字段：id、review_id、task_id nullable、achievement_id nullable、feedback_item_id nullable、note。

约束：task_id、achievement_id、feedback_item_id 三者必须且只能有一个非空。

### 3.6 V2 Agent 与集成

#### agent_workflows
字段：id、workspace_id、name、description、trigger_type、trigger_config、workflow_config、enabled、created_at、updated_at。

#### agent_runs
字段：id、workflow_id、workspace_id、status、trigger_payload、result_summary、started_at、finished_at、error_message。

#### agent_run_steps
字段：id、agent_run_id、step_key、step_type、input_json、output_json、status、started_at、finished_at、error_message。

#### approvals
字段：id、workspace_id、agent_run_id、action_description、risk_level、status、requested_at、decided_by、decided_at。

#### integration_connections
字段：id、workspace_id、provider、external_account_label、scopes_json、status、credential_reference、connected_at、revoked_at。

敏感凭据应放在安全密钥存储中，数据库仅保存安全引用，不保存明文 API Token。

#### audit_logs
字段：id、workspace_id、actor_id、action、target_type、target_id、before_json、after_json、created_at。

## 4. 关键约束与索引

1. 所有业务数据表都必须有 workspace_id，便于做数据隔离和权限策略。
2. 所有业务查询都必须校验当前用户是否属于该 workspace。
3. Supabase 场景下，对用户可访问的表启用 Row Level Security（RLS）。
4. 常用索引：
   - tasks(workspace_id, status, due_at)
   - tasks(project_id, status)
   - source_items(workspace_id, created_at)
   - extraction_candidates(extraction_run_id, review_status)
   - achievements(workspace_id, created_at)
   - reviews(workspace_id, period_start, period_end)
   - agent_runs(workspace_id, status, started_at)
5. 依赖关系不能形成环。
6. 所有时间使用 timestamptz，并按用户时区展示。
7. JSONB 用于模型原始输出、灵活配置和非核心元数据；任务、成果、反馈等核心字段保持结构化。
8. AI 不得直接覆盖用户已确认的成果或任务；修改应产生可审核的变更记录。

## 5. V0–V3 数据库实施顺序

整体设计考虑 V0–V3，但不要求第一轮把所有表全部开发完。

| 版本 | 优先落地的数据表 | 目标 |
|---|---|---|
| V0 | profiles、workspaces、workspace_members、source_items、projects、goals、tasks、task_dependencies、task_events、artifacts | 用户、空间和基础工作管理 |
| V1 | extraction_runs、extraction_candidates、task_sources、feedback_items、achievements、achievement_evidence、skills、achievement_skills、reviews、review_items | 完成 AI 提取、工作闭环和成果沉淀 |
| V2 | agent_workflows、agent_runs、agent_run_steps、approvals、integration_connections、audit_logs | 支持受控 Agent、审批、集成和审计 |
| V3 | 扩展 skills、achievement_skills、reviews，并新增成长计划与能力趋势所需表 | 基于证据生成成长洞察和计划 |

## 6. 必须避免的数据库设计错误

- 不要只保存 AI 最终总结而丢失原始输入。
- 不要把 AI 提取结果未经确认就写进正式任务表。
- 不要只保存“成果描述”而没有原始证据。
- 不要把 AI 置信度直接当作能力评分。
- 不要将文件二进制直接塞进数据库。
- 不要把所有业务对象都塞进一个万能 JSON 表。
- 不要用没有外键约束的字符串拼接任务、成果和证据关系。
- 不要在 V0 就实现复杂多租户协作、Agent 市场和全量第三方集成。

## 7. 待确认事项

1. 是否采用 Supabase Auth、PostgreSQL 和 Storage。
2. 初期是否严格保持单人私人工作空间，还是需要邀请协作者。
3. 是否需要从第一版支持任务计时。
4. 用户上传的文档是否保留原文件，还是只保存解析文本和证据位置。
5. 首版是否支持图片和语音，还是先支持文本、PDF、DOCX。
6. 是否需要为用户提供完全本地部署模式。

**下一步：** 技术栈确认后，将本设计转化为 SQL migration、RLS 策略和类型定义，并用一条真实工作流程验证表关系。
