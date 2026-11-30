# P0-16C 管理员评价处置后端

> 历史任务卡：CR-12 已改为根评论隐藏/恢复且不影响评分聚合；当前实现见 `admin_comments.py`、`comment_moderation.py` 和 `docs/evidence/cr12-final-report.md`。

| 项目 | 内容 |
|---|---|
| 父任务 | P0-16 评价、回复与处置后端 |
| 父任务依赖 | P0-11 |
| 波次 / 执行域 | W6 / BE |
| 开发前置 | P0-16A |
| 联调前置 | — |
| 必读契约 | API §10.1、§10.3、§2.5；数据库 `review_moderation_records`、`moderation_version`、追加式约束 |

## 目标

实现管理员评价查询、隐藏/恢复、幂等和不可变处置记录，确保隐藏评价不进入公开列表和评分聚合。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/admin_reviews.py`
- `elp-api/app/schemas/review_moderation.py`
- `elp-api/app/models/review_moderation.py`
- `elp-api/app/services/review_moderation.py`
- `elp-api/tests/test_review_moderation*.py`

只读或禁改：

- P0-16A 评价服务、P0-16B 回复文件、P0-06B 幂等服务。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`app/models/__init__.py`。
- 数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `GET /admin/reviews` 支持关键词、课程、评分、`VISIBLE/HIDDEN`、时间范围和分页。
- [ ] `POST /admin/reviews/{reviewId}/moderation` 要求 `Idempotency-Key`，动作仅 `HIDE/RESTORE`。
- [ ] 处置必须携带当前 `moderation_version`，与评价内容版本分离；冲突返回 `409 VERSION_CONFLICT`。
- [ ] 隐藏/恢复原因必填；重复隐藏等非法状态迁移返回 `409 INVALID_STATE_TRANSITION`。
- [ ] 同一事务更新评价公开状态和处置版本，并追加 `review_moderation_records` 与操作日志。
- [ ] 处置记录不可更新或删除；不提供物理删除评价入口。
- [ ] `HIDDEN` 评价不进入公开列表、评价数和平均评分，回复也不公开；`RESTORE` 后恢复聚合。
- [ ] 无 `review:moderate` 返回 `403 FORBIDDEN`，不存在返回 `404 NOT_FOUND`。

## 验收要求

工作包完成定义：

- 查询筛选、隐藏/恢复、幂等、版本冲突、非法迁移和处置记录追加测试通过。
- 公开聚合随处置实时变化，记录不可变；P0-16A 合并并联调后才可完成。

父任务验收原文：

> 一人一课一条；讲师只能回复本人课程；隐藏评价不参与公开聚合；处置记录不可变

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_review_moderation*.py -q
uv run ruff check app tests/test_review_moderation*.py
uv run mypy app
```

至少覆盖：HIDE/RESTORE、原因必填、幂等缺失/重复/冲突、版本、非法状态、公开聚合、追加记录、404/403、CSRF。

交付报告：

```text
工作包：P0-16C
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
契约验证：处置版本、幂等、不可变记录、公开聚合
遗留问题：无 / 具体说明
```
