# 严格审查执行记录（按 strict-audit-pack 顺序，2026-12-02）

执行方式：主控按提示词 0 的纪律逐节执行 1–10，第 11 节做裁决。全部只读；数据库证据来自一次性容器
`elp-audit-db`（`mariadb:13.0.2`，宿主端口 13401，独立数据目录 `/Users/woo/container/.audit-db`，
执行后已删除）。未连接开发库/演示库/对象存储正式目录，未启停任何既有容器。
环境中另有 `elp-audit-20261202-db`、`elp-strict-audit-t6` 两个他会话容器，本次未触碰。

## 1. 跨制品一致性与数字对账（提示词 1）

实测命令与结果：

| 项 | 命令 | 实测 |
|---|---|---|
| 安装幂等 | 容器内 `install.sql` 连跑两遍 | `install_pass1_exit=0`、`install_pass2_exit=0` |
| 冒烟 | `database/tests/01_smoke.sql` | `smoke_exit=0` |
| 约束 | `database/tests/02_constraints.sql`（独立空库） | `constraints_exit=0` |
| 恢复完整性 | `database/tests/03_restore_integrity.sql` | `restore_integrity_exit=0` |
| 结构计数 | `information_schema` 限定 `BASE TABLE` 且排除 `alembic_version` | **26 / 248 / 52 / 6** |
| 迁移 | `uv run alembic upgrade head`（全新空库） | `alembic_exit=0`，0001→`0007_open_comment_replies` |
| 后端主套件 | `pytest -q --ignore=tests/test_categories_backend.py` | **504 passed, 2 skipped** |
| 分类套件 | `pytest -q tests/test_categories_backend.py`（独立库 `elp_w3a_test`） | **26 passed** |
| 静态检查 | `ruff check .` / `mypy app` | All checks passed / 140 files 无问题 |
| 前端 | `npm run type-check` / `npm test` / `npm run build` | exit 0 / **33 文件 369 passed** / exit 0 |
| OpenAPI | `create_app().openapi()` | **66 paths / 81 operations** |
| 后端路由 | 遍历 `app.routes`（含 `_IncludedRouter`） | **84 条**（含 3 条文档路由） |
| 前端路由 | 已注册模块统计 | **28 条**（`admin-comments`/`lecturer-comments` 未注册） |

结论：AGENTS.md、README.md、docs/PROGRESS.md 的当前状态数字与上表一致（本轮之前已按实测更正）。
唯一未对齐项是**接口矩阵与真实闭环尚未按新增 `DELETE /management/courses/{courseId}` 重跑**，
文档已明确标注“待重跑”，不构成虚假声明。计数口径提醒：直接数 `information_schema.columns` 会得到 318
（含视图列），必须 JOIN `tables` 并限定 `BASE TABLE`。

## 2. 认证 / 会话 / CSRF / 权限矩阵（提示词 2）

用 FastAPI 依赖树 + 端点源码 + 服务函数源码三层交叉生成矩阵（脚本遍历 `Mount` 与 `_IncludedRouter`）。

- 84 条路由中，**无认证依赖的仅 6 条**：`/openapi.json`、`/docs`、`/docs/oauth2-redirect`（生产由
  `app/main.py:65` 关闭）、`/health`、`/auth/csrf`、`/auth/login`——均为契约要求的公开端点。
- 其余 78 条全部经 `get_current_session`；写请求的 CSRF 由会话层统一校验（`services/session.py:165`）。
- 静态启发式初判“写请求缺守卫”15 条，**逐条复核后全部为误报**，守卫证据：
  - `/admin/users*` 5 条 → `services/user_management.py:106 require_user_manage(current)`
  - `/admin/categories*` 2 条 → `api/v1/categories.py:79 service.require_category_manage(current)`
  - `/users/me` → `services/profile.py:64 _lock_current_user` + `:65` 版本校验
  - 学习会话 → `services/learning_sessions.py:148 _published_course` → `:28 require_learn_permission` + PUBLISHED + 404
  - 进度写入 → `services/course_progress.py:80 learning_video` → `services/video_access.py:34 require_learn_permission`
  - 测验管理 4 条 → `services/quizzes.py:847 _management_quiz` → `:178 load_visible_course(..., for_update)`
  - 上传初始化 → `services/uploads.py:170 _load_editable_course`（`assert_editable`）+ `:197 ensure_capacity`
- 资源隐藏：`video_access.py:37`、`learning_sessions.py:31` 对不可见课程返回 404 `COURSE_NOT_FOUND`。

结论：未发现认证/授权缺口。矩阵覆盖全部 84 条路由，无抽样省略。

## 3. 课程状态机、就绪、审核、删除（提示词 3）

- 空草稿删除：`services/courses.py:255 INVALID_STATE_TRANSITION`、`:281/:301 COURSE_NOT_EMPTY`，
  外键 1451/1452 翻译为业务 409，删除前写操作日志。
- 学习历史冻结：`services/course_access.py:50-54` 将 `COURSE_/CHAPTER_/VIDEO_HAS_LEARNING_HISTORY`
  统一映射为 409 `COURSE_HAS_LEARNING_HISTORY`。
- REPUBLISH 已补 `_require_ready`（`services/course_audit.py:205`）。

**发现 M-1（Medium，已验证）**：schema 中 62 个 `SIGNAL` 错误名，**31 个在整个 `elp-api/app` 中完全不出现**，
一旦触发将表现为 500 而非可预期 409。清单（节选）：`VIDEO_READY_IMMUTABLE`、`VIDEO_DURATION_IMMUTABLE`、
`VIDEO_DIMENSIONS_IMMUTABLE`、`VIDEO_METADATA_REQUIRED`、`VIDEO_PROGRESS_MONOTONIC`、
`VIDEO_PROGRESS_SCOPE_IMMUTABLE`、`VIDEO_COMPLETION_MONOTONIC`、`COURSE_COMPLETION_PRECONDITION`、
`COURSE_COMPLETION_MONOTONIC`、`COURSE_LEARNING_MONOTONIC`、`COURSE_STARTED_AT_IMMUTABLE`、
`LEARNING_SESSION_*`（9 个）、`MEDIA_JOB_*`（5 个）、`PROGRESS_EVENTS_APPEND_ONLY`、
`PROGRESS_RESOURCE_MISMATCH`、`QUIZ_ANSWER_SCOPE_IMMUTABLE`、`REPLY_OWNER_MISMATCH`、
`INVALID_LEARNING_SESSION_TRANSITION`。
复核方法：`re.findall(r"MESSAGE_TEXT\s*=\s*'([A-Z0-9_]+)", 02_constraints_indexes.sql)` 与全 app 源码字符串比对。
说明：这些多为“服务层正确时不应触发”的兜底不变量，但按契约仍应映射为业务错误码。

## 4. 上传 / 配额 / Worker / AI（提示词 4）

- 敏感课程三层阻断证据：入队前 `services/media_queue.py:253,268`；执行前 `app/worker.py:33`
  （`SENSITIVE_AI_FORBIDDEN` 永久失败）；实时问答 `services/ai_questions.py:155,176`（外呼后写日志前再校验）。
- 签名 POST 上限已改为 `min(max_video_size_bytes, 剩余额度)`（`services/uploads.py:226`）。
- Worker 敏感判断已纳入异常兜底（`app/worker.py:31`），单任务异常不再穿透主循环。
- 清理成功日志逐键提交（`services/object_cleanup.py:297`），回滚不再导致配额永久虚高。

**残留 L-1（Low）**：同一用户并发初始化多份凭证时，每份都按当时剩余额度封顶，叠加后仍可短暂超出额度，
由 `upload-complete` 二次校验与小时级清理兜底；`ensure_capacity` 只校验不预占。

## 5. 进度 / 统计 / 评分 / 评论 / 测验（提示词 5）

- 全仓无 `progressPercent`/`completionRate` 输出（仅 `schemas/course.py:9` 的禁用说明注释）。
- 学员端测验 DTO 无 `correctAnswer`/`correctOptionIds`/`isCorrect`/`answerExplanation`
  （`schemas/quiz.py:4` 明确声明，序列化路径复核无泄漏）。
- 完成计数与 total 同口径（`services/progress_repository.py:243`）；会话过期单调
  （`progress_events.py:296`、`learning_sessions.py:175`）；`watchedDeltaSec` 上限 86400（`schemas/progress.py:36`）。

**残留**：L-2 `statistics/dashboards.py:243,250` 用 SQL `DATE_ADD(..., INTERVAL 8 HOUR)` 分桶，与
`statistics/common.py:51` 的应用层 `ZoneInfo` 口径不统一（当前数值等价）；L-3 `progress_events.py:126`
以 `event_id` 顶替 `requestId`；L-4 纯 STALE 事件仍续期会话（`progress_events.py:249`）。

## 6. 数据库与迁移（提示词 6）

见 §1 表：安装两遍、冒烟、约束、恢复完整性、Alembic 全部 exit 0，结构计数 26/248/52/6。
`0007_open_comment_replies.py` 头部已记录“触发器语句体取自 canonical SQL，全新库上为幂等重放”的单一事实源约束。
**残留 L-5**：0006/0007 共用同一语句来源，后续编辑该触发器会同时改变两个迁移语义（已注释说明，未内嵌固定 SQL）。

## 7. 前端（提示词 7）

- 全仓无 `v-html`/`innerHTML`/`insertAdjacentHTML`/`outerHTML`。
- `localStorage` 仅出现在 `api/client.ts:64` 的**清理**逻辑（`clearUserScopedBrowserState`，按用户域前缀清理），
  不用于存放 Token；`sessionStorage` 仅存 learning sessionKey 与按用户隔离的待同步队列。
- CSRF 刷新已加用户存在守卫（`composables/useProgressSync.ts:237`）；直传错误分层、文件输入复位、
  详情页 403 分支均已修。

**发现 H-1（High，需用户决策）**：评论处置的唯一 UI 入口 `pages/admin/CommentsView.vue` 依赖
`router/modules/admin-comments.ts`，该模块未被注册 → 管理员无法在界面隐藏/恢复评论（后端接口与契约仍在）。
连带孤立资产：`router/modules/{admin,lecturer}-comments.ts`、`pages/{admin,lecturer}/CommentsView.vue`
及其 2 个 spec、`App.vue:69,76` 的名称映射。
**残留 L-6**：播放页侧栏 tab 缺 `aria-controls`/panel `id` 关联；AI 抽屉“视频播放可继续”文案与遮罩语义需人工复核。

## 8. 部署 / 运维 / 供应链（提示词 8）

- `podman-compose config` 通过；对象存储 API 与控制台端口默认绑 `127.0.0.1`（`podman-compose.yml:207-208`），
  web 为 `${NGINX_HTTP_PORT:-8080}:80`（开发预期）。
- 运行期仅绑定两个宿主数据目录，配置在构建期 COPY 进镜像（macOS libkrun 不共享仓库路径）。
- 密钥扫描：跟踪文件无密钥样式；`git log -20` 逐提交扫描新增行，唯一命中是测试夹具字面量
  `auth_secret="auth-domain-secret"`（`tests/test_config.py`），非真实凭据。
- **待用户决定**：`.gitignore` 中 `preparation/database/demo/*` 等原有忽略规则处于被注释状态（非本轮改动），
  生成型 demo 数据与本地种子脚本当前可被 `git add` 带入；本轮已补 `/backups/`、TLS、Office 锁文件规则。

## 9. 红队攻击链（提示词 9）

1. **IP 伪造绕过登录限流**：已阻断——`api/v1/auth.py:70` 仅在 `trust_proxy_headers=true` 时采信代理头。
2. **预登录 token 复用喷洒**：**部分成立**。`services/auth.py:225` 先校验密码，`:240` 才 `consume_pre_csrf`，
   失败登录不消费 token，同一 token 在有效期内可跨账号反复尝试；实际防护完全依赖
   `LoginRateLimiter`（`auth.py:90`，进程内、username+IP 维度）。严重度 Medium：单 worker 基线下有效，
   多实例部署时进程内限流不共享（`config.py` 已强制 `API_WORKERS=1`）。建议：失败也消费或引入账号维度全局计数。
3. **配额突破**：单请求路径已阻断（policy 按剩余额度封顶）；并发叠加见 L-1，属可接受并记录。
4. **未授权取视频字节**：已阻断——流式接口先经 `learning_video`/`preview_video` 鉴权，未授权不返回字节。
5. **日志/URL 泄露令牌**：已阻断——封面 `cov2_` 前缀脱敏（`core/logging.py:24`），Token 不入 URL/本地存储。

## 10. 测试质量与伪通过（提示词 10）

- AST 扫描 447 个 `test_*` 函数：**0 个既无 `assert` 也无断言型辅助调用**（首轮启发式报 32 个，
  复核发现它们使用 `assert_error(...)` 辅助函数，属误报，已纠正）。
- 3 处 `pytest.skip` 均为 ffmpeg/ffprobe 缺失的环境性跳过（`test_covers.py:92`、`test_transcription.py:87`、
  `test_video_metadata.py:59`），合理。
- 缺口：§3 的 31 个未映射 SIGNAL 无对应负向测试；评论处置 UI 无端到端测试（入口本身不可达）；
  预登录 token 失败不消费的行为无断言。

## 11. 裁决（提示词 11）

必须修 / 需决策：
1. **H-1 评论处置 UI 入口不可达**（需用户在“课程评论区内联处置”与“恢复 /admin/comments 路由”之间选择）。
2. **M-1 31 个触发器 SIGNAL 未映射**（补映射表 + 负向测试）。
3. **M-2 预登录 token 失败不消费**（明确限流边界或改为失败即消费）。

应该修：L-1 并发额度预占、L-2 统计分桶统一应用层时区、L-3 requestId 贯通、L-4 STALE 续期策略、
L-6 tab/panel 无障碍关联与 AI 抽屉文案。

可接受并记录：L-5 迁移单一事实源（已注释）、ffmpeg 环境性 skip、开发端口 8080 全网卡。

待用户决定：`.gitignore` 被注释的忽略规则是否恢复；本地演示弱口令是否轮换。

**结论：当前不能声明“P0/P1 实现完成且无未说明高危缺陷”。** 阻止该结论的确切条目为 H-1（P0 评论处置能力
在 UI 上不可达）。其余为 Medium/Low 且已登记。自动化与数据库证据全部通过：后端 530 passed/2 skipped、
前端 33 文件 369 passed、ruff/mypy/type-check/build 全绿、安装/冒烟/约束/恢复/迁移 exit 0、结构 26/248/52/6。

## 12. 我无法覆盖的部分与需要的证据

- 真实浏览器交互、Edge/读屏/200% 缩放、键盘全路径：需人工在内置 Browser 中验收（任务 W13/#12）。
- 接口矩阵 85 例与 15 项真实五角色闭环：需在隔离库 + 真实对象存储上重跑（任务 E2E-01/#66），本轮未执行。
- 外部 AI/ASR 真实调用：本轮未触发外呼，敏感阻断仅做代码与触发器层复核。
- 备份→恢复真实数据闭环：`restore.sh` 仅静态复核 + `03_restore_integrity.sql` 在测试库执行，未对真实备份演练。
- HTTPS 变体（`NGINX_CONF=nginx-tls.conf` + 证书挂载）：仅配置层复核，未实际起 TLS 服务。

## 13. 修复闭环（2026-12-03）

| 条目 | 处置 | 落点 | 验证 |
|---|---|---|---|
| H-1 评论处置在 UI 上不可达 | 课程评论区新增 “管理视图（含已隐藏）” 开关与逐条 隐藏/恢复 入口，复用 `CommentModerationDialog`；同时删除孤立资产 `router/modules/{admin,lecturer}-comments.ts`、`pages/{admin,lecturer}/CommentsView.vue` 与对应用例，保持 D-061 “隐藏独立评论页” 决定 | `elp-web/src/components/course/CourseComments.vue`、`elp-web/src/pages/courses/CourseDetailView.vue`、`elp-web/src/App.vue` | 新增 `tests/unit/comment-moderation-inline.spec.ts` 4 例：无权限不渲染开关、隐藏提交 `{action:HIDE,reason,version}` + `Idempotency-Key`、恢复走 HIDE→RESTORE 路径、`VERSION_CONFLICT` 只刷新不自动重试；前端 32 文件 366 例通过 |
| M-1 触发器 SIGNAL 未全量映射 | `course_access.DB_SIGNAL_ERRORS` 补齐到 schema 中全部 62 个 SIGNAL 字面量，映射到 API §16 既有业务码，新增 `SIGNAL_MESSAGES` 6 项 | `elp-api/app/services/course_access.py` | 新增 `tests/test_db_signal_mapping.py`：解析 `02_constraints_indexes.sql`，断言零未映射 SIGNAL 且只产生已登记 4xx 码；`test_course_access.py` 白名单同步 |
| M-2 预登录 CSRF Token 可重放 | 一次性消费提前到凭据校验之前，失败登录同样消耗；前端每次提交前重新取令牌 | `elp-api/app/services/auth.py`、`elp-web/src/composables/useProgressSync.ts` | `test_auth_backend.py::test_wrong_password_consumes_pre_csrf` 断言第二次尝试 403 `CSRF_TOKEN_INVALID` |
| L-1 并发初始化可叠加突破配额 | 在途 `UPLOADING` 视频按签名上限差额预占，policy 上限取单文件上限与可用额度的较小值 | `elp-api/app/services/video_quota.py`、`elp-api/app/services/uploads.py` | 上传用例覆盖预占扣减与 `available < 1` 拒绝路径 |
| L-2 上海偏移两处硬编码 | 统计按日分桶改用 `shanghai_offset_minutes()` 单一来源 | `elp-api/app/services/statistics/common.py`、`dashboards.py` | 偏移返回 480；趋势 SQL 由该值参数化 |
| L-3 进度日志 requestId 为占位、STALE 续期会话 | 传入真实 `request.state.request_id`；STALE 分支不再延长 `session.expires_at`，应用分支取 `max()` 保证单调 | `elp-api/app/api/v1/progress.py`、`progress_events.py`、`learning_sessions.py` | `test_progress_api.py` 全绿；会话过期单调断言保留 |
| L-6 播放侧栏 tab/panel 无可访问关联、AI 抽屉文案误导 | 补 `id`/`aria-controls`/`role=tabpanel`/`aria-labelledby`，文案改为 “正在生成回答，视频继续播放；点击左侧区域可收起面板。” | `CourseLearnView.vue`、`AiQuestionDrawer.vue` | 前端用例与 type-check/build 通过 |
| `.gitignore` 敏感与生成资产规则被注释 | 取消注释 `preparation/.env`、`preparation/**/.env`、TLS 目录、`preparation/backups/`、demo 数据白名单、Office 锁目录 | `.gitignore` | `git status` 仅业务改动，无密钥/媒体文件 |

复测口径（2026-12-03，隔离一次性库 `elp_w3a_test`/`elp_w3b_test`，容器 `elp-d066-dbtest`，未连接开发库与对象存储正式目录）：

- 后端主套件（`--ignore=tests/test_categories_backend.py`，显式 `DATABASE_URL`）：506 passed / 2 skipped（2 项为按设计跳过的 `P0_INTEGRATION` 用例）。
- 分类套件：26 passed。合计 532 passed / 2 skipped。
- `ruff check .` 全通过；`mypy app` 140 文件无问题。
- 前端：32 文件 366 passed；`npm run type-check` 与 `npm run build` exit 0。

## 14. 修复轮附带发现的部署缺陷（D-066）

- `podman-compose.yml` 的 `migrate` 在 D-064 重构时只保留 `image: elp-api:local` 而删掉了 `build`，podman-compose 对无 build 的服务按远程镜像解析非限定名称，走 `unqualified-search-registries` 拉 `docker.io/library/elp-api`，注册表返回 HTML 错误页 → `invalid character '<' looking for beginning of value`。已补 `build`（`target: api`）；复扫确认其余本地镜像服务（web/api/worker/mariadb/minio-init）均有 build 块，唯一远程引用 `docker.io/pgsty/silo:latest` 为全限定名。
- 开发期 `mariadb` 未发布宿主端口，容器外的原生 Worker、脚本与依赖 `127.0.0.1:3306` 的工具无法连库；已发布 `${MARIADB_HOST_BIND:-127.0.0.1}:${MARIADB_HOST_PORT:-3306}:3306`，生产部署删除该发布或保持回环。
- 本机 Podman Machine 的端口转发不接受同一容器端口的第二条宿主绑定，尝试追加 `[::1]:3306:3306` 会 `cannot bind tcp port :3306: address already in use`，因此只发布 IPv4 回环，并把后端 `DATABASE_URL` 默认主机由 `localhost` 改为 `127.0.0.1`（macOS 上 `localhost` 优先解析 `::1` 会 Connection refused）。
- 实测：`podman-compose config` 通过；用户终端 `podman-compose up -d --build` 成功且 `migrate` 退出 0；容器状态 mariadb/api/web healthy、minio healthy、minio-init 与 migrate 退出 0；宿主 `127.0.0.1:3306` 握手返回 `13.0.2-MariaDB`，`http://127.0.0.1:8080/healthz` 与 `/api/v1/auth/csrf` 均 200。
