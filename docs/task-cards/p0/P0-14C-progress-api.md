# P0-14C 进度查询与保存 API

| 项目 | 内容 |
|---|---|
| 父任务 | P0-14 进度事件引擎后端 |
| 父任务依赖 | P0-13 |
| 波次 / 执行域 | W9 / BE |
| 开发前置 | P0-14A、P0-14B |
| 联调前置 | — |
| 必读契约 | API §8.8、§8.9；数据库进度/课程汇总约束 |

## 目标

实现进度查询/保存 HTTP 接口和课程汇总编排，把 14A 事务引擎与 14B 纯策略组合为稳定 DTO。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/progress.py`
- `elp-api/app/schemas/progress.py`
- `elp-api/app/services/course_progress.py`
- `elp-api/tests/test_progress_api*.py`

只读或禁改：

- P0-14A 仓储/事件引擎、P0-14B 策略、P0-13A 会话。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`。
- 数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `GET /courses/{courseId}/videos/{videoId}/progress` 返回状态、位置、时长、有效观看、完成标记、last/nextSequence、progressVersion 和更新时间。
- [ ] 无记录时返回 NOT_STARTED、位置 0、lastSequence 0、nextSequence 1、progressVersion 0。
- [ ] `PUT /courses/{courseId}/videos/{videoId}/progress` 接收 sessionId、eventId、sequence、positionSec、watchedDeltaSec、clientOccurredAt。
- [ ] 不接受客户端 `completed`、真实时长或 `syncStatus`；出现非法字段返回 `400 VALIDATION_ERROR`。
- [ ] 调用 14A 完成幂等、顺序、会话校验和事务写入，调用 14B 计算有效观看/完成。
- [ ] 重复事件返回首次 processingResult 和响应；STALE 不递增 progressVersion。
- [ ] `SEQUENCE_CONFLICT/SESSION_SUPERSEDED/VERSION_CONFLICT` 等错误映射为契约状态码。
- [ ] 同一事务更新课程/视频汇总，完成状态不回退，最近学习时间单调。
- [ ] 所有学习响应不得包含 `progressPercent/completionRate` 或课程完成百分比。

## 验收要求

工作包完成定义：

- 查询/保存 DTO、无记录、重复/乱序/超前、会话替代、完成不回退和 progressVersion 测试通过。
- 14A/14B 真实联调后，工作包才可完成。

父任务验收原文：

> 跨会话 `nextSequence` 连续；重复事件返回首次结果；乱序不覆盖；有效观看可超过时长；完成使用 `min(validWatchedSec, durationSec) / durationSec >= completionThresholdRatio`；完成状态不回退

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_progress_api*.py -q
uv run ruff check app tests/test_progress_api*.py
uv run mypy app
```

至少覆盖：DTO 白名单、无记录、重复事件、STALE、序号冲突、旧会话、完成不回退、无百分比、用户隔离。

交付报告：

```text
工作包：P0-14C
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
契约验证：DTO、错误码、progressVersion、无百分比
遗留问题：无 / 具体说明
```
