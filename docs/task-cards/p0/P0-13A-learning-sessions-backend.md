# P0-13A 学习会话后端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-13 学习会话与视频流后端 |
| 父任务依赖 | P0-08、P0-11 |
| 波次 / 执行域 | W7 / BE |
| 开发前置 | P0-11A、P0-08B |
| 联调前置 | P0-09B |
| 必读契约 | API §8.6、§3.2；数据库 `learning_sessions` ACTIVE 唯一槽位、滑动 TTL、`video_progress.last_sequence` |

## 目标

实现学习会话创建/恢复/替代、滑动空闲 TTL、当前视频选择和全局 `nextSequence`，不处理视频 Range 字节流。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/learning_sessions.py`
- `elp-api/app/schemas/learning_session.py`
- `elp-api/app/models/learning_session.py`
- `elp-api/app/services/learning_sessions.py`
- `elp-api/tests/test_learning_sessions*.py`

只读或禁改：

- P0-11A 课程访问、P0-08B READY 视频、P0-09B 发布状态、P0-13B 视频流。
- P0-14A 进度仓储；本卡通过参数化 SQL 读取 `video_progress.last_sequence`，不修改进度表。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`app/models/__init__.py`。
- 数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `POST /courses/{courseId}/learning-sessions` 校验 `course:learn`、课程已发布、视频归属/启用/READY。
- [ ] 校验浏览器 `sessionKey` 为 UUID；`videoId` 可省略并按最近未完成、第一个未开始、全部完成顺序选择。
- [ ] 同一用户/课程/`sessionKey` 在有效期内复用会话；有效活动后按 `last_activity_at + TTL` 滑动延长。
- [ ] 新 `sessionKey` 创建会话时，在同一事务锁定旧会话、标记失效并建立新 ACTIVE 会话。
- [ ] 过期判定只使用服务端时间；默认 TTL 1800 秒，非法配置拒绝启动。
- [ ] 返回 `sessionId/sessionKey/nextSequence/expiresAt/currentVideo/learning/playback`。
- [ ] `nextSequence=video_progress.last_sequence+1`，跨会话继续，绝不从 1 重置。
- [ ] 已完成视频默认 `startMode=FROM_START/recommendedStartSec=0`，同时返回 `resumePositionSec`。
- [ ] 本人课程预览不调用本接口，不创建学习会话或进度。
- [ ] 并发创建会话通过数据库 ACTIVE 唯一槽位保证同一用户/课程只有一个活动会话。

## 验收要求

工作包完成定义：

- 同键复用、滑动过期、新键替代、视频选择、完成重播和 nextSequence 测试通过。
- 并发替代与旧会话失效正确；P0-09B 联调后才可完成。

父任务验收原文：

> 30 分钟内同键复用；新会话替代旧会话；200/206/416、`Content-Range`、`Accept-Ranges` 正确；未授权不返回任何字节

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_learning_sessions*.py -q
uv run ruff check app tests/test_learning_sessions*.py
uv run mypy app
```

至少覆盖：同键复用、TTL 边界、新键替代、并发替代、过期、视频选择、已完成 FROM_START、跨会话 nextSequence、预览隔离、403/404。

交付报告：

```text
工作包：P0-13A
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
并发验证：ACTIVE 唯一槽位、旧会话失效
契约验证：滑动 TTL、nextSequence、播放模式、预览隔离
遗留问题：无 / 具体说明
```
