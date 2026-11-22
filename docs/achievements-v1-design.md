# 成果档案 V1 实施约定

沿用 PRD 的 STAR 字段和 draft/confirmed/archived 状态。成果必须由用户主动创建/确认，完成任务不触发成果写入。

- 原 achievements.task_id 保留，作为兼容首个关联任务；新增 achievement_tasks 支持多任务，并迁移历史 task_id。关联任务必须在同一工作空间，可来自同一空间不同项目；成果自身最多关联一个项目。
- 新增 description、completed_at、achievement_type，保留全部原字段与原用户数据。完成时间与确认时间分开。
- 能力标签使用 skills/achievement_skills 规范化存储。本轮仅人工标签，不实现 AI 评分、成长分析。
- achievement_evidence 本轮只支持 artifact 证据（artifact_id 非空，唯一），不提前建立反馈/来源证据字段；将来扩展时通过新迁移加入互斥约束。
- artifacts 保存原始显示名、MIME、大小、SHA256 和随机存储键，文件在项目 storage/evidence 下，不挂载静态目录。
- 每个关联表均含 workspace_id；复合外键与后端成员权限校验共同隔离数据。
- 图片限 PNG/JPEG/WebP；PDF、DOCX、XLSX 支持上传与下载。图片使用 Pillow 验证；Office 验证 ZIP 结构、XML、CRC 和解压限制，不执行或解压到磁盘。PDF 检查文件签名与结尾。均限制 10 MB，拒绝路径及非法文件名。
- 上传为原始二进制请求（filename 查询参数），在读取请求体前校验权限，流式计数限制大小，避免不必要的 multipart 依赖。上传失败回滚并清理文件。
- 文件下载/预览每次鉴权。图片/PDF 可浏览器预览；Office 下载后查看；响应携带 sandbox CSP、nosniff、no-store。没有公开文件 URL。
- 删除先提交元数据，再清理私有文件；若操作系统拒绝删除，将记录 cleanup pending，残余文件不再可通过接口访问。正式部署应补充垃圾清理和磁盘容量监控。
- 本地 V1 不声称完成病毒扫描或 Office 在线渲染。参考 [OWASP 文件上传指引](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)。

迁移前备份：D:\Program\MigrationBackups\LoopMate\before-achievements-v1.dump，31886 字节。迁移 ab84d7253a3b，保留原有数据，不进行重建。
