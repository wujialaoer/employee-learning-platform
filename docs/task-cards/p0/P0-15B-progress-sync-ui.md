# P0-15B 进度同步与离线重放前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-15 课程学习页、播放器与学习辅助前端 |
| 父任务依赖 | P0-08、P0-13、P0-14 |
| 波次 / 执行域 | W10 / FE |
| 开发前置 | P0-13A、P0-14C |
| 联调前置 | P0-15A |
| 必读契约 | 前端 §8.5、§11.3、§12、§16.3；API §8.8、§8.9 |

## 目标

实现定时保存、离线队列、用户隔离、sequence 顺序重放和旧会话/序号冲突恢复，确保快速切换视频不串写。

## 文件边界

可新建或修改：

- `elp-web/src/composables/useProgressSync.ts`
- `elp-web/src/services/progressQueue.ts`
- `elp-web/src/storage/progressQueue.ts`
- `elp-web/src/api/progress.ts`
- `elp-web/src/api/progress-types.ts`
- `elp-web/tests/unit/progress-sync*.test.ts`

只读或禁改：

- P0-15A 播放器/页面、P0-15C 学习辅助、P0-13A/P0-14C 后端。
- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`。
- 数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 正常播放每 15～30 秒保存；暂停、拖动、切换视频前立即保存。
- [ ] 每个事件使用稳定 `eventId` 和当前视频自己的全局 `nextSequence`。
- [ ] 重复 eventId 不生成新事件；processingResult 只接受 APPLIED/STALE。
- [ ] 断网事件进入按用户隔离的离线队列；恢复网络后按 nextSequence 顺序重放。
- [ ] `409 SEQUENCE_CONFLICT` 先查询进度，再以最新序号重放同一 eventId。
- [ ] `409 SESSION_SUPERSEDED` 重新创建/恢复会话，再按最新 nextSequence 重放，绝不重置为 1。
- [ ] CSRF 失效时刷新内存 Token 后重放进度事件；其他用户主动写请求不自动重放。
- [ ] 快速切换视频取消旧请求或按视频 ID 隔离，旧响应不得覆盖新视频。
- [ ] `syncStatus` 仅前端维护；进度失败不阻断播放并显示可重试提示。
- [ ] 退出/切换账号清理 sessionStorage 学习键和旧用户待同步事件；Session/CSRF 不写入存储。

## 验收要求

工作包完成定义：

- 定时保存、离线重放、序号冲突、旧会话、CSRF 失效、快速切换和用户隔离测试通过。
- 浏览器确认失败不阻断播放；P0-15A 组合联调后才可完成。

父任务验收原文：

> 首次从 0 开始；已完成默认从头并可继续上次位置；暂停/拖动/切换前保存；快速切换不串写；进度失败不阻断播放；进度事件按 `nextSequence` 自动顺序重放，用户主动写请求不自动重放；无课程百分比；学习辅助与章节目录并列展示，覆盖处理中/空/失败/禁用状态，摘要与预置问答纯文本渲染并标注 AI 生成内容仅供参考

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/progress-sync*.test.ts
npm run build
```

浏览器必须验证：暂停/拖动保存、断网重连、SEQUENCE_CONFLICT、SESSION_SUPERSEDED、CSRF 刷新、快速切换、退出清理、播放不中断。

交付报告：

```text
工作包：P0-15B
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：离线、冲突、重放、快速切换、清理
安全验证：用户隔离、Token 不落存储、无业务写自动重放
遗留问题：无 / 具体说明
```
