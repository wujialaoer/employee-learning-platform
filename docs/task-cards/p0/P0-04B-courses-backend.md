# P0-04B 课程管理后端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-04 分类与课程管理后端 |
| 父任务依赖 | P0-03 |
| 波次 / 执行域 | W3 / BE |
| 开发前置 | P0-03A |
| 联调前置 | P0-04A |
| 必读契约 | API §3、§9.2～§9.6、§16；数据库 `courses`、审核/敏感课程/课程结构冻结约束 |

## 目标

实现讲师/管理员课程列表、工作台、创建、编辑、详情和预览数据，统一敏感性、状态权限、资源归属、乐观锁和课程结构冻结映射。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/management_courses.py`
- `elp-api/app/api/v1/management_dashboard.py`
- `elp-api/app/schemas/course.py`
- `elp-api/app/models/course.py`
- `elp-api/app/services/courses.py`
- `elp-api/app/services/course_access.py`
- `elp-api/tests/test_courses*.py`
- `elp-api/tests/test_course_access*.py`

只读或禁改：

- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`app/models/__init__.py`、`app/schemas/__init__.py`。
- P0-04A 分类文件、P0-06A 章节/视频文件、P0-09B 审核文件。
- `services/idempotency.py` 归 P0-06B；本卡创建课程幂等先在 `services/courses.py` 内按 API §2.5 实现，后续抽取不得改变契约。
- 数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `GET /management/dashboard` 只统计当前讲师本人课程；管理员走独立平台工作台契约。
- [ ] `GET /management/courses` 支持关键词、分类、状态、提交时间范围和分页；讲师传入的 `lecturerId` 必须被忽略。
- [ ] `POST /management/courses` 校验标题 1～100、简介 1～5000、启用分类和 `sensitivity=NORMAL|SENSITIVE`，要求 `Idempotency-Key`。
- [ ] 管理员可代建并指定讲师；讲师创建时服务端强制当前用户，不信任客户端 `lecturerId`。
- [ ] `GET/PATCH /management/courses/{courseId}` 校验归属和状态；`PATCH` 携带 `version`，冲突返回 `409 VERSION_CONFLICT`。
- [ ] `DRAFT/REJECTED` 允许讲师编辑；`PENDING_REVIEW/PUBLISHED` 锁定；`OFFLINE` 仅管理员可编辑。
- [ ] 创建、编辑、详情、预览和列表响应均包含 `sensitivity`；敏感课程学习辅助状态派生为 `DISABLED`。
- [ ] 课程改为敏感时，在同一事务取消未完成 AI 任务并清理学习辅助/AI 日志；数据库拒绝敏感课程 AI 写入。
- [ ] `GET /management/courses/{courseId}/preview` 返回基本信息、封面、启用目录、处理状态、审核记录和可见能力，不创建学习会话或进度。
- [ ] 将数据库课程结构冻结、内容锁和状态机错误映射为 `409 COURSE_HAS_LEARNING_HISTORY`、`409 COURSE_CONTENT_LOCKED`、`409 INVALID_STATE_TRANSITION`。
- [ ] 章节/视频变化导致父课程 `version` 递增时，编辑响应返回最新版本；封面派生字段不递增版本。
- [ ] 管理列表使用 `completedVideoRecordCount/validVideoCount`，不返回课程完成百分比。

## 验收要求

工作包完成定义：

- 课程创建、列表、详情、编辑、预览、敏感性、归属、状态锁和版本冲突用例通过。
- 停用分类历史关联、管理员代建、讲师越权、敏感课程清理和结构冻结映射通过。
- 创建课程幂等键缺失/重复/请求体冲突行为符合 API §2.5。
- P0-04A 合并并联调后，工作包才可完成。

父任务验收原文：

> 分类停用后不可新选但历史关联保留；讲师只能管理本人课程；`OFFLINE` 仅管理员可编辑；所有响应包含 `sensitivity`

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_courses*.py tests/test_course_access*.py -q
uv run ruff check app tests/test_courses*.py tests/test_course_access*.py
uv run mypy app
```

至少覆盖：五角色权限、本人/他人课程、管理员代建、状态矩阵、版本冲突、幂等键、敏感性、预览不写学习数据、无完成百分比。

交付报告：

```text
工作包：P0-04B
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
契约验证：sensitivity、version、状态锁、归属、幂等、预览隔离
遗留问题：无 / 具体说明
```
