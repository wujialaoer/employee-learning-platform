# P0-12B 学员工作台与我的学习前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-12 学员课程前端 |
| 父任务依赖 | P0-11、PR-05 |
| 波次 / 执行域 | W5 / FE |
| 开发前置 | P0-11B |
| 联调前置 | P0-09B、P0-14C |
| 必读契约 | 前端 §8.1、§8.4、§11.4、§12；API §8.2、§8.3 |

## 目标

实现学员学习工作台和我的学习页面，提供继续学习、复习、最近课程、筛选分页和数量口径。

## 文件边界

可新建或修改：

- `elp-web/src/pages/employee/DashboardView.vue`
- `elp-web/src/pages/employee/MyLearningView.vue`
- `elp-web/src/components/course/LearningCourseCard.vue`
- `elp-web/src/api/learning/dashboard.ts`
- `elp-web/src/api/learning/types.ts`
- `elp-web/src/router/modules/employee.ts`
- `elp-web/tests/unit/learning-dashboard*.test.ts`

只读或禁改：

- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`、`src/api/types.ts`。
- P0-11B 后端、P0-12A 课程卡片、P0-19A 个人统计组件。
- 数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 工作台展示欢迎信息、继续学习、学习数量摘要和最近课程。
- [ ] 有未完成视频时优先继续最近学习课程；全部完成时显示“复习课程”。
- [ ] 无学习记录时 `continueLearning` 为空，显示引导前往课程中心的空状态。
- [ ] 我的学习支持学习中/已完成标签、关键词、分类和分页。
- [ ] 列表展示状态、`completedVideoCount/totalVideoCount`、最近学习时间和继续/复习入口。
- [ ] 不展示必修任务、截止日期或课程完成百分比。
- [ ] 覆盖加载、空数据、失败、网络异常和会话过期。
- [ ] 使用服务端时间展示；课程卡片操作进入 P0-15A 学习页。
- [ ] 路由模块交整合所有者注册，键盘焦点和 `aria-live` 完整。

## 验收要求

工作包完成定义：

- 工作台空态、继续/复习、最近课程和我的学习筛选分页通过浏览器验证。
- 用户隔离、数量字段、动作和服务端时间正确，无完成百分比。
- P0-09B、P0-14C 合并并联调后，工作包才可完成。

父任务验收原文：

> 开始/继续/复习动作正确；筛选、排序、分页、空状态和失败状态完整；目录状态与后端一致；课程详情按需展示学习辅助状态，敏感课程不暴露生成入口

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/learning-dashboard*.test.ts
npm run build
```

浏览器必须验证：空态、继续/复习、最近排序、标签/筛选/分页、失败重试、会话过期、无百分比、键盘操作。

交付报告：

```text
工作包：P0-12B
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：工作台、我的学习、动作、异常
契约验证：数量口径、服务端时间、无百分比
遗留问题：无 / 具体说明
```
