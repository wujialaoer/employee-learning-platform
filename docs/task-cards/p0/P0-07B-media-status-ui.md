# P0-07B 媒体处理状态与封面前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-07 上传与处理状态前端 |
| 父任务依赖 | P0-06 |
| 波次 / 执行域 | W6 / FE |
| 开发前置 | P0-07A |
| 联调前置 | P0-08B、P0-08C |
| 必读契约 | 前端 §6.5、§9.3、§11.4；API §9.8、§9.11 |

## 目标

实现视频处理状态轮询、元数据只读展示和封面加载/回退，处理状态不阻塞讲师其他课程操作。

## 文件边界

可新建或修改：

- `elp-web/src/components/course/VideoProcessingStatus.vue`
- `elp-web/src/components/course/CourseCoverImage.vue`
- `elp-web/src/api/media/status.ts`
- `elp-web/tests/unit/media-status*.test.ts`

只读或禁改：

- P0-07A 上传组件、P0-05A 课程编辑页、P0-08B/P0-08C 后端。
- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`。
- 数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 轮询 `GET /management/courses/{courseId}/videos/{videoId}`，使用退避策略并在 READY/FAILED 终态停止。
- [ ] 展示 `UPLOADING/PROCESSING/READY/FAILED`、失败原因和重试入口；状态更新不阻塞其他课程操作。
- [ ] 时长、宽高、大小和编码信息只读展示，不提供元数据编辑表单。
- [ ] 封面使用详情返回的站内 URL，不拼接 MinIO 地址；加载失败按 `404 COVER_NOT_FOUND/410 COVER_GONE` 回退占位图。
- [ ] 不强制 `no-store` 覆盖封面私有缓存头，支持浏览器 ETag/304。
- [ ] 覆盖加载、处理中、成功、失败、网络异常和组件卸载后的轮询清理。
- [ ] 状态提示支持 `aria-live`，封面具备可访问替代文本。

## 验收要求

工作包完成定义：

- 状态轮询、终态停止、元数据只读和封面回退通过浏览器验证。
- 处理中/失败不阻塞课程其他操作；P0-08B/P0-08C 联调后才可完成。

父任务验收原文：

> 浏览器不上传平台 Cookie 到 MinIO；真实上传进度可见；CORS/过期/超限/配额异常有明确状态；处理状态不阻塞其他课程操作

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/media-status*.test.ts
npm run build
```

浏览器必须验证：处理中轮询、READY/FAILED 停止、失败重试、元数据只读、封面 404/410、ETag/304、卸载清理、`aria-live`。

交付报告：

```text
工作包：P0-07B
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：轮询、终态、元数据、封面回退
契约验证：不阻塞其他操作、缓存头、可访问状态
遗留问题：无 / 具体说明
```
