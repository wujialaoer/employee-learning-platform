# 企业员工学习平台核心功能测试用例与实测报告（任务书 1222 基线）

> **编制依据**：`preparation/吴振禾毕业论文（设计）任务书1222.docx`、`preparation/吴振禾开题报告1222.docx` 及 1222 收缩版前后端/数据库设计文档  
> **实测日期**：2026-12-25  
> **适用用途**：毕业论文《系统测试》章节正文表格、答辩验收核对及自动化回归追溯

---

## 1. 测试环境与系统基线

| 项目 | 实测配置 / 基线 |
|---|---|
| 后端运行环境与测试框架 | Python 3.14.10、FastAPI、SQLAlchemy、PyMySQL、pytest 9.2.0、ruff、mypy |
| 前端运行环境与测试框架 | Node.js 26 LTS、Vue 3、TypeScript、Element Plus、Vite 7.3.8、Vitest 4.1.12 |
| 数据库与迁移基线 | MariaDB 13.0.2（`utf8mb4_0900_ai_ci`、`+00:00`）、Alembic head `0008_contract_1222_core`（19 张业务表 / 188 字段 / 38 命名触发器 / 5 读模型视图） |
| 私有对象存储 | Silo（`pgsty/silo:RELEASE.2026-11-12T00-00-00Z`，兼容 S3，私有 Bucket，仅放通 `raw/*` 与 `covers/*`） |
| 接口与路由基线 | 后端 OpenAPI 精确 43 路径 / 53 核心操作 / 12 项核心权限；前端 23 个独立页面 / 24 条显式核心路由 |
| 范围红线校验 | 零 AI 辅助/实时问答、零选做测验、零敏感性分级、零用户/账号管理后台、零 `/profile` 编辑、零趋势/学员明细、零课程或视频完成百分比 |

---

## 2. 自动化测试总览与汇总结果

| 测试维度 | 执行命令 | 实测结果 | 备注 |
|---|---|---|---|
| 后端 1222 七项核心专项测试 | `DATABASE_URL='mariadb+pymysql://root@127.0.0.1:13306/elp_w3b_test?charset=utf8mb4' uv run pytest -v tests/test_1222_core_acceptance.py` | **14 passed**（`BE-01`～`BE-14`） | 覆盖任务书 7 项核心测试正反向场景 |
| 后端全量主集 + 分类专项 | `bash preparation/scripts/test/backend_tests.sh` | **416 passed**（主集 390 + 分类 26，2 项集成默认跳过） | 隔离 MariaDB 13.0.2（`127.0.0.1:13306`） |
| 后端真实服务集成测试 | `P0_INTEGRATION=1 uv run pytest -s tests/integration`（D-075 实测） | **2 passed** | 真实 MariaDB + Silo + FFmpeg 全链路 |
| 后端静态检查与模型一致性 | `uv run ruff check .`、`uv run mypy app`、`python preparation/scripts/test/models_vs_sql.py` | **0 errors / 0 差异** | 119 个源码文件、19 表 / 188 字段完全一致 |
| 前端 1222 七项核心专项测试 | `npx vitest run tests/unit/core-acceptance-1222.spec.ts` | **14 passed**（`FE-01`～`FE-14`） | 覆盖任务书 7 项核心测试页面与交互契约 |
| 前端全量单元测试与构建 | `npm run type-check`、`npm test`、`npm run build` | **24 文件 285 passed**；`vue-tsc` 0 错；`vite build` 通过 | 1877 个模块完成生产构建 |
| 数据库安装、约束与演示校验 | `install.sql`×2、`01_smoke.sql`、`02_constraints.sql`、`03_restore_integrity.sql`、`test_demo_scripts.py`（D-075 实测） | **全部 PASSED**；演示脚本 **21 passed** | 全新库与 0007→0008 升级路径一致 |

> **说明**：以上均为可重复执行的自动化验证实测结果；浏览器人工视觉走查（Chrome/Edge 1280～1440、200% 缩放、键盘焦点与读屏检查）需由用户在可见浏览器窗口独立补证。

---

## 3. 任务书 1222 七项核心测试用例明细（28 项前后端映射）

下文按《吴振禾毕业论文（设计）任务书1222.docx》规定的 **7 项核心测试** 逐项列出 **14 项后端测试用例（`BE-01`～`BE-14`）** 与 **14 项前端测试用例（`FE-01`～`FE-14`）**，每项均与可执行自动化测试函数一一对应。

### 3.1 测试域一：登录认证与首次登录强制改密

| 用例编号 | 端别 | 测试场景 | 前置条件 | 输入与操作步骤 | 预期结果 | 实测结果 | 自动化测试映射 |
|---|---|---|---|---|---|---|---|
| `BE-01` | 后端 | CSRF 登录认证与首次登录强制改密拦截 | 存在 `must_change_password=1` 的预置员工账号；匿名会话未登录 | 1. 匿名调用 `GET /api/v1/auth/csrf` 获取 CSRF Token；<br>2. 携带 `X-CSRF-Token` 提交 `POST /api/v1/auth/login`；<br>3. 未改密直接请求 `GET /api/v1/courses` 与 `GET /api/v1/me/learning/dashboard`；<br>4. 请求白名单接口 `GET /api/v1/users/me`。 | 登录返回 `200` 且 `mustChangePassword=true`；业务接口均返回 `403 FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED`；白名单 `GET /users/me` 返回 `200`。 | **通过** | `elp-api/tests/test_1222_core_acceptance.py::test_be01_login_with_csrf_and_force_change_password_blocks_business_apis` |
| `BE-02` | 后端 | 强制改密成功后旧会话失效与业务接口解锁 | 同一账号已存在两个登录会话（会话 A 与会话 B），均处于强制改密态 | 1. 在会话 A 调用 `POST /api/v1/users/me/password` 提交符合策略的新密码；<br>2. 使用会话 B 请求 `GET /api/v1/users/me`；<br>3. 使用新密码重新登录并请求 `GET /api/v1/courses`。 | 改密返回 `200`；原会话 B 返回 `401 UNAUTHENTICATED`（旧会话已吊销）；新密码登录后 `mustChangePassword=false` 且课程列表返回 `200`。 | **通过** | `elp-api/tests/test_1222_core_acceptance.py::test_be02_password_change_invalidates_old_session_and_unlocks_apis` |
| `FE-01` | 前端 | 登录页（`PUB-01`）CSRF 初始化与入口合规校验 | 处于未登录态，挂载 `LoginView` | 1. 渲染 `/login` 页面；<br>2. 断言自动调用 `fetchCsrfToken()`；<br>3. 检查页面文案与 DOM 元素。 | 仅呈现工号/密码登录表单，不存在“注册”“忘记密码”“第三方登录”“切换角色”等范围外入口。 | **通过** | `elp-web/tests/unit/core-acceptance-1222.spec.ts::FE-01` |
| `FE-02` | 前端 | 首次登录强制改密路由守卫与 `COM-01` 密码框规范 | 已登录且 `mustChangePassword=true` | 1. 导航至 `/courses` 业务路由；<br>2. 渲染 `ChangePasswordView` 并检查密码输入框与交互元素。 | 路由守卫强制重定向至 `/change-password?redirect=/courses`；页面包含 3 个 `type="password"` 输入框且均无显隐切换按钮、无个人资料编辑入口。 | **通过** | `elp-web/tests/unit/core-acceptance-1222.spec.ts::FE-02` |

### 3.2 测试域二：角色权限与资源归属校验（含越权访问拦截）

| 用例编号 | 端别 | 测试场景 | 前置条件 | 输入与操作步骤 | 预期结果 | 实测结果 | 自动化测试映射 |
|---|---|---|---|---|---|---|---|
| `BE-03` | 后端 | 三角色模块权限隔离与写操作 CSRF 强制校验 | 已登录员工、讲师 A、管理员账号 | 1. 员工访问 `/admin/dashboard` 与 `/management/courses`；<br>2. 讲师访问 `/admin/course-audits` 与 `POST /admin/categories`；<br>3. 纯管理员访问学员端 `/me/learning/dashboard`；<br>4. 管理员不带 `X-CSRF-Token` 创建分类。 | 跨角色模块越权全部返回 `403 FORBIDDEN`（管理员不自动拥有学员权限）；缺少 CSRF 的写请求返回 `403 CSRF_TOKEN_MISSING`。 | **通过** | `elp-api/tests/test_1222_core_acceptance.py::test_be03_role_permission_isolation_and_csrf_enforcement` |
| `BE-04` | 后端 | 讲师资源归属隔离与 `404` / `403` 防枚举边界 | 讲师 A 拥有 1 门 `DRAFT` 与 1 门 `PUBLISHED` 课程；已登录讲师 B 与员工 | 1. 讲师 B 尝试查看/编辑讲师 A 的草稿课程（管理端接口）；<br>2. 员工通过学员端 `GET /courses/{id}` 访问草稿课程；<br>3. 讲师 B 通过学员端访问讲师 A 已发布课程。 | 讲师 B 管理端越权返回 `404 COURSE_NOT_FOUND`（禁止资源枚举）；员工访问非公开课程返回 `404`；讲师 B 访问他人已发布课程按普通学员处理（`200`）。 | **通过** | `elp-api/tests/test_1222_core_acceptance.py::test_be04_lecturer_ownership_isolation_and_404_vs_403_boundary` |
| `FE-03` | 前端 | 1222 收缩版 24 条显式路由注册与范围外路由清零 | 创建应用路由表 `createAppRouter` | 1. 统计所有具名/显式路由路径；<br>2. 校验恢复的 `/lecturer/comments` 与 `/admin/comments`；<br>3. 校验范围外路径是否存在。 | 精确存在 24 条显式核心路由；不包含 `/profile`、`/admin/users`、`/roles`、`/quizzes` 等范围外路由。 | **通过** | `elp-web/tests/unit/core-acceptance-1222.spec.ts::FE-03` |
| `FE-04` | 前端 | 顶栏按角色隔离导航、无多余控件与跨角色 `/403` 拦截 | 分别以员工、管理员角色挂载外壳与路由守卫 | 1. 员工登录渲染 `AppShell`，检查顶栏菜单与元素；<br>2. 员工尝试访问 `/admin/course-audits`；<br>3. 核查面包屑右侧固定标注。 | 员工仅见学员端导航，顶栏无全局搜索框、铃铛通知与审批徽标；面包屑右侧显示 `内部培训 · 权限隔离 · 过程留痕`；越权路径跳转 `/403`。 | **通过** | `elp-web/tests/unit/core-acceptance-1222.spec.ts::FE-04` |

### 3.3 测试域三：课程审核（提交/通过/驳回）与下架/重新上架流转

| 用例编号 | 端别 | 测试场景 | 前置条件 | 输入与操作步骤 | 预期结果 | 实测结果 | 自动化测试映射 |
|---|---|---|---|---|---|---|---|
| `BE-05` | 后端 | 课程完整状态机流转（提交→驳回→修改重提→通过→下架→重新上架） | 讲师 A 创建含启用章节与 `READY` 视频的 `DRAFT` 课程 | 1. 讲师提交审核（`SUBMIT`）；<br>2. 管理员空原因驳回（应失败）后填写驳回原因驳回（`REJECT`）；<br>3. 讲师更新标题（递增 `version`）后重新提交并由管理员审核通过（`APPROVE`）；<br>4. 管理员下架（`OFFLINE`）后在内容未变前提下直接重新上架（`REPUBLISH`）；<br>5. 查询审核详情 `auditRecords`。 | 状态依次正确迁移 `DRAFT→PENDING_REVIEW→REJECTED→PENDING_REVIEW→PUBLISHED→OFFLINE→PUBLISHED`；空原因驳回返回 `400/422`；只追加审核记录完整包含 `SUBMIT`/`REJECT`/`APPROVE`/`OFFLINE`/`REPUBLISH`。 | **通过** | `elp-api/tests/test_1222_core_acceptance.py::test_be05_course_submit_reject_resubmit_approve_offline_republish_lifecycle` |
| `BE-06` | 后端 | 空草稿物理删除允许与非空/已发布课程删除拦截 | 讲师 A 拥有空 `DRAFT`、含章节 `DRAFT` 与 `PUBLISHED` 三门课程 | 1. 删除空 `DRAFT` 课程；<br>2. 尝试删除含章节 `DRAFT` 课程；<br>3. 尝试删除 `PUBLISHED` 课程。 | 空草稿返回 `200` 且 `deleted=true`；含章节草稿返回 `409 COURSE_NOT_EMPTY`；已发布课程返回 `409 INVALID_STATE_TRANSITION`。 | **通过** | `elp-api/tests/test_1222_core_acceptance.py::test_be06_empty_draft_delete_allowed_and_nonempty_or_published_rejected` |
| `FE-05` | 前端 | `LEC-03` 课程编辑页 3-Tab 结构与范围外字段清理 | 讲师打开草稿课程编辑页 `CourseEditView` | 1. 挂载 `CourseEditView` 并读取全部 Tab 标签；<br>2. 核查页面文本与表单项。 | 仅暴露“基本信息”“章节与视频”“预览与审核”3 个 Tab；无敏感性分级、选做测验或学习辅助配置项。 | **通过** | `elp-web/tests/unit/core-acceptance-1222.spec.ts::FE-05` |
| `FE-06` | 前端 | `ADM-03` 审核驳回必填原因、二次确认与乐观锁/幂等头透传 | 管理员打开待审核课程详情 `CourseAuditView` | 1. 点击“驳回”打开弹窗；<br>2. 未填原因时点击确认（应阻止提交）；<br>3. 填写驳回原因并确认提交，检查 API 调用参数。 | 未填原因不发请求；填写原因确认后以 `action="REJECT"`、必填 `reason`、当前 `version` 与 `Idempotency-Key` 发起请求。 | **通过** | `elp-web/tests/unit/core-acceptance-1222.spec.ts::FE-06` |

### 3.4 测试域四：私有视频按权限播放（含未授权/未发布/已下架访问拦截）

| 用例编号 | 端别 | 测试场景 | 前置条件 | 输入与操作步骤 | 预期结果 | 实测结果 | 自动化测试映射 |
|---|---|---|---|---|---|---|---|
| `BE-07` | 后端 | 已授权学员 Range 流式播放私有视频 | 已发布课程含 `READY` 私有视频；已登录员工账号 | 1. 员工携带 `Range: bytes=0-9` 请求 `GET /api/v1/courses/{courseId}/videos/{videoId}/stream`。 | 返回 `206 Partial Content`，`Content-Range: bytes 0-9/100`，响应体精确返回请求的 10 字节，由后端鉴权代理输出。 | **通过** | `elp-api/tests/test_1222_core_acceptance.py::test_be07_private_video_range_stream_for_authorized_learner` |
| `BE-08` | 后端 | 未登录、无学员权限、草稿及已下架课程播放零字节拦截 | 存在 `PUBLISHED`、`DRAFT`、`OFFLINE` 三门课程；对象存储桩函数若被调用直接断言失败 | 1. 匿名用户请求已发布视频流；<br>2. 纯管理员请求已发布视频流；<br>3. 员工请求 `DRAFT` 与 `OFFLINE` 课程视频流。 | 分别返回 `401 UNAUTHENTICATED`、`403 FORBIDDEN`、`404 COURSE_NOT_FOUND`、`404 COURSE_NOT_FOUND`；底层对象存储读取函数 0 次调用（零视频字节泄漏）。 | **通过** | `elp-api/tests/test_1222_core_acceptance.py::test_be08_unauthorized_unpublished_and_offline_video_stream_returns_zero_bytes` |
| `FE-07` | 前端 | `EMP-04` 课程学习页走后端鉴权流播放且无 AI/测验入口 | 员工进入已发布课程学习页 `CourseLearnView` | 1. 挂载 `CourseLearnView`；<br>2. 检查 `<video>` 播放地址 `src` 及页面结构。 | 视频源指向 `/api/v1/courses/{courseId}/videos/{videoId}/stream`（绝不直连对象存储）；右侧仅展示章节目录，无 AI 浮球、学习辅助或测验入口。 | **通过** | `elp-web/tests/unit/core-acceptance-1222.spec.ts::FE-07` |
| `FE-08` | 前端 | `SYS-02` 404 页面展示统一不可见文案 | 学员访问未发布/已下架或不存在课程触发 `/404` | 1. 挂载 `NotFoundView`（`SYS-02`）；<br>2. 检查主提示文案与返回入口。 | 准确展示规范文案“资源不存在或不可见”，不泄露资源是否存在或所属状态。 | **通过** | `elp-web/tests/unit/core-acceptance-1222.spec.ts::FE-08` |

### 3.5 测试域五：学习进度记录（最后播放位置、断点续播）与按章节/课程汇总

| 用例编号 | 端别 | 测试场景 | 前置条件 | 输入与操作步骤 | 预期结果 | 实测结果 | 自动化测试映射 |
|---|---|---|---|---|---|---|---|
| `BE-09` | 后端 | 播放位置持久化、断点续播、重复事件幂等、超前序号与旧会话替代 | 已发布课程；员工创建学习会话 1 | 1. 提交 `sequence=1` 时钟锚点与 `sequence=2`（`positionSec=25`, `watchedDeltaSec=25`）；<br>2. 用相同 `eventId` 重放 `sequence=2`；<br>3. 提交超前序号 `sequence=6`；<br>4. 创建新会话 2 检查续播位置；<br>5. 用旧会话 1 提交 `sequence=3`。 | 首次应用返回 `APPLIED`、`positionSec=25`、`nextSequence=3`；重放返回一致快照不重复累计；超前返回 `409 SEQUENCE_CONFLICT`；新会话 `recommendedStartSec=25` 且 `nextSequence=3`；旧会话返回 `409 SESSION_SUPERSEDED`。 | **通过** | `elp-api/tests/test_1222_core_acceptance.py::test_be09_progress_checkpoint_resume_idempotency_and_sequence_conflict` |
| `BE-10` | 后端 | 两章节视频完成汇总至课程完成、完成不回退与全链路零百分比 | 已发布课程含 2 章共 2 个 10s 视频 | 1. 观看第一章视频至 9s（达到 90% 阈值），查询课程详情；<br>2. 从头重播第一章视频（`positionSec=2`）；<br>3. 观看完成第二章视频，查询课程详情与 `GET /me/learning/courses?tab=completed`。 | 第一章完成后课程汇总为 `IN_PROGRESS`（`1/2`）；重播后视频仍为 `COMPLETED`（不回退）；第二章完成后课程汇总为 `COMPLETED`（`2/2`、`action="REVIEW"`）且含分类信息；全部响应无任何百分比字段。 | **通过** | `elp-api/tests/test_1222_core_acceptance.py::test_be10_chapter_course_rollup_completion_never_reverts_and_no_percentages` |
| `FE-09` | 前端 | `EMP-04` 已完成视频默认从头播放并提供“继续上次位置”次要入口 | 会话接口返回 `playback.mode="FROM_START"`、`recommendedStartSec=0`、`resumePositionSec=185` | 1. 挂载 `CourseLearnView`；<br>2. 检查初始播放定位与次要恢复按钮文案。 | 已完成视频默认从 `0` 秒起播，同时呈现次要按钮“继续上次位置 03:05”供学员主动跳转。 | **通过** | `elp-web/tests/unit/core-acceptance-1222.spec.ts::FE-09` |
| `FE-10` | 前端 | `EMP-05` 我的学习展示分类、已完成视频数、“复习课程”且无百分比 | 员工存在已完成课程（`completedVideoCount=4, totalVideoCount=4, action="REVIEW"`） | 1. 挂载 `MyLearningView`；<br>2. 检查卡片信息、操作按钮及全文是否出现 `%`。 | 正确显示课程分类名称、`4 / 4` 已完成视频计数与“复习课程”按钮；页面无 `%` 符号与完成率进度条。 | **通过** | `elp-web/tests/unit/core-acceptance-1222.spec.ts::FE-10` |

### 3.6 测试域六：评价隐藏与恢复（公开列表、多层回复联动、平均评分排除与重计）

| 用例编号 | 端别 | 测试场景 | 前置条件 | 输入与操作步骤 | 预期结果 | 实测结果 | 自动化测试映射 |
|---|---|---|---|---|---|---|---|
| `BE-11` | 后端 | 1～10 分一次性评分、多条评论、3 层嵌套回复与“讲师回复”标识 | 讲师 A 的已发布课程；已登录员工、讲师 A、讲师 B | 1. 员工提交 9 分评分后再次提交评分（应拦截）；<br>2. 员工连续发布 2 条根评论；<br>3. 讲师 A 回复评论 1（L1）→ 员工回复 L1（L2）→ 讲师 B 回复 L2（L3）；<br>4. 查询公开评论列表。 | 重复评分返回 `409 RATING_ALREADY_EXISTS`；允许同用户多条评论与 3 层嵌套回复；仅本人课程讲师 A 的回复 `isLecturerReply=true`，其他讲师 B 按普通学员处理（`isLecturerReply=false`）。 | **通过** | `elp-api/tests/test_1222_core_acceptance.py::test_be11_rating_comment_multilevel_replies_and_lecturer_badge` |
| `BE-12` | 后端 | 管理员隐藏与恢复根评论（回复子树联动、平均评分排除与重计） | 员工（评分 2 分 + 根评论 + 2 层回复）与讲师 B（评分 10 分 + 根评论）已评价；初始 `ratingCount=2, averageRating=6.0` | 1. 管理员 `HIDE` 员工根评论（必填原因）；<br>2. 查询公开评价摘要与公开评论列表；<br>3. 查询管理端评价列表；<br>4. 管理员 `RESTORE` 该根评论并复查公开摘要与评论列表。 | 隐藏后公开列表同时隐藏根评论及其整棵多层回复子树，公开统计变为 `ratingCount=1, averageRating=10.0`（管理端仍可见该评论及隐藏状态）；恢复后公开列表重新展示根评论与完整子树，统计重计为 `ratingCount=2, averageRating=6.0`。 | **通过** | `elp-api/tests/test_1222_core_acceptance.py::test_be12_hide_and_restore_sync_public_subtree_and_average_rating` |
| `FE-11` | 前端 | `CommentReplyTree` 多层回复纯文本防 XSS 渲染与“讲师回复”徽标 | 构造含 `<img src=x onerror=alert(1)>` 的 2 层嵌套回复树，其中一层 `isLecturerReply=true` | 1. 挂载 `CommentReplyTree`；<br>2. 检查 DOM 中是否存在注入 `<img>` 标签；<br>3. 检查纯文本展示与“讲师回复”标签。 | 恶意 HTML 仅按纯文本转义展示（0 个注入 `<img>` 标签）；本人讲师回复展示“讲师回复”徽标，多层缩进结构清晰。 | **通过** | `elp-web/tests/unit/core-acceptance-1222.spec.ts::FE-11` |
| `FE-12` | 前端 | `ADM-06` 评价隐藏/恢复弹窗二次确认与评分重计提示 | 管理员打开评价内容管理页 `AdminCommentsView` | 1. 对可见根评论触发隐藏弹窗，核查评分排除提示与必填原因校验；<br>2. 对已隐藏根评论触发恢复弹窗，核查“重新计入平均评分”提示并提交。 | 隐藏弹窗提示子回复一并隐藏且暂不计入平均评分；恢复弹窗明确提示“重新公开并重新计入平均评分”，提交时携带 `moderationVersion` 与 `Idempotency-Key`。 | **通过** | `elp-web/tests/unit/core-acceptance-1222.spec.ts::FE-12` |

### 3.7 测试域七：学习统计口径（管理员全量、讲师仅本人课程、无课程完成百分比）

| 用例编号 | 端别 | 测试场景 | 前置条件 | 输入与操作步骤 | 预期结果 | 实测结果 | 自动化测试映射 |
|---|---|---|---|---|---|---|---|
| `BE-13` | 后端 | 管理员全量 vs 讲师仅本人课程统计口径与 `range=all` 对账 | 讲师 A 课程有 1 名完成学员 + 评分 8；讲师 B 课程有 1 名学习中学员 + 评分 10 | 1. 管理员与讲师 A 分别调用 `GET /api/v1/management/statistics/overview?range=all` 与 `GET /api/v1/management/statistics/courses?range=all`；<br>2. 对比学习人数、学习中/完成人数、已完成视频数、评分数、平均分及课程列表归属与字段。 | 管理员返回全量（2 门课、2 人次、1 学习中、1 完成、平均分 9.0）；讲师 A 仅返回本人课程（1 门课、1 完成、平均分 8.0）；课程列表含 `category` 与 `status`。 | **通过** | `elp-api/tests/test_1222_core_acceptance.py::test_be13_statistics_admin_all_vs_lecturer_own_and_range_all` |
| `BE-14` | 后端 | 统计接口零完成百分比红线、员工无权访问与范围外统计路由下线 | 已登录管理员、讲师 A、员工 | 1. 递归扫描概览与课程统计 JSON 键名；<br>2. 员工请求统计接口；<br>3. 管理员请求已收缩移除的 `/trends` 与 `/learners` 路径。 | 全部统计响应不含任何 `percent`/`completionRate` 字段；员工访问返回 `403 FORBIDDEN`；已移除的趋势/学员明细路径均返回 `404`。 | **通过** | `elp-api/tests/test_1222_core_acceptance.py::test_be14_statistics_never_exposes_completion_percentage_and_denies_employee` |
| `FE-13` | 前端 | `ADM-07` 学习数据统计仅展示纯人数分布、无趋势图/学员明细/百分比 | 管理员访问 `AdminStatisticsView` | 1. 挂载 `AdminStatisticsView`；<br>2. 检查核心指标卡片、状态分布组件与课程统计表。 | 展示平台总学习人数、学习次数、学习中/完成人数、已完成视频总数、评分数与平均评分；状态分布仅展示人数计数，无趋势图、无“查看学员”抽屉、全文无 `%`。 | **通过** | `elp-web/tests/unit/core-acceptance-1222.spec.ts::FE-13` |
| `FE-14` | 前端 | `LEC-06` 讲师课程统计仅本人课程范围且无趋势/明细/百分比 | 讲师访问 `LecturerStatisticsView` | 1. 挂载 `LecturerStatisticsView`；<br>2. 检查展示数据与页面文案。 | 仅请求并展示讲师本人课程统计口径（含分类与状态），无趋势折线/趋势表、无学员明细入口、全文无 `%`。 | **通过** | `elp-web/tests/unit/core-acceptance-1222.spec.ts::FE-14` |

---

## 4. 测试结论

1. **核心目标覆盖度**：任务书 1222 规定的 **7 项核心测试** 已实现后端（`BE-01`～`BE-14`）与前端（`FE-01`～`FE-14`）双端全覆盖，28 项专项验收用例全部实测通过，并与全仓既有自动化测试（后端 416 + 2 集成 = 418 项，前端 285 项，数据库安装/约束/恢复与演示脚本 21 项）共同形成完整回归防线。
2. **范围红线合规性**：经 OpenAPI 契约测试、前端路由测试与专项断言核验，系统严格收敛在 1222 核心闭环范围内，未残留任何 AI、测验、敏感性分级、账号后台、统计趋势/学员明细或课程完成百分比输出。
3. **待补人工签核项**：可见桌面浏览器（Chrome / Edge，1280～1440 及 200% 缩放）人工视觉走查与键盘/读屏无障碍验收待项目负责人现场演示确认。
