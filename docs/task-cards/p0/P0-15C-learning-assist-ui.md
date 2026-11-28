# P0-15C 学习辅助标签前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-15 课程学习页、播放器与学习辅助前端 |
| 父任务依赖 | P0-08、P0-13、P0-14 |
| 波次 / 执行域 | W8 / FE |
| 开发前置 | P0-08E |
| 联调前置 | P0-15A |
| 必读契约 | 前端 §8.5、§8.6、§14.2；API §12.2 |

## 目标

实现学习页右侧“学习辅助”标签，展示摘要、预置问答、来源和六种状态；内容纯文本渲染并标注 AI 免责声明。

## 文件边界

可新建或修改：

- `elp-web/src/components/learning/LearningAssistPanel.vue`
- `elp-web/src/api/learningAssist.ts`
- `elp-web/src/api/learning-assist-types.ts`
- `elp-web/tests/unit/learning-assist*.test.ts`

只读或禁改：

- P0-15A 学习页负责组合标签，本卡只交付面板和 API 封装。
- P0-08E 后端、P0-15B 进度同步、P1 实时 AI 问答。
- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`。
- 数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 与章节目录标签并列，由 P0-15A 组合；面板默认展示课程摘要。
- [ ] 覆盖 `PENDING/PROCESSING/READY/EMPTY/FAILED/DISABLED` 六种状态。
- [ ] READY 展示摘要、预置问答和章节/视频来源引用；问答使用折叠列表或卡片。
- [ ] 摘要、问答和来源纯文本渲染，禁止 `v-html`；覆盖 XSS 负向用例。
- [ ] 标注“AI 生成内容仅供参考”；内容按当前课程隔离。
- [ ] 敏感课程显示 DISABLED，不显示生成入口或实时 AI 助手。
- [ ] 失败、空和禁用状态不阻塞视频播放或进度保存。
- [ ] 覆盖加载、空、失败、网络异常和 `aria-live`；不新增独立路由。

## 验收要求

工作包完成定义：

- 六种状态、摘要、问答、来源、免责声明和纯文本 XSS 防护通过组件/浏览器验证。
- 学习辅助故障不影响播放器；P0-15A 组合联调后才可完成。

父任务验收原文：

> 首次从 0 开始；已完成默认从头并可继续上次位置；暂停/拖动/切换前保存；快速切换不串写；进度失败不阻断播放；进度事件按 `nextSequence` 自动顺序重放，用户主动写请求不自动重放；无课程百分比；学习辅助与章节目录并列展示，覆盖处理中/空/失败/禁用状态，摘要与预置问答纯文本渲染并标注 AI 生成内容仅供参考

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/learning-assist*.test.ts
npm run build
```

浏览器必须验证：六种状态、摘要/问答/来源、免责声明、敏感 DISABLED、XSS、网络失败、不影响播放、键盘和读屏标签。

交付报告：

```text
工作包：P0-15C
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：六种状态、内容、故障隔离、无障碍
安全验证：纯文本、XSS、无 P1 实时 AI 入口
遗留问题：无 / 具体说明
```
