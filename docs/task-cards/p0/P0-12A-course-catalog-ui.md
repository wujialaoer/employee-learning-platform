# P0-12A 课程中心与课程详情前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-12 学员课程前端 |
| 父任务依赖 | P0-11、PR-05 |
| 波次 / 执行域 | W5 / FE |
| 开发前置 | P0-11A |
| 联调前置 | P0-09B |
| 必读契约 | 前端 §4.6、§8.2、§8.3、§11.4、§12；API §8.4、§8.5 |

## 目标

实现课程中心、课程详情和目录，覆盖筛选、排序、分页、空态、失败态和个人学习动作；讲师访客按普通学员展示。

## 文件边界

可新建或修改：

- `elp-web/src/pages/courses/CourseCenterView.vue`
- `elp-web/src/pages/courses/CourseDetailView.vue`
- `elp-web/src/components/course/CourseCard.vue`
- `elp-web/src/components/course/CourseDirectory.vue`
- `elp-web/src/api/courses/catalog.ts`
- `elp-web/src/api/courses/types.ts`
- `elp-web/src/router/modules/courses.ts`
- `elp-web/tests/unit/course-catalog*.test.ts`

只读或禁改：

- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`、`src/api/types.ts`。
- P0-11A/P0-11B 后端、P0-17A 评论区、P0-15A 学习页。
- 数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 课程中心支持关键词、分类、最新发布、最近学习、评分排序和分页。
- [ ] 课程卡片展示封面、标题、讲师、分类、简介、视频数量/时长、学习人数、评分和个人动作。
- [ ] 未开始/学习中/已完成分别显示开始学习、继续学习、复习课程。
- [ ] 课程详情展示头部、数据、主操作、启用章节目录、个人视频状态和课程介绍。
- [ ] 只展示已发布课程；非公开资源 404 统一进入“资源不存在或不可见”。
- [ ] 讲师访客不出现编辑、审核、下架、回复评价等管理操作。
- [ ] 敏感课程可正常学习，但不显示学习辅助生成入口或实时 AI 入口。
- [ ] 所有页面只展示状态、已完成视频数和有效视频数，禁止完成百分比。
- [ ] 覆盖加载、空数据、失败、网络异常、分页边界和封面 404/410 回退。
- [ ] 不渲染 P1 测验入口或占位按钮；路由模块交整合所有者注册。

## 验收要求

工作包完成定义：

- 课程中心、详情、目录、筛选排序分页和三种学习动作通过浏览器验证。
- 讲师访客与员工能力一致；资源隐藏、敏感课程和无百分比口径正确。
- P0-09B 合并并联调后，工作包才可完成。

父任务验收原文：

> 开始/继续/复习动作正确；筛选、排序、分页、空状态和失败状态完整；目录状态与后端一致；课程详情按需展示学习辅助状态，敏感课程不暴露生成入口

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/course-catalog*.test.ts
npm run build
```

浏览器必须验证：筛选排序分页、空态/失败态、开始/继续/复习、目录状态、讲师访客、404、封面回退、无 P1 入口、键盘操作。

交付报告：

```text
工作包：P0-12A
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：课程中心、详情、目录、动作、异常
契约验证：PUBLISHED、纯文本、无百分比、无 P1 入口
遗留问题：无 / 具体说明
```
