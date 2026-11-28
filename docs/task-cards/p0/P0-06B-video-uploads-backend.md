# P0-06B 视频上传后端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-06 章节、视频与上传后端 |
| 父任务依赖 | P0-04 |
| 波次 / 执行域 | W5 / BE |
| 开发前置 | P0-06A |
| 联调前置 | — |
| 必读契约 | API §2.5、§9.8、§16、§19.2；数据库 `videos`、`media_jobs`、`idempotency_keys`、配额约束 |

## 目标

实现 presigned POST 上传初始化、对象校验、上传确认、幂等和异步媒体任务入队。只支持单次 MP4 POST，不支持 PUT、分片或断点续传。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/video_uploads.py`
- `elp-api/app/schemas/upload.py`
- `elp-api/app/models/media_job.py`
- `elp-api/app/services/uploads.py`
- `elp-api/app/services/idempotency.py`
- `elp-api/tests/test_video_uploads*.py`
- `elp-api/tests/test_idempotency*.py`

只读或禁改：

- P0-06A 的章节、视频、配额和清理文件；通过其接口释放预占。
- P0-08A 的 Worker 队列文件、P0-04B 的课程文件。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`app/models/__init__.py`。
- canonical SQL、Alembic、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `POST /management/courses/{courseId}/videos/uploads` 必须携带 `Idempotency-Key`，缺失返回 `400 INVALID_REQUEST`。
- [ ] 服务端生成 `raw/{讲师UUID}/{视频UUID}/{文件名}` 对象键，不接受客户端路径，禁止路径穿越。
- [ ] 返回 `uploadMethod=POST`、`uploadUrl`、`formFields`、`fileField`、有效期、大小范围和 `quotaBytes/usedBytes`。
- [ ] `formFields` 原样包含 `key`、`Content-Type`、`policy`、`x-amz-algorithm`、`x-amz-credential`、`x-amz-date`、`x-amz-signature`，不得改名或改大小写。
- [ ] POST policy 限制对象键、`video/mp4`、`content-length-range` 和有效期；签名必须基于 `MINIO_PUBLIC_ENDPOINT`。
- [ ] 初始化时在事务内原子预占配额，`usedBytes` 包含本次预占；配额不足返回 `413 STORAGE_QUOTA_EXCEEDED`，不创建视频记录。
- [ ] 大小/类型错误分别返回 `413 UPLOAD_TOO_SMALL/LARGE`、`415 UNSUPPORTED_MEDIA_TYPE`。
- [ ] `POST /management/courses/{courseId}/videos/{videoId}/upload-complete` 不要求幂等键，按 `uploadId`、当前状态和任务唯一键保证幂等。
- [ ] 确认时校验对象存在、对象键一致、真实类型和大小；明显损坏返回 `422 VIDEO_METADATA_INVALID`，完整 FFprobe 留给 Worker，API 线程不执行长耗时媒体处理。
- [ ] 确认成功后设置 `PROCESSING`，原子创建 `VIDEO_METADATA` 任务；普通课程在 READY 后创建学习辅助任务，首个有效视频创建封面任务。
- [ ] 重复确认进入 `PROCESSING/READY/FAILED` 时返回当前状态，不重复创建任务、扣减配额或累计统计。
- [ ] 失败重传使用新的 `Idempotency-Key`；相同键不同请求体返回 `409 IDEMPOTENCY_CONFLICT`。

## 验收要求

工作包完成定义：

- 签名策略、对象键、配额预占、幂等和重复确认测试通过。
- 使用独立 MinIO 测试 Bucket 完成真实 POST 上传和确认联调，浏览器端点不出现容器内部地址。
- 不返回 MinIO 长期密钥，不向浏览器暴露平台 Session 或 CSRF 到 MinIO。

父任务验收原文：

> 返回 `uploadMethod=POST/uploadUrl/formFields`（签名字段名为 `x-amz-signature`）；对象键落在 `raw/` 前缀且策略限制键、类型和大小；初始化与确认均校验配额并返回 `quotaBytes/usedBytes`；失败可用新幂等键重传；删除章节/视频时清理关联任务、释放配额并记录可重试对象清理日志；不支持分片

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_video_uploads*.py tests/test_idempotency*.py -q
uv run ruff check app tests/test_video_uploads*.py tests/test_idempotency*.py
uv run mypy app
```

至少覆盖：缺失/重复/冲突幂等键、policy 字段、公开端点、对象键、大小/类型/配额、重复确认、任务唯一去重、无权访问、CSRF。

交付报告：

```text
工作包：P0-06B
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
MinIO 联调：真实 POST、CORS、对象校验、内部地址隔离
契约验证：幂等、配额、policy、任务入队、错误码
遗留问题：无 / 具体说明
```
