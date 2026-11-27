# P0-06A 章节、视频与清理后端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-06 章节、视频与上传后端 |
| 父任务依赖 | P0-04 |
| 波次 / 执行域 | W4 / BE |
| 开发前置 | P0-04B |
| 联调前置 | — |
| 必读契约 | API §9.4、§9.7～§9.9；数据库 `course_chapters`、`videos`、`media_jobs`、配额与结构冻结触发器 |

## 目标

实现章节/视频管理、排序启停、元数据只读、删除清理、配额释放和学习历史冻结。上传初始化与确认由 P0-06B 承接。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/curriculum.py`
- `elp-api/app/schemas/curriculum.py`
- `elp-api/app/models/chapter.py`
- `elp-api/app/models/video.py`
- `elp-api/app/services/curriculum.py`
- `elp-api/app/services/video_quota.py`
- `elp-api/app/services/media_cleanup.py`
- `elp-api/tests/test_curriculum*.py`
- `elp-api/tests/test_video_quota*.py`

只读或禁改：

- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`app/models/__init__.py`、`app/schemas/__init__.py`。
- P0-04B 课程文件、P0-06B 上传文件、P0-08A Worker 文件。
- canonical SQL、Alembic、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 新增/编辑/删除章节，校验标题 1～100、同课程排序唯一和课程状态权限。
- [ ] 编辑视频只接受标题、排序、启用状态和 `version`；请求携带元数据字段返回 `400 VALIDATION_ERROR`。
- [ ] `GET /management/courses/{courseId}/videos/{videoId}` 返回处理状态和只读元数据。
- [ ] 任一 `learning_sessions`、`course_learning_records`（含 `NOT_STARTED`）或 `video_progress` 行存在时，禁止结构新增/删除和 `enabled` 变更，返回 `409 COURSE_HAS_LEARNING_HISTORY`。
- [ ] 删除视频/章节仅允许可编辑且无学习记录的课程；在同一数据库事务取消/删除关联非终态任务、删除资源、释放原始视频配额并写操作日志。
- [ ] 操作日志记录 `raw/`、`derived/` 对象键和可重试清理信息；对象存储实际删除由 P0-08A 异步执行，不把 MinIO 失败伪装成数据库回滚。
- [ ] 删除或重排后重新计算首个有效视频并触发封面/学习辅助更新任务。
- [ ] 子资源变更后返回最新父课程 `version`；标题和排序仍按课程状态权限调整。
- [ ] 所有写操作校验 CSRF 和资源归属；数据库触发器错误映射为固定业务错误码。

## 验收要求

工作包完成定义：

- 章节/视频 CRUD、排序启停、版本冲突、元数据只读和归属负向用例通过。
- 有学习记录时结构冻结、无学习记录时可编辑、删除清理和配额释放通过独立数据库测试。
- 本卡不实现 presigned POST；P0-06B 完成后共同满足父任务上传验收。

父任务验收原文：

> 返回 `uploadMethod=POST/uploadUrl/formFields`（签名字段名为 `x-amz-signature`）；对象键落在 `raw/` 前缀且策略限制键、类型和大小；初始化与确认均校验配额并返回 `quotaBytes/usedBytes`；失败可用新幂等键重传；删除章节/视频时清理关联任务、释放配额并记录可重试对象清理日志；不支持分片

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_curriculum*.py tests/test_video_quota*.py -q
uv run ruff check app tests/test_curriculum*.py tests/test_video_quota*.py
uv run mypy app
```

数据库约束测试只能在独立 MariaDB 13.0.2 空库执行；至少覆盖结构冻结正反向、删除任务/配额/日志、排序唯一、版本冲突、元数据只读和状态锁。

交付报告：

```text
工作包：P0-06A
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
数据库验证：独立库约束用例 + 结果
契约验证：结构冻结、删除清理、配额、版本、错误码
遗留问题：无 / 具体说明
```
