# P0-14A 进度仓储与事件引擎

| 项目 | 内容 |
|---|---|
| 父任务 | P0-14 进度事件引擎后端 |
| 父任务依赖 | P0-13 |
| 波次 / 执行域 | W8 / BE |
| 开发前置 | P0-13A |
| 联调前置 | — |
| 必读契约 | API §8.8、§8.9；数据库 `video_progress`、`progress_events`、`course_learning_records` 行锁/单调/追加约束 |

## 目标

实现进度事件的事务仓储、全局 eventId 去重、sequence 顺序、STALE/冲突、会话校验和课程汇总写入，为 P0-14C 提供稳定服务接口。

## 文件边界

可新建或修改：

- `elp-api/app/models/progress.py`
- `elp-api/app/services/progress_repository.py`
- `elp-api/app/services/progress_events.py`
- `elp-api/tests/test_progress_events*.py`

只读或禁改：

- P0-13A 学习会话、P0-14B 纯策略、P0-14C API/汇总编排。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`app/models/__init__.py`。
- 数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 在同一事务锁定/创建 `video_progress` 行，按用户+课程+视频维护 `last_sequence` 和 `version`。
- [ ] `eventId` 全局唯一；重复事件直接返回首次 `processingResult` 和响应快照，不重复累计。
- [ ] 仅 `sequence=nextSequence` 的新事件可 APPLIED；较小序号记 STALE 且不更新进度；超前序号返回 `409 SEQUENCE_CONFLICT` 且不落行。
- [ ] `processing_result` 仅 `APPLIED/STALE`；STALE 每个 eventId 只保存一次。
- [ ] 校验 Session、用户、课程、视频一致；旧会话事件返回 `409 SESSION_SUPERSEDED`。
- [ ] 服务端接收时间写入 `received_at`，客户端时间只用于审计，不参与排序、TTL 或完成判断。
- [ ] 调用 P0-14B 计算有效增量和完成状态；APPLIED 递增 `progressVersion`，STALE/重复不递增。
- [ ] 同一事务更新 `video_progress`、`course_learning_records` 和追加 `progress_events`，保证最近学习时间单调。
- [ ] 不同用户/课程/视频严格隔离；追加事件不可更新或删除。
- [ ] 不实现 HTTP DTO/路由，不自行重算有效观看公式。

## 验收要求

工作包完成定义：

- 重复、乱序、超前、跨会话、并发和完成不回退测试通过。
- 行锁顺序无死锁，事件与汇总事务一致；P0-13A 联调后才可完成。

父任务验收原文：

> 跨会话 `nextSequence` 连续；重复事件返回首次结果；乱序不覆盖；有效观看可超过时长；完成使用 `min(validWatchedSec, durationSec) / durationSec >= completionThresholdRatio`；完成状态不回退

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_progress_events*.py -q
uv run ruff check app tests/test_progress_events*.py
uv run mypy app
```

数据库测试使用独立 MariaDB 13.0.2；至少覆盖并发同序号、重复 eventId、STALE、SEQUENCE_CONFLICT、SESSION_SUPERSEDED、事务回滚、时间单调和完成不回退。

交付报告：

```text
工作包：P0-14A
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
并发验证：行锁、sequence、幂等、跨会话
数据库验证：独立库事务与单调约束
遗留问题：无 / 具体说明
```
