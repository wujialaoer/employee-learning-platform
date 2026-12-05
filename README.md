# 企业员工学习平台

基于 B/S 架构的企业员工学习平台，本科毕业设计项目。当前已完成需求/页面/API/数据库/部署设计、P0 核心业务实现与自动化验收，P0 全面复查问题已修复，P1-01～P1-07 已全部实现并进入候选验收。认证态浏览器、Edge、读屏和缩放验收仍未完成，未提交、未打标签或冻结。

## 项目信息

| 项目 | 内容 |
|---|---|
| 前端 | Vue 3 + TypeScript + Vite + Vue Router + Pinia + Element Plus + Axios |
| 后端 | FastAPI + SQLAlchemy + Pydantic + Alembic + Uvicorn |
| Python | 3.14，使用 uv 管理版本与依赖（`pyproject.toml` + `uv.lock`） |
| 前端运行时 | Node.js 26 LTS，使用 npm 与 `package-lock.json` |
| 数据库 | MariaDB 13.0.2 + InnoDB + `utf8mb4_0900_ai_ci` |
| 对象存储 | Silo（MinIO 兼容分支，`docker.io/pgsty/silo`）私有 Bucket，浏览器签名 POST 直传，视频经 API Range 流 |
| 部署 | Nginx + Podman Compose |
| 基础镜像 | `python:3.14-slim-bookworm`、`node:26-alpine`、`nginx:stable-alpine-slim`、`astral/uv:0.13.10`、`mariadb:13.0.2`、`pgsty/silo:RELEASE.2026-11-12T00-00-00Z`、`pgsty/mc:RELEASE.2026-11-12T00-00-00Z` |
| 认证 | 服务端 Session + 全链路 CSRF，不使用 JWT 作为业务认证 |
| 业务基线 | 26 张业务表、248 个字段、52 个命名触发器、6 个视图；Alembic head `0007_open_comment_replies`；`alembic_version` 为迁移元数据表，不计入业务数量 |

## 当前实现范围

已实现：

- FastAPI 应用入口、统一成功/错误包络、`requestId` 中间件、结构化日志、CORS/TrustedHost 配置。
- `/api/v1/health` 健康检查，分别检查 MariaDB 与 MinIO，失败返回 `503 SERVICE_UNAVAILABLE`。
- SQLAlchemy 数据库会话、MinIO boto3 客户端、可运行 Worker 入口。
- Alembic 首个基线：直接执行 `preparation/database/` 中的 canonical SQL，避免维护两套结构。
- pytest、Ruff、mypy 与后端单元/接口/迁移解析测试。
- Vue 3 基础布局、路由守卫、Pinia 内存会话、Axios 统一客户端、Element Plus 基础页面。
- Vitest 前端路由、API 客户端与业务组件测试、类型检查与生产构建。

已实现：P0 认证、课程与媒体管理、Worker 学习辅助、审核、学习会话与进度、十分制一次性独立评分、无限评论/所有登录用户多条回复、空草稿删除、评论处置、核心统计和容器化部署；P1 实时 AI、测验、用户管理和单学员明细前后端已全部实现并接入共享路由。当前候选已通过后端 534 项（2 项跳过）与 2 项真实服务集成测试、前端 32 文件 366 项回归，Ruff/mypy/type-check/build 全绿；接口矩阵 85 例覆盖全部 81 个唯一操作（84 通过、1 跳过），真实五角色业务闭环 14/14（外部 AI 实时问答未配置，沿用 11-30 的真实调用结论），28/28 路由矩阵；仍受人工浏览器、Edge、读屏和缩放验收约束。CR-15 全局审查结论与遗留项见 `docs/evidence/cr15-global-review-20261202.md`，第二轮严格审查与修复见 `docs/evidence/strict-audit-20261205.md`。

## 目录结构

```text
employee-learning-platform/
├── AGENTS.md
├── README.md
├── Dockerfile                  # 多 target 统一构建：web/api/worker/database/storage-init
├── podman-compose.yml          # 唯一编排入口（开发/演示/生产由 .env 切换）
├── .env.example                # 复制为根目录 .env 后填写，不提交
├── docs/
│   ├── TASKS.md
│   └── PROGRESS.md
├── elp-api/
│   ├── .python-version
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/
│   │       ├── 0001_baseline.py
│   │       ├── 0002_curriculum_freeze.py
│   │       ├── 0003_media_job_terminal_slots.py
│   │       ├── 0004_course_readiness_scope.py
│   │       ├── 0005_split_ratings_comments.py
│   │       ├── 0006_rating_ten_and_self_reply.py
│   │       ├── 0007_open_comment_replies.py
│   │       └── __init__.py
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── worker.py
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   └── v1/
│   │   │       ├── __init__.py
│   │   │       ├── health.py
│   │   │       └── router.py
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── config.py
│   │   │   ├── dependencies.py
│   │   │   ├── logging.py
│   │   │   └── responses.py
│   │   ├── db/
│   │   │   ├── __init__.py
│   │   │   ├── base.py
│   │   │   ├── session.py
│   │   │   └── sql_baseline.py
│   │   ├── models/
│   │   │   └── __init__.py
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   └── common.py
│   │   └── services/
│   │       └── __init__.py
│   ├── tests/
│   │   ├── __init__.py
│   │   ├── conftest.py
│   │   ├── test_baseline_sql.py
│   │   ├── test_config.py
│   │   ├── test_envelope.py
│   │   ├── test_health.py
│   │   └── test_worker.py
│   └── .venv/                 # uv 生成，忽略
├── elp-web/
│   ├── .env.example
│   ├── env.d.ts
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── tsconfig.json
│   ├── tsconfig.app.json
│   ├── tsconfig.node.json
│   ├── vite.config.ts
│   ├── src/
│   │   ├── App.vue
│   │   ├── main.ts
│   │   ├── api/
│   │   │   ├── client.ts
│   │   │   ├── health.ts
│   │   │   └── types.ts
│   │   ├── pages/
│   │   │   ├── ChangePasswordView.vue
│   │   │   ├── DashboardView.vue
│   │   │   ├── ForbiddenView.vue
│   │   │   ├── LoginView.vue
│   │   │   ├── NotFoundView.vue
│   │   │   └── ScaffoldView.vue
│   │   ├── router/
│   │   │   └── index.ts
│   │   ├── stores/
│   │   │   └── user.ts
│   │   └── styles/
│   │       └── main.css
│   ├── tests/
│   │   └── unit/
│   │       ├── client.spec.ts
│   │       └── router.spec.ts
│   ├── node_modules/          # npm 生成，忽略
│   └── dist/                  # 构建产物，忽略
├── preparation/
│   ├── database/
│   ├── deploy/                  # nginx/mariadb/minio/backup 配置与脚本，构建期 COPY 进镜像
│   └── 参考文献/
└── LICENSE
```

## 后端开发

要求 Python 3.14 与 uv；依赖默认使用阿里云 PyPI 镜像（`http://mirrors.aliyun.com/pypi/simple/`）。

```bash
cd elp-api
uv sync --frozen
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

本地直跑时，在 `elp-api/.env` 配置 `DATABASE_URL`、MinIO 等变量（可从根目录 `.env.example` 复制，不要提交），或直接导出环境变量；未配置依赖时应用仍可启动，但健康检查会返回 `DOWN`。

本地语音转写（Apple Silicon）：

```bash
cd elp-api
uv sync --extra local-asr
ASR_ENABLED=true ASR_PROVIDER=local ASR_LANGUAGE=zh \
  ASR_LOCAL_MODEL_DIR=/path/to/local/model \
  uv run --extra local-asr python -m app.worker
```

需先配置可用的 `DATABASE_URL` 与 MinIO，并另行启动 API。Worker 在视频 `READY` 后异步执行 FFmpeg 16kHz 单声道 WAV 提取、ModelScope/MLX Whisper 识别和 `derived/` 文本写入。`ASR_LOCAL_MODEL_DIR` 为空时自动下载缓存模型，`ASR_LANGUAGE=auto` 自动识别语言。`local-asr` 是可选扩展，API/Worker 镜像默认不安装 MLX/ModelScope，避免拖入 PyTorch/CUDA；Linux/GPU 环境若需本地推理，建议后续接入 `faster-whisper` 或 `whisper.cpp`，当前本地 provider 仅支持 Apple Silicon。

使用 Podman 一键栈时，Linux 容器不能运行 MLX；本机验收采用宿主原生 Worker 连接同一套 MariaDB/MinIO，容器 Worker 保持停止。部署到 Linux 时应改用远程 ASR 或后续接入 `faster-whisper`/`whisper.cpp`，不要同时启动两个 Worker 消费同一队列。

健康检查：

```bash
curl http://127.0.0.1:8000/api/v1/health
```

质量检查：

```bash
uv run ruff check .
uv run mypy app
# pytest 不连开发库：先起一次性隔离 MariaDB（127.0.0.1:13306），再用统一入口跑三段测试
bash preparation/scripts/test/backend_tests.sh                  # 主集 + 用户管理 + 分类专项
bash preparation/scripts/test/backend_tests.sh --integration   # 追加真实服务集成（还需 127.0.0.1:13307 与 19000）
```

pytest 固定访问隔离实例 `127.0.0.1:13306`，主集与分类专项分别使用 `elp_w3b_test`、`elp_w3a_test` 两个库且会清空其中的表，所以不能指向开发库；脚本会拒绝 3306 端口并自动补建两个测试库。依赖容器的一次性启动命令见脚本头部注释与 AGENTS §8。

数据库迁移前先准备独立 MariaDB 13.0.2 测试库，并设置 `DATABASE_URL`（不要指向开发库）：

```bash
DATABASE_URL='mariadb+pymysql://root@127.0.0.1:13306/elp_migrate_test?charset=utf8mb4' \
  uv run alembic upgrade head
```

首个迁移会执行 `preparation/database/schema/`、视图与参考数据 SQL；`alembic_version` 只记录迁移版本，业务表/字段断言会显式排除它。迁移不提供降级：0001～0007 的 `downgrade` 均为 `NotImplementedError`。MariaDB 开启 binlog 时通过 `log_bin_trust_function_creators=1` 允许应用 schema owner 创建触发器，不授予应用账号 `SUPER` 权限。

## 前端开发

要求 Node.js 26 LTS；依赖默认使用阿里云 npm 镜像（`http://registry.npmmirror.com`，见 `elp-web/.npmrc`）。

```bash
cd elp-web
cp .env.example .env
npm ci
npm run dev
```

默认访问 `http://localhost:5173`，API 默认请求同源 `/api/v1`；本地直连 API 时可在 `.env` 设置 `VITE_API_BASE_URL`。

质量检查与构建：

```bash
npm run type-check
npm test
npm run build
```

构建产物输出到 `elp-web/dist/`。

## 容器运行

部署入口在仓库根目录：`Dockerfile`（多 target 统一构建 web/api/worker/database/storage-init）与 `podman-compose.yml`（唯一编排文件，已取消 prod overlay）。nginx 配置、MariaDB `my.cnf` 与对象存储初始化脚本都在构建期 COPY 进镜像，容器运行只绑定两个宿主数据目录，因此不会再因为 macOS Podman Machine 未共享仓库路径而报 `statfs ... no such file or directory`。

```bash
cp .env.example .env
# 编辑根目录 .env，替换全部 ChangeMe 值；不要提交真实密钥
podman-compose config
podman-compose up -d --build
podman-compose ps
```

默认地址：

- Web：`http://localhost:8080`
- API 健康检查：`http://localhost:8080/api/v1/health`
- 对象存储 API（Silo）：`http://localhost:9000`
- 对象存储控制台（Silo WebUI）：`http://localhost:9001`
- MariaDB：`127.0.0.1:3306`（开发期发布到宿主回环，供原生 Worker 与脚本直连；后端 pytest 使用独立的 `127.0.0.1:13306` 测试实例，不连该端口。`MARIADB_HOST_BIND`/`MARIADB_HOST_PORT` 可调，生产部署删除该发布或保持回环，不得暴露公网）

容器内 API 默认只在 compose 网络内可达（`expose: 8000`），宿主访问统一走 web 的 `/api` 反代；需要宿主直连容器 API 时按 `podman-compose.yml` 中注释开启 `127.0.0.1:8000`。compose 中每个使用本地镜像的服务都带 `build` 块：缺失时 podman 会把 `elp-api:local` 这类非限定名称当作远程镜像名走注册表拉取并报错，因此 `migrate` 复用 api 构建产物时也需重复声明 `build`（`target: api`）。

生产不再叠加 overlay 文件：在 `.env` 中设置 `APP_ENV=production`、`DEBUG=false`、`SESSION_COOKIE_SECURE=true`、独立的 `AUTH_SECRET`、`TRUSTED_HOSTS`（真实域名加 `127.0.0.1`，后者供容器内健康探针使用）、`CORS_ALLOWED_ORIGINS`、`MINIO_PUBLIC_ENDPOINT`（HTTPS）和需要时的 `FORWARDED_ALLOW_IPS`，API 启动会校验这些口径并拒绝不合规配置（缺少 `AUTH_SECRET`、只保留开发默认的 `TRUSTED_HOSTS` 或任一公开端点不是 HTTPS 都会拒绝启动）。启用 HTTPS 用 `NGINX_CONF=nginx-tls.conf podman-compose build web` 重建 web 镜像，并把证书目录挂到 `/etc/nginx/tls`（`tls-guard.sh` 只在监听 443 的配置上强制检查占位域名）。

MariaDB、对象存储控制台和 Worker 不直接暴露公网。MinIO 开源镜像已停更，对象存储改用 Silo（固定发布标签 `docker.io/pgsty/silo:RELEASE.2026-11-12T00-00-00Z`，不使用 `latest`），初始化客户端使用同版本的 `docker.io/pgsty/mc:RELEASE.2026-11-12T00-00-00Z`；升级对象存储时同步修改 `.env` 的 `SILO_IMAGE`/`SILO_MC_IMAGE`、`podman-compose.yml` 默认值与 Dockerfile 的 `MC_IMAGE`，因为换版会直接影响磁盘格式与 S3 行为。服务名与 `MINIO_*` 变量名保持不变，因为 Silo 沿用同一批环境变量、`/minio/health/live` 健康检查路径和 MinIO 磁盘格式，可直接读取既有 `/Users/woo/container/minio/data`。数据库镜像由 `docker.io/library/mariadb:13.0.2` 派生（本机已无 `mariadb:latest` 标签），数据目录仍为 `/Users/woo/container/mariadb`。同一目录不得同时被两个实例写入；`podman-compose down` 会保留两个宿主目录，`down -v` 只删除 Worker 临时命名卷，不会删除它们，仅在确认后使用。

## 范围与文档

- P0：十周核心闭环与学习辅助（元数据、自动封面、转音频、ASR、摘要、预置问答），W1～W15 已实现并完成自动化与真实服务验收；当前继续执行 UI 一致性、十轮代码审查和最终人工浏览器补证。
- P1：P0 验收后四周增强（实时 AI 问答、选做测验、用户与账号管理、统计明细）。
- P2：不纳入当前开发范围。
- 业务硬契约与工程规范见 [AGENTS.md](AGENTS.md)。
- 任务范围与验收见 [docs/TASKS.md](docs/TASKS.md)。
- 状态、证据、风险与决策见 [docs/PROGRESS.md](docs/PROGRESS.md)。

## 许可

[PolyForm Noncommercial 1.0.0](LICENSE)，仅限非商业用途。
