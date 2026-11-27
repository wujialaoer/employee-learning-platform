# P0-11B 学习工作台与我的学习后端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-11 学员课程查询后端 |
| 父任务依赖 | P0-04、P0-09 |
| 波次 / 执行域 | W4 / BE |
| 开发前置 | P0-04B |
| 联调前置 | P0-09B、P0-14C |
| 必读契约 | API §8.2、§8.3；数据库 `v_my_learning`、`course_learning_records`、`video_progress` |

## 目标

实现学习工作台和我的学习查询，提供继续学习、复习、最近学习课程和视频数量口径，不向前端输出完成百分比。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/me_learning.py`
- `elp-api/app/schemas/learning_dashboard.py`
- `elp-api/app/services/learning_dashboard.py`
- `elp-api/app/services/my_learning.py`
- `elp-api/tests/test_learning_dashboard*.py`
- `elp-api/tests/test_my_learning*.py`

只读或禁改：

- P0-11A 课程查询文件、P0-14C 进度文件、P0-04B 课程管理文件。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`。
- 前端、数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `GET /me/learning/dashboard` 返回用户摘要、`continueLearning` 和最近课程。
- [ ] 优先返回最近学习且有未完成视频的课程；全部完成时 `action=REVIEW`；无记录时 `continueLearning=null`、`recentCourses=[]`。
- [ ] `GET /me/learning/courses` 支持 `tab=learning|completed`、关键词、分类、最近学习排序和分页。
- [ ] 只返回当前用户已开始学习的课程，不接受客户端指定其他用户。
- [ ] 每项返回状态、`completedVideoCount`、`totalVideoCount`、最近学习时间、下一视频和动作。
- [ ] 不返回必修任务、截止日期、`progressPercent/completionRate` 或课程完成百分比。
- [ ] 最近学习时间使用服务端时间；按 API ISO 8601 输出，统计分日仍由统计服务负责。
- [ ] 对已下架或不可见课程按资源隐藏规则处理，不泄露非公开课程。

## 验收要求

工作包完成定义：

- 工作台空态、继续学习、复习、最近课程和我的学习筛选分页测试通过。
- 用户隔离、数量口径、动作和服务端时间正确，无完成百分比。
- P0-09B 与 P0-14C 合并并联调后，工作包才可完成。

父任务验收原文：

> 只返回已发布课程；个人状态来自服务端；不返回课程完成百分比；讲师访客与员工看到相同学员能力；学习辅助状态按课程敏感性派生

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_learning_dashboard*.py tests/test_my_learning*.py -q
uv run ruff check app tests/test_learning_dashboard*.py tests/test_my_learning*.py
uv run mypy app
```

至少覆盖：无记录空态、继续/复习、最近排序、tab/筛选/分页、用户隔离、下架隐藏、数量字段、无百分比。

交付报告：

```text
工作包：P0-11B
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
契约验证：用户隔离、动作、数量口径、服务端时间、无百分比
遗留问题：无 / 具体说明
```
