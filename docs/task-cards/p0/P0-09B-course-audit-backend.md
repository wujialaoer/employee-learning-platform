# P0-09B 课程审核与上下架后端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-09 审核与上下架后端 |
| 父任务依赖 | P0-08 |
| 波次 / 执行域 | W9 / BE |
| 开发前置 | P0-09A |
| 联调前置 | P0-04B |
| 必读契约 | API §9.5、§11、§17.1；数据库课程状态机、`course_audit_records`、幂等与乐观锁 |

## 目标

实现提交审核、管理员通过/驳回、下架/重新上架和不可变审核记录，所有状态迁移在同一事务按当前版本复核。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/course_audits.py`
- `elp-api/app/api/v1/admin_course_status.py`
- `elp-api/app/schemas/course_audit.py`
- `elp-api/app/models/course_audit.py`
- `elp-api/app/services/course_audit.py`
- `elp-api/tests/test_course_audit*.py`

只读或禁改：

- P0-09A 就绪校验器、P0-04B 课程服务、P0-06B 幂等服务。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`app/models/__init__.py`。
- 数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `POST /management/courses/{courseId}/submit` 要求 `Idempotency-Key` 和当前 `version`，仅允许 DRAFT/REJECTED 讲师本人课程，管理员可提交 OFFLINE。
- [ ] 提交前在同一事务调用 P0-09A 按当前版本复核；不满足返回 `422 COURSE_NOT_READY` 和结构化 errors。
- [ ] `POST /admin/courses/{courseId}/audit/decision` 要求幂等键，仅 PENDING_REVIEW 可 APPROVE/REJECT；驳回原因必填。
- [ ] 审核通过设置 `PUBLISHED/approved_version=version/published_at`，员工和讲师访客立即可见。
- [ ] `PATCH /admin/courses/{courseId}/status` 要求幂等键，仅 PUBLISHED→OFFLINE、OFFLINE→PUBLISHED。
- [ ] REPUBLISH 必须 `approvedVersion=version` 且下架后未修改，否则返回 `409 INVALID_STATE_TRANSITION`。
- [ ] 下架后课程详情/视频流/封面分别返回 `404 COURSE_NOT_FOUND/NOT_FOUND/COVER_NOT_FOUND`，历史进度保留。
- [ ] 审核、下架、重新上架和管理员 OFFLINE 编辑写入不可变审核记录与操作日志。
- [ ] 版本冲突返回 `409 VERSION_CONFLICT`；状态冲突返回 `409 INVALID_STATE_TRANSITION`；学习辅助失败不阻断审核。

## 验收要求

工作包完成定义：

- 提交、通过、驳回、下架、直接重新上架、修改后重新审核和幂等测试通过。
- 审核记录不可变，当前版本复核和资源隐藏正确；P0-04B 联调后才可完成。

父任务验收原文：

> 空课程/处理中/失败视频返回 `422 COURSE_NOT_READY`；驳回原因必填；审核记录不可变；下架未修改可直接上架，修改后必须重新审核；学习辅助处理中或失败不阻断审核

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_course_audit*.py -q
uv run ruff check app tests/test_course_audit*.py
uv run mypy app
```

至少覆盖：全部状态迁移、幂等缺失/重复/冲突、版本冲突、空课程/处理中/失败、驳回原因、记录追加、下架隐藏、REPUBLISH 条件。

交付报告：

```text
工作包：P0-09B
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
契约验证：状态机、幂等、版本、422/409、不可变记录
遗留问题：无 / 具体说明
```
