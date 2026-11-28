# P0-17A 课程评论区前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-17 评价互动与管理前端 |
| 父任务依赖 | P0-16 |
| 波次 / 执行域 | W6 / FE |
| 开发前置 | P0-16A |
| 联调前置 | — |
| 必读契约 | 前端 §8.3、§9.7、§12；API §8.10 |

## 目标

实现课程详情中的评分概况、公开评论、本人评价和提交评价，所有用户内容纯文本渲染。

## 文件边界

可新建或修改：

- `elp-web/src/components/course/CourseReviews.vue`
- `elp-web/src/components/course/ReviewForm.vue`
- `elp-web/src/api/reviews.ts`
- `elp-web/src/api/review-types.ts`
- `elp-web/tests/unit/course-reviews*.test.ts`

只读或禁改：

- P0-12A 课程详情页通过组件插槽组合，本卡不直接改其页面文件。
- P0-17B 讲师回复管理、P0-17C 管理员处置页面、P0-16A 后端。
- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`。
- 数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 展示平均评分、评价数、评分分布、公开列表和分页。
- [ ] 展示讲师公开回复；隐藏评价和隐藏回复不出现。
- [ ] 提供 1～5 分评分和 1～500 字评论，提交中禁用按钮。
- [ ] 重复提交返回 `409 REVIEW_ALREADY_EXISTS` 时展示“已评价”和本人评价，不重复累计。
- [ ] 失败保留用户输入，由用户主动重试，不自动重放写请求。
- [ ] 讲师访客只显示查看和评价，不显示回复/管理操作。
- [ ] 评论、回复和课程简介纯文本渲染，禁止 `v-html`；覆盖 XSS 负向用例。
- [ ] 覆盖加载、空态、失败、分页和网络异常；状态提示支持 `aria-live`。

## 验收要求

工作包完成定义：

- 评分分布、公开列表、本人评价、提交、重复评价和隐藏排除通过浏览器验证。
- 纯文本 XSS 防护和讲师访客权限正确；P0-16A 联调后才可完成。

父任务验收原文：

> 用户内容纯文本渲染；讲师访客不能管理他人评价；隐藏/恢复后公开列表和评分同步更新

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/course-reviews*.test.ts
npm run build
```

浏览器必须验证：评分提交、重复评价、分页、空态/失败、隐藏评价、回复展示、讲师访客、XSS 负向、键盘操作。

交付报告：

```text
工作包：P0-17A
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：评论、评分、重复、隐藏、访客
安全验证：纯文本、XSS、无自动重放
遗留问题：无 / 具体说明
```
