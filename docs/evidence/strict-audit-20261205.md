# 严格审查与修复证据（CR-16，2026-12-05）

- 审查基线：分支 `feature/ui-layout-polish`，HEAD `bbafd82`（修复前）。
- 审查方式：按 `docs/review-prompts/strict-audit-pack.md` 的顺序 1 → 6 → 3 → 4 → 5 → 2 → 7 → 8 → 9 → 10 → 11 执行，只读。子代理通道全程不可用（模型繁忙），因此是**单人审查**，没有第二份独立意见可做仲裁。
- 隔离手段：一次性容器 `elp-sa-mariadb`（MariaDB 13.0.2，127.0.0.1:13306/13307）、`elp-sa-silo`（127.0.0.1:19000）、`elp-sa-db6`（无端口）；未触碰开发栈 `enterprise-learning-platform_*` 与 `/Users/woo/container/*`。审查阶段结束时 `git status`、HEAD、index 哈希、工作区 diff 哈希四项与开始时一致。
- 审查结论：无 Blocker；2 项 High、4 项 Medium、若干 Low；产品代码中未发现越权、泄露或进度/统计可被客户端污染的路径。

## 1. 实测数字（修复前）

| 项目 | 声明值 | 实测值 | 命令 |
|---|---|---|---|
| 后端 pytest（文档命令） | `uv run pytest` → 532/2 | 215 passed / 2 skipped / **317 errors** | `uv run --frozen pytest -q`（默认连 127.0.0.1:13306，且要求预建 `elp_w3a_test`/`elp_w3b_test`） |
| 后端 pytest（隔离库分段） | 532/2 | 506/2 + 26 = **532 passed / 2 skipped** | 主集 `DATABASE_URL=…/elp_w3b_test --ignore=tests/test_categories_backend.py`；分类 `tests/test_categories_backend.py` |
| 真实服务集成 | PROGRESS 记录 2 passed | **2 failed** | `P0_INTEGRATION=1 uv run pytest tests/integration` |
| ruff / mypy | 通过 | 通过 / 140 source files | `ruff check .`、`mypy app` |
| 前端 | 32 文件 366 | 32 文件 / 366；type-check、build 通过 | `npm test` 等 |
| 数据库基线 | 26/248/52/6 | 26 / 248 / 52 / 6（朴素口径 32/318） | `information_schema`，限定 `BASE TABLE` 且排除 `alembic_version` |
| OpenAPI | 66 路径 / 81 操作 | 66 / 81 | `app.openapi()` |
| 前端注册路由 | 28/28 | 28 条（core 7 + 模块 21） | `elp-web/src/router/**` |
| install.sql ×2 / 01 / 02 / 03 | 通过 | 均 exit 0；删一个触发器后 03 exit 1 | 空容器 `elp-sa-db6` |
| Alembic | head 0007 | 全新升级与 5 个历史快照升级后结构均与 install.sql 一致 | `alembic stamp <head>` → `upgrade head` + 8 维结构对比 |

## 2. 发现与处置

| ID | 级别 | 发现 | 处置 |
|---|---|---|---|
| H1 | High | `0005` 用 canonical 当前建表语句建 `course_ratings`（CHECK 已是 1～10），`0006` 据此判断旧量纲并跳过放大；带数据的旧库升级后旧评分原值落入 1～10 量表（实测 3,4,4,5 未变成 6,8,8,10） | 已修 |
| H2 | High | 真实服务集成夹具 `login_actor` 复用一次性预登录 Token 做密码回退重试，D-065 之后在全新库必然 403；另有一处仍按 CR-15 之前的口径断言“新孤儿对象立即被清理” | 已修 |
| M1 | Medium | README / AGENTS §8 的测试命令无法复现声明数字；§8 注释“默认连 3306”与代码不符；alembic 示例指向开发库 | 已修 |
| M2 | Medium | 生产不强制显式 `TRUSTED_HOSTS`（只拒绝 `*`），与 compose 注释“不合规直接拒绝启动”不符 | 已修 |
| M3 | Medium | Silo / mc 镜像使用 `latest`，上游发版会静默改变对象存储行为 | 已修 |
| M5 | Medium | 生产可回退用 `MINIO_SECRET_KEY` 派生会话、CSRF、封面签名密钥 | 已修（契约收紧，见 D-068） |
| L1 | Low | Alembic 路径的触发器执行顺序与 install.sql 不同 | 记录（无触发器修改 `NEW`，三种顺序下 `02_constraints.sql` 均通过） |
| L2 | Low | 0001～0007 的 `downgrade` 全部 `NotImplementedError` | 记录（README 与数据库文档已写明） |
| L3 | Low | 过时数字与注释：PROGRESS 现状表、`.env.example` 三处 “the override refuses to start”、Word 测试文件数等 | 已修 |
| L4 | Low | `tests/test_quizzes.py` 用宿主本地日期构造 `dateFrom` | 已修 |
| L5 | Low | OpenAPI 未声明会话 Cookie 安全方案 | 记录（当前 FastAPI 无原生参数，需后处理合并，暂不引入） |
| L7 | Low | `course_access.py:350` 用全局 `get_settings()` 签名封面令牌，其余用 `app.state.settings` | 记录（生产两者同源） |
| ~~M4~~ | — | ~~Worker 异常兜底与租约恢复无测试~~ | **撤回**：`tests/test_media_queue.py` 已有 `test_expired_lease_is_recovered`、并发租约恢复与 `test_run_job_isolates_processor_crash`；原结论来自被截断的 grep 输出 |
| ~~L6~~ | — | ~~上传完成后 DB 更新失败会留下终态键孤儿对象~~ | **撤回**：`cleanup_orphan_objects` 按日回收超过上传保留期的未登记 `raw/` 对象，属设计内行为 |

## 3. 修复内容

1. **H1** `elp-api/alembic/versions/0005_split_ratings_comments.py`：回填语句收进 `LEGACY_BACKFILL_STATEMENTS`，评分拷贝改为 `rating * 2`；新增 `tests/test_rating_scale_migration.py`（会话级临时表执行迁移内同一组语句）；数据库设计文档同步。
2. **H2** `tests/integration/conftest.py`：每次登录尝试重新 `GET /auth/csrf`；`tests/integration/test_p0_recovery.py`：对真实对象存储验证“保留期内不删、超过保留期回收”两侧。
3. **M1** 新增 `preparation/scripts/test/backend_tests.sh`（拒绝 3306、自动补建测试库、`--integration` 追加集成）；README 与 AGENTS §8 改为该入口并补一次性依赖容器命令与两条完成标准。
4. **M2/M5** `elp-api/app/core/config.py`：生产拒绝 `DEBUG=true`、要求显式 `AUTH_SECRET`、`TRUSTED_HOSTS` 不得只含开发默认值（保留回环地址供容器内健康探针）；`tests/test_config.py` 改为“其余项合规、只测一项”的写法并新增正反向用例；compose、`.env.example`、AGENTS §6、README 同步。
5. **M3** `podman-compose.yml`、`Dockerfile`、`.env.example`、AGENTS、README、Word：Silo 与 mc 固定到 `RELEASE.2026-11-12T00-00-00Z`（经 `podman manifest inspect` 确认该标签的 arm64 清单摘要与正在运行的镜像一致）。
6. **L3/L4** 修正过时数字与注释；`tests/test_quizzes.py` 改用 `Asia/Shanghai` 日期。
7. Word 技术方案升至 V2.9：修订说明、封面版本、镜像标签、生产配置项、正文“当前状态”段落中的过时数字；仅 `word/document.xml` 一个部件变化，文档技能 postcheck 结果与修改前一致。

## 4. 修复后验证

| 验证 | 结果 |
|---|---|
| `bash preparation/scripts/test/backend_tests.sh --integration` | 主集+用户管理 **508 passed / 2 skipped**；分类 **26 passed**；集成 **2 passed**；合计 **534 passed / 2 skipped** |
| 集成测试连续两轮 | 2 passed / 2 passed |
| `uv run ruff check .` | All checks passed |
| `uv run mypy app` | Success: no issues found in 140 source files |
| 带数据旧库（b64337e canonical + 旧演示种子）`stamp 0003` → `upgrade head` | 评分 3,4,4,5 → **6,8,8,10**，0 条不匹配；评论 6 条（4 根 + 2 回复）与处置记录 3 条迁移正确 |
| 全新库 `alembic upgrade head` | exit 0 → `0007_open_comment_replies`；01、02 通过；dump→恢复后 03 通过 |
| 全新 Alembic / 旧库升级 / 恢复库 vs install.sql（库名与注释规范化后 8 维对比） | tables、columns、indexes、constraints、checks、fks、views、triggers 全部一致（26/52/6） |
| `podman-compose config` | exit 0；解析出的镜像为固定发布标签 |
| Word postcheck（修改前 / 后） | 均为 6/9，通过项与既有的静态目录提示一致，未引入新问题 |
| 前端 | 本轮未改动 `elp-web/`，沿用同日实测 32 文件 / 366 通过、type-check 与 build 通过 |

## 5. 镜像构建与真实栈复验（2026-12-05 续）

| 验证 | 结果 |
|---|---|
| `podman build --target database / storage-init / api / worker / web`（标签 `:cr16-verify`，不覆盖开发栈 `:local`） | 5 个目标全部成功。web 首次构建卡在从 Docker Hub 拉取 `node:26-alpine`（10 分钟无进展），改用 `--pull=never` 基于本地镜像后成功（`npm ci`、`vue-tsc --noEmit`、`vite build` 1922 模块） |
| 镜像对比 | `elp-db`、`elp-init`、`elp-web` 的镜像 ID 与开发栈 `:local` 完全相同（全层命中缓存，固定 mc 标签未改变初始化镜像）；`elp-api`、`elp-worker` 为含本轮代码改动的新镜像 |
| 临时栈 | 独立项目 `elp-cr16-e2e`：`--env-file` 指向一次性随机凭据，数据放在命名卷，端口只绑回环（MariaDB 13307、API 18001、对象存储 19000/19001）；解析结果确认未使用仓库根目录的开发 `.env` |
| `migrate` / `minio-init` / 健康 | `migrate` 在真实 api 镜像内 0001→0007 退出 0；`minio-init`（固定标签 mc）完成 bucket、应用用户、策略与生命周期；`/api/v1/health` 返回 UP/UP/UP |
| `business_flow_20261130.py` | **14/14 通过**：环境与基线、私有 Bucket、五账号与强制改密、三类工作台、分类、用户管理、建课上传与 Worker 元数据/封面、学习进度（有效观看 18.0 秒）、评分评论回复与处置、下架与直接重新发布、统计对账、敏感课程、他人课程访问、对象与任务对账；报告 `business-e2e-20261205.md/json` |
| `api_matrix_20261130.py` | **85 个用例，覆盖全部 81 个唯一操作（脚本自带未覆盖即报错），84 通过、1 跳过**（`POST /courses/{courseId}/ai/questions`，未配置外部 AI）；报告 `api-matrix-20261205.md/json` |
| 报告脱敏 | 两份报告经扫描不含临时栈的任何凭据值或令牌形态字符串 |
| 收尾 | `down -v` 清除项目容器、命名卷、匿名卷与网络；verify 镜像删除；开发栈 7 个容器与健康检查未受影响 |

补充说明：

- 闭环脚本首次运行在学习进度步骤失败，原因是临时生成的演示片段只有 8 秒：脚本固定发 10 个事件、每个申报 2 秒，服务端按设计不计首个事件的有效观看，累计 18 秒；片段须约 20 秒才能达到 90% 阈值。已在脚本中写明该前提并改用 20 秒片段，重跑通过。
- 两个 e2e 脚本的报告路径改为可由 `E2E_REPORT_MD` / `E2E_REPORT_JSON` 指定，默认值不变，重跑不再覆盖 11-30 的历史证据。
- 本机已为 `pgsty/silo` 与 `pgsty/mc` 补上 `RELEASE.2026-11-12T00-00-00Z` 本地标签（与 `latest` 同一镜像 ID），避免固定标签后 `podman-compose up` 触发慢速拉取。

## 6. 未覆盖与遗留

- 浏览器人工验收（键盘全路径、焦点陷阱、1280～1440、200% 缩放、Edge、读屏）仍未完成。
- 外部 AI 实时问答未配置，本轮接口矩阵与业务闭环均未执行该步骤，沿用 11-30 的真实调用结论。
- SQLAlchemy models 与 canonical SQL 的逐列语义 diff 未执行。
- 依赖弃用提示：Starlette `TestClient` 与 `httpx` 的组合已被标记弃用（建议 `httpx2`），目前仅是警告，登记为 R-19。
- 若在 web 容器之前再加一层反向代理，`X-Real-IP` 会退化为代理地址，登录 IP 限流被合并，登记为 R-20。
- 本机从 Docker Hub 拉取基础镜像可能长时间无进展，重建 web 镜像需 `--pull=never`（本地已有基础镜像时）。
- 本轮所有改动均未提交。
