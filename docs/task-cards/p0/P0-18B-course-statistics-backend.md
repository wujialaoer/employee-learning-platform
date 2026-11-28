# P0-18B 课程统计与学员明细后端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-18 核心统计后端 |
| 父任务依赖 | P0-14、P0-16 |
| 波次 / 执行域 | W11 / BE |
| 开发前置 | P0-18A |
| 联调前置 | — |
| 必读契约 | API §14.6～§14.8；数据库课程/学习/评价读模型 |

## 目标

实现课程统计列表、单课程统计和课程学员明细，严格限定讲师本人课程并避免 N+1。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/statistics_courses.py`
- `elp-api/app/schemas/course_statistics.py`
- `elp-api/app/services/statistics/courses.py`
- `elp-api/tests/test_course_statistics*.py`

只读或禁改：

- P0-18A 公共范围/指标、P0-14C 进度、P0-16A 评价。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`。
- P1 单学员跨课程明细、数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `GET /management/statistics/courses` 支持关键词、课程、分类、讲师、日期、排序和分页。
- [ ] 排序白名单为 learnerCount、completedLearnerCount、completedVideoCount、averageRating。
- [ ] `GET /management/statistics/courses/{courseId}` 返回课程指标、趋势、视频/学员状态分布。
- [ ] `GET /management/statistics/courses/{courseId}/learners` 支持关键词、状态和分页。
- [ ] 学员明细返回学员、状态、`completedVideoCount/totalVideoCount`、最近/开始/完成时间。
- [ ] 讲师只能查询本人课程；他人/不存在课程返回 `404 COURSE_NOT_FOUND`，无权限 `403 FORBIDDEN`。
- [ ] 使用 18A 的 Asia/Shanghai 日期和公开评价口径，批量查询避免 N+1。
- [ ] 不输出完成百分比，不实现 P1 单学员跨课程明细。

## 验收要求

工作包完成定义：

- 列表排序分页、单课程统计、学员明细、角色范围、404/403 和 N+1 检查通过。
- 指标与 18A/底表一致；工作包才可完成。

父任务验收原文：

> 学习人数/次数/完成数/评价数与底表对账；讲师范围强制限定本人课程；按 Asia/Shanghai 分日；避免 N+1；不输出完成百分比

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_course_statistics*.py -q
uv run ruff check app tests/test_course_statistics*.py
uv run mypy app
```

至少覆盖：排序白名单、分页、单课程、学员筛选、讲师范围、404/403、公开评价、时区、无百分比、查询计数。

交付报告：

```text
工作包：P0-18B
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
对账验证：课程指标与底表一致
性能验证：无 N+1、参数化、排序白名单
遗留问题：无 / 具体说明
```
