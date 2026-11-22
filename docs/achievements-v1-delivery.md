# 成果档案 V1 交付报告

2026-11-15。代码位于 D:\Projects\loopmate；没有提交/推送。

2026-11-16 补充：用户曾在旧标签页看到第一阶段只读页面，刷新后恢复新版。原验收未覆盖用户已有标签页，浏览器仅测试 PNG，未填写 STAR。已完成专项排查及 STAR、PDF、DOCX、XLSX、整页刷新和下载内容比对补验，见 [实际页面专项排查](achievements-page-audit-2026-11-16.md)。以下原测试数据属于 11 月 15 日验收，不应理解为当时逐项做过所有浏览器操作。

## 已交付
- 成果创建、列表、详情、编辑、永久删除、归档和恢复草稿。
- 标题、描述、完成时间、类型、人工能力标签、STAR 字段、确认人与时间、创建/更新时间。
- 一个项目、多项任务真实关联；已完成任务详情页主动创建成果；项目详情显示相关成果；成果详情可返回项目与任务。
- 搜索、状态/标签筛选、分页、绿色卡片、明确空/加载/错误状态。
- 私有附件上传、元数据展示、下载、删除；图片/PDF 可浏览器查看，Office 下载后查看。
- Dashboard 只展示用户确认的真实成果，并跳转详情。任务完成不会自动确认成果。

## 数据库
新增迁移 ab84d7253a3b（接在 f784ee6e3ca9 后），已执行，Alembic check 无差异。

achievements 新增 description、completed_at、achievement_type 及 (id, workspace_id) 唯一约束。保留原字段，task_id 兼容首个关联任务。

新增 achievement_tasks、skills、achievement_skills、artifacts、achievement_evidence。各表有 workspace_id 和跨表外键隔离；历史单任务关联在迁移中回填。

迁移前备份 D:\Program\MigrationBackups\LoopMate\before-achievements-v1.dump（31886 字节）。验收后原有 1 个用户、1 个项目、1 个任务保持，成果 0 条（测试成果已清理）。

## 文件上传与安全
- 实体文件：storage/evidence/<workspace UUID>/<随机键>，不作为公开静态资源。
- 单文件上限 10 MB，支持 PNG/JPEG/WebP/PDF/DOCX/XLSX。检查文件名、扩展名、内容签名/结构；Office ZIP 有条目数量、解压大小/压缩比限制；禁止宏及嵌入对象。
- PostgreSQL 保存显示名、MIME、大小、SHA256、随机存储键和成果关系。
- 上传先鉴权再读取，流式限制请求体；失败回滚并清理文件。查看/下载/删除逐次校验当前用户、工作空间及成果归属。
- 响应使用 no-store/nosniff/sandbox；文件目录与 .env 已确认被 Git 忽略。
- 不使用云存储。原有认证、CSRF、CORS 保留。

## API

|方法|路径|说明|
|---|---|---|
|GET|`/api/achievements`|需身份与空间权限|
|POST|`/api/achievements`|需身份与空间权限|
|GET|`/api/achievements/{aid}`|需身份与空间权限|
|PATCH|`/api/achievements/{aid}`|需身份与空间权限|
|DELETE|`/api/achievements/{aid}`|需身份与空间权限|
|POST|`/api/achievements/{aid}/attachments`|需身份与空间权限|
|GET|`/api/achievements/{aid}/attachments/{eid}`|preview=true 可预览图片/PDF|
|DELETE|`/api/achievements/{aid}/attachments/{eid}`|需身份与空间权限|

PATCH 使用完整可编辑字段表示；只改状态时前端保留其他字段。上传接口为原始二进制 body，filename 查询参数，Content-Type: application/octet-stream；浏览器仍发送现有 CSRF 请求头。

列表可使用 q、status、project_id、task_id、tag、achievement_type、offset、limit。未指定 status 默认排除已归档。

## 实际测试
|检查|结果|
|---|---|
|pytest 全量|22 passed；1 条既有 Starlette/httpx 弃用提示|
|新增成果后端测试|7 项，含 PNG/PDF/DOCX/XLSX 四类文件字节写入、下载一致性与删除|
|权限与输入|越权读取/更新/删除/关联/上传/下载被拒绝；路径穿越、伪造图片、超限、空文件被拒绝|
|成果浏览器 E2E|通过：从完成任务创建、多任务关联、实际 PNG 上传/下载、编辑、确认、Dashboard 跳转、归档恢复与删除|
|第一阶段桌面回归|通过|
|第一阶段移动端回归|通过；首次路由切换等待不足，补充等待 URL/页面标题后重跑通过|
|Next.js 生产构建|通过|
|TypeScript|tsc --noEmit 通过|
|ESLint|34 个源代码/测试文件，0 errors、0 warnings（直接 ESLint API，避免 Windows CLI 枚举挂起）|
|运行验证|/achievements HTTP 200；/health/db status=ok|

截图来自临时自动化账号的真实数据库记录，测试账号已清理。证据文件为专门生成的测试图，未使用用户私人文件。后端文档文件是生成的格式测试样本；未宣称用 Word/Excel 应用做了人工打开验收。

## 新增文件

- `services/api/app/models/evidence.py`
- `services/api/app/schemas/achievement.py`
- `services/api/app/services/achievement.py`
- `services/api/app/services/files.py`
- `services/api/app/api/achievements.py`
- `services/api/alembic/versions/ab84d7253a3b_achievement_v1.py`
- `services/api/tests/test_achievements.py`
- `apps/web/features/achievements/achievement-form.tsx`
- `apps/web/features/achievements/achievement-detail.tsx`
- `apps/web/features/achievements/project-achievements.tsx`
- `apps/web/features/achievements/types.ts`
- `apps/web/app/achievements/[id]/page.tsx`
- `apps/web/tests/e2e/achievements.spec.ts`
- `apps/web/tests/fixtures/evidence.png`
- `docs/achievements-v1-design.md`

## 修改文件

- `services/api/app/models/work.py`
- `services/api/app/models/__init__.py`
- `services/api/app/core/config.py`
- `services/api/app/main.py`
- `services/api/app/api/dashboard.py`
- `services/api/requirements.txt`
- `services/api/requirements-lock.txt`
- `services/api/tests/cleanup_e2e.py`
- `apps/web/features/achievements/achievement-list.tsx`
- `apps/web/app/achievements/page.tsx`
- `apps/web/features/tasks/task-detail.tsx`
- `apps/web/features/projects/project-detail.tsx`
- `apps/web/features/dashboard/dashboard.tsx`
- `apps/web/app/globals.css`
- `apps/web/tests/e2e/product.spec.ts`
- `README.md`
- `docs/local-development.md`

## 启动与使用
当前后台服务已运行，访问 http://localhost:3000/achievements 。请用自己的账号登录；可从已完成任务点击“创建成果”。

重启后：
```powershell
cd D:\Projects\loopmate
docker compose up -d --wait
conda activate loopmate
cd services\api
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```
另一终端：
```powershell
cd D:\Projects\loopmate\apps\web
npm run dev -- --hostname 127.0.0.1
```
如当前生产预览仍占用 3000，请先停止本项目该进程，不要重复启动。后端新增依赖仅 Pillow 12.3.0；已安装至 loopmate 环境并更新依赖锁。

## 未实现与边界
- DOCX/XLSX 在线预览/转换、病毒扫描、批量导出、来源/反馈型证据关联未实现。
- PDF 做签名与结尾检查，Office 做容器/结构检查，不代表内容可信或无恶意内容；本轮不执行上传内容。
- 如果操作系统拒绝物理删除，数据库权限入口先移除并记录 cleanup pending；生产部署需文件垃圾清理与磁盘容量监控。
- 仍沿用本地开发认证部署限制和历史 npm audit 提示，不扩大本轮范围至 AI Agent/成长分析。

## 截图
achievement-list.png：卡片列表；achievement-detail.png：多任务、能力标签、已确认状态及实际上传证据。
