# P0-07A 视频上传前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-07 上传与处理状态前端 |
| 父任务依赖 | P0-06 |
| 波次 / 执行域 | W5 / FE |
| 开发前置 | P0-05A |
| 联调前置 | P0-06A、P0-06B |
| 必读契约 | 前端 §9.3、§11.4、§12；API §9.8、§2.5 |

## 目标

实现课程编辑页的章节/视频区域、FormData 单次上传、真实进度、配额展示和失败重传。处理状态轮询由 P0-07B 承接。

## 文件边界

可新建或修改：

- `elp-web/src/components/course/ChapterVideoTab.vue`
- `elp-web/src/components/course/VideoUploadPanel.vue`
- `elp-web/src/api/media/upload.ts`
- `elp-web/src/api/media/types.ts`
- `elp-web/tests/unit/video-upload*.test.ts`

只读或禁改：

- P0-05A 的 `CourseEditView.vue` 和课程 API；本卡交付 `ChapterVideoTab.vue`，由 P0-05A 所有者合并标签入口。
- P0-07B 状态轮询与封面组件、P0-06B 后端文件。
- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`。
- 数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 上传前调用初始化接口并生成新的 `Idempotency-Key`，保存 `videoId/uploadId/uploadMethod/uploadUrl/formFields/fileField`。
- [ ] 用 `FormData` 原样提交全部 `formFields`，最后追加 `fileField` 指定的文件；不得增删、改名或改大小写。
- [ ] 使用 XHR 或 fetch 上传到 `uploadUrl`，平台请求必须 `credentials: omit` 或不携带 Cookie，不发送 Session/CSRF 到 MinIO。
- [ ] 展示真实上传进度、文件名、大小、提交中和失败状态；进度不能由前端定时器模拟。
- [ ] 配额只展示初始化响应中的 `quotaBytes/usedBytes`，不新增独立配额查询接口。
- [ ] 上传完成后调用 `upload-complete`，将后续状态轮询交给 P0-07B。
- [ ] CORS、URL 过期、413/415、配额不足、网络中断和初始化失败分别提示；失败后用新幂等键重新初始化。
- [ ] 不支持 PUT、分片、并行分片或断点续传；页面不提供相关入口。
- [ ] 章节/视频操作受课程状态和结构冻结约束；`409 COURSE_HAS_LEARNING_HISTORY` 时结构只读并提示新建课程。
- [ ] 删除章节/视频二次确认；用户内容纯文本渲染，表单支持键盘和 `aria-live`。

## 验收要求

工作包完成定义：

- 文件选择、初始化、FormData、真实进度、完成确认和失败新键重传通过浏览器验证。
- 网络面板确认 MinIO 请求不携带平台 Cookie，页面不出现内部端点或对象密钥。
- P0-06A/P0-06B 真实联调完成后，工作包才可完成。

父任务验收原文：

> 浏览器不上传平台 Cookie 到 MinIO；真实上传进度可见；CORS/过期/超限/配额异常有明确状态；处理状态不阻塞其他课程操作

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/video-upload*.test.ts
npm run build
```

浏览器必须验证：真实上传进度、CORS、过期重试、413/415、配额不足、重复提交防护、Cookie 隔离、结构冻结提示、键盘操作。

交付报告：

```text
工作包：P0-07A
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：上传、进度、重试、配额、异常、键盘
安全验证：FormData 字段原样、Cookie 隔离、无分片/PUT
遗留问题：无 / 具体说明
```
