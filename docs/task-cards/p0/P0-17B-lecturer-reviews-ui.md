# P0-17B 讲师评价管理前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-17 评价互动与管理前端 |
| 父任务依赖 | P0-16 |
| 波次 / 执行域 | W7 / FE |
| 开发前置 | P0-16B |
| 联调前置 | — |
| 必读契约 | 前端 §9.5、§9.7、§6.8、§12；API §10.2 |

## 目标

实现讲师本人课程评价列表、筛选和回复编辑，严格区分评价内容版本与回复版本。

## 文件边界

可新建或修改：

- `elp-web/src/pages/lecturer/ReviewsView.vue`
- `elp-web/src/components/review/ReplyEditor.vue`
- `elp-web/src/api/management/reviews.ts`
- `elp-web/src/api/management/review-types.ts`
- `elp-web/src/router/modules/lecturer-reviews.ts`
- `elp-web/tests/unit/lecturer-reviews*.test.ts`

只读或禁改：

- P0-17A 学员评论区、P0-17C 管理员处置页、P0-16B 后端。
- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`。
- 数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 支持按本人课程、评分、是否回复、评价时间筛选和分页。
- [ ] 评价卡片展示用户、课程、评分、内容、时间、处置状态和回复。
- [ ] 回复使用 `PUT /management/reviews/{reviewId}/reply`，新回复 `version=0`，已有回复使用 `reply.version`。
- [ ] 提交中禁用按钮；`409 VERSION_CONFLICT` 重载后由用户确认，不静默覆盖。
- [ ] 一条评价最多一条回复；重复提交更新同一条，不要求 `Idempotency-Key`。
- [ ] 隐藏评价仍可显示 `moderationStatus=HIDDEN`，但学员端不可见；页面不提供删除或处置入口。
- [ ] 讲师访问他人课程不能进入管理页或调用回复接口。
- [ ] 评论和回复纯文本渲染，禁止 `v-html`；路由模块交整合所有者注册。

## 验收要求

工作包完成定义：

- 筛选分页、回复新增/更新、版本冲突、隐藏状态和越权保护通过浏览器验证。
- 讲师访客无管理操作；P0-16B 联调后才可完成。

父任务验收原文：

> 用户内容纯文本渲染；讲师访客不能管理他人评价；隐藏/恢复后公开列表和评分同步更新

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/lecturer-reviews*.test.ts
npm run build
```

浏览器必须验证：筛选分页、回复、版本冲突、隐藏状态、他人课程拒绝、纯文本 XSS、键盘操作。

交付报告：

```text
工作包：P0-17B
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：评价列表、回复、冲突、隐藏、越权
安全验证：纯文本、无自动重放、无他人管理
遗留问题：无 / 具体说明
```
