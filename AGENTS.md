# AGENTS.md

> 项目级约定，适用于本仓库内所有人工与 AI 辅助开发工作。  
> 工程基线日期：2026-11-27；毕业设计任务基线：2026-12-10（任务书 1210）。任何变更不得绕过本文件中的安全、数据一致性和验收要求。

## 1. 当前项目基线

- 项目：基于 B/S 架构的企业员工学习平台，作为本科毕业设计项目。
- 毕业设计验收基线：`docs/吴振禾毕业论文（设计）任务书1210.doc`。核心验收为 6 项目标：需求分析与系统设计、登录认证与权限控制、课程/章节/视频管理与审核上下架、课程浏览/视频播放/学习进度、课程评价/回复/学习统计、核心功能测试与部署演示及论文答辩。AI 问答、学习辅助（转音频/ASR/摘要/预置问答）、选做测验、用户管理和统计明细为工程扩展，不计入核心验收。
- 当前阶段：UI 参考落地、全站一致性适配、上中下布局改造、十轮代码审查、评分/评论区拆分与 CR-14 交互修复已完成并提交，CR-15 全局审查修复与 strict-audit 修复轮（D-065）完成待复核，第二轮严格审查修复（CR-16 / D-068）完成待复核，CR-10～CR-14 报告待用户复核；部署侧按 D-066 修正 `migrate` 构建块并为开发期发布 `127.0.0.1:3306`。W1～W15 与 P1-01～P1-07 已实现并完成自动化回归、真实服务全链路与独立干净环境部署验收；Alembic head 为 `0007_open_comment_replies`，数据库基线 26/248/52/6 由全新库实测，Nginx 与 Silo 对象存储链路实测通过。后端 534 项（2 项跳过）与 2 项真实服务集成测试、前端 32 文件 366 项回归与 ruff/mypy/type-check/build 静态检查通过，28/28 路由矩阵通过，接口矩阵 85 例覆盖 OpenAPI 实测 66 路径 / 81 唯一操作（84 通过、1 跳过），真实五角色业务闭环 14/14；本地 FFmpeg/MLX Whisper 与 GLM-5.3-Flash 分块摘要、重点时间戳已接入，外部 AI 真实问答与敏感课程阻断已验证；浏览器 Native viewport、Edge/读屏/缩放仍待用户补证；已提交但未打标签或冻结。
- 技术栈：Vue 3 + TypeScript + Vite + Vue Router + Pinia + Element Plus + Axios；FastAPI + SQLAlchemy + Pydantic + Alembic + Uvicorn；MariaDB 13.0.2；Silo 对象存储（MinIO 兼容分支，镜像 `docker.io/pgsty/silo:RELEASE.2026-11-12T00-00-00Z`，客户端 `docker.io/pgsty/mc:RELEASE.2026-11-12T00-00-00Z`，固定发布标签、不使用 `latest`，升级时同步修改 Compose、Dockerfile 与文档）；Nginx；Podman Compose。文中 “MinIO” 与 `MINIO_*` 变量名一律指该 S3 兼容对象存储服务及其接口，Silo 直接复用同名环境变量与磁盘格式。
- 运行目标：API/Worker 使用 Python 3.14，Web 构建使用 Node.js 26 LTS，数据库使用 MariaDB 13.0.2。本机版本不一致时，以容器和锁文件为准。
- 开发与生产统一使用 `mariadb:13.0.2`（本机镜像仓库已无 `mariadb:latest` 标签），可复用宿主数据目录 `/Users/woo/container/mariadb`；对象存储复用宿主目录 `/Users/woo/container/minio/data`，由 Silo 直接读取原 MinIO 磁盘格式；不得让两个实例同时写入同一目录。
- 工程实施沿用 P0 核心闭环、P1 增强、P2 暂缓的划分；毕业设计核心验收以任务书 1210 的 6 项目标为准，P1 与学习辅助等扩展能力不得阻塞核心验收。学校进程为 2026-11-30～2027-04-15，答辩不晚于 2027-04-15。

## 2. 必读文件与职责

开始工作前至少阅读与本任务相关的文件：

| 文件 | 职责 |
|---|---|
| [docs/吴振禾毕业论文（设计）任务书1210.doc](docs/吴振禾毕业论文（设计）任务书1210.doc) | 毕业设计题目、任务目标、成果形式、工作进程和参考书目；是核心验收范围的唯一来源 |
| [docs/TASKS.md](docs/TASKS.md) | 任务范围、依赖、交付物和验收标准；是工作分解的唯一来源 |
| [docs/PROGRESS.md](docs/PROGRESS.md) | 任务状态、证据、风险、阻塞、决策和周期记录；是进度的唯一来源 |
| [preparation/企业员工学习平台_完整技术方案20261126.docx](preparation/企业员工学习平台_完整技术方案20261126.docx) | 总体架构、技术选型、模块边界和验收设计 |
| [preparation/企业员工学习平台_前端页面规划.md](preparation/企业员工学习平台_前端页面规划.md) | 页面、路由、交互、状态和无障碍要求 |
| [preparation/企业员工学习平台_后端API接口设计.md](preparation/企业员工学习平台_后端API接口设计.md) | HTTP 路径、请求响应、权限、错误码和业务契约 |
| [preparation/企业员工学习平台_数据库设计20261126.md](preparation/企业员工学习平台_数据库设计20261126.md) | 数据模型、约束、状态机、统计口径和验证基线 |
| [preparation/database/](preparation/database/) | 可执行 SQL、初始化数据和数据库测试 |
| [Dockerfile](Dockerfile) | 仓库根目录统一构建文件，多 target：`web`、`api`、`worker`、`database`、`storage-init` |
| [podman-compose.yml](podman-compose.yml) | 开发/演示/生产同一份服务拓扑与配置编排入口（已取消 prod overlay 文件） |

领域内以对应专门文档为准：数据库物理结构看数据库文档与 SQL，HTTP 契约看 API 文档，页面行为看前端规划，部署行为看 Compose 与部署脚本。发现冲突时不得静默选择一种口径；先在 `docs/PROGRESS.md` 记录冲突和影响，再与项目负责人确认。

## 3. 范围控制

### 核心验收（任务书 1210）

1. 需求分析与系统设计：明确管理员、讲师、员工三类角色与功能边界，完成核心数据模型和课程状态流转设计。
2. 登录认证与权限控制：登录认证、首次登录强制改密，服务端校验角色、资源归属和资源状态，不依赖前端隐藏按钮。
3. 课程、章节、视频管理与审核上下架：分类管理、课程创建与编辑、章节管理、视频上传、提交审核、审核通过/驳回、下架与重新上架。
4. 课程浏览、视频播放与学习进度：课程中心、课程详情、我的学习、私有视频 Range 播放、按视频记录最后播放位置、按章节/课程汇总进度。
5. 课程评价、回复与学习统计：评分与评论、讲师回复、管理员隐藏与恢复；学习人数、学习次数、完成人数等统计，管理员看全量、讲师仅看本人课程，不输出课程完成百分比。
6. 核心功能测试与交付：核心测试报告、系统部署与演示、论文撰写与答辩准备。

视频元数据与自动封面属于核心发布链路；转音频、ASR、摘要和预置问答属于工程扩展。

### 工程扩展（已实现，不计入核心验收）

实时 AI 问答、学习辅助（转音频/ASR/摘要/预置问答/来源引用）、选做测验、用户与账号管理、统计明细。扩展能力可保留在演示环境，但不得作为核心验收、论文主线或答辩的阻塞项；扩展失败不得影响核心闭环。

### 当前明确不做

公开注册、找回密码、第三方登录、公告、部门、学习任务分配、课程推荐、证书、积分、强制测验、视频转码、直播、HLS、DRM、完整移动端应用、Redis、Kubernetes。

不得在首版页面放置尚未实现的功能入口，不得为了“看起来完整”引入范围外能力。

## 4. 不可变更的业务契约

### 4.1 认证、角色与授权

- 使用服务端 Session，不使用 JWT Bearer Token 作为业务认证方案。
- 登录前公开调用 `GET /auth/csrf`；登录及所有 `POST/PUT/PATCH/DELETE` 必须校验 `X-CSRF-Token`。
- Session Cookie 和预登录绑定 Cookie 仅 HttpOnly；业务 CSRF Token 只保存在前端内存，不写入 URL、localStorage 或日志。
- 登录成功轮换 Session 与 CSRF；退出、改密、重置密码、停用账号和角色变更必须使相关旧会话失效。
- 初始种子账号强制改密。未改密前只允许 `GET /auth/csrf`、个人资料、修改密码、退出登录和必要认证接口。
- 角色权限取并集；管理员角色不自动拥有学员权限。
- 每次请求都必须由服务端校验“角色 + 资源归属 + 资源状态”。前端隐藏菜单和按钮不能替代后端授权。
- 讲师只能管理本人课程；访问其他讲师已发布课程时按普通学员处理。员工只能访问已发布课程。
- 对普通学员不可见的非公开资源返回 `404`，模块无权访问返回 `403`，避免资源枚举。

### 4.2 课程与审核

- 课程状态固定为 `DRAFT/PENDING_REVIEW/PUBLISHED/REJECTED/OFFLINE`。
- `DRAFT/REJECTED` 允许讲师编辑；`PENDING_REVIEW/PUBLISHED` 内容锁定；`OFFLINE` 仅管理员可编辑、重新提交或直接上架。
- 已发布内容不得直接覆盖；修改必须先下架、修改、重新审核。
- 提交审核和审核通过必须在事务内按当前版本重新校验：至少一个启用章节；每个启用章节至少一个启用且 `READY` 的视频；无启用 `UPLOADING/PROCESSING/FAILED` 视频；元数据完整；封面为 `READY/PLACEHOLDER`。
- 课程一旦存在学习记录，章节/视频新增、删除和 `enabled` 变更被禁止，返回 `409 COURSE_HAS_LEARNING_HISTORY`；标题和排序仍按状态权限调整。
- 课程仅允许物理删除无任何业务依赖的 `DRAFT` 空草稿；讲师只能删除本人空草稿，管理员可删除任意空草稿。非草稿返回 `409 INVALID_STATE_TRANSITION`，存在章节、视频、媒体任务、审核、学习、评分、评论或测验依赖返回 `409 COURSE_NOT_EMPTY`；删除前保留不可变操作日志。
- 审核、上下架和重新提交写入不可变审核记录；驳回原因必填。

### 4.3 媒体、上传与 Worker

- MinIO Bucket 保持私有。浏览器使用后端签发的短期 presigned POST，以 `FormData` 单次直传；不支持 PUT 直传、分片或断点续传。
- 签名必须基于 `MINIO_PUBLIC_ENDPOINT`，不得返回 `minio:9000` 等容器内部地址。
- POST policy 必须限制对象键、`video/mp4`、大小范围和有效期；初始化和 `upload-complete` 均校验配额。
- 对象键由服务端生成；浏览器不保存 MinIO 长期密钥，不向 MinIO 发送平台 Cookie。
- 视频元数据、封面、转音频、ASR、摘要和预置问答均由独立 Worker 异步执行；其中元数据与封面属于核心发布链路，转音频/ASR/摘要/预置问答和实时 AI 问答属于工程扩展，不计入核心验收。API 请求线程不得调用 FFmpeg 或执行长耗时媒体处理。
- `media_jobs` 使用数据库唯一键原子去重；`FAILED/SUCCEEDED/CANCELLED` 是终态，不可复活。重试使用非终态更新或新任务，不改写历史终态。
- 视频 `READY` 后时长、宽度和高度冻结。AI/ASR/封面失败不得把已 `READY` 视频改为 `FAILED`，不得阻断审核、播放或进度保存。
- 视频播放统一经过 API 鉴权后的 Range 流式接口；未授权时不得返回任何视频字节。

### 4.4 学习进度与统计

- 服务端数据库是学习进度和统计的唯一长期事实，前端本地数据只用于临时同步和展示。
- `sequence` 按“用户 + 课程 + 视频”跨会话全局单调递增；创建/恢复会话和查询进度均返回 `nextSequence=last_sequence+1`。
- `eventId` 全局唯一；重复事件返回首次处理结果，不重复累计。`processingResult` 只能为 `APPLIED/STALE`。
- 仅 `sequence=nextSequence` 的新事件可应用；过期序号记为 `STALE`，超前序号返回 `409 SEQUENCE_CONFLICT`。
- 同一用户同一课程只允许一个活动学习会话；新会话替代旧会话，旧会话事件返回 `409 SESSION_SUPERSEDED`。
- 有效观看只计连续正向播放，由服务端结合接收时间、位置差、申报增量和允许倍速计算。重复观看可累计超过视频时长。
- 完成状态只能由后端计算：`min(validWatchedSec, durationSec) / durationSec >= completionThresholdRatio`，默认阈值 `0.90`，可配置。
- 已完成状态不回退；再次播放默认从头开始，可恢复上次位置。
- 学习时间使用服务端时间且单调递增；客户端时间不参与排序、会话过期或完成判断。
- 所有课程/视频学习响应只展示状态、已完成视频数和有效视频总数；禁止输出 `progressPercent`、`completionRate` 或课程完成百分比。
- 预览、审核和讲师本人课程预览不计入学习次数、个人进度或统计。

### 4.5 评分、评论、回复与 AI

- 评分与评论分离：一人一课一条独立评分，评分范围 1～10，提交后不可修改且不包含评价正文；评分统计只聚合评分，不受评论隐藏/恢复影响。
- 任务书 1210 的「隐藏评价仅管理端可见，恢复后重新进入公开列表并计入平均评分」按 D-072 解释为评论处置口径；保持评分与评论分离、评分不受隐藏/恢复影响的实现，论文与答辩按本口径说明差异。
- 评论区独立开放，同一用户可对同一课程发布多条评论，不限制评论条数；评论仍必须通过登录、CSRF、课程访问权和内容长度校验。
- 所有具备课程访问权和评论权限的登录用户都可对每条根评论发布多条回复；回复仅一层，不限制条数。其他讲师访问他人已发布课程时按普通学员处理，可查看公开评论和回复。
- 管理员可隐藏或恢复评论，隐藏评论不进入公开列表和公开回复展示，不物理删除；处置记录只追加。
- 测验为选做，允许重复作答，不设必过分，不影响视频学习状态和核心统计。
- 学员端测验响应不得包含 `correctAnswer`、`correctOptionIds`、`isCorrect`、`answerExplanation`；只返回得分、本人答案和每题得分。
- 课程敏感性固定为 `NORMAL/SENSITIVE`。敏感课程在学习辅助和 AI 三个层面阻断：API 入队前、Worker 执行前、数据库写入约束。
- 敏感课程不调用外部 AI、不生成内容、不写 AI 日志；P0 学习辅助接口返回 `200` 且 `status=DISABLED`，P1 实时问答接口返回 `403 AI_ASSISTANCE_DISABLED`。
- AI 问答限定当前课程并附来源引用；不可用时优先降级，全部不可用统一返回 `503 AI_SERVICE_UNAVAILABLE`，不使用 `502` 表达该业务错误。
- AI 生成内容必须标注“AI 生成内容仅供参考”。

## 5. 工程与数据约定

### 5.1 目录与入口

- `elp-api/`：后端工程，Python 3.14 + uv（`pyproject.toml`/`uv.lock`），入口固定为 `app.main:app`，Worker 入口固定为 `app.worker`。
- `elp-web/`：前端工程，Node.js 26 LTS + npm（`package.json`/`package-lock.json`），构建产物为 `dist/`。
- `preparation/`：设计资料、SQL 和部署运维脚本（`preparation/deploy/` 存 nginx 配置、MariaDB 参数、对象存储初始化与备份脚本，构建时 COPY 进镜像）。
- 仓库根目录：`Dockerfile`（多 target 统一构建）与 `podman-compose.yml`（唯一编排入口，开发/演示/生产靠 `.env` 切换，不再使用 prod overlay）。
- `docs/`：项目任务与进度管理，不进入运行时镜像。

后端按 `api/v1`、`services`、`models`、`schemas`、`core`、`db` 分层，`app/worker.py` 为 Worker 入口；路由层不承载复杂业务，事务和授权在服务层完成。前端按 `api`、`router`、`stores`、`components`、`pages`、`composables` 组织，统一 API 客户端和权限守卫。

### 5.2 命名、类型与时间

- 数据库使用 `snake_case`，API JSON 使用 `camelCase`，由应用层显式映射。
- 数据库主键使用 UUID 字符串，业务关联不使用自增 ID；对外 ID 不暴露自增值。
- 数据库时间为 UTC `DATETIME(6)`；MariaDB 服务器默认时区必须为 `+00:00`，使 `DEFAULT CURRENT_TIMESTAMP(6)` 也写入 UTC；容器 `TZ` 只影响日志。API 输出 ISO 8601；统计和页面日期按 `Asia/Shanghai` 在应用层聚合。
- 对象键由服务端生成，前缀固定为 `raw/`（原始视频）、`derived/`（派生音频、转写、摘要）、`covers/`（封面），必须与 MinIO 应用用户策略允许的前缀一致。
- 可编辑资源使用整数 `version` 乐观锁；幂等写操作以 API 文档 §2.5 清单为准使用 `Idempotency-Key`，作用域为“用户 + 接口路径 + 幂等键”，清单之外不新增必填要求。
- 排序、筛选、状态和权限字段使用白名单；SQL 必须参数化。

### 5.3 数据库与迁移

- MariaDB 13.0.2 + InnoDB + `utf8mb4_0900_ai_ci`；该排序规则在 MariaDB 13 中作为 `NO PAD` 别名提供，JSON 字段使用文本校验，结构比较使用 `JSON_EQUALS()`。
- 当前基线为 26 张业务表、248 个字段、52 个命名触发器、6 个视图；该数量是验证口径，不是可以随意改动的目标。Alembic 的 `alembic_version` 是迁移元数据表，不计入业务表/字段数量，安装与恢复检查必须显式排除。
- `preparation/database/schema/` 是安装与设计基线。运行时迁移使用 Alembic；首个基线直接执行仓库内 canonical SQL 文件并随 API 镜像分发，避免两套结构；之后不得并行维护两套互不相同的结构。
- 任何表、字段、约束、触发器、视图或统计口径变化，必须同步更新 SQL、Alembic、数据库文档、API、前端、测试和部署脚本。
- 审核记录、进度事件、评论处置记录和操作日志只追加，不更新、不删除。

### 5.4 前端约定

- 使用 Vue 3 Composition API 和 TypeScript，避免绕过类型检查。
- Axios 统一处理 `credentials`、CSRF 请求头、错误码、会话过期和站内回跳；回跳地址必须限制为站内路径。
- 不读取 HttpOnly Cookie，不持久化 Session/CSRF Token。学习 `sessionKey` 可放 sessionStorage；待同步事件如使用 IndexedDB，必须按用户隔离并在退出或切换账号时清理。
- 用户内容按纯文本渲染，不使用 `v-html` 直接展示评论、回复、简介或 AI 输出。
- 列表覆盖加载、空数据、失败状态；表单覆盖校验、提交中、成功、失败和重复提交。
- 删除、驳回、下架、隐藏评论等高风险操作必须二次确认。
- 首版重点覆盖 1280～1440 桌面宽度、Chrome/Edge、键盘操作、可见焦点、表单标签、`aria-live` 和播放器可访问名称。

## 6. 安全与运行要求

- 不在代码、文档、日志、截图或提交中记录真实密码、密码哈希、Session ID、CSRF Token、MinIO 密钥或 AI API Key。
- `.env`、证书、备份和真实媒体数据不得提交；示例配置只保留占位值。
- 日志必须脱敏，统一记录 `requestId`、操作人、动作、资源和结果，不返回堆栈、SQL 或内部地址。
- 生产环境启用 HTTPS、`Secure` Cookie、显式 `TRUSTED_HOSTS` 和可信代理；`FORWARDED_ALLOW_IPS` 不得使用 `*`。`TRUSTED_HOSTS` 必须包含真实域名（回环地址仅因容器内健康探针保留），不得只写开发默认值；必须显式配置独立的 `AUTH_SECRET`，不得回退对象存储密钥；`DEBUG` 必须为 false。以上口径由 API 启动校验，不合规拒绝启动。
- CORS 只允许明确前端来源，不使用 `*`。
- 数据库、对象存储控制台（Silo WebUI）和 Worker 不直接暴露公网。
- `podman-compose down` 默认保留数据卷；`down -v`、恢复覆盖、凭据轮换等破坏性或高风险操作必须先确认。
- 不自动提交、推送、强推或修改共享配置；提交与推送必须在用户明确要求时进行。

## 7. 标准工作流程

1. 阅读本文件、相关领域文档和 `docs/TASKS.md`，选定任务 ID。
2. 在 `docs/PROGRESS.md` 将任务标记为 `DOING`，记录当前目标和阻塞。
3. 先实现最小纵向切片，再补测试；不要同时扩张到未授权模块。
4. 按本文件契约实现，并同步更新所有受影响表示层。
5. 执行适用的自动化测试和人工验收，保存命令、结果和证据。
6. 将任务标记为 `DONE`，记录完成日期、验证结果和提交/证据位置。
7. 更新周期记录、风险和下一步；未完成项不得标记完成。

状态定义：

- `TODO`：未开始。
- `DOING`：正在实施。
- `BLOCKED`：存在无法自行解决的阻塞，必须记录原因和所需决策。
- `REVIEW`：实现完成，等待验收或复核。
- `DONE`：验收标准全部满足且有可验证证据。
- `DEFERRED`：经确认移出当前阶段。

## 8. 测试与完成标准

以下命令在对应工程初始化并加入脚本后生效；未初始化前不得把“命令通过”写入进度。

```bash
# 后端：在 elp-api/ 执行，Python 版本由 .python-version 固定为 3.14
uv sync --frozen
uv run ruff check .
uv run mypy app
# pytest 不连开发库（3306），而是访问一次性隔离 MariaDB 13.0.2（127.0.0.1:13306，root 空密码）：
# 主集与用户管理专项使用 elp_w3b_test，分类专项只接受 elp_w3a_test，必须分两段调用。统一入口：
#   bash preparation/scripts/test/backend_tests.sh                  # 主集 + 用户管理 + 分类专项
#   bash preparation/scripts/test/backend_tests.sh --integration   # 追加真实服务集成测试
# 脚本会拒绝 3306 端口并自动补建两个测试库；等价的手工命令：
#   DATABASE_URL='mariadb+pymysql://root@127.0.0.1:13306/elp_w3b_test?charset=utf8mb4' \
#     uv run pytest --ignore=tests/test_categories_backend.py
#   DATABASE_URL='mariadb+pymysql://root@127.0.0.1:13306/elp_w3a_test?charset=utf8mb4' \
#     uv run pytest tests/test_categories_backend.py
#   P0_INTEGRATION=1 uv run pytest tests/integration   # 另需 127.0.0.1:13307 的 MariaDB 与 127.0.0.1:19000 的对象存储
# Alembic 基线：先准备独立 MariaDB 13.0.2 测试库并设置 DATABASE_URL（不得指向开发库）
DATABASE_URL='mariadb+pymysql://root@127.0.0.1:13306/elp_migrate_test?charset=utf8mb4' \
  uv run alembic upgrade head

# 前端：在 elp-web/ 执行
npm run type-check
npm test
npm run build

# 数据库：在仓库根目录执行。本机没有 mariadb 客户端，统一在 MariaDB 13.0.2 容器内执行。
# 约束测试只能针对独立空测试库，不得指向开发库或演示库。
# 一次性测试容器（不发布端口，不复用已有数据卷）：
podman run --rm -d --name elp-db-test -e MARIADB_ALLOW_EMPTY_ROOT_PASSWORD=yes \
  mariadb:13.0.2 --default-time-zone=+00:00 \
  --character-set-server=utf8mb4 --collation-server=utf8mb4_0900_ai_ci
for i in $(seq 1 60); do
  podman exec elp-db-test mariadb-admin -uroot ping --silent >/dev/null 2>&1 && break
  sleep 2
done
podman exec -i elp-db-test mariadb -uroot --default-character-set=utf8mb4 \
  -e "CREATE DATABASE elp_test"
# install.sql 用 SOURCE 引用相对路径，必须把 database/ 拷入容器并在其父目录执行。
podman exec elp-db-test mkdir -p /tmp/preparation
podman cp preparation/database elp-db-test:/tmp/preparation/database
podman exec -i -w /tmp/preparation elp-db-test sh -c \
  'mariadb -uroot --default-character-set=utf8mb4 elp_test < database/install.sql'
podman exec -i -w /tmp/preparation elp-db-test sh -c \
  'mariadb -uroot --default-character-set=utf8mb4 elp_test < database/tests/01_smoke.sql'
podman exec -i -w /tmp/preparation elp-db-test sh -c \
  'mariadb -uroot --default-character-set=utf8mb4 elp_test < database/tests/02_constraints.sql'
podman stop elp-db-test
# 恢复真实数据库后使用 database/tests/03_restore_integrity.sql 做只读完整性检查；
# 不得在恢复的真实库运行 02_constraints.sql。

# 后端 pytest 的一次性依赖容器（不占用开发端口；--rm 启动，用完 podman stop 即删除）。
# 就绪判断同上：podman exec elp-test-mariadb mariadb-admin -uroot ping --silent。
# 第二个容器只在跑真实服务集成（--integration）时需要；integration-* 是测试夹具固定的一次性值。
podman run --rm -d --name elp-test-mariadb -e MARIADB_ALLOW_EMPTY_ROOT_PASSWORD=yes \
  -p 127.0.0.1:13306:3306 -p 127.0.0.1:13307:3306 mariadb:13.0.2 --default-time-zone=+00:00 \
  --character-set-server=utf8mb4 --collation-server=utf8mb4_0900_ai_ci
podman run --rm -d --name elp-test-silo -e MINIO_ROOT_USER=integration-access \
  -e MINIO_ROOT_PASSWORD=integration-secret -p 127.0.0.1:19000:9000 \
  docker.io/pgsty/silo:RELEASE.2026-11-12T00-00-00Z server /data

# 容器：完成前后端脚手架并在仓库根目录准备本地 .env 后执行
podman-compose config
podman-compose up -d --build
podman-compose ps
```

完成任务必须满足：

- 功能符合任务验收标准和领域契约。
- 新增或修改的逻辑有单元/接口/契约测试；负向权限和异常路径得到覆盖。
- 数据库变更通过独立测试库验证，安装可重复执行。
- Alembic 迁移若搬运或换算存量数据，除全新库外还必须在带数据的旧库上验证升级结果；结构一致不等于数据正确。
- 改动认证、上传、Worker 或清理逻辑后的回归必须执行真实服务集成测试（`--integration`），不得只以“按设计跳过”计入通过。
- 前端变更启动开发服务器并在浏览器验证主路径与关键边界；无法验证时明确记录，不得声称已通过。
- 安全、日志、脱敏、XSS、CSRF、越权和资源隐藏要求得到检查。
- 受影响文档、SQL、API、前端、部署和测试保持同步。
- 毕业设计核心验收以任务书 1210 的 6 项目标为准；工程扩展（AI/ASR、测验、用户管理、统计明细）的缺陷不影响核心任务标记 `DONE`，但必须在 `PROGRESS.md` 单独记录状态。
- `docs/PROGRESS.md` 已记录证据；没有未说明的阻塞或范围变更。

## 9. 文档同步规则

任何被接受的契约或评审结论，必须一次性同步到所有受影响表示层，不得只改其中一层：

1. 数据库 Markdown、SQL、迁移和数据库测试。
2. API 文档、后端 DTO/服务/测试。
3. 前端页面规划、路由、类型和组件测试。
4. Word 技术方案与相关设计说明。
5. Compose、Dockerfile、Nginx、环境变量和运维脚本。
6. `docs/TASKS.md`、`docs/PROGRESS.md` 的决策、风险和验收证据。
7. `docs/吴振禾毕业论文（设计）任务书1210.doc` 的任务目标、成果形式与工作进程，以及论文结构和答辩材料。

修改 `.docx` 时使用文档工具读取和保存，保留未受影响内容，不得把局部摘要当作全文依据。
