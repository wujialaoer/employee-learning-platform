# P0 W1～W16 任务卡索引

> 基线日期：2026-11-27
> 任务范围与验收以 [TASKS.md](../../TASKS.md) 为准；并行策略以 [P0_PARALLEL_TASKS.md](../../P0_PARALLEL_TASKS.md) 为准。
> 本目录只保存可独立分派的任务卡，不维护任务状态；状态与证据仍写入 [PROGRESS.md](../../PROGRESS.md)。

## 分派前检查

- [ ] G0 已满足：`PR-09` 得到用户最终确认，共享契约、接口桩和文件所有者已冻结。
- [ ] 执行者只修改任务卡“文件边界”允许的文件；共享入口、聚合导出和 `PROGRESS.md` 由整合所有者处理。
- [ ] “开发前置”未满足时不得开始编码；“联调前置”未满足时可用 mock 开发，但不得声明工作包完成。
- [ ] 父任务验收标准必须全部满足；子工作包完成不等于父任务 `DONE`。
- [ ] 不引入 P1/P2 功能，不在代码、日志、截图或提交中写入真实口令、Token、Session、MinIO 或 AI 密钥。

## W1

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-01A | [认证后端](P0-01A-auth-backend.md) | P0-01 | BE | G0 | — |
| P0-20C | [演示脚本与脱敏种子](P0-20C-demo-seed.md) | P0-20 | OPS | G0、PR-08 | P0-20A |

## W2

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-02A | [登录与强制改密前端](P0-02A-auth-ui.md) | P0-02 | FE | P0-01A | P0-03A |
| P0-03A | [权限与个人资料后端](P0-03A-permissions-profile-backend.md) | P0-03 | BE | P0-01A | — |

## W3

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-02B | [个人中心、主动改密与退出](P0-02B-profile-ui.md) | P0-02 | FE | P0-03A | P0-01A |
| P0-03B | [权限 Store 与路由守卫](P0-03B-route-guards.md) | P0-03 | FE | P0-03A | P0-02A |
| P0-04A | [分类后端](P0-04A-categories-backend.md) | P0-04 | BE | P0-03A | — |
| P0-04B | [课程管理后端](P0-04B-courses-backend.md) | P0-04 | BE | P0-03A | P0-04A |

## W4

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-05A | [讲师工作台与课程编辑前端](P0-05A-lecturer-course-ui.md) | P0-05 | FE | P0-04B | P0-04A |
| P0-05B | [课程预览前端](P0-05B-course-preview-ui.md) | P0-05 | FE | P0-04B | P0-13B、P0-08B、P0-08C |
| P0-06A | [章节、视频与清理后端](P0-06A-curriculum-backend.md) | P0-06 | BE | P0-04B | — |
| P0-11A | [课程中心与详情后端](P0-11A-course-catalog-backend.md) | P0-11 | BE | P0-04B | P0-09B |
| P0-11B | [学习工作台与我的学习后端](P0-11B-learning-dashboard-backend.md) | P0-11 | BE | P0-04B | P0-09B、P0-14C |
| P0-13B | [私有视频 Range 流](P0-13B-video-stream-backend.md) | P0-13 | BE | P0-04B | P0-08B、P0-09B |

## W5

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-06B | [视频上传后端](P0-06B-video-uploads-backend.md) | P0-06 | BE | P0-06A | — |
| P0-07A | [视频上传前端](P0-07A-video-upload-ui.md) | P0-07 | FE | P0-05A | P0-06A、P0-06B |
| P0-08A | [Worker 队列与清理骨架](P0-08A-worker-queue.md) | P0-08 | WRK | G0 | P0-06A、P0-06B |
| P0-12A | [课程中心与课程详情前端](P0-12A-course-catalog-ui.md) | P0-12 | FE | P0-11A | P0-09B |
| P0-12B | [学员工作台与我的学习前端](P0-12B-learning-dashboard-ui.md) | P0-12 | FE | P0-11B | P0-09B、P0-14C |
| P0-16A | [公开评价后端](P0-16A-reviews-backend.md) | P0-16 | BE | P0-11A | P0-09B |

## W6

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-08B | [视频元数据 Worker](P0-08B-video-metadata-worker.md) | P0-08 | WRK | P0-08A | P0-06B |
| P0-08C | [自动封面与封面读取](P0-08C-cover-worker-api.md) | P0-08 | WRK/BE | P0-08A | P0-08B、P0-04B |
| P0-08D | [转音频与 ASR Worker](P0-08D-transcription-worker.md) | P0-08 | WRK | P0-08A | P0-08B |
| P0-07B | [媒体处理状态与封面前端](P0-07B-media-status-ui.md) | P0-07 | FE | P0-07A | P0-08B、P0-08C |
| P0-16B | [讲师评价回复后端](P0-16B-review-replies-backend.md) | P0-16 | BE | P0-16A、P0-04B | — |
| P0-16C | [管理员评价处置后端](P0-16C-review-moderation-backend.md) | P0-16 | BE | P0-16A | — |
| P0-17A | [课程评论区前端](P0-17A-course-reviews-ui.md) | P0-17 | FE | P0-16A | — |

## W7

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-08E | [学习辅助生成与读取](P0-08E-learning-assist-worker-api.md) | P0-08 | WRK/BE | P0-08A、P0-08D | P0-08B、P0-04B |
| P0-13A | [学习会话后端](P0-13A-learning-sessions-backend.md) | P0-13 | BE | P0-11A、P0-08B | P0-09B |
| P0-17B | [讲师评价管理前端](P0-17B-lecturer-reviews-ui.md) | P0-17 | FE | P0-16B | — |
| P0-17C | [管理员评价处置前端](P0-17C-admin-reviews-ui.md) | P0-17 | FE | P0-16C | — |

## W8

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-09A | [课程就绪校验器](P0-09A-course-readiness.md) | P0-09 | BE | P0-08B、P0-08C、P0-08E | — |
| P0-14A | [进度仓储与事件引擎](P0-14A-progress-event-engine.md) | P0-14 | BE | P0-13A | — |
| P0-14B | [有效观看与完成策略](P0-14B-progress-policy.md) | P0-14 | BE | P0-13A | — |
| P0-15C | [学习辅助标签前端](P0-15C-learning-assist-ui.md) | P0-15 | FE | P0-08E | P0-15A |

## W9

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-09B | [课程审核与上下架后端](P0-09B-course-audit-backend.md) | P0-09 | BE | P0-09A | P0-04B |
| P0-14C | [进度查询与保存 API](P0-14C-progress-api.md) | P0-14 | BE | P0-14A、P0-14B | — |

## W10

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-10A | [管理员工作台与审核列表前端](P0-10A-admin-dashboard-audit-list-ui.md) | P0-10 | FE | P0-09B | — |
| P0-10B | [管理员审核详情与课程管理前端](P0-10B-admin-audit-course-ui.md) | P0-10 | FE | P0-09B、P0-05B | — |
| P0-15A | [课程学习页与播放器前端](P0-15A-course-learning-player-ui.md) | P0-15 | FE | P0-13A、P0-13B、P0-14C、P0-11A | — |
| P0-15B | [进度同步与离线重放前端](P0-15B-progress-sync-ui.md) | P0-15 | FE | P0-13A、P0-14C | P0-15A |
| P0-18A | [统计公共范围、概况与趋势后端](P0-18A-statistics-overview-backend.md) | P0-18 | BE | P0-14C、P0-16A | — |

## W11

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-18B | [课程统计与学员明细后端](P0-18B-course-statistics-backend.md) | P0-18 | BE | P0-18A | — |
| P0-19A | [讲师统计与个人学习概况前端](P0-19A-lecturer-statistics-ui.md) | P0-19 | FE | P0-18A | — |

## W12

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-19B | [管理员统计与课程学员明细前端](P0-19B-admin-statistics-ui.md) | P0-19 | FE | P0-18A、P0-18B | — |
| P0-20A | [后端与 Worker 全链路集成](P0-20A-backend-integration.md) | P0-20 | QA/BE | BE-CORE | P0-20C |

## W13

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-20B | [五账号前端端到端验收](P0-20B-frontend-e2e.md) | P0-20 | QA/FE | FE-CORE、P0-20A | P0-20C |

## W14

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-21A | [安全回归](P0-21A-security-regression.md) | P0-21 | QA | P0-20A、P0-20B | — |
| P0-21B | [媒体与并发回归](P0-21B-media-concurrency-regression.md) | P0-21 | QA | P0-20A、P0-20B | — |
| P0-21C | [性能、无障碍与兼容回归](P0-21C-performance-accessibility-regression.md) | P0-21 | QA/FE | P0-20B | — |

## W15

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-22A | [干净环境部署验收](P0-22A-clean-deployment-acceptance.md) | P0-22 | OPS/QA | P0-21A、P0-21B、P0-21C | — |

## W16

| 工作包 | 任务卡 | 父任务 | 域 | 开发前置 | 联调前置 |
|---|---|---|---|---|---|
| P0-22B | [P0 验收、缺陷收口与冻结](P0-22B-p0-freeze-acceptance.md) | P0-22 | QA/OPS | P0-22A | — |

## 推荐并行组合

- W1：P0-01A + P0-20C。
- W2：P0-02A + P0-03A。
- W3：P0-02B + P0-03B + P0-04A + P0-04B；前后端共享文件由整合所有者串行合并。
- W4：P0-05A + P0-05B + P0-06A + P0-11A + P0-11B + P0-13B；其中 05B、11A、11B、13B 必须先按契约开发，满足联调前置后再验收。
- W5：P0-06B + P0-07A + P0-08A + P0-12A + P0-12B + P0-16A；上传与 Worker 队列优先真实联调。
- W6：P0-08B + P0-08C + P0-08D + P0-07B + P0-16B + P0-16C + P0-17A；媒体三线并行，评价回复/处置并行。
- W7：P0-08E + P0-13A + P0-17B + P0-17C；学习辅助依赖 ASR，评价前端依赖各自后端。
- W8：P0-09A + P0-14A + P0-14B + P0-15C；进度仓储与纯策略可并行，学习辅助面板等待 15A 组合。
- W9：P0-09B + P0-14C；审核状态机与进度 API 并行收口。
- W10：P0-10A + P0-10B + P0-15A + P0-15B + P0-18A；管理前端、学习页和统计基础并行。
- W11：P0-18B + P0-19A；课程统计后端与讲师统计前端并行。
- W12：P0-19B + P0-20A；管理统计前端与后端全链路集成并行。
- W13：P0-20B 单独执行五账号浏览器端到端验收。
- W14：P0-21A + P0-21B + P0-21C；安全、媒体并发、性能/无障碍三线回归。
- W15：P0-22A 单独执行干净环境部署验收。
- W16：P0-22B 单独执行缺陷收口、证据汇总和冻结。
