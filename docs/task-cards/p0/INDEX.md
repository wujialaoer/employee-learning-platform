# P0 W1～W4 任务卡索引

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

## 推荐并行组合

- W1：P0-01A + P0-20C。
- W2：P0-02A + P0-03A。
- W3：P0-02B + P0-03B + P0-04A + P0-04B；前后端共享文件由整合所有者串行合并。
- W4：P0-05A + P0-05B + P0-06A + P0-11A + P0-11B + P0-13B；其中 05B、11A、11B、13B 必须先按契约开发，满足联调前置后再验收。
