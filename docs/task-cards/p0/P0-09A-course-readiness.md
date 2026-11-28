# P0-09A 课程就绪校验器

| 项目 | 内容 |
|---|---|
| 父任务 | P0-09 审核与上下架后端 |
| 父任务依赖 | P0-08 |
| 波次 / 执行域 | W8 / BE |
| 开发前置 | P0-08B、P0-08C、P0-08E |
| 联调前置 | — |
| 必读契约 | API §9.5、§17.1；数据库课程状态机、有效视频、封面发布门槛 |

## 目标

实现可复用的纯课程就绪校验器，为提交审核和审核通过提供同一套结构化错误，不直接执行状态迁移。

## 文件边界

可新建或修改：

- `elp-api/app/services/course_readiness.py`
- `elp-api/app/schemas/course_readiness.py`
- `elp-api/tests/test_course_readiness*.py`

只读或禁改：

- P0-08B/P0-08C/P0-08E 媒体状态、P0-04B 课程模型、P0-09B 审核状态机。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`。
- 数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 输入使用不可变快照 DTO，校验课程名称、分类、简介和敏感性完整。
- [ ] 至少一个启用章节；每个启用章节至少一个启用且 READY 的视频。
- [ ] 不存在启用的 `UPLOADING/PROCESSING/FAILED` 视频。
- [ ] READY 视频时长、宽度、高度完整且为正数。
- [ ] 自动封面状态为 `READY` 或 `PLACEHOLDER`。
- [ ] 课程内容可预览，启用目录和视频归属一致。
- [ ] 学习辅助处理中或失败不参与阻断条件。
- [ ] 返回结构化问题列表，包含章节/视频 ID 和稳定错误码，供 API 映射为 `422 COURSE_NOT_READY`。
- [ ] 不写数据库、不修改课程状态、不调用 FFmpeg 或外部服务。

## 验收要求

工作包完成定义：

- 空课程、无启用章节、空章节、处理中/失败视频、元数据缺失、封面 PENDING 等表驱动用例通过。
- 学习辅助失败/处理中不阻断；校验器无副作用，可被 09B 在同一事务按当前版本调用。

父任务验收原文：

> 空课程/处理中/失败视频返回 `422 COURSE_NOT_READY`；驳回原因必填；审核记录不可变；下架未修改可直接上架，修改后必须重新审核；学习辅助处理中或失败不阻断审核

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_course_readiness*.py -q
uv run ruff check app tests/test_course_readiness*.py
uv run mypy app
```

至少覆盖：全部负向条件、边界值、结构化错误、无数据库写入、学习辅助状态解耦。

交付报告：

```text
工作包：P0-09A
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
契约验证：就绪条件、422 映射输入、学习辅助解耦、无副作用
遗留问题：无 / 具体说明
```
