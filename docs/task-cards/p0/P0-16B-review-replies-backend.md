# P0-16B 讲师评价回复后端

> 历史任务卡：CR-12 已改为每条根评论多条讲师回复；当前实现见 `management_comments.py`、`management_comments` 服务和 `docs/evidence/cr12-final-report.md`。

| 项目 | 内容 |
|---|---|
| 父任务 | P0-16 评价、回复与处置后端 |
| 父任务依赖 | P0-11 |
| 波次 / 执行域 | W6 / BE |
| 开发前置 | P0-16A、P0-04B |
| 联调前置 | — |
| 必读契约 | API §10.1、§10.2、§2.5；数据库 `review_replies` 唯一约束与版本字段 |

## 目标

实现讲师本人课程评价查询和一条公开回复的新增/更新，严格校验课程归属和回复自身版本。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/management_reviews.py`
- `elp-api/app/schemas/review_reply.py`
- `elp-api/app/models/review_reply.py`
- `elp-api/app/services/review_replies.py`
- `elp-api/tests/test_review_replies*.py`

只读或禁改：

- P0-16A 评价模型/服务、P0-16C 处置文件、P0-04B 课程归属服务。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`app/models/__init__.py`。
- 数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `GET /management/reviews` 支持课程、评分、是否回复、时间范围和分页，只返回当前讲师本人课程评价。
- [ ] 列表返回评价内容版本和独立 `reply.version`、`moderationStatus`、回复内容与时间。
- [ ] `PUT /management/reviews/{reviewId}/reply` 校验评价所属课程讲师的当前用户身份。
- [ ] 尚无回复时 `version=0`，已有回复时使用回复自身版本；冲突返回 `409 VERSION_CONFLICT`。
- [ ] 一条评价最多一条回复；重复 PUT 更新同一条，不要求 `Idempotency-Key`。
- [ ] 回复长度 1～1000，按纯文本存储；隐藏评价的回复不在学员端公开。
- [ ] 讲师访问他人课程返回 `403 FORBIDDEN`；评价不存在或不属于本人课程返回 `404 NOT_FOUND`。
- [ ] 所有写操作校验 CSRF；列表避免 N+1。

## 验收要求

工作包完成定义：

- 本人课程筛选、回复新增/更新、版本冲突、一条回复和隐藏状态测试通过。
- 越权讲师与资源隐藏行为正确；P0-16A/P0-04B 合并并联调后才可完成。

父任务验收原文：

> 一人一课一条；讲师只能回复本人课程；隐藏评价不参与公开聚合；处置记录不可变

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_review_replies*.py -q
uv run ruff check app tests/test_review_replies*.py
uv run mypy app
```

至少覆盖：本人/他人课程、回复 version 0/冲突、重复 PUT、长度边界、隐藏评价、404/403、CSRF、分页和 N+1。

交付报告：

```text
工作包：P0-16B
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
契约验证：课程归属、回复唯一、独立版本、隐藏不可公开
遗留问题：无 / 具体说明
```
