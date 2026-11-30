# P0 核心任务并行执行拆分

> 基线日期：2026-11-27
> 适用范围：P0-01～P0-22，十周核心闭环。
> 本文件是执行拆解，不是第二份任务范围或进度表。
> 历史说明：P0-16A/B/C 的“评价正文 + 一条回复”拆解已由 CR-12 的独立评分、无限评论和多条讲师回复契约取代；当前口径以 `AGENTS.md`、API/数据库/前端文档和 `docs/evidence/cr12-final-report.md` 为准。

## 1. 权威边界与使用规则

- 任务范围、父任务依赖和验收标准以 [TASKS.md](TASKS.md) 为准；本文件只把父任务拆成可独立开发、测试和合并的工作包。
- 任务状态、证据、阻塞和决策仍只在 [PROGRESS.md](PROGRESS.md) 维护；不得在本文件记录 `DOING/DONE` 代替进度更新。
- 业务契约以 [AGENTS.md](../AGENTS.md)、[API 接口设计](../preparation/企业员工学习平台_后端API接口设计.md)、[前端页面规划](../preparation/企业员工学习平台_前端页面规划.md) 和[数据库设计](../preparation/企业员工学习平台_数据库设计20261126.md) 为准。
- 父任务的全部工作包完成，且父任务验收标准通过后，才能在 `PROGRESS.md` 将父任务标记为 `DONE`。
- 不引入 P1/P2：实时 AI 问答、测验、用户管理、单学员跨课程明细、公告、部门、推荐、证书、积分、转码、直播、HLS、DRM、Redis、Kubernetes 均不在本文件内。
- 当前 `PR-09` 为 `REVIEW`；得到用户最终确认前，只允许做契约冻结、测试设计和本地准备，不把 P0 标记为已启动。

## 2. 并行判定方法

### 2.1 依赖类型

| 标记 | 含义 | 完成要求 |
|---|---|---|
| `G0` | P0 启动门禁 | `PR-09` 最终确认；共享契约、接口桩和文件所有者已冻结 |
| 开发前置 | 开始编码前必须已合并的代码或接口 | 前置工作包可被当前工作包直接导入或调用 |
| 联调前置 | 可先用 mock/契约测试并行开发 | 当前工作包验收前，前置代码必须合并并完成真实联调 |
| `—` | 无额外前置 | 仍需满足父任务依赖和全局质量门禁 |

父任务依赖自动继承。本表中的“联调前置”只列需要特别指出的直接门禁，不重复展开全部传递依赖。

### 2.2 可并行与不可并行

满足以下条件才可并行：

1. 两个工作包不修改同一文件，或已把共享逻辑提取为单一所有者维护的接口模块。
2. API 路径、DTO、错误码、状态机和数据库约束已冻结，不依赖彼此尚未决定的业务口径。
3. 一个工作包的失败不会要求回滚另一个工作包已提交的代码。
4. 合并后能独立运行该工作包的单元/接口/组件测试。

以下内容不得按“低耦合”强行并行：

- Session、CSRF、强制改密和会话轮换必须由同一事务边界负责。
- 课程提交/审核通过必须复用同一就绪校验器，不能各写一套规则。
- 进度事件的事务顺序、行锁、全局 `sequence` 和幂等只能有一个整合所有者。
- 学习页播放器与进度同步可并行开发组件，但同一页面整合只能由一名所有者完成。
- P0 最终验收、缺陷关闭和版本冻结必须串行收口。

### 2.3 执行域

| 代码 | 执行域 | 主要目录 |
|---|---|---|
| `BE` | 后端 API、服务、模型与 schema | `elp-api/app/api/v1/`、`app/services/`、`app/models/`、`app/schemas/` |
| `WRK` | Worker、媒体处理、对象清理 | `elp-api/app/worker.py`、`app/services/media/` |
| `FE` | 前端页面、组件、composable 与 API 封装 | `elp-web/src/` |
| `QA` | 契约、集成、安全、性能与浏览器验收 | `elp-api/tests/`、`elp-web/tests/` |
| `OPS` | 演示数据、部署与验收证据 | `preparation/`、容器与运维脚本 |

## 3. 启动门禁 G0

G0 是协调活动，不新增业务范围，也不占用新的父任务 ID。开始并行开发前完成：

- [ ] 用户确认 `PR-09`，允许进入 P0。
- [ ] 冻结认证/Session 上下文、权限服务和 `users/me` 响应契约。
- [ ] 冻结课程状态机、审核就绪规则、媒体任务状态和封面派生字段规则。
- [ ] 冻结学习会话、进度事件、`nextSequence`、有效观看计算和完成阈值接口。
- [ ] 冻结评价、回复、处置版本和统计数据范围 DTO。
- [ ] 冻结前端 API 类型、用户 Store、权限 Guard、通用错误/确认/空态组件接口。
- [ ] 指定共享文件整合所有者；每个工作包只拥有第 6 节列出的文件。
- [ ] 确认 Q-02 的 ASR/AI 服务方案；未确认时允许先实现适配器和失败降级，但不得伪造真实服务验收结果。
- [ ] 确认数据库仍保持 26 表、248 字段、52 触发器、6 视图；本拆解默认不需要结构变更。

## 4. 工作包总表

### 4.1 认证、权限与基础管理

| 工作包 | 父任务 | 域 | 交付与文件边界 | 开发前置 | 联调前置 | 波次 |
|---|---|---|---|---|---|---|
| P0-01A | P0-01 | BE | 认证后端：预登录 CSRF、Session、登录/退出、Argon2id、限流、强制改密、旧会话失效与轮换；`auth.py`、`services/auth*.py`、`core/security.py`、认证测试 | G0 | — | W1 |
| P0-02A | P0-02 | FE | 登录页与强制改密页：CSRF 内存更新、错误态、深链回跳；`LoginView.vue`、`ChangePasswordView.vue`、`api/auth/`、认证组件 | P0-01A | P0-03A | W2 |
| P0-02B | P0-02 | FE | 个人资料、主动改密与退出：显示名称乐观锁、版本冲突、退出清理；`ProfileView.vue`、`api/profile/`、个人中心组件 | P0-03A | P0-01A | W3 |
| P0-03A | P0-03 | BE | 权限并集、`users/me`、`homePath`、个人资料更新、强制改密白名单；`users.py`、`services/permissions.py`、`services/profile.py` | P0-01A | — | W2 |
| P0-03B | P0-03 | FE | 权限 Store、路由 Guard、按钮权限、刷新恢复、403/404 与站内回跳；`stores/user.ts`、`router/`、`composables/usePermission.ts` | P0-03A | P0-02A | W3 |
| P0-04A | P0-04 | BE | 分类查询与管理：启用/停用、排序、乐观锁、历史关联保留；`categories.py`、`services/categories.py`、分类测试 | P0-03A | — | W3 |
| P0-04B | P0-04 | BE | 课程 CRUD、敏感性、状态权限、资源归属、课程结构冻结映射；`management_courses.py`、`services/courses.py`、课程测试 | P0-03A | P0-04A | W3 |

### 4.2 讲师管理、章节上传与媒体 Worker

| 工作包 | 父任务 | 域 | 交付与文件边界 | 开发前置 | 联调前置 | 波次 |
|---|---|---|---|---|---|---|
| P0-05A | P0-05 | FE | 讲师工作台、我的课程、课程基本信息编辑与状态操作矩阵；讲师页面、课程列表/编辑组件、`api/management/courses.ts` | P0-04B | P0-04A | W4 |
| P0-05B | P0-05 | FE | 课程预览页与可复用预览区；`CoursePreviewView.vue`、`components/course/CoursePreview*.vue` | P0-04B | P0-13B、P0-08B、P0-08C | W4 |
| P0-06A | P0-06 | BE | 章节/视频 CRUD、排序启停、元数据只读、删除清理、配额释放、学习历史冻结；`curriculum.py`、`services/curriculum.py`、`services/video_quota.py` | P0-04B | — | W4 |
| P0-06B | P0-06 | BE | presigned POST 初始化、对象校验、上传确认、幂等、`media_jobs` 入队；`video_uploads.py`、`services/uploads.py`、`services/idempotency.py` | P0-06A | — | W5 |
| P0-07A | P0-07 | FE | 课程编辑页章节/视频标签、FormData 单次上传、真实进度、配额、失败新幂等键重传；`VideoUploadPanel.vue`、`api/media/upload.ts` | P0-05A | P0-06A、P0-06B | W5 |
| P0-07B | P0-07 | FE | 视频处理状态轮询、元数据只读展示、封面加载与 404/410 回退；`VideoProcessingStatus.vue`、`CourseCoverImage.vue`、`api/media/status.ts` | P0-07A | P0-08B、P0-08C | W6 |
| P0-08A | P0-08 | WRK | Worker 队列骨架：原子领取、重试、终态保护、心跳、24 小时上传清理、孤儿对象重试清理；`worker.py`、`services/media_queue.py`、`services/object_cleanup.py` | G0 | P0-06A、P0-06B | W5 |
| P0-08B | P0-08 | WRK | FFmpeg/ffprobe 元数据：时长/宽/高、READY 写入与冻结、失败不回退；`services/media/metadata.py`、元数据测试 | P0-08A | P0-06B | W6 |
| P0-08C | P0-08 | WRK/BE | 自动封面、占位图、封面刷新、鉴权读取、ETag/304/404/410 与缓存头；`services/media/covers.py`、`files.py`、封面测试 | P0-08A | P0-08B、P0-04B | W6 |
| P0-08D | P0-08 | WRK | 视频转音频、ASR、转写清洗分段、临时文件清理、 provider 适配；`services/media/transcription.py`、`services/providers/asr.py` | P0-08A | P0-08B | W6 |
| P0-08E | P0-08 | WRK/BE | 摘要、预置问答、来源引用、学习辅助读取、敏感性三层阻断与失败降级；`services/media/assistance.py`、`learning_assist.py`、`services/providers/ai.py` | P0-08A、P0-08D | P0-08B、P0-04B | W7 |

### 4.3 审核、课程浏览与学习进度

| 工作包 | 父任务 | 域 | 交付与文件边界 | 开发前置 | 联调前置 | 波次 |
|---|---|---|---|---|---|---|
| P0-09A | P0-09 | BE | 课程就绪校验器：启用章节/READY 视频/处理中/失败/元数据/封面；`services/course_readiness.py`、纯函数测试 | P0-08B、P0-08C、P0-08E | — | W8 |
| P0-09B | P0-09 | BE | 提交审核、通过/驳回、下架/重新上架、不可变审核记录、版本复核；`course_audits.py`、`admin_course_status.py`、`services/course_audit.py` | P0-09A | P0-04B | W9 |
| P0-10A | P0-10 | FE | 管理员平台工作台、审核列表与状态刷新；`pages/admin/DashboardView.vue`、`CourseAuditListView.vue` | P0-09B | — | W10 |
| P0-10B | P0-10 | FE | 审核详情、通过/驳回/上下架、全部课程、分类/评价管理入口；`CourseAuditView.vue`、`AllCoursesView.vue`，复用 P0-05B 预览区 | P0-09B、P0-05B | — | W10 |
| P0-11A | P0-11 | BE | 学员课程中心/详情/目录查询：仅已发布、筛选排序分页、资源隐藏、个人状态与学习辅助状态；`course_catalog.py`、`services/course_catalog.py` | P0-04B | P0-09B | W4 |
| P0-11B | P0-11 | BE | 学习工作台与我的学习查询：继续学习、状态、已完成视频数/有效视频数；`me_learning.py`、`services/learning_dashboard.py` | P0-04B | P0-09B、P0-14C | W4 |
| P0-12A | P0-12 | FE | 课程中心、课程详情、筛选/排序/分页、目录与空/失败状态；`CourseCenterView.vue`、`CourseDetailView.vue`、课程卡片组件 | P0-11A | P0-09B | W5 |
| P0-12B | P0-12 | FE | 学员工作台与我的学习：开始/继续/复习、状态与数量展示；`EmployeeDashboardView.vue`、`MyLearningView.vue` | P0-11B | P0-09B、P0-14C | W5 |
| P0-13A | P0-13 | BE | 学习会话创建/恢复/替代、滑动 TTL、`nextSequence`；`learning_sessions.py`、`services/learning_sessions.py` | P0-11A、P0-08B | P0-09B | W7 |
| P0-13B | P0-13 | BE | 学员与预览私有视频 Range 流：鉴权、200/206/416、`If-Range`、缓存头；`video_stream.py`、`services/video_stream.py` | P0-04B | P0-08B、P0-09B | W4 |
| P0-14A | P0-14 | BE | 进度仓储与事件引擎：行锁、eventId 去重、全局 sequence、STALE/冲突、会话校验；`progress_repository.py`、`progress_events.py` | P0-13A | — | W8 |
| P0-14B | P0-14 | BE | 有效观看与完成计算纯策略：服务端时间、正向播放、倍速上限、90% 阈值、完成不回退；`progress_policy.py`、策略测试 | P0-13A | — | W8 |
| P0-14C | P0-14 | BE | 进度查询/保存 API、事务整合、课程/视频汇总、`progressVersion`；`progress.py`、`services/course_progress.py` | P0-14A、P0-14B | — | W9 |
| P0-15A | P0-15 | FE | 学习页外壳、播放器、章节目录、断点恢复、已完成重播、键盘操作；`CourseLearnView.vue`、`VideoPlayer.vue`、`ChapterDirectory.vue` | P0-13A、P0-13B、P0-14C、P0-11A | — | W10 |
| P0-15B | P0-15 | FE | 定时保存、离线队列、用户隔离、顺序重放、旧会话/序号冲突处理；`useProgressSync.ts`、`progressQueue.ts`、同步测试 | P0-13A、P0-14C | P0-15A | W10 |
| P0-15C | P0-15 | FE | 学习辅助标签、六种状态、来源引用、纯文本与免责声明；`LearningAssistPanel.vue`、`api/learningAssist.ts` | P0-08E | P0-15A | W8 |

### 4.4 评价、统计与集成验收

| 工作包 | 父任务 | 域 | 交付与文件边界 | 开发前置 | 联调前置 | 波次 |
|---|---|---|---|---|---|---|
| P0-16A | P0-16 | BE | 公开评价查询/提交、一人一课一条、可见性过滤与评分聚合；`course_reviews.py`、`services/reviews.py` | P0-11A | P0-09B | W5 |
| P0-16B | P0-16 | BE | 讲师回复：本人课程校验、一条回复、回复自身版本；`management_reviews.py`、`services/review_replies.py` | P0-16A、P0-04B | — | W6 |
| P0-16C | P0-16 | BE | 管理员隐藏/恢复、处置版本、幂等、不可变处置记录；`admin_reviews.py`、`services/review_moderation.py` | P0-16A | — | W6 |
| P0-17A | P0-17 | FE | 学员评论区、评分、提交与纯文本渲染；`CourseReviews.vue`、`api/reviews.ts` | P0-16A | — | W6 |
| P0-17B | P0-17 | FE | 讲师评价管理与回复；`LecturerReviewsView.vue`、回复组件 | P0-16B | — | W7 |
| P0-17C | P0-17 | FE | 管理员评价处置、原因必填、二次确认与列表刷新；`AdminReviewsView.vue`、处置组件 | P0-16C | — | W7 |
| P0-18A | P0-18 | BE | 统计公共范围、Asia/Shanghai 分日、概况与趋势、底表对账；`services/statistics/common.py`、`dashboards.py`、`statistics.py` | P0-14C、P0-16A | — | W10 |
| P0-18B | P0-18 | BE | 课程统计列表/单课程统计/课程学员明细、角色范围与避免 N+1；`services/statistics/courses.py`、`statistics_courses.py` | P0-18A | — | W11 |
| P0-19A | P0-19 | FE | 讲师统计与个人学习概况组件；`LecturerStatisticsView.vue`、`LearningOverview.vue` | P0-18A | — | W11 |
| P0-19B | P0-19 | FE | 管理员统计与课程学员明细抽屉；`AdminStatisticsView.vue`、`CourseLearnersDrawer.vue` | P0-18A、P0-18B | — | W12 |
| P0-20C | P0-20 | OPS | 演示脚本、虚构/脱敏种子、重复初始化与清理流程；只准备脚本与样例，不提交真实媒体、口令或密钥 | G0、PR-08 | P0-20A | W1 |
| P0-20A | P0-20 | QA/BE | 后端与 Worker 全链路契约/集成测试；`tests/integration/test_p0_flow.py` 及异常恢复用例 | BE-CORE | P0-20C | W12 |
| P0-20B | P0-20 | QA/FE | 五账号前端端到端与浏览器主路径；`elp-web/tests/e2e/`、操作证据 | FE-CORE、P0-20A | P0-20C | W13 |
| P0-21A | P0-21 | QA | 安全回归：CSRF、越权、资源隐藏、日志脱敏、XSS、敏感课程三层阻断；`tests/security/` | P0-20A、P0-20B | — | W14 |
| P0-21B | P0-21 | QA | 媒体与并发回归：Range、上传、配额、幂等、全局 sequence、重复/乱序/跨会话；`tests/media_concurrency/` | P0-20A、P0-20B | — | W14 |
| P0-21C | P0-21 | QA/FE | 性能、无障碍、Chrome/Edge、1280～1440、200% 缩放、键盘/读屏；性能与浏览器验收证据 | P0-20B | — | W14 |
| P0-22A | P0-22 | OPS/QA | 干净环境重复启动、迁移、MinIO、核心链路与恢复验收 | P0-21A、P0-21B、P0-21C | — | W15 |
| P0-22B | P0-22 | QA/OPS | 缺陷收口、验收记录、冻结版本、答辩演示脚本与证据归档；只更新 `PROGRESS.md` 和验收证据 | P0-22A | — | W16 |

### 4.5 依赖别名

为保持总表可读，以下别名只用于第 4.4 节：

- `BE-CORE`：P0-01A、P0-03A、P0-04A、P0-04B、P0-06A、P0-06B、P0-08A～P0-08E、P0-09A、P0-09B、P0-11A、P0-11B、P0-13A、P0-13B、P0-14A～P0-14C、P0-16A～P0-16C、P0-18A、P0-18B。
- `FE-CORE`：P0-02A、P0-02B、P0-03B、P0-05A、P0-05B、P0-07A、P0-07B、P0-10A、P0-10B、P0-12A、P0-12B、P0-15A、P0-15B、P0-15C、P0-17A～P0-17C、P0-19A、P0-19B。

## 5. 并行波次与关键路径

### 5.1 波次总览

波次只表示“何时可以开始编码”，不代表跳过联调前置。同一波次内优先选择不同执行域、不同文件的工作包。

| 波次 | 可并行工作包 | 并行重点 |
|---|---|---|
| W1 | P0-01A、P0-20C | 认证关键路径；同时准备演示脚本骨架 |
| W2 | P0-02A、P0-03A | 登录/改密页面与权限/个人资料后端并行 |
| W3 | P0-02B、P0-03B、P0-04A、P0-04B | 个人中心、路由守卫、分类、课程后端 |
| W4 | P0-05A、P0-05B、P0-06A、P0-11A、P0-11B、P0-13B | 讲师前端、章节视频后端、课程查询、Range 流 |
| W5 | P0-06B、P0-07A、P0-08A、P0-12A、P0-12B、P0-16A | 上传、Worker 骨架、学员页面、评价后端 |
| W6 | P0-08B、P0-08C、P0-08D、P0-07B、P0-16B、P0-16C、P0-17A | 元数据、封面、ASR、媒体状态、评价回复/处置 |
| W7 | P0-08E、P0-13A、P0-17B、P0-17C | 学习辅助、学习会话、评价管理前端 |
| W8 | P0-09A、P0-14A、P0-14B、P0-15C | 就绪校验、进度仓储/策略、学习辅助组件 |
| W9 | P0-09B、P0-14C | 审核状态机与进度事务整合 |
| W10 | P0-10A、P0-10B、P0-15A、P0-15B、P0-18A | 管理审核前端、学习页、进度同步、统计基础 |
| W11 | P0-18B、P0-19A | 课程统计与讲师/个人统计前端 |
| W12 | P0-19B、P0-20A | 管理员统计与后端全链路集成 |
| W13 | P0-20B | 五账号前端端到端与浏览器验收 |
| W14 | P0-21A、P0-21B、P0-21C | 安全、媒体并发、性能/无障碍三线回归 |
| W15 | P0-22A | 干净环境部署验收 |
| W16 | P0-22B | 缺陷收口、冻结与答辩演示 |

### 5.2 关键路径

```text
G0
→ P0-01A → P0-03A → P0-04B → P0-06A → P0-06B
→ P0-08A → P0-08B → P0-08D → P0-08E
→ P0-09A → P0-09B → P0-11A → P0-13A
→ P0-14A → P0-14C → P0-15B
→ P0-20B → P0-21C → P0-22A → P0-22B
```

并行支线：

```text
课程发布支线：P0-04A/P0-04B → P0-05A/P0-06A → P0-06B → P0-08A → P0-08C
审核管理支线：P0-09A → P0-09B → P0-10A/P0-10B
学习查询支线：P0-04B → P0-11A/P0-11B → P0-12A/P0-12B
评价统计支线：P0-11A → P0-16A → P0-16B/P0-16C → P0-18A → P0-18B → P0-19A/P0-19B
```

关键路径上的工作包优先安排经验最充分的执行者；非关键路径工作包用于填充等待时间，不得反向修改关键路径的共享契约。

## 6. 文件所有权与合并规则

### 6.1 后端与 Worker

| 文件/目录 | 所有者 | 规则 |
|---|---|---|
| `elp-api/app/api/v1/router.py`、`app/main.py` | 整合所有者 | 各工作包新建自己的路由模块；由整合所有者统一注册，禁止多人同时改入口文件 |
| `elp-api/app/core/config.py`、`core/dependencies.py`、`db/session.py` | 基础整合所有者 | 只接受必要的新增配置/依赖；媒体配置由 P0-08A 提出，统一合并 |
| `elp-api/app/models/__init__.py`、`app/schemas/__init__.py` | 基础整合所有者 | 领域模型/schema 使用独立文件；公共导出由一人维护 |
| `elp-api/app/services/idempotency.py` | P0-06B | 首个幂等实现落地后冻结接口，后续任务只调用 |
| `elp-api/app/services/permissions.py` | P0-03A | 权限代码、并集和资源归属只在此维护 |
| `elp-api/app/services/course_readiness.py` | P0-09A | 提交与审核通过共用，禁止复制规则 |
| `elp-api/app/services/progress_policy.py` | P0-14B | 有效观看/完成公式只在此维护 |
| `elp-api/app/services/progress_repository.py`、`progress_events.py` | P0-14A | 事务、行锁和 sequence 只能由该工作包修改 |
| `elp-api/app/worker.py` | P0-08A | 只负责装配队列；08B～08E 通过处理接口接入 |
| `elp-api/app/services/media/` | 08B/08C/08D/08E 各自文件 | 按工作包分文件；共享 DTO 先冻结，禁止交叉修改 |
| `preparation/database/**`、Alembic、`sql_baseline.py` | 数据库整合所有者 | 默认不改结构；确需变更时暂停并行，按 AGENTS.md 全制品同步并重跑 26/248/52/6 验证 |

### 6.2 前端

| 文件/目录 | 所有者 | 规则 |
|---|---|---|
| `elp-web/src/api/client.ts` | 基础整合所有者 | 只处理通用 credentials、CSRF、错误和会话过期；领域 API 放 `src/api/<domain>/` |
| `elp-web/src/api/types.ts` | 基础整合所有者 | 只保留通用类型；领域类型放独立文件，避免并行追加冲突 |
| `elp-web/src/stores/user.ts` | P0-03B | 认证页面调用 Store，不直接改 Store 内部 |
| `elp-web/src/router/index.ts` | P0-03B/整合所有者 | 各页面提供路由模块，由一人注册 |
| `elp-web/src/App.vue`、`main.ts`、全局样式 | 基础整合所有者 | 页面只使用既有布局和设计变量 |
| `elp-web/src/components/course/CoursePreview*.vue` | P0-05B | P0-10B 复用，不复制第二套预览逻辑 |
| `elp-web/src/composables/useProgressSync.ts`、`progressQueue.ts` | P0-15B | 播放器只调用同步接口，不自行实现 sequence 队列 |
| `elp-web/src/components/learning/LearningAssistPanel.vue` | P0-15C | 学习页只组合组件；内容纯文本渲染 |
| `elp-web/src/components/statistics/LearningOverview.vue` | P0-19A | 学员工作台可复用，统计口径由后端提供 |

### 6.3 文档与测试

- `docs/TASKS.md`、`docs/PROGRESS.md`、`AGENTS.md` 和领域设计文档只由协调所有者修改。
- 每个工作包拥有自己的测试文件，测试命名必须包含工作包或领域名，避免多人改同一测试文件。
- 共享 fixture 由协调所有者先建立；领域 fixture 放各测试目录。
- 合并顺序：接口/schema → 服务 → 路由/页面 → 集成测试；每步至少运行对应质量命令。
- 不使用 `git add .`、强推、强制重置或跳过钩子；本文件不授权提交、推送或修改共享配置。

## 7. 不可过度拆分的整合点

| 整合点 | 负责工作包 | 约束 |
|---|---|---|
| 认证事务 | P0-01A | 登录、改密、退出和轮换共享 Session/CSRF 规则 |
| 课程就绪校验 | P0-09A | 09B 只能调用，不得另写条件 |
| Worker 队列 | P0-08A | 08B～08E 不直接争抢任务或修改队列状态机 |
| 敏感课程阻断 | P0-04B、P0-08A、P0-08E | API 入队前、Worker 执行前、数据库约束三层均需验证 |
| 进度事务 | P0-14A、P0-14C | 14B 只提供纯计算，不直接写库 |
| 学习页整合 | P0-15A、P0-15B、P0-15C | 播放器、同步、辅助面板通过 props/composable 组合 |
| 统计口径 | P0-18A | 18B 和前端不得自行重算完成率或百分比 |
| 最终冻结 | P0-22B | 22A 未通过不得标记 P0 完成 |

## 8. 验收门禁

| 门禁 | 对应里程碑 | 必须满足 | 证据 |
|---|---|---|---|
| G0 | M1 后启动 | PR-09 确认；契约、文件所有者、Q-02 处理方案明确 | `PROGRESS.md` 决策与启动记录 |
| G1 认证与权限 | M2 / P0-03 | 01A～03B 完成；CSRF、强制改密、轮换、多角色并集、资源隐藏通过 | 后端认证测试、前端 Guard 测试、浏览器深链记录 |
| G2 课程发布 | M3 / P0-10 | 04A～10B 完成；建课→上传→Worker→审核→上下架通过；学习辅助失败不阻断审核 | 上传/Worker/审核集成测试、浏览器操作记录 |
| G3 学习闭环 | M4 / P0-15 | 11A～15C 完成；Range、会话替代、sequence、幂等、有效观看、完成不回退通过 | 进度并发测试、播放器/同步浏览器记录 |
| G4 评价与统计 | P0-16～P0-19 | 评价/回复/处置与统计完成；底表对账、角色范围、Asia/Shanghai 分日通过 | 评价测试、统计对账、页面验收 |
| G5 集成与冻结 | M5 / P0-22 | 20A～22B 完成；安全/性能/无障碍/兼容回归通过；干净环境可重复启动 | 回归报告、部署记录、冻结版本与验收证据 |

每个门禁都要覆盖负向权限和异常路径；不得以“页面可打开”或“代码已写完”替代父任务验收。

## 9. 已知阻塞与风险前置

| 事项 | 影响工作包 | 处理要求 |
|---|---|---|
| PR-09 仍为 REVIEW | 全部 | 用户确认前不启动 P0 实现 |
| Q-02 ASR/AI 服务、额度与数据授权未确认 | P0-08D、P0-08E | 可先做适配器、超时、限流和降级；真实服务验收前不得标记父任务完成 |
| R-05 MinIO CORS、POST policy、Range 联调复杂 | P0-06B、P0-07A、P0-13B | 在 W5/W6 前移真实上传与 Range 负向测试 |
| R-06 进度并发和 sequence 复杂 | P0-14A～P0-14C | W8 起专项覆盖重复、乱序、跨会话、并发和完成不回退 |
| R-11 Worker 心跳缺失 | P0-08A | 队列骨架同时交付应用级心跳，不能只检查 PID |
| R-12 课程结构冻结覆盖 | P0-04B、P0-06A、P0-14C | 任一学习会话/汇总记录/视频进度存在时冻结结构，含 NOT_STARTED |
| 数据库基线约束 | 全部 BE/WRK | 默认 26/248/52/6；任何变化先暂停并行并跨制品同步 |
| 浏览器与无障碍验证 | P0-20B、P0-21C | 必须实际操作；无法验证时明确记录，不得声称通过 |

## 10. 单工作包执行卡模板

复制以下模板作为单个并行任务的执行说明：

```text
工作包 ID：
父任务 ID：
执行域：
波次：
开发前置：
联调前置：
目标：只完成本工作包交付，不扩张父任务范围
拥有文件：
只读契约：TASKS.md、AGENTS.md、对应 API/前端/数据库章节
禁止修改：第 6 节中不属于自己的共享文件、其他工作包文件、PROGRESS.md
实现要求：
测试要求：单元/接口/组件测试 + 负向权限/异常路径
完成定义：测试通过、真实联调前置满足、无共享文件冲突、可独立合并
证据：命令、结果、测试文件、浏览器/联调记录
遗留：无 / 具体阻塞与所需决策
```

## 11. 快速并行建议

- 第一优先组合：P0-02A + P0-03A；随后 P0-02B + P0-03B + P0-04A + P0-04B。
- 媒体支线组合：P0-08B + P0-08C + P0-08D，随后 P0-08E；上传前端 P0-07B 可同步推进。
- 学习支线组合：P0-14A + P0-14B，随后 P0-14C；学习辅助组件 P0-15C 可提前完成。
- 评价支线组合：P0-16B + P0-16C，随后 P0-17B + P0-17C。
- 回归支线组合：P0-21A + P0-21B + P0-21C，必须使用同一冻结候选版本。
- 若执行者少于工作包数量，优先保证关键路径；不要为追求并行让多个执行者修改同一共享文件。
