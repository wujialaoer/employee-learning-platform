# P0-19B 管理员统计与课程学员明细前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-19 工作台与统计前端 |
| 父任务依赖 | P0-18 |
| 波次 / 执行域 | W12 / FE |
| 开发前置 | P0-18A、P0-18B |
| 联调前置 | — |
| 必读契约 | 前端 §10.7、§16.4；API §14.2～§14.8 |

## 目标

实现管理员学习统计、课程排行和课程学员明细抽屉，支持时间/课程/分类/讲师筛选，不引入 P1 单学员明细。

## 文件边界

可新建或修改：

- `elp-web/src/pages/admin/StatisticsView.vue`
- `elp-web/src/components/statistics/CourseLearnersDrawer.vue`
- `elp-web/src/components/statistics/AdminTrendChart.vue`
- `elp-web/src/api/statistics/admin.ts`
- `elp-web/src/router/modules/admin-statistics.ts`
- `elp-web/tests/unit/admin-statistics*.test.ts`

只读或禁改：

- P0-19A 讲师统计/个人概况、P0-18A/P0-18B 后端。
- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`。
- P1 单学员跨课程明细、数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 展示平台学习人数/次数、学习中/已完成人数、完成视频、评价数和平均评分。
- [ ] 支持时间、课程、分类、讲师筛选和课程统计排序分页。
- [ ] 使用可访问表格/图形展示趋势、课程排行、完成对比和状态分布。
- [ ] 课程学员明细抽屉支持关键词、状态筛选和分页。
- [ ] 明细展示学员、状态、`completedVideoCount/totalVideoCount`、最近/开始/完成时间。
- [ ] 不展示课程完成百分比，不渲染 P1 单学员跨课程明细入口。
- [ ] 仅管理员可访问；员工/讲师直接访问按权限处理。
- [ ] 覆盖加载、空数据、失败、筛选无结果、抽屉打开/关闭焦点和 `aria-live`。

## 验收要求

工作包完成定义：

- 管理员统计、筛选排序、图表、学员明细抽屉和权限通过浏览器验证。
- 数据口径与后端一致；P0-18A/P0-18B 联调后才可完成。

父任务验收原文：

> 三类角色使用同一数据口径；筛选、图表、分页和空状态完整；员工不能访问管理统计

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/admin-statistics*.test.ts
npm run build
```

浏览器必须验证：平台指标、筛选、排序分页、趋势/排行、学员抽屉、空态/失败、权限、焦点、无百分比。

交付报告：

```text
工作包：P0-19B
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：统计、筛选、图表、学员明细、无障碍
契约验证：同一口径、无百分比、无 P1 入口
遗留问题：无 / 具体说明
```
