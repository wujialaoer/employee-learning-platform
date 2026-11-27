# P0-05A 讲师工作台与课程编辑前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-05 讲师课程管理前端 |
| 父任务依赖 | P0-04 |
| 波次 / 执行域 | W4 / FE |
| 开发前置 | P0-04B |
| 联调前置 | P0-04A |
| 必读契约 | 前端 §4.6、§9.1～§9.3、§11.4、§12；API §9.2～§9.5 |

## 目标

实现讲师教学工作台、我的课程和课程基本信息编辑，按服务端能力展示状态操作，并处理乐观锁、重复提交和异常状态。章节视频标签由 P0-07A 后续接入，本卡不实现 P1 测验标签。

## 文件边界

可新建或修改：

- `elp-web/src/pages/lecturer/DashboardView.vue`
- `elp-web/src/pages/lecturer/CoursesView.vue`
- `elp-web/src/pages/lecturer/CourseEditView.vue`
- `elp-web/src/api/management/dashboard.ts`
- `elp-web/src/api/management/courses.ts`
- `elp-web/src/api/management/types.ts`
- `elp-web/src/components/course/CourseList.vue`
- `elp-web/src/components/course/CourseBasicForm.vue`
- `elp-web/src/router/modules/lecturer.ts`
- `elp-web/tests/unit/lecturer-course*.test.ts`

只读或禁改：

- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`、`src/api/types.ts`。
- P0-05B 预览组件、P0-07A 上传组件、P0-04B 后端文件。
- 数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 教学工作台展示本人课程总数、草稿、待审核、已发布、已驳回、待回复评价和最近课程。
- [ ] 我的课程支持关键词、分类、状态、提交时间筛选和分页。
- [ ] 列表展示封面、分类、敏感性、状态、`completedVideoRecordCount/validVideoCount`、提交/审核时间，不展示完成百分比。
- [ ] 创建课程携带 `Idempotency-Key`，字段包含标题、分类、简介和敏感性。
- [ ] 编辑页加载时保存 `version`，保存原样携带；冲突提示并重载，由用户确认后再次提交。
- [ ] 按 `capabilities` 和课程状态显示编辑、预览等操作；`PENDING_REVIEW/PUBLISHED` 只读，`OFFLINE` 仅管理员可编辑。
- [ ] 讲师访客访问他人课程时不出现编辑、审核、下架、回复评价等管理操作。
- [ ] 表单覆盖校验、提交中、成功、失败和重复提交；课程简介纯文本渲染。
- [ ] 路由模块交 P0-03B/整合所有者注册；不直接改中央路由表。
- [ ] 不渲染测验设置、实时 AI、公告等范围外标签或占位按钮。

## 验收要求

工作包完成定义：

- 讲师工作台、课程列表、创建和基本信息编辑通过浏览器验证。
- 状态矩阵、版本冲突、幂等创建、筛选分页和异常状态完整。
- 管理员代建和讲师本人范围按后端能力展示，前端不替代授权。
- P0-04A 分类联调完成后，工作包才可完成。

父任务验收原文：

> 课程状态与操作矩阵正确；讲师访客不出现管理操作；表单具备校验、重复提交和异常状态

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/lecturer-course*.test.ts
npm run build
```

浏览器必须验证：讲师工作台、筛选分页、创建课程、编辑保存、版本冲突、状态只读、管理员代建、讲师访客无管理操作、键盘焦点。

交付报告：

```text
工作包：P0-05A
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：工作台、列表、创建、编辑、冲突、状态矩阵
安全验证：纯文本、权限按钮、无 P1 入口、无完成百分比
遗留问题：无 / 具体说明
```
