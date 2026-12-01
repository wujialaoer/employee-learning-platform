# CR-15 全局代码审查报告（2026-12-02）

审查方式：按五个互不重叠的域并行审查（认证授权、课程与媒体、学习进度/统计/评论/AI、前端全局、数据库与部署跨制品），加上主控的跨域不变量检查与全部结论复核。范围以 `main..HEAD` 的当前实现为准（含 CR-14 十项修复、Silo 切换与部署入口重构）。

判定原则：只接受有代码或数据证据的问题；修复后必须回归；无法在本轮安全验证的条目登记为遗留，不写成已完成。

合计 31 项发现：20 项已修复（§1）、11 项定级遗留（§3），另有 4 组经复核判为无需修改（§2）。

## 1. 已修复

| # | 域 | 位置 | 问题 | 修复 |
|---|---|---|---|---|
| 1 | 认证 | `elp-api/app/api/v1/auth.py:70` | `_client_ip` 无条件优先信任 `X-Real-IP`，直连 API 时可每请求伪造来源 IP，使登录的 IP 维度限流失效并利于跨账号密码喷洒 | 代理头（含 `X-Forwarded-For`）仅在 `trust_proxy_headers=true` 时采信，否则只用 `request.client.host` |
| 2 | 认证 | `elp-api/app/core/config.py:112` | `app_env=production` 未校验部署签名密钥；密钥为空时 `idempotency.request_fingerprint` 退化为仓库内公开常量，可离线验证含 `temporaryPassword` 的请求体 | 生产分支要求 `AUTH_SECRET`/`MINIO_SECRET_KEY` 非空；空密钥回退改用与 `auth_key` 同一套进程随机键；补 `SameSite=none ⇒ Secure` 校验 |
| 3 | 认证 | `elp-api/app/services/session.py:158` | 派生 CSRF 不匹配时对**任意方法**（含 GET）吊销会话，密钥轮换后首个只读请求即打死全部会话且无法自愈 | 仅写请求吊销；只读请求返回 401 让前端重新登录 |
| 4 | 日志 | `elp-api/app/core/logging.py:24` | 封面路径本身是 AEAD 令牌 `cov2_…`，现有脱敏规则只匹配 `token=`/`Bearer`，请求日志会落明文令牌 | 新增 `cov2_` 前缀脱敏规则 |
| 5 | 配置 | `elp-api/app/core/config.py:30`、`podman-compose.yml`、`.env.example` | `CSRF_ENABLED` 全后端零读取，设成 false 静默无效（fail-safe 但违反 §9 配置-文档同步） | 删除该字段与两处配置项，注释说明 CSRF 不可关闭 |
| 6 | 暴露面 | `elp-api/app/main.py:65` | 生产仍暴露 `/docs` 与 `/openapi.json` | `app_env=production` 时关闭两者（`/redoc` 原本已关） |
| 7 | 进度 | `elp-api/app/services/progress_repository.py:243` | 课程汇总的 `completed` 统计全部 `video_progress` 行，而 `total` 只算启用且 READY 的视频，与触发器 `trg_course_learning_completed_bu` 和视图口径不一致，可能 `completed>total` 或触发 SIGNAL 500 | 完成计数改为按同一 `enabled+READY` 联结口径 |
| 8 | 进度 | `elp-api/app/schemas/progress.py:36` | `watchedDeltaSec` 只有 `ge=0`，超过 `DECIMAL(10,2)` 时数据库 1264 → 500 而非 400 | 增加 `le=86400` 上限 |
| 9 | 进度 | `elp-api/app/services/progress_events.py:251,296`、`learning_sessions.py:175` | TTL 调小后 `expires_at = now + ttl` 会让 ACTIVE 会话过期时间回退，触发器 SIGNAL → 500 | 改为 `max(原值, now + ttl)` |
| 10 | 上传 | `elp-api/app/services/uploads.py:97,226` | 签名 POST 的 `content-length-range` 上限取全局 2 GiB，与用户剩余额度无关：申报 1 字节即可绕过配额直传大文件 | policy 上限改为 `min(max_video_size_bytes, 剩余额度)`；跨请求并发叠加的残留由 upload-complete 二次校验与小时级清理兜底 |
| 11 | 审核 | `elp-api/app/services/course_audit.py:205` | `REPUBLISH` 只比 `approved_version`，不复核就绪；下架期间分类被停用或视频转非 READY 时可直接上架 | REPUBLISH 走与提交/审核相同的 `_require_ready` |
| 12 | Worker | `elp-api/app/worker.py:31` | `is_sensitive_job`/`fail_job` 在 `try` 之外，锁等待或 1020/2013 类错误会穿透主循环杀死 Worker，全部媒体处理停摆 | 敏感判断并入 `try`，异常按既有 `PROCESSOR_CRASHED` 可重试路径收敛 |
| 13 | 配额 | `elp-api/app/services/object_cleanup.py:297` | 对象已物理删除，但成功日志只在循环末尾一次提交；期间任何异常触发 `rollback()` 会丢失确认记录，`video_quota` 永不释放该字节 → 讲师已用容量虚高并持续 413 | 逐键提交清理日志（S3 删除不可回滚，日志必须同事务边界落库） |
| 14 | 文档 | `preparation/企业员工学习平台_后端API接口设计.md:249,1771` | 权限矩阵仍写“讲师回复必须课程归属”，与 AGENTS §4.5、代码和 `tests/test_review_replies.py:154` 冲突（§9 表示层未同步） | 改为“回复不要求课程归属，仅处置/管理接口要求”，并把“其他讲师课程不能调用回复接口”修正为只约束评论管理接口 |
| 15 | 前端 | `elp-web/src/composables/useProgressSync.ts:237` | CSRF 刷新成功后无条件 `setCsrfToken`，与退出登录交错时会把旧会话 Token 写回内存 | 无当前用户时直接返回 false，不写 Token 也不刷新会话 |
| 16 | 前端 | `elp-web/src/api/media/upload.ts:113` | 直传失败除 413/415 外一律报“上传地址已失效”，5xx 与策略拒绝被误导为过期 | 分层：`0/≥500 → NETWORK_ERROR`，`401/403/404 → UPLOAD_URL_EXPIRED`，其它 → `UPLOAD_REJECTED`；`VideoUploadPanel.vue` 补对应文案 |
| 17 | 前端 | `elp-web/src/components/course/VideoUploadPanel.vue:110` | 上传成功后未清空 `input.value`，再次选择同一文件不触发 `change`，无法直接重传 | 完成态清空文件输入框 |
| 18 | 前端 | `elp-web/src/pages/courses/CourseDetailView.vue:102` | 缺 `FORBIDDEN → /403` 分支，与 Learn/Edit/Preview 三页不一致 | 补齐分支 |
| 19 | 迁移 | `elp-api/alembic/versions/0007_open_comment_replies.py` | 0006/0007 都从当前 schema 文件读取同名触发器语句，全新库上 0007 成幂等重放，后续编辑该触发器会同时改变两个迁移语义 | 在迁移头部记录该单一事实源约束（§5.3 要求），不改语句来源 |
| 20 | 测试 | `elp-api/tests/test_review_replies.py:154` | CR-14 提交遗留 E501（110 > 100），`ruff check` 不通过 | 折行修复，`ruff`/`mypy` 复验通过 |

新增回归：`tests/test_config.py` 增加生产密钥缺失拒绝、`AUTH_SECRET` 优先、`SameSite=none ⇒ Secure` 三组断言。

## 2. 复核后判定为无需修改

- 全仓无 `progressPercent`/`completionRate`/`v-html`/`innerHTML`，测验学员端无答案字段，AI 业务错误统一 503 无 502；敏感课程三处阻断与 `pendingModerationCount` 口径三处一致（D-046）已由现有测试覆盖。
- 事件幂等（eventId 唯一 + 首次快照）、`SEQUENCE_CONFLICT`/`SESSION_SUPERSEDED`、完成判定单调、预览不建会话不计统计、空草稿删除依赖校验、退出/改密/停用/角色变更吊销旧会话，均有对应测试且本轮复核确认与实现一致。
- 课程类测试合跑干扰：本轮以单进程顺序执行 `pytest` 全量通过，未见失败；审查期间的个别失败可归因于多个进程并发共用 `elp_w3b_test` 的清表竞争，非实现缺陷。后续如需并行，应改为按进程派生独立库名。

## 3. 遗留（需决策或后续处理）

| # | 级别 | 事项 | 说明 |
|---|---|---|---|
| 1 | 高 | 评论处置失去 UI 入口 | CR-14 第 5 项隐藏独立评论页后，`moderateComment` 仅存在于 `pages/admin/CommentsView.vue`，而 `router/modules/admin-comments.ts` 已不被注册 → 管理员在界面上无法隐藏/恢复评论（后端能力与 API 契约仍在）。需你选：在课程评论区为 `review:moderate` 用户内联“隐藏/恢复”，或恢复 `/admin/comments` 路由与导航入口 |
| 2 | 中 | 孤立前端资产 | 同上：`router/modules/{admin,lecturer}-comments.ts` 未被注册，`pages/{admin,lecturer}/CommentsView.vue` 与其 2 个 spec 因此不可达；`App.vue` 仍保留两处名称映射。待第 1 项决策后一并清理或复用 |
| 3 | 中 | 触发器 SIGNAL 未映射 | `services/course_access.py:49` 缺 `VIDEO_READY_IMMUTABLE`、`VIDEO_DURATION_IMMUTABLE`、`VIDEO_DIMENSIONS_IMMUTABLE`、`VIDEO_METADATA_REQUIRED`、`MEDIA_JOB_*` 等映射，命中即 500 而非 409；`:353` `_error_text` 为死代码 |
| 4 | 中 | 统计时区口径漂移 | `statistics/dashboards.py:243,250` 用 SQL `DATE_ADD(..., INTERVAL 8 HOUR)` 分桶，`statistics/common.py:51` 与 `quizzes.py:1268` 用应用层 `ZoneInfo`；当前数值等价，但违反 §5.2“应用层聚合”的约定 |
| 5 | 低 | 幂等清理与配额并发窗口 | `object_cleanup.py:364` 对每个登记键重复全表扫描 `operation_logs`（平方级）；同时初始化的多份签名 POST 仍可在单轮清理周期内叠加占用额度 |
| 6 | 低 | 操作日志 requestId 语义 | `progress_events.py:126` 以 `event_id` 顶替 `requestId`，破坏 §6 的按请求贯通；需要把请求上下文 ID 透传到 `apply_progress_event`（涉及路由→服务签名改动） |
| 7 | 低 | 改派讲师后的归属分叉 | `courses.py:488` 改派后对象键仍留 `raw/{旧讲师}/…`，而配额按当前 `lecturer_id` 统计；API 文档 §9.4 未描述 PATCH `lecturerId` |
| 8 | 低 | 纯 STALE 事件续期会话 | `progress_events.py:249` 对过期序号事件仍会续期，理论上可用旧序号保活；`comments.py:51` 对回复的 `VISIBLE` 过滤因处置只覆盖根评论而成为死条件 |
| 9 | 低 | 播放器可访问性细节 | 播放页侧栏 tab 缺 `aria-controls`/面板 `id` 关联，`role="tabpanel"` 容器包两个 `v-show` 面板；与 AI 抽屉“视频播放可继续”的文案语义一并留待人工浏览器/读屏验收（任务 W13/#12） |
| 10 | 提示 | 本地口令强度 | 开发 `.env` 的数据库与对象存储口令沿用演示弱口令；答辩演示前建议轮换（`preparation/deploy/mariadb/rotate-app-password.sh`） |
| 11 | 提示 | Silo/mc 无不可变标签 | registry 标签在本机不可枚举，compose 与 Dockerfile 暂用 `latest` + 注释记录实测版本 |

## 4. 回归证据

全部命令在修复完成后顺序执行，数据库为一次性容器 `elp-cr15-dbtest`（`mariadb:13.0.2`，`--default-time-zone=+00:00`、`utf8mb4_0900_ai_ci`、`log_bin_trust_function_creators=1`，宿主端口 13306，验证后已删除；未连接开发库、演示库或对象存储正式目录）。

```text
elp-api：
  uv run ruff check .        All checks passed!
  uv run mypy app            Success: no issues found in 140 source files
  DATABASE_URL=...elp_w3b_test uv run pytest -q --ignore=tests/test_categories_backend.py
                             504 passed, 2 skipped in 100.40s
  DATABASE_URL=...elp_w3a_test uv run pytest -q tests/test_categories_backend.py
                             26 passed in 7.50s
  合计 530 passed / 2 skipped

elp-web：
  npm run type-check         exit 0
  npm test                   33 files, 369 passed
  npm run build              exit 0

数据库基线（全新空库执行 uv run alembic upgrade head 后实测）：
  BASE TABLE 26 | 基础表字段 248 | 命名触发器 52 | 视图 6
  （information_schema.columns 含视图列时为 318，计数必须 JOIN information_schema.tables
    且限定 table_type='BASE TABLE'，并排除 alembic_version）

OpenAPI 实测：66 paths / 81 operations（`create_app().openapi()`）

跨域不变量扫描：
  progressPercent|completionRate 在 app/src 仅出现在 schemas/course.py 的禁用说明注释
  v-html|innerHTML|insertAdjacentHTML|outerHTML：无
  502：无（AI 业务错误统一 503）
  localStorage/sessionStorage：仅 learning sessionKey 与按用户隔离的待同步事件队列
  提交内容与跟踪文件：无密钥样式
```

## 5. 后续动作

1. 用户对遗留第 1、2 项（评论处置入口与孤立评论页资产）给出取舍，之后按 AGENTS §9 一次性同步前后端、文档与测试。
2. 任务 E2E-01/#66：在隔离库上重跑接口矩阵（预期 85 例 / 81 唯一操作）与 15 项真实闭环，并补 `docs/evidence/cr14-final-report.md`。
3. 需要更强保证时再做：触发器 SIGNAL 映射表（遗留 3）、统计分桶统一应用层时区（遗留 4）、`requestId` 贯通进度事件（遗留 6）。

