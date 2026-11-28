# P0-17C 管理员评价处置前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-17 评价互动与管理前端 |
| 父任务依赖 | P0-16 |
| 波次 / 执行域 | W7 / FE |
| 开发前置 | P0-16C |
| 联调前置 | — |
| 必读契约 | 前端 §10.6、§6.8、§12；API §10.3 |

## 目标

实现管理员评价查询和隐藏/恢复处置，包含二次确认、原因必填、幂等键、处置版本和列表刷新。

## 文件边界

可新建或修改：

- `elp-web/src/pages/admin/ReviewsView.vue`
- `elp-web/src/components/review/ModerationDialog.vue`
- `elp-web/src/api/admin/reviews.ts`
- `elp-web/src/api/admin/review-types.ts`
- `elp-web/src/router/modules/admin-reviews.ts`
- `elp-web/tests/unit/admin-reviews*.test.ts`

只读或禁改：

- P0-17A 学员评论区、P0-17B 讲师回复页、P0-16C 后端。
- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`。
- 数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 支持关键词、课程、评分、`VISIBLE/HIDDEN`、时间范围和分页。
- [ ] 隐藏/恢复均二次确认；隐藏原因必填，纯文本展示。
- [ ] 处置请求携带 `Idempotency-Key` 和当前 `moderationVersion`，不使用评价内容版本。
- [ ] 提交中禁用按钮；`409 VERSION_CONFLICT` 重载后由管理员确认，`409 INVALID_STATE_TRANSITION` 刷新状态。
- [ ] 不提供物理删除、修改或删除处置记录入口。
- [ ] 处置成功后刷新列表、公开状态和评价计数；隐藏评价的回复同步不可见。
- [ ] 无 `review:moderate` 权限不显示页面入口；直接访问进入 403。
- [ ] 评论、回复和原因纯文本渲染，禁止 `v-html`；路由模块交整合所有者注册。

## 验收要求

工作包完成定义：

- 查询筛选、隐藏/恢复、确认、原因、幂等、版本冲突和刷新通过浏览器验证。
- 无删除入口、纯文本和权限守卫正确；P0-16C 联调后才可完成。

父任务验收原文：

> 用户内容纯文本渲染；讲师访客不能管理他人评价；隐藏/恢复后公开列表和评分同步更新

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/admin-reviews*.test.ts
npm run build
```

浏览器必须验证：筛选、HIDE/RESTORE、二次确认、原因校验、幂等、版本冲突、公开列表/评分更新、403、XSS、键盘操作。

交付报告：

```text
工作包：P0-17C
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：处置、确认、冲突、刷新、权限
安全验证：纯文本、幂等、无物理删除
遗留问题：无 / 具体说明
```
