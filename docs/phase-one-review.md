# 第一阶段工程审查与落地约定

2026-11-15，实施前：仅 `/health`、`/health/db` 两个 API；四张业务表 profiles、workspaces、workspace_members、source_items（均 0 行），以及 alembic_version。迁移 7c1e8d4620e1，基础测试 5 项通过。登录、项目、任务和成果页面均为占位，不算功能完成。Git main 分支有未提交新增工程文件，无提交或推送。

沿用 PRD 与既定架构。本阶段补全此前概念设计未指定的工程细节：

- 认证由 FastAPI 管理：独立 auth_accounts 和 auth_sessions 表，profiles 不改列。随机会话令牌仅在 HttpOnly Cookie 中，数据库仅存 SHA256 摘要；密码使用 scrypt 随机盐。会话 7 天有效，退出即时撤销。写请求校验 Origin 和自定义请求头，CORS 使用精确来源。HTTPS 部署须启用 COOKIE_SECURE。
- 每次注册在同一事务创建资料、私人空间、owner 成员关系；后端从有效会话及成员关系确定工作空间，不信任前端传入的 workspace_id。
- projects 使用文档建议字段，状态 planning/active/paused/completed/archived，优先级 low/medium/high/urgent。名称必填，描述和日期可空；日期使用 PostgreSQL date 表达日历日期。其他事件时间使用 timestamptz。这是对文档“所有时间”概括规则的语义细化。
- 项目使用归档代替硬删除，保留关联任务；归档项目不接受新增任务。进度 = 已完成任务 / 非取消任务，零任务为 0%，不保存冗余进度字段。
- tasks 保留设计字段、六种状态；本轮不开放父任务、计时、依赖编辑。跨工作空间关系由服务端检查和复合外键共同约束。完成状态写入 completed_at，重新打开时清空。
- task_events 添加 workspace_id，解决字段列表遗漏与全局隔离原则的冲突。项目及任务重要操作记录 audit_logs，满足安全要求；不开发 Agent。
- achievements 按文档建表，仅提供真实列表查询供工作台和成果页展示，编辑、证据上传属于后续范围；不把完成任务自动伪装为成果。
- Dashboard 按资料时区的自然日计算今日、逾期及未来 7 天事项。日期时间输入按用户时区转换，默认 Asia/Shanghai。

安全参考：[OWASP 密码存储](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)、[OWASP CSRF 防护](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)。本地单进程认证限流属于开发基线；正式多实例部署前应接入共享限流、HTTPS、邮箱验证及密码找回。
