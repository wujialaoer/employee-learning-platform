# P0-11A 课程中心与详情后端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-11 学员课程查询后端 |
| 父任务依赖 | P0-04、P0-09 |
| 波次 / 执行域 | W4 / BE |
| 开发前置 | P0-04B |
| 联调前置 | P0-09B |
| 必读契约 | API §3.2、§8.4、§8.5、§12.2；数据库 `v_course_catalog`、`v_active_videos`、学习与评价读模型 |

## 目标

实现学员课程中心、课程详情和目录查询，只返回已发布课程，并按当前用户附带个人学习状态和学习辅助状态。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/courses.py`
- `elp-api/app/schemas/course_catalog.py`
- `elp-api/app/services/course_catalog.py`
- `elp-api/app/services/course_detail.py`
- `elp-api/tests/test_course_catalog*.py`
- `elp-api/tests/test_course_detail*.py`

只读或禁改：

- P0-04B 课程管理文件、P0-06A 章节视频文件、P0-09B 审核文件。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`app/models/__init__.py`。
- 前端、数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `GET /courses` 支持关键词、分类、`latest/recentlyLearned/rating` 排序和分页，只返回 `PUBLISHED`。
- [ ] `GET /courses/{courseId}` 返回课程头部、目录、个人状态、有效视频数和封面；只返回启用章节/视频。
- [ ] 普通学员不可见非公开课程返回 `404 COURSE_NOT_FOUND`；无 `course:learn` 返回 `403 FORBIDDEN`。
- [ ] 讲师访问他人课程时与员工看到相同学员能力，不返回管理能力。
- [ ] 个人状态来自服务端学习记录，动作仅为 `START/CONTINUE/REVIEW`。
- [ ] 响应包含 `sensitivity`；敏感课程学习辅助状态为 `DISABLED`，不返回生成内容。
- [ ] 不输出 `progressPercent/completionRate` 或课程完成百分比。
- [ ] 使用 `v_course_catalog`/`v_active_videos` 作为基础读模型，但在服务层继续追加角色、课程归属和资源可见性过滤。
- [ ] 含个人学习状态的响应使用 `no-store` 或等效私有策略，不得使用 `public`。
- [ ] 不实现 P1 测验接口，不返回测验入口能力。

## 验收要求

工作包完成定义：

- 课程列表、筛选排序分页、详情目录、个人状态和资源隐藏契约测试通过。
- 仅已发布课程可见；讲师访客与员工能力一致；敏感课程状态正确。
- P0-09B 合并并联调后，工作包才可完成。

父任务验收原文：

> 只返回已发布课程；个人状态来自服务端；不返回课程完成百分比；讲师访客与员工看到相同学员能力；学习辅助状态按课程敏感性派生

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_course_catalog*.py tests/test_course_detail*.py -q
uv run ruff check app tests/test_course_catalog*.py tests/test_course_detail*.py
uv run mypy app
```

至少覆盖：非公开 404、无权限 403、筛选排序分页、启用目录、个人动作、讲师访客、敏感课程、无百分比、缓存头。

交付报告：

```text
工作包：P0-11A
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
契约验证：PUBLISHED、404/403、个人状态、sensitivity、无百分比
遗留问题：无 / 具体说明
```
