# P0-10A 管理员工作台与审核列表前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-10 管理员审核与管理前端 |
| 父任务依赖 | P0-09 |
| 波次 / 执行域 | W10 / FE |
| 开发前置 | P0-09B |
| 联调前置 | — |
| 必读契约 | 前端 §10.1、§10.2、§4.6、§12；API §11.2、§11.3 |

## 目标

实现管理员平台工作台和课程审核列表，展示待审核、课程/学习概况、最近审核记录并支持筛选分页。

## 文件边界

可新建或修改：

- `elp-web/src/pages/admin/DashboardView.vue`
- `elp-web/src/pages/admin/CourseAuditListView.vue`
- `elp-web/src/api/admin/dashboard.ts`
- `elp-web/src/api/admin/course-audits.ts`
- `elp-web/src/router/modules/admin-core.ts`
- `elp-web/tests/unit/admin-audit-list*.test.ts`

只读或禁改：

- P0-10B 审核详情/全部课程、P0-19B 管理统计页、P0-09B 后端。
- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`。
- 数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 工作台展示待审核、课程总数、已发布、学习人数、学习状态分布、待处理评价和最近审核记录。
- [ ] 审核列表支持课程名、讲师、分类、状态、提交时间筛选和分页。
- [ ] 列表展示课程、讲师、分类、提交时间、状态、审核时间、驳回原因和操作。
- [ ] 状态标签与后端一致；审核操作进入 `/admin/courses/:courseId/audit`。
- [ ] 仅管理员可见入口；员工/讲师直接访问进入 403。
- [ ] 覆盖加载、空数据、失败、网络异常和分页边界；动态状态支持 `aria-live`。
- [ ] 不展示课程完成百分比；不渲染 P1 用户管理或单学员明细入口。
- [ ] 路由模块交整合所有者注册，刷新后按服务端权限恢复。

## 验收要求

工作包完成定义：

- 工作台指标、最近审核、审核列表筛选分页和权限守卫通过浏览器验证。
- 数据口径与后端一致，无完成百分比；P0-09B 联调后才可完成。

父任务验收原文：

> `/admin/courses/:courseId/audit` 守卫和刷新正确；高风险操作二次确认；审核后列表和状态及时刷新；展示元数据、封面与学习辅助处理状态，学习辅助失败不阻断审核操作

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/admin-audit-list*.test.ts
npm run build
```

浏览器必须验证：工作台、筛选分页、审核深链、刷新、403、空态/失败、无百分比、键盘操作。

交付报告：

```text
工作包：P0-10A
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：工作台、审核列表、深链、刷新、权限
遗留问题：无 / 具体说明
```
