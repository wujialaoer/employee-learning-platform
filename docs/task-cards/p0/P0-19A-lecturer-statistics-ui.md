# P0-19A 讲师统计与个人学习概况前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-19 工作台与统计前端 |
| 父任务依赖 | P0-18 |
| 波次 / 执行域 | W11 / FE |
| 开发前置 | P0-18A |
| 联调前置 | — |
| 必读契约 | 前端 §9.6、§10.7、§16.4；API §14.2～§14.5 |

## 目标

实现讲师课程统计和可复用的个人学习概况组件，统一展示数量、趋势和筛选，不展示完成百分比。

## 文件边界

可新建或修改：

- `elp-web/src/pages/lecturer/StatisticsView.vue`
- `elp-web/src/components/statistics/LearningOverview.vue`
- `elp-web/src/components/statistics/MetricCard.vue`
- `elp-web/src/components/statistics/TrendTable.vue`
- `elp-web/src/api/statistics/overview.ts`
- `elp-web/src/api/statistics/types.ts`
- `elp-web/src/router/modules/lecturer-statistics.ts`
- `elp-web/tests/unit/lecturer-statistics*.test.ts`

只读或禁改：

- P0-19B 管理员统计、P0-12B 学员工作台、P0-18A 后端。
- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`。
- 不新增图表依赖；数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 展示学习人数、学习中/已完成人数、已完成视频总数、评价数和平均评分。
- [ ] 支持时间、课程、分类筛选；讲师范围由后端强制限定本人课程。
- [ ] 使用表格/可访问图形展示趋势、课程排行、完成对比和状态分布。
- [ ] `LearningOverview.vue` 可被学员工作台复用，只使用服务端数量字段。
- [ ] 所有页面只展示状态、已完成视频数和有效视频数，禁止完成百分比。
- [ ] 员工不能访问管理统计；直接访问进入 403。
- [ ] 覆盖加载、空数据、失败、筛选无结果和分页；图表提供文字替代。
- [ ] 路由模块交整合所有者注册，动态状态支持 `aria-live`。

## 验收要求

工作包完成定义：

- 讲师统计、筛选、图表文字替代、空态/失败和个人概况组件通过浏览器验证。
- 数据口径与后端一致，无完成百分比；P0-18A 联调后才可完成。

父任务验收原文：

> 三类角色使用同一数据口径；筛选、图表、分页和空状态完整；员工不能访问管理统计

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/lecturer-statistics*.test.ts
npm run build
```

浏览器必须验证：指标、筛选、趋势/排行、文字替代、空态/失败、员工 403、无百分比、键盘操作。

交付报告：

```text
工作包：P0-19A
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：讲师统计、个人概况、筛选、图表替代
契约验证：同一口径、无百分比、员工 403
遗留问题：无 / 具体说明
```
