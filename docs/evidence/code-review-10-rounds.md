# CR-10 十轮最严格代码审查报告

- 日期：2026-11-30
- 分支：`feature/ui-layout-polish`
- 基线提交：`b64337e`
- 范围：后端全部业务接口、Worker、数据库触发器/迁移、前端全部已注册页面与共享组件、部署配置和跨制品文档
- 结论：**PASS（自动化与真实服务闭环）；人工浏览器兼容验收项单独保留**

## 1. 审查结论

十轮分域审查共按同类根因归并为 **40 项可执行发现**：

| 严重度 | 数量 | 修复后未关闭 |
|---|---:|---:|
| High | 17 | 0 |
| Medium | 18 | 0 |
| Low | 5 | 0 |

High 指认证绕过、数据丢失、核心闭环中断、敏感信息泄漏；Medium 指逻辑边界、权限/契约漂移、并发与错误处理缺陷；Low 指注释、日志、可维护性和测试缺口。所有发现均已修复并补回归；CR-11 已补执行本地 ASR 与 GLM-5.3-Flash 真实外部调用，并追加 D-057 内容变更重建与 D-058 瞬时数据库冲突恢复；CR-12 已完成评分/评论区拆分、Alembic `0005` 迁移与全链路复验；CR-13 已完成播放页交互修复、十分制一次性评分、作者自回复与 Alembic `0006` 迁移。认证态原生浏览器、Edge、读屏和 200% 缩放仍待用户人工验收，不将自动化通过表述为人工验收通过。

## 2. 审查方法

1. 每轮限定一个领域，完整阅读相关路由、服务、模型、前端页面和测试，不做片段式结论。
2. 每条发现记录严重度、复现场景、根因、修复文件和回归测试；跨轮重复项按根因归并。
3. 修复后执行对应单元/接口/契约测试，再执行全量后端、前端、静态检查和真实 Podman 闭环。
4. 对数据库、API、前端、Word、Compose、Nginx 和进度文档逐项同步，保存后回读 Word。
5. 保留用户原有未提交改动，尤其 `elp-api/app/services/ai_questions.py`；未提交、未推送、未打标签。

## 3. 十轮发现与修复

### 第一轮：认证与用户安全

| ID | 严重度 | 发现与修复 | 主要证据 |
|---|---|---|---|
| CR1-01 | High | 登录/改密缺少限流，生产配置未强制 HTTPS/Secure Cookie，多进程会放大内存限流与 CSRF 重放状态不一致。增加账号+IP 限流、同密码拒绝、生产安全校验，并强制 `API_WORKERS=1`。 | `elp-api/app/services/auth.py:210`、`elp-api/app/services/auth.py:268`、`elp-api/app/core/config.py:120` |
| CR1-02 | Medium | 登录查询使用函数表达式且 Argon2 校验持有用户行锁，造成索引失效和锁竞争。改为大小写不敏感等值查询，锁前完成密码校验，锁内复核哈希与状态。 | `elp-api/app/services/auth.py:219`、`elp-api/app/services/auth.py:228` |
| CR1-03 | High | 非 ASCII 或超长预登录 CSRF Token 可能触发编码/解析异常并返回 500。增加 ASCII 与 Base64URL 白名单校验，非法令牌统一返回 403。 | `elp-api/app/core/security.py:105`、`elp-api/tests/test_auth_backend.py` |
| CR1-04 | Medium | 资料更新可能读取 identity map 旧值，关键认证操作缺少可追溯日志。锁定当前用户并使用 `populate_existing`，补充脱敏结构化登录、退出、改密和资料日志。 | `elp-api/app/services/profile.py:96`、`elp-api/app/services/auth.py:248`、`elp-api/tests/test_logging.py` |

### 第二轮：课程与分类

| ID | 严重度 | 发现与修复 | 主要证据 |
|---|---|---|---|
| CR2-01 | High | 分类/讲师并发校验和发布就绪触发器存在竞态，停用章节/视频仍可能阻断发布。增加分类锁/share read，触发器只检查启用章节和启用视频，并新增 Alembic `0004_course_readiness_scope`。 | `elp-api/app/services/courses.py:943`、`preparation/database/schema/02_constraints_indexes.sql:14`、`elp-api/alembic/versions/0004_course_readiness_scope.py:11` |
| CR2-02 | Medium | 幂等重放/冲突校验晚于可变资源校验，并发同键建课可能死锁。先处理幂等结果，再校验业务资源；捕获死锁并重试，命中唯一键时返回首次结果或 409。 | `elp-api/app/services/courses.py:292`、`elp-api/app/services/courses.py:369`、`elp-api/app/services/courses.py:873` |
| CR2-03 | Medium | 停用当前封面来源视频后仍保留旧 `source_video_id/cover_object_key`，可能返回失效封面。清理来源字段并重置 `PLACEHOLDER`，随后调度刷新。 | `elp-api/app/services/curriculum.py:178`、`elp-api/tests/test_curriculum.py` |
| CR2-04 | Medium | 停用分类守卫可能阻断 Worker 封面派生回写。将守卫限定为分类变更或新建非草稿课程，豁免 Worker 派生字段。 | `preparation/database/schema/02_constraints_indexes.sql:517`、`elp-api/alembic/versions/0004_course_readiness_scope.py:14` |

### 第三轮：上传与媒体

| ID | 严重度 | 发现与修复 | 主要证据 |
|---|---|---|---|
| CR3-01 | High | 封面令牌使用明文 Base64 JSON，虽签名但可读出对象键和课程元数据。改为 AES-GCM 不透明 `cov2_` 令牌，绑定 AAD、随机 nonce 和版本。 | `elp-api/app/services/cover_tokens.py:72`、`elp-api/tests/test_covers.py` |
| CR3-02 | High | 上传清理和元数据终态写入存在锁序、快照读和对象重建竞态，可能误删新对象或提交迟到终态。统一 C→J→V 锁序、当前读、条件 UPDATE、注册代次/时间校验和 attempt fencing。 | `elp-api/app/services/object_cleanup.py:97`、`elp-api/app/services/media/metadata.py:82`、`elp-api/app/services/media_queue.py:118` |
| CR3-03 | Medium | 超长数字 Range 可触发 ValueError/500，跳过视频字节时一次读入大块内存。统一转换为 `InvalidRange`/416，丢弃读取改为 64 KiB 分块。 | `elp-api/app/services/range_parser.py:25`、`elp-api/app/services/video_stream.py:19`、`elp-api/tests/test_range_parser.py` |
| CR3-04 | Medium | 动态封面 ETag 未包含对象版本，CORS 未允许 `If-None-Match`，可能导致旧缓存或预检失败。ETag 绑定 S3 对象 revision，并补充 CORS 允许头。 | `elp-api/app/api/v1/files.py:147`、`elp-api/app/main.py:77`、`elp-api/tests/test_http_middleware.py` |

### 第四轮：Worker 与 AI

| ID | 严重度 | 发现与修复 | 主要证据 |
|---|---|---|---|
| CR4-01 | High | Worker 领取任务后未绑定 attempt，迟到完成/失败可能覆盖新 attempt 或终态。领取时保存 `_claim_attempt`，完成、失败和 AI 锁均校验当前 `RUNNING` 与 attempt。 | `elp-api/app/services/media_queue.py:79`、`elp-api/app/services/media_queue.py:118`、`elp-api/tests/test_media_queue.py` |
| CR4-02 | High | 封面刷新复用终态任务并返回错误状态，终态后无法创建新任务。仅复用 `PENDING/RUNNING/RETRY_WAIT`，终态创建新任务并返回真实状态。 | `elp-api/app/api/v1/files.py:211`、`elp-api/tests/test_covers.py` |
| CR4-03 | Medium | AI/ASR provider 无界缓冲响应，旧版本 READY 摘要/问答可能在新课程版本继续展示。改为流式限长读取；学习辅助按 `source_version` 校验，过期返回 `PENDING`。 | `elp-api/app/services/providers/ai.py:106`、`elp-api/app/services/providers/asr.py:85`、`elp-api/app/services/media/assistance.py:289` |
| CR4-04 | Low | 孤儿清理去重状态和审计日志不统一。活动任务集合限定为 `PENDING/RUNNING/RETRY_WAIT/SUCCEEDED`，集中记录 `audit_write_accepted`。 | `elp-api/app/services/media_cleanup.py:229`、`elp-api/app/services/media_cleanup.py:56`、`elp-api/tests/test_object_cleanup.py` |

### 第五轮：学习会话与进度

| ID | 严重度 | 发现与修复 | 主要证据 |
|---|---|---|---|
| CR5-01 | High | 课程汇总行未先锁定，跨视频并发完成可能被旧快照覆盖。在读取计数和当前进度前锁定用户+课程汇总，并使用当前读。 | `elp-api/app/services/progress_repository.py:31`、`elp-api/app/services/progress_repository.py:224`、`elp-api/tests/test_progress_api.py` |
| CR5-02 | High | 会话恢复缺少零增量首事件，快速切视频可能串写 sequence/会话。增加零 delta seed、per-video `nextSequence`、视频令牌、用户代次和串行保存/切换。 | `elp-web/src/composables/useProgressSync.ts:406`、`elp-web/src/composables/useProgressSync.ts:472`、`elp-web/src/services/progressQueue.ts:186` |
| CR5-03 | Medium | 小数视频时长边界、seek/回退循环和播放器越界位置可能造成错误 400 或有效观看误计。增加 1 秒元数据容差并钳制位置，拆分 seek/回退事件，播放器位置以服务端 duration 为上界。 | `elp-api/app/services/progress_events.py:213`、`elp-web/src/services/progressQueue.ts:108`、`elp-web/src/components/learning/VideoPlayer.vue` |
| CR5-04 | Low | 进度失败隔离和全局待同步计数不足。失败只影响同步状态，不阻断播放；维护全局 pending 数并在会话丢失时清理。 | `elp-web/src/services/progressQueue.ts:71`、`elp-web/src/composables/useProgressSync.ts:123`、`elp-web/tests/unit/progress-sync.spec.ts` |

### 第六轮：评价、统计与测验

| ID | 严重度 | 发现与修复 | 主要证据 |
|---|---|---|---|
| CR6-01 | High | 评价插入与课程下架存在竞态，可能给非公开课程写入评价。锁定课程行并重新校验 `PUBLISHED` 后插入。 | `elp-api/app/services/reviews.py:131`、`elp-api/tests/test_reviews.py` |
| CR6-02 | Medium | 讲师回复他人课程时返回 403，暴露资源存在性；学员明细先过滤再判断共同课程，可能得到错误 404/403。非归属回复统一 404，统计先构建角色范围 CTE 再判断共同课程。 | `elp-api/app/services/review_replies.py:123`、`elp-api/app/services/learner_statistics.py:39` |
| CR6-03 | Medium | 截止时间“学习中”口径、UTC 时间序列化不一致。修正 `completed_at >= :to` 边界，UTC naive 时间统一补 `Z`。 | `elp-api/app/services/statistics/courses.py:78`、`elp-api/app/services/statistics/dashboards.py:419`、`elp-api/tests/test_course_statistics.py` |
| CR6-04 | Medium | 评分/判分存在浮点舍入差异，课程详情未返回真实测验开关与可参加能力。统一 Decimal `ROUND_HALF_UP`，课程目录/详情返回真实 `quizEnabled`、`quiz` 和 `canTakeQuiz`。 | `elp-api/app/services/quizzes.py:119`、`elp-api/app/services/reviews.py:163`、`elp-api/app/services/course_detail.py:132` |

### 第七轮：前端基础与认证

| ID | 严重度 | 发现与修复 | 主要证据 |
|---|---|---|---|
| CR7-01 | High | CSRF 获取、会话恢复和退出存在并发/迟到响应竞态。CSRF single-flight+abort+generation，会话恢复合并请求并否决旧代次响应。 | `elp-web/src/api/auth/auth.ts:47`、`elp-web/src/stores/user.ts:159`、`elp-web/tests/unit/auth-api.spec.ts` |
| CR7-02 | Medium | 畸形 `/users/me` 200 响应可能保留不可信状态，回跳 URL 需限制站内路径。畸形响应清空内存并返回 `INVALID_RESPONSE`；回跳统一走站内白名单。 | `elp-web/src/stores/user.ts:175`、`elp-web/src/router/index.ts:75`、`elp-web/tests/unit/router.spec.ts` |
| CR7-03 | Medium | 退出与页面跳转竞态、重复点击可能造成错误导航。退出期间禁用重复操作，完成后清理会话并统一跳转登录。 | `elp-web/src/App.vue:192`、`elp-web/tests/unit/app-shell.spec.ts` |
| CR7-04 | Low | 全局角色导航、搜索和头像菜单缺少完整 ARIA 状态。补充主导航名称、`aria-current`、`aria-haspopup`、`aria-expanded` 和可见焦点。 | `elp-web/src/App.vue:240`、`elp-web/src/styles/main.css:70` |

### 第八轮：学员端页面

| ID | 严重度 | 发现与修复 | 主要证据 |
|---|---|---|---|
| CR8-01 | High | 课程 A 的迟到请求可覆盖课程 B 详情。增加请求代次与课程 ID 校验，导航后仅应用当前请求结果。 | `elp-web/src/pages/courses/CourseDetailView.vue:78`、`elp-web/tests/unit/course-catalog.spec.ts` |
| CR8-02 | High | 敏感课程仍可能挂载 AI 入口，学习会话加载失败无重试。按 `sensitivity=NORMAL` 条件挂载学习辅助/AI；增加加载失败重试并隔离旧请求。 | `elp-web/src/pages/courses/CourseLearnView.vue:74`、`elp-web/src/pages/courses/CourseLearnView.vue:205` |
| CR8-03 | Medium | 已完成视频默认起点、继续上次位置、切视频保存与进度失败状态不一致。统一服务端 `playback` 语义，切视频先保存旧视频并隔离新上下文。 | `elp-web/src/pages/courses/CourseLearnView.vue:232`、`elp-web/src/composables/useProgressSync.ts:406` |
| CR8-04 | Low | 课程中心关键词深链、列表请求代次、空态/失败态和视频深链不完整。同步 query keyword，增加请求代次隔离，开始学习携带 `?video=`。 | `elp-web/src/pages/courses/CourseCenterView.vue:95`、`elp-web/src/pages/courses/CourseDetailView.vue:117`、`elp-web/src/pages/employee/MyLearningView.vue:32` |

### 第九轮：讲师与管理员页面

| ID | 严重度 | 发现与修复 | 主要证据 |
|---|---|---|---|
| CR9-01 | High | 章节/视频标题、排序、启停编辑缺失或未使用子资源 version。补齐 PATCH、子版本乐观锁、结构冻结提示和成功后刷新父课程版本。 | `elp-web/src/components/course/ChapterVideoTab.vue:176`、`elp-web/src/components/course/ChapterVideoTab.vue:223`、`elp-web/tests/unit/lecturer-course.spec.ts` |
| CR9-02 | High | 上传确认重试可能丢失 `videoId/uploadId` 并重新初始化，造成配额泄漏或重复对象。保留上传合同，只有直传失败才重新初始化。 | `elp-web/src/components/course/VideoUploadPanel.vue:102`、`elp-web/tests/unit/video-upload.spec.ts` |
| CR9-03 | Medium | 审核深链、用户详情抽屉的高风险操作和版本冲突处理不完整。补齐路由守卫、二次确认、当前版本写操作、操作日志和失败反馈。 | `elp-web/src/components/admin/UserDetailDrawer.vue:180`、`elp-web/src/components/admin/UserDetailDrawer.vue:243`、`elp-web/tests/unit/admin-users.spec.ts` |
| CR9-04 | Low | 讲师/管理员/测验/状态页存在重复页头页尾和主题漂移。统一全局外壳、设计 token、卡片、表格、表单、抽屉、对话框、分页、空态和响应式布局。 | `elp-web/src/styles/main.css:2`、`elp-web/src/styles/main.css:639`、`elp-web/src/App.vue:225` |

### 第十轮：跨制品与部署安全

| ID | 严重度 | 发现与修复 | 主要证据 |
|---|---|---|---|
| CR10-01 | High | 日志可能记录密码、令牌、URL 查询、SQL 参数或异常文本/堆栈。统一 JSON 日志、敏感键/文本脱敏、仅记录异常类型，数据库引擎隐藏参数。 | `elp-api/app/core/logging.py:62`、`elp-api/app/db/session.py:15`、`elp-api/tests/test_logging.py` |
| CR10-02 | High | Nginx 访问日志可能记录 query、Cookie、Authorization 和封面令牌。改为安全 JSON 日志，只记录 requestId、方法、路径、状态、字节数和耗时。 | `preparation/deploy/nginx/nginx.conf:17` |
| CR10-03 | Medium | 宿主代理环境可能拦截 MinIO/健康检查，部署配置与文档存在旧口径。为 app、MinIO、minio-init 增加 `NO_PROXY`，同步 Compose、Nginx 和 API 文档。 | `preparation/podman-compose.yml:6`、`preparation/podman-compose.yml:165`、`preparation/deploy/nginx/nginx.conf:44` |
| CR10-04 | Medium | SQL/Alembic/API/前端/Word/进度文档曾就课程就绪范围、媒体槽位、敏感课程响应和当前实现状态漂移；演示视频未忽略。新增/同步 `0004`、修正 P0 学习辅助 `200 DISABLED` 与 P1 AI `403` 语义、回读 Word V2.5，并忽略媒体文件。 | `elp-api/alembic/versions/0004_course_readiness_scope.py:6`、`preparation/企业员工学习平台_完整技术方案20261126.docx`、`.gitignore:234`、`AGENTS.md:103` |

## 4. 全接口与全页面可达矩阵

### 4.1 后端接口

- 从真实运行服务读取 `/openapi.json`，共 **80 个唯一操作**。
- 执行 **84 个用例**：84 通过，0 跳过。
- `POST /api/v1/courses/{courseId}/ai/questions` 已使用 GLM-5.3-Flash 执行真实调用，验证回答、6 条引用、免责声明与 `degraded=false`。
- 覆盖认证、用户、分类、课程、章节、视频、上传、封面、审核、学习会话、Range、进度、十分制一次性评分、无限评论、作者自回复、多条讲师回复、评论处置、测验、统计、用户管理和操作日志。
- 报告：`docs/evidence/api-matrix-20261130.md`、`docs/evidence/api-matrix-20261130.json`。

### 4.2 前端页面

- 从路由模块提取 **30 条已注册路由**（含状态页与 catch-all）。
- 真实 Web 容器未登录矩阵 **30/30 PASS**：受保护路由跳转 `/login`，`/403`、`/404`、`/network-error` 可达，未知 P2 路径正确进入 404。
- 认证态页面由 33 个 Vitest 文件、368 项测试覆盖登录、权限并集、强制改密、课程学习、测验、讲师和管理员页面；真实 Web 容器完成 23 个角色页面 DOM 回归、AI 抽屉、改密密码框、测验恢复与 1440×900 无溢出检查，并完成十分制评分、无限评论、作者自回复、多条讲师回复与管理员隐藏/恢复的认证态浏览器流程。
- 报告：`docs/evidence/frontend-route-matrix-20261130.md`。
- 未附着 Native Browser viewport，未声明认证态截图、Edge、读屏或 200% 缩放人工验收完成。

## 5. 真实服务与自动化验证

| 验证 | 结果 |
|---|---|
| 后端主集 | 482 passed，2 skipped |
| 分类真实 MariaDB 专项 | 26 passed |
| 用户管理真实 MariaDB 专项 | 17 passed |
| 后端合计 | 525 passed，2 skipped |
| 课程/目录契约 | 58 passed |
| Ruff | All checks passed |
| mypy | 140 source files，无问题 |
| 前端 Vitest | 33 文件，368 passed |
| 前端 type-check | 通过 |
| 前端 production build | 通过 |
| 五角色真实业务闭环 | 15 项通过（含本地 ASR、GLM 摘要/时间戳/实时问答、独立评分与无限评论） |
| 全接口矩阵 | 84 passed，0 skipped，80 个唯一操作 |
| 前端路由矩阵 | 30/30 passed |
| Nginx 配置与代理 | 通过 |
| Word 保存后回读与结构检查 | 一致，0 issues |
| 证据 JSON / Markdown 表格 / 密钥扫描 | 通过 |
| `git diff --check` | 通过 |

真实环境使用独立 `elp_e2e_20261129` MariaDB 13.0.2 库和 `elp-e2e-media` 私有 Bucket，未触碰现有 `elp` 演示库。测试账号直接入库，密码仅存测试进程内存；演示视频前 20 秒完成真实上传、Worker 元数据/封面、Range 播放和进度完成验证。CR-11 另使用项目下 8 个小视频完成 FFmpeg→MLX Whisper→GLM 分块摘要/重点时间戳全链路，27 条问答中 22 条带合法时间戳，敏感课程 AI 日志为 0。

## 6. 跨制品同步结果

- 数据库：canonical SQL、Alembic `0001`～`0006`、数据库文档和约束测试一致；基线为 26 表、248 字段、52 触发器、6 视图，`course_ratings` 支持 1～10 分一次性评分，自引用 `course_comments` 支持无限评论、多条讲师回复和作者自回复。
- API：课程就绪范围、媒体终态槽位、敏感课程 P0/P1 响应语义和真实测验能力已同步。
- 前端：路由清单、权限守卫、敏感课程入口、进度同步、章节/视频编辑和上传重试契约已同步。
- Word：技术方案升级为 V2.7，CR-10 保存时版本为 `f096533a1f42231bc8711b013a62ddf67e130b920ed1808fd6ce595c29eb75f6`；登录页页头同步后版本为 `92f5e95ffbc0c79c73f065543a85f30e470b1e2381be3e77e527fbdf5dd1d598`，上中下布局与 GLM 时间戳同步后版本为 `ac217dbef584621087575bc07b038fc90e98dfa0e20a6abce41af232f15ee47d`，D-057 内容变更重建同步后版本为 `b82a19df22bc96afa22bdad1fa2790b5236e0ddf4a16321406995c154eb4876d`，D-058 Worker 瞬时冲突恢复同步后版本为 `7b74730b36ff79b04b9a6dc63bfd6b9c45ba1b0092d66e6ca85cada6cf704653`，CR-12 评分/评论区拆分同步后版本为 `411fcdc1de9282354ec1d3124b65786a62e6e6b10f7f3a76d02245c43ce7e693`，CR-13 播放页修复与十分制评分同步后版本为 `401165dd1e741677261cdf3ce4723b06c455a8eefb7e9add13b8945e76118542`；保存后回读一致且 `check_document` 均为 0 项。
- 部署：Nginx 安全日志、CORS `If-None-Match`、Compose `NO_PROXY` 和单 API 进程限制已同步。
- 进度：`docs/PROGRESS.md` 记录 D-051 敏感课程响应口径澄清、D-057 内容变更重建契约、D-058 瞬时冲突恢复、D-059/CR-12 评分评论拆分和 D-060/CR-13 播放页修复最终证据。

## 7. 残余风险与未验收项

1. **AI 密钥轮换**：密钥曾意外出现在工具输出，已停止传播；用户应在正式演示或提交前轮换，报告不记录密钥值。
2. **人工浏览器兼容验收未完成**：认证态原生 viewport、Edge、屏幕阅读器、键盘全路径和 200% 缩放仍需用户启动服务后补证。
3. **单进程限制**：在限流与 CSRF 重放状态改为共享存储前，API 必须保持 `API_WORKERS=1`。
4. **测试数据保留**：临时审查数据库已清理；独立 E2E 库和 Bucket 保留供用户复核。
5. **未提交 Git**：所有改动保留在工作树，未创建提交、未推送、未打标签。

## 8. 交付物

- `docs/evidence/code-review-10-rounds.md`
- `docs/evidence/cr11-final-report.md`
- `docs/evidence/cr12-final-report.md`
- `docs/evidence/ui-refactor-20261130.md`
- `docs/evidence/glm-flow-20261130.md`
- `docs/evidence/business-e2e-20261130.md`
- `docs/evidence/business-e2e-20261130.json`
- `docs/evidence/api-matrix-20261130.md`
- `docs/evidence/api-matrix-20261130.json`
- `docs/evidence/frontend-route-matrix-20261130.md`
- `preparation/scripts/e2e/business_flow_20261130.py`
- `preparation/scripts/e2e/api_matrix_20261130.py`
- `elp-api/alembic/versions/0004_course_readiness_scope.py`
- `elp-api/alembic/versions/0005_split_ratings_comments.py`
- `elp-api/alembic/versions/0006_rating_ten_and_self_reply.py`
- `docs/evidence/cr13-final-report.md`
- `docs/evidence/cr13-ui-20261130.png`
- `docs/evidence/cr13-ai-drawer-20261130.png`
