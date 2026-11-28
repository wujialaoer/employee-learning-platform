# P0-08A Worker 队列与清理骨架

| 项目 | 内容 |
|---|---|
| 父任务 | P0-08 Worker 元数据、自动封面与学习辅助 |
| 父任务依赖 | P0-06、PR-06 |
| 波次 / 执行域 | W5 / WRK |
| 开发前置 | G0 |
| 联调前置 | P0-06A、P0-06B |
| 必读契约 | API §9.8、§12.2、§19；数据库 `media_jobs`、配额/敏感课程/终态触发器；Compose Worker 配置 |

## 目标

实现 Worker 原子领取、租约、重试、终态保护、应用级心跳、24 小时上传清理和孤儿对象重试清理，为 08B～08E 提供统一队列接口。

## 文件边界

可新建或修改：

- `elp-api/app/worker.py`
- `elp-api/app/services/media_queue.py`
- `elp-api/app/services/object_cleanup.py`
- `elp-api/app/services/worker_heartbeat.py`
- `elp-api/tests/test_media_queue*.py`
- `elp-api/tests/test_object_cleanup*.py`

只读或禁改：

- P0-06B 的 `models/media_job.py` 和上传服务、P0-06A 的配额/清理接口。
- `app/core/config.py`、`app/api/v1/router.py`、`app/main.py`。
- 08B～08E 处理模块、数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 使用数据库事务、行锁或条件更新原子领取 `PENDING/RETRY_WAIT` 任务，不能依赖普通 SELECT。
- [ ] 实现租约、`attempt_count/max_attempts`、`available_at`、指数退避或既定重试策略和崩溃恢复。
- [ ] `FAILED/SUCCEEDED/CANCELLED` 为终态，禁止更新或复活；重试使用非终态更新或同内容版本新任务。
- [ ] 通过唯一键和生成槽位保证任务去重，不使用“先查再插”替代数据库约束。
- [ ] Worker 执行前再次校验课程敏感性；敏感课程禁止 ASR/摘要/预置问答/学习辅助，不写 AI 日志。
- [ ] 每 24 小时清理超时 `UPLOADING`：取消任务、标记 `FAILED/UPLOAD_EXPIRED`、释放配额并异步删除不完整对象。
- [ ] 扫描 `raw/`、`derived/`、`covers/` 孤儿对象，依据数据库和清理操作日志重试删除；失败保留可重试记录并告警。
- [ ] 临时文件在成功、失败和取消路径均清理；不在内存中完整加载大视频。
- [ ] 提供应用级心跳文件和/或健康信号，不能只检查 PID 1；SIGTERM/SIGINT 优雅停止。
- [ ] API 请求线程只入队/查询，不调用 FFmpeg、ASR 或外部 AI。

## 验收要求

工作包完成定义：

- 多 Worker 并发领取无重复执行，终态不可复活，重试和租约恢复测试通过。
- 24 小时上传清理、配额释放、孤儿对象重试和临时文件清理通过。
- 敏感课程执行前阻断和 Worker 心跳通过；P0-06A/P0-06B 联调后才可完成。

父任务验收原文：

> API 不同步处理媒体；`READY` 后时长/宽/高冻结且不可回退为 `FAILED`；封面派生字段可在 `PENDING_REVIEW/PUBLISHED` 回写且不递增 `version`；封面失败使用占位图或保留旧封面；封面接口鉴权、ETag、404/410 行为正确，`Cache-Control: private, max-age=300, must-revalidate` 经反向代理透传不被覆盖；普通课程异步生成学习辅助并带来源与“AI 生成内容仅供参考”；敏感课程在 API、Worker、数据库三层阻断且不写 AI 日志；ASR/摘要/预置问答失败只影响学习辅助状态，不阻断审核、播放或进度保存；临时文件清理、任务幂等与 `raw/`/`derived/` 孤儿对象重试清理通过

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_media_queue*.py tests/test_object_cleanup*.py -q
uv run ruff check app tests/test_media_queue*.py tests/test_object_cleanup*.py
uv run mypy app
```

至少覆盖：并发领取、租约过期、重试上限、终态保护、唯一键冲突、敏感课程、上传超时、对象清理重试、临时目录、心跳和优雅停机。

交付报告：

```text
工作包：P0-08A
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
并发验证：多 Worker 领取与任务终态
运行验证：心跳、SIGTERM、上传/孤儿清理
遗留问题：无 / 具体说明
```
