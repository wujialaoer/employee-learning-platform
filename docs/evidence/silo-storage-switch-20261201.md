# 对象存储与基础镜像切换证据（2026-12-01）

## 1. 背景与决策

MinIO 官方开源镜像已停止更新且本机镜像仓库中已不存在，按 D-063 将对象存储服务切换为 Silo（PGSTY 维护的 MinIO 兼容分支，AGPLv3），初始化客户端切换为 Silo 的 mc；同时按本机 `podman images` 清单同步其余基础镜像。业务契约（S3 接口、签名 POST 直传、Range 流、私有 Bucket、前缀策略、生命周期、版本化）保持不变。

本机可用镜像清单（切换依据）：

```text
docker.io/library/node                 26-alpine
docker.io/astral/uv                    latest            # 与 0.13.10 同一构建（431f11f2c581）
docker.io/library/python               3.14-slim-bookworm
docker.io/library/nginx                stable-alpine-slim # nginx 1.30.8
docker.io/library/mariadb              13.0.2
docker.io/pgsty/silo                   latest             # RELEASE.2026-11-12T00-00-00Z
docker.io/pgsty/mc                     latest             # RELEASE.2026-11-12T00-00-00Z
```

## 2. 变更清单

| 文件 | 变更 |
|---|---|
| `preparation/podman-compose.yml` | `minio` 服务镜像改为 `docker.io/pgsty/silo:latest`（变量 `SILO_IMAGE`）；`minio-init` 改为 `docker.io/pgsty/mc:latest`（变量 `SILO_MC_IMAGE`）；开发库镜像默认 `mariadb:13.0.2` |
| `preparation/podman-compose.prod.yml` | 生产 overlay 同步 Silo 与 mc 镜像 |
| `preparation/.env.example` | `MINIO_IMAGE`/`MINIO_MC_IMAGE` 替换为 `SILO_IMAGE`/`SILO_MC_IMAGE`，`MARIADB_IMAGE=mariadb:13.0.2` |
| `preparation/deploy/api/Dockerfile`、`preparation/deploy/worker/Dockerfile` | uv 来源由 `ghcr.io/astral-sh/uv:0.13.10` 改为 `docker.io/astral/uv:0.13.10`（本机不可达 ghcr.io） |
| `preparation/deploy/web/Dockerfile` | 运行阶段由 `nginx:1.28-alpine` 改为 `docker.io/library/nginx:stable-alpine-slim` |
| `README.md`、`AGENTS.md`、API 接口设计、数据库设计、Word V2.8 | 同步对象存储与服务镜像口径 |

服务名保持 `minio`/`minio-init`，`MINIO_*` 环境变量名保持不变：Silo 直接读取同一批变量、`/minio/health/live` 健康检查路径与 MinIO 磁盘格式，`elp-api` 的 boto3 配置与备份/恢复脚本无需改动。

## 3. Silo 兼容性验证（独立一次性容器，宿主数据目录的克隆副本）

以 `cp -c` 克隆 `/Users/woo/container/minio/data` 后挂载给 Silo，全程未写入正式目录：

| 检查项 | 命令/方式 | 结果 |
|---|---|---|
| 版本与许可 | `podman run --rm --entrypoint silo docker.io/pgsty/silo:latest --version` | `RELEASE.2026-11-12T00-00-00Z (go1.27.4)`，AGPLv3，Copyright MinIO + PGSTY 修改 |
| 读取原 MinIO 数据目录 | `mc ls` 指向克隆目录 | 原 `elp-media`、`elp-e2e-media` 两桶及 `raw/`、`covers/` 对象完整列出 |
| 健康检查路径 | `curl -o /dev/null -w %{http_code}` | `/minio/health/live`、`/minio/health/cluster`、`/minio/health/ready` 均 200；`/silo/health/live` 403（不存在该路径） |
| 响应头 | `curl -I` | `Server: Silo` |
| 控制台 | `--console-address ":9001"` | 9001 返回 200；不加该参数时控制台绑定随机高位端口，故 compose 保留该参数 |
| 初始化脚本兼容性 | `pgsty/mc` 直接执行现有 `preparation/deploy/minio/init.sh` | 建桶、`anonymous set none`、`version enable`、`admin user add/enable`、`policy create/attach`、`ilm rule import` 全部成功，脚本零修改 |
| 签名 POST 直传 | boto3 `generate_presigned_post` + `FormData` POST | `204`，对象 `Content-Type=video/mp4` |
| 大小限制 | `content-length-range 1..1000` 上传 5000B | `400 EntityTooLarge` |
| Range 读取 | `get_object(Range="bytes=1000-1999")` | `206`，返回 1000 字节，`Content-Range` 正确 |
| 前缀策略 | 应用用户写 `outside/` | `AccessDenied` |
| CORS 预检 | `MINIO_API_CORS_ALLOW_ORIGIN` + `OPTIONS` | `204`，回显 `Access-Control-Allow-Origin/Methods/Headers` |
| 默认 CMD 陷阱 | `podman run docker.io/pgsty/silo:latest`（无参数） | 仅打印帮助并退出；必须显式 `server /data`，Compose 的 `command:` 已保证 |

## 4. 候选栈真实验证

隔离目录 `/Users/woo/container/.silo-check`（独立 Compose 副本 + 独立 MariaDB/Silo 数据目录，端口 18080/19000/19001，不与宿主正式实例双写；因本机 Podman Machine 无法 bind 项目路径，配置文件以副本方式挂载）：

```text
podman-compose build        # web/api/worker 三镜像全新构建成功
podman-compose up -d        # 7 容器：mariadb/minio/minio-init/migrate/api/worker/web
elp-silo-check_mariadb_1    Up (healthy)
elp-silo-check_minio_1      Up (healthy)          # Silo RELEASE.2026-11-12T00-00-00Z
elp-silo-check_minio-init_1 Exited (0)             # pgsty/mc 执行 init.sh 成功
elp-silo-check_migrate_1    Exited (0)             # 0001→0007_open_comment_replies
elp-silo-check_api_1        Up (healthy)
elp-silo-check_worker_1     Up                     # worker_started、object_cleanup_completed
elp-silo-check_web_1        Up (healthy)           # nginx:stable-alpine-slim + busybox wget 探针
```

在 API 容器内用 Compose 注入的真实配置复测存储链路：

```text
bucket: elp-media | public_url_signed_ok: True     # 基于 MINIO_PUBLIC_ENDPOINT 签发
post_status: 204
head_bytes: 262144 video/mp4
range_len: 4096 bytes 0-4095/262144
policy_prefix_denied: AccessDenied
```

平台健康检查：

```json
{"code":"OK","message":"success","data":{"status":"UP","database":"UP","objectStorage":"UP"}}
```

## 5. 部署入口重构（D-064，同日晚些时候）

变更：`Dockerfile` 与 `podman-compose.yml` 移到仓库根目录；单文件多 target 取代三份服务 Dockerfile；删除 `podman-compose.prod.yml`；`my.cnf`、`nginx.conf`、`init.sh`、`tls-guard.sh` 改为构建期 COPY；`.env.example` 移到根目录并同步键名；备份/恢复/改密脚本的 `compose_dir` 改为仓库根并显式传 `-f`。

复现并消除原报错：

```text
原报错（podman-compose up -d --build）：
Error: statfs <repo>/preparation/deploy/mariadb/my.cnf: no such file or directory
Error: statfs <repo>/preparation/deploy/minio/init.sh: no such file or directory
→ 本机 libkrun Podman Machine 未共享仓库路径，文件与目录 bind 均不可用（已分别实测），
  而构建上下文可正常读取（podman build 成功 COPY 仓库文件）。
重构后：grep -icE "statfs|Error:" 部署日志 = 0
```

根目录全新构建与拉起结果：

```text
localhost/elp-api:local  elp-web:local  elp-worker:local  elp-db:local  elp-init:local
enterprise-learning-platform_mariadb_1   Up (healthy)   ← elp-db:local
enterprise-learning-platform_minio_1     Up (healthy)   ← docker.io/pgsty/silo:latest
enterprise-learning-platform_minio-init_1 Exited (0)    ← elp-init:local
enterprise-learning-platform_migrate_1   Exited (0)     → 0006 → 0007_open_comment_replies
enterprise-learning-platform_api_1       Up (healthy)
enterprise-learning-platform_worker_1    Up
enterprise-learning-platform_web_1       Up (healthy)

GET /api/v1/health → {"status":"UP","database":"UP","objectStorage":"UP"}
GET / 200, GET /healthz 200
web 日志：[tls-guard] HTTP-only nginx config; TLS placeholder check skipped.
数据库变量：log_bin_trust_function_creators=1, slow_query_log=1, sync_binlog=1,
           binlog_expire_logs_seconds=604800, collation_server=utf8mb4_0900_ai_ci
           （证明镜像内 /etc/mysql/mariadb.conf.d/elp.cnf 生效）
```

验证使用独立数据目录 `/Users/woo/container/.deploy-check/{mariadb,minio}`，结束后已删除；正式目录 `/Users/woo/container/{mariadb,minio/data}` 未被写入。

## 6. 残留事项

- Silo 与 mc 目前只有 `latest` 标签可用，本机无法枚举 registry 标签以确认不可变标签；已实测构建版本为 `RELEASE.2026-11-12T00-00-00Z`。确认可用的固定标签后，应同时替换 `podman-compose.yml` 的 `SILO_IMAGE`/`SILO_MC_IMAGE`、根目录 `Dockerfile` 的 `ARG` 默认值与 `.env.example`。
- 本轮验证的候选栈与克隆数据目录在证据归档后已清理；正式数据目录未被任何验证容器写入。
- 真实视频「上传初始化 → 直传 → Worker 处理 READY → API Range 播放」业务闭环尚未在本候选栈重跑（存储层分步断言已全部通过），可在 CR-14 最终回归（任务 E2E-01/#66）中一并覆盖。

## 7. 代码审查（部署重构轮，2026-12-02）

审查范围：`8385d4c`、`e2f57ba` 两个提交的全部差异，以及 `Dockerfile`、`podman-compose.yml`、`preparation/deploy/**` 与相关文档。

| # | 级别 | 发现 | 处置 |
|---|---|---|---|
| 1 | Medium | `x-api-build` YAML 锚点只被 `api` 一处引用，属多余抽象，且 `migrate` 未引用它、易被误读为两处共用构建 | 已内联到 `api.build` 并删除锚点，注释改为说明 migrate 复用镜像而非 build |
| 2 | Low | `PYTHON_IMAGE`/`NODE_IMAGE`/`NGINX_IMAGE`/`UV_IMAGE`/`WEB_HEALTHCHECK_URL` 在 compose 中可覆盖，但 `.env.example` 未列出，运维侧不可发现 | 已补齐并加注释（含 HTTPS 时 `WEB_HEALTHCHECK_URL` 改 https 的说明） |
| 3 | Low | compose 头部 HTTPS 说明只提证书挂载，漏了 443 端口映射，照做会得到“配置了 TLS 但外部不可达” | 已补“在 web.ports 追加 443 映射，生产把 NGINX_HTTP_PORT 设为 80” |
| 4 | Low | 证据文档残留 “prod overlay / `podman-compose.prod.yml`” 表述，该文件本轮已删除 | 已改为指向根目录 compose 与 Dockerfile ARG |
| 5 | Info | `my.cnf`/`nginx.conf`/`init.sh` 改为构建期注入后，改配置不改镜像会静默沿用旧内容 | 属预期权衡（消除 statfs 失败）；已在 README 与 compose 注释写明需 `--build` |
| 6 | Info | 干净机器上不带 `--build` 的 `up -d` 会因缺 `elp-db:local`/`elp-init:local` 失败（此前可直接用官方镜像名） | README 与 AGENTS 命令均为 `up -d --build`，保持现状 |
| 7 | Security | 检查提交内容是否带入凭据；检查端口暴露面 | `.env` 未被跟踪；Dockerfile/compose 只引用变量名；`minio` API/控制台仍绑 `127.0.0.1`；`/backups/` 改为仓库根后已确认被忽略 |
| 8 | Risk(待用户) | `.gitignore` 中 `preparation/database/demo/*` 等原有忽略规则处于被注释状态（非本轮改动，本轮仅追加根目录规则） | 未替用户改回；建议恢复，以免把生成型 demo 数据或本地种子脚本提交 |

已核实为正常、无需修改的行为：`minio-init` 与 `migrate` 作为一次性任务容器 `Exited (0)`；api/worker 入口用 `alembic heads|current` 探测迁移就绪，因此日志中会出现额外的 alembic INFO 行；`Waiting for MariaDB: OperationalError` 是等待重试日志。

验证：`podman-compose config` 通过且五个 target 解析正确；四个 shell 脚本 `sh -n` 通过；`git diff --check` 无空白错误；`preparation/` 与代码、测试目录中已无对被删文件的引用。

