# V3 投递版系统与数据

## 系统架构

```mermaid
flowchart LR
    user["个人工作空间 · 浏览器"] --> web["Next.js 页面与审核表单"]
    web -->|"/backend 同源代理"| api["FastAPI · 会话、Origin、工作空间校验"]
    api --> work["项目、任务、工作台、成果"]
    api --> review["V2 来源、提取版本与审核"]
    review --> model["DeepSeek Chat Completions"]
    model --> contract["Schema、图方向、逐字引文定位"]
    contract --> store["SQLAlchemy 事务"]
    review --> store
    work --> store
    store --> pg[("PostgreSQL 17")]
    work --> files["私有附件目录 UPLOAD_ROOT"]
```

写请求需要受信 Origin、请求标志和有效会话。保存原文先在本地数据库完成。提取请求先落库，再释放数据库锁调用模型；只有整批通过校验的输出才可发布。文件内容存于受保护目录，数据库保存关联、路径、大小和摘要。模型配置由服务端读取。

## 数据库关系

图覆盖当前 21 张应用表。为便于阅读，仅画主要业务外键，省略重复的操作者和工作空间列。迁移元数据表另计。

```mermaid
erDiagram
    profiles ||--o| auth_accounts : credentials
    profiles ||--o{ auth_sessions : signs_in
    workspaces ||--o{ auth_sessions : scopes
    profiles ||--o{ workspaces : owns
    profiles ||--o{ workspace_members : joins
    workspaces ||--o{ workspace_members : includes
    workspaces ||--o{ projects : contains
    projects o|--o{ tasks : groups
    workspaces ||--o{ tasks : owns
    tasks ||--o{ task_events : records
    workspaces ||--o{ audit_logs : records
    projects o|--o{ achievements : groups
    achievements ||--o{ achievement_tasks : links
    tasks ||--o{ achievement_tasks : supports
    achievements ||--o{ achievement_skills : demonstrates
    skills ||--o{ achievement_skills : labels
    achievements ||--o{ achievement_evidence : documents
    artifacts ||--o| achievement_evidence : attached
    workspaces ||--o{ source_items : captures
    source_items ||--o{ inbox_candidates : legacy
    tasks o|--o| inbox_candidates : legacy_confirmation
    source_items ||--o{ inbox_extraction_requests : attempts
    source_items ||--o{ inbox_extractions : versions
    inbox_extractions o|--o{ inbox_extraction_requests : published_batch
    inbox_extractions ||--o{ inbox_v2_items : contains
    inbox_extractions ||--o{ inbox_candidate_links : contains
    inbox_v2_items ||--o{ inbox_candidate_links : from_item
    inbox_v2_items ||--o{ inbox_candidate_links : to_item
    tasks o|--o| inbox_v2_items : human_confirmation
```

`source_items` 保留原文及来源协议。`inbox_extraction_requests` 记录尝试、失败和基础版本。`inbox_extractions` 按来源和代数唯一。边的两个端点均以包含批次 ID 的复合外键指向同批节点。候选的正式任务外键有唯一约束。候选和边各自保存证据、审核状态、审核人及时间。澄清答复按疑问关联记录，并纳入相应任务的确认快照。迁移 head 为 `d39f0c4d812b`。

## AI 提取与人工审核

```mermaid
flowchart TD
    raw["保存原文"] --> request["用户发起提取或主动创建新版本"]
    request --> extract["调用模型，保留原始日期用语"]
    extract --> valid{"结构、端点与引文均有效？"}
    valid -->|否| failed["保留原文与失败记录，允许重试"]
    valid -->|是| pending["整批发布，事项与关联各自待审核"]
    pending --> review["逐条审阅、修改文案、接受或拒绝"]
    review --> gate{"该任务是否满足建单条件？"}
    gate -->|待澄清| clarify["核对归属、答复疑问或澄清冲突"]
    clarify --> review
    gate -->|满足| confirm["用户确认；同一事务写入任务、事件与快照"]
    confirm --> trace["任务详情查看原文、版本、证据和审核记录"]
```

共享事实有多条归属边。确认任务 A 时，任务 B 的边保留自己的决定。历史背景日期不会成为任务截止时间；可比较的强制时间窗口由后端核验。暂缓只适用于已确认归属、仅缺具体时刻的日期，需要单独记录原因。截止时间由用户明确提供；原文欠缺依据时可以保持为空。
