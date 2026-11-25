# 本地开发

原有产品与架构文档保持不变。当前包含用户认证、私人工作空间、项目与任务管理、真实工作台，成果档案支持 CRUD、多任务关联与私有附件。

## 启动

首次使用复制根目录 `.env.example` 为 `.env` 并设置独立密码；复制 `apps/web/.env.example` 为 `.env.local`。不要提交这些本地文件。以下各终端均从仓库根目录打开。

数据库（根目录）：
```powershell
docker compose up -d --wait
```
后端（独立终端）：
```powershell
conda activate loopmate
cd .\services\api
python -m pip install -r requirements-lock.txt
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```
前端（独立终端）：
```powershell
cd .\apps\web
npm ci
npm run dev -- --hostname 127.0.0.1
```
浏览器 http://localhost:3000；API http://localhost:8001/docs。

## 浏览器来源与写请求

根目录 `.env.example` 中的 `CORS_ORIGINS` 是 JSON 字符串数组。默认允许 `http://localhost:3000` 和 `http://127.0.0.1:3000`。配置时填写浏览器地址栏的来源（协议、主机和非默认端口），省略路径和结尾斜杠。前端通过 `/backend` 代理时仍使用浏览器来源。

环境变量会替换整个列表。需要第二个开发端口、IPv6 回环地址或局域网地址时，把实际使用的来源加入数组。以下 PowerShell 示例只影响当前终端及其子进程，请将局域网示例 IP 换成实际地址，并仅保留需要的条目。

```powershell
$env:CORS_ORIGINS = '["http://localhost:3000","http://127.0.0.1:3000","http://localhost:3001","http://[::1]:3000","http://192.168.1.20:3000"]'
```

修改环境变量或根目录 `.env` 后，在相应环境中重启 API 服务。白名单控制请求来源，监听地址和防火墙单独配置。本机开发可继续绑定 `127.0.0.1`。生产环境填入实际的 HTTPS 前端来源，例如 `["https://app.example.com"]`。

若 API 启动时报 `error parsing value for field "cors_origins"`，请检查环境变量是否为带双引号的 JSON 数组。若报来源校验错误，请检查列表中是否包含通配符、路径或结尾斜杠。

写请求必须同时提供精确匹配的 `Origin` 和 `X-LoopMate-Request: 1`，包括 curl 等非浏览器客户端。缺失、重复或不匹配时返回 HTTP 403。带自定义请求头的跨源写请求还须通过浏览器的 OPTIONS 预检。

## Python 依赖与工作台时区

后端以 Python 3.12 为本地开发基线。`services/api/requirements.txt` 声明运行依赖，`requirements-dev.txt` 引入运行依赖并添加 pytest。日常安装使用包含两者的 `requirements-lock.txt`。

修改直接依赖后，在独立的 Python 3.12 工具虚拟环境中激活环境，从 `services/api` 运行以下命令。保留现有锁文件作为版本偏好，复核生成的 diff。

```powershell
python -m pip install uv==0.8.22
uv pip compile requirements-dev.txt --universal --python-version 3.12 --output-file requirements-lock.txt
```

在另一个全新 Python 3.12 虚拟环境中，从同一目录验证安装。以下时区测试无需连接数据库。

```powershell
python -m pip install -r requirements-lock.txt
python -m pip check
python -c "from zoneinfo import ZoneInfo; print(ZoneInfo('Asia/Shanghai'))"
python -m pytest -q tests/test_dashboard_timezone.py
```

工作台按个人 IANA 时区的本地零点切换“今日”。Windows 缺少系统时区库时，Python 从运行依赖 `tzdata` 加载规则。若个人时区无法加载，工作台返回 HTTP 503 并提示检查时区名称及服务端安装。

## 验证

后端测试从独立终端运行。先核对专用测试库、角色、宿主端口和集群标识，并设置独立上传目录，再运行 `python -m pytest -q`、`python -m alembic check`。完整套件包含真实提交的并发用例。配置和分组命令见[项目 README](../README.md#测试)。
前端目录：`npm run lint`、`npm run build`。
工作台“重新检查”分别请求 API 与数据库；失败显示真实错误。断库测试可在根目录 `docker compose stop postgres`，检查后务必 `docker compose up -d --wait`。

## 持久化与安全

数据库端口仅绑定 127.0.0.1:5432；命名卷 loopmate_postgres_data 持久化数据。`docker compose stop` 保留数据。不要使用 `down -v`，它会删除数据卷。修改 .env 中密码不会自动修改已初始化数据库用户密码。

当前已实现服务端认证和工作空间权限。开发服务仅绑定本机；正式部署前需 HTTPS、COOKIE_SECURE=true、共享限流、邮箱验证和密码找回。设计落地约定见 phase-one-review.md。


## 浏览器测试

在隔离前后端与测试库运行后，从 apps/web 执行相应 Playwright spec。浏览器使用本机 Edge。V2 浏览器验收会在专用库保留虚构账号与演示数据。传统用例若使用清理子进程，须让该进程也继承同一套测试数据库配置。

浏览器通过同源 /backend 代理访问 FastAPI；写请求包含 X-LoopMate-Request 和可信 Origin。登录 Cookie 为 HttpOnly、SameSite=Lax，7 天有效，退出即时撤销。无需 JWT 密钥。首次访问 /login 注册自己的账号。

成果档案 V1：见 [实施说明](achievements-v1-design.md)。

## 文本智能收件箱

在后端目录运行 `python -m alembic upgrade head`。仅需保存原文时可以留空模型配置。启用提取时，在根目录本地 `.env` 设置 `AI_CHAT_URL`（完整 Chat Completions 地址）、`AI_MODEL` 和 `AI_API_KEY`，重启 API。服务端需要能够访问该地址，模型需要支持 JSON 对象输出。

打开「智能收件箱」，粘贴并保存工作原文。点击「提取建议」后服务端才会把这段文本发送到配置的模型。引文校验失败可重试。核对并编辑建议后，点击「确认并创建任务」或「拒绝」。日期按原文保留，任务的正式截止时间可在任务详情设置。
