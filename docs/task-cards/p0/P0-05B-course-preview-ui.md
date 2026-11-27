# P0-05B 课程预览前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-05 讲师课程管理前端 |
| 父任务依赖 | P0-04 |
| 波次 / 执行域 | W4 / FE |
| 开发前置 | P0-04B |
| 联调前置 | P0-13B、P0-08B、P0-08C |
| 必读契约 | 前端 §9.3、§9.4、§6.5；API §9.4、§9.6、§9.11 |

## 目标

实现讲师课程预览页和可复用预览区，展示课程、目录、视频处理状态、封面和学习辅助状态；预览流不得创建学习会话、进度或统计。

## 文件边界

可新建或修改：

- `elp-web/src/pages/lecturer/CoursePreviewView.vue`
- `elp-web/src/components/course/CoursePreviewHeader.vue`
- `elp-web/src/components/course/CoursePreviewDirectory.vue`
- `elp-web/src/components/course/CoursePreviewPlayer.vue`
- `elp-web/src/api/management/preview.ts`
- `elp-web/src/router/modules/course-preview.ts`
- `elp-web/tests/unit/course-preview*.test.ts`

只读或禁改：

- P0-05A 页面与课程 API、P0-13B 后端流接口、P0-08B/P0-08C Worker 文件。
- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`。
- 数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 调用 `GET /management/courses/{courseId}/preview`，展示封面、标题、简介、状态、章节目录和可见范围。
- [ ] 展示视频元数据、封面处理状态和学习辅助状态；学习辅助失败不阻止预览。
- [ ] 视频使用 `/management/courses/{courseId}/videos/{videoId}/preview-stream`，不使用学员流地址。
- [ ] 预览不调用学习会话、进度查询/保存或评价提交接口。
- [ ] 讲师只能预览本人课程；管理员可预览全部；讲师访问他人课程不得进入本页。
- [ ] 封面 404/410 回退占位图；视频非 READY、停用或归属错误显示明确状态。
- [ ] 预览区组件可由后续管理员审核详情复用，不在组件内写死讲师专属权限。
- [ ] 路由模块交整合所有者注册；覆盖加载、空目录、处理中、失败和网络异常。
- [ ] 用户内容纯文本渲染，播放器具备键盘控制和可访问名称。

## 验收要求

工作包完成定义：

- 预览数据、目录、状态和封面回退通过浏览器验证。
- 预览流联调通过，且网络面板确认没有学习会话/进度/统计写入。
- P0-13B、P0-08B、P0-08C 合并并联调后，工作包才可完成。

父任务验收原文：

> 课程状态与操作矩阵正确；讲师访客不出现管理操作；表单具备校验、重复提交和异常状态

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/course-preview*.test.ts
npm run build
```

浏览器必须验证：本人课程预览、管理员预览、他人课程拒绝、封面回退、非 READY 视频、预览不写学习数据、键盘播放。

交付报告：

```text
工作包：P0-05B
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：预览、目录、封面、播放器、权限
契约验证：preview-stream、无学习会话/进度/统计写入
遗留问题：无 / 具体说明
```
