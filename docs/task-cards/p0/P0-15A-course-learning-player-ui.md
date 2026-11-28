# P0-15A 课程学习页与播放器前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-15 课程学习页、播放器与学习辅助前端 |
| 父任务依赖 | P0-08、P0-13、P0-14 |
| 波次 / 执行域 | W10 / FE |
| 开发前置 | P0-13A、P0-13B、P0-14C、P0-11A |
| 联调前置 | — |
| 必读契约 | 前端 §8.5、§16.3、§16.9；API §8.6、§8.7、§8.8 |

## 目标

实现课程学习页外壳、私有 Range 播放器、章节目录、断点恢复和已完成重播，提供进度同步与学习辅助的组件插槽。

## 文件边界

可新建或修改：

- `elp-web/src/pages/courses/CourseLearnView.vue`
- `elp-web/src/components/learning/VideoPlayer.vue`
- `elp-web/src/components/learning/ChapterDirectory.vue`
- `elp-web/src/api/learning/session.ts`
- `elp-web/src/router/modules/course-learning.ts`
- `elp-web/tests/unit/course-learning*.test.ts`

只读或禁改：

- P0-15B 进度同步、P0-15C 学习辅助面板、P0-13A/P0-13B/P0-14C 后端。
- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`。
- 数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 进入学习页创建/恢复会话，使用服务端 `nextSequence`、当前视频和播放模式。
- [ ] 首次观看从 0 开始；有历史位置时恢复并等待用户主动播放。
- [ ] 已完成视频默认从头播放，并提供“继续上次位置”按钮，恢复位置不清除完成状态。
- [ ] 播放器使用同源 API Range 地址，不拼接 MinIO 内部地址或永久公开 URL。
- [ ] 支持播放/暂停、拖动、音量、静音、全屏和键盘控制，控件具备可访问名称。
- [ ] 章节目录展示未开始/学习中/已完成；切换视频前调用 P0-15B 保存旧进度。
- [ ] 顶部展示课程、当前视频和已完成视频数/有效视频数，不展示完成百分比。
- [ ] 通过插槽组合 P0-15B 同步状态和 P0-15C 学习辅助标签，不直接修改其文件。
- [ ] 覆盖加载、可播放、播放中、暂停、完成、元数据失败、403/404 和网络异常。
- [ ] 不渲染测验或实时 AI 入口。

## 验收要求

工作包完成定义：

- 会话恢复、Range 播放、断点恢复、已完成重播、章节切换和键盘操作通过浏览器验证。
- 进度失败不阻断播放；P0-15B/P0-15C 组合联调后共同满足父任务。

父任务验收原文：

> 首次从 0 开始；已完成默认从头并可继续上次位置；暂停/拖动/切换前保存；快速切换不串写；进度失败不阻断播放；进度事件按 `nextSequence` 自动顺序重放，用户主动写请求不自动重放；无课程百分比；学习辅助与章节目录并列展示，覆盖处理中/空/失败/禁用状态，摘要与预置问答纯文本渲染并标注 AI 生成内容仅供参考

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/course-learning*.test.ts
npm run build
```

浏览器必须验证：首次/恢复播放、Range 拖动、已完成从头/续播、章节切换、键盘、元数据失败、403/404、无百分比。

交付报告：

```text
工作包：P0-15A
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：会话、播放器、目录、恢复、键盘
契约验证：Range、无百分比、无 P1 入口
遗留问题：无 / 具体说明
```
