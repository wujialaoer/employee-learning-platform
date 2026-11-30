# P0-16A 公开评价后端

> 历史任务卡：CR-12 已拆分为独立评分与无限评论；当前实现见 `course_ratings.py`、`ratings.py`、`course_comments.py`、`comments.py` 和 `docs/evidence/cr12-final-report.md`。

| 项目 | 内容 |
|---|---|
| 父任务 | P0-16 评价、回复与处置后端 |
| 父任务依赖 | P0-11 |
| 波次 / 执行域 | W5 / BE |
| 开发前置 | P0-11A |
| 联调前置 | P0-09B |
| 必读契约 | API §8.10、§16；数据库 `course_reviews`、公开评价视图与唯一约束 |

## 目标

实现学员课程评价查询与提交、公开评分聚合和一人一课一条约束。讲师回复和管理员处置分别由 P0-16B/P0-16C 承接。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/course_reviews.py`
- `elp-api/app/schemas/review.py`
- `elp-api/app/models/course_review.py`
- `elp-api/app/services/reviews.py`
- `elp-api/tests/test_reviews*.py`

只读或禁改：

- P0-11A 课程访问服务、P0-16B 回复文件、P0-16C 处置文件。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`app/models/__init__.py`。
- 数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `GET /courses/{courseId}/reviews` 支持 `rating`、`page`、`pageSize`，返回摘要、评分分布、`myReview`、列表和分页。
- [ ] 只允许访问已发布且当前用户可学习的课程；不可见课程返回 `404 COURSE_NOT_FOUND`。
- [ ] 公开列表、`reviewCount`、`averageRating` 和评分分布只聚合 `VISIBLE` 评价。
- [ ] `myReview` 只返回当前用户本人的评价，不向其他用户泄露。
- [ ] `POST /courses/{courseId}/reviews` 校验 `review:create`、评分 1～5、内容 1～500。
- [ ] 一人一课一条，重复提交返回 `409 REVIEW_ALREADY_EXISTS`；不要求 `Idempotency-Key`。
- [ ] 隐藏评价不进入公开列表和聚合；已提交用户可看到“已评价”状态。
- [ ] 评价内容按纯文本存储和返回，不在后端生成 HTML。
- [ ] 列表避免 N+1，讲师回复通过 P0-16B 的关联数据组合，未实现时返回空回复。

## 验收要求

工作包完成定义：

- 查询、提交、分页、评分聚合、一人一课一条和隐藏排除测试通过。
- 课程访问权、用户隔离、重复评价和纯文本契约正确。
- P0-09B 合并并联调后，工作包才可完成。

父任务验收原文：

> 一人一课一条；讲师只能回复本人课程；隐藏评价不参与公开聚合；处置记录不可变

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_reviews*.py -q
uv run ruff check app tests/test_reviews*.py
uv run mypy app
```

至少覆盖：评分/长度边界、重复评价、公开聚合排除隐藏、`myReview` 隔离、分页、非公开 404、无权限 403、CSRF、N+1。

交付报告：

```text
工作包：P0-16A
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
契约验证：一人一课一条、公开聚合、用户隔离、纯文本
遗留问题：无 / 具体说明
```
