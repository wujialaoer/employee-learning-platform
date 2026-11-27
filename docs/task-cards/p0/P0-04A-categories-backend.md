# P0-04A 分类后端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-04 分类与课程管理后端 |
| 父任务依赖 | P0-03 |
| 波次 / 执行域 | W3 / BE |
| 开发前置 | P0-03A |
| 联调前置 | — |
| 必读契约 | API §3.1、§7、§16；数据库 `course_categories` 与课程分类约束 |

## 目标

实现分类查询、管理员新增/编辑/排序/启停，保证停用分类不可新选但历史课程关联保留。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/categories.py`
- `elp-api/app/schemas/category.py`
- `elp-api/app/models/category.py`
- `elp-api/app/services/categories.py`
- `elp-api/tests/test_categories*.py`

只读或禁改：

- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`app/models/__init__.py`、`app/schemas/__init__.py`。
- P0-03A 的权限/用户服务和 P0-04B 的课程文件。
- canonical SQL、Alembic、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `GET /categories` 仅返回启用分类，用于学员筛选和讲师新建课程。
- [ ] `GET /admin/categories` 返回全部分类，需要 `category:manage`。
- [ ] `POST /admin/categories` 校验名称 1～50、唯一、`sortOrder` 非负和 `enabled`。
- [ ] `PATCH /admin/categories/{categoryId}` 必须携带当前 `version`；冲突返回 `409 VERSION_CONFLICT` 和最新版本。
- [ ] 停用分类后不可新选；已有课程保留关联并可显示分类名称。
- [ ] 不提供物理删除分类接口。
- [ ] 无权限返回 `403 FORBIDDEN`，不存在返回 `404 NOT_FOUND`。
- [ ] 所有写操作校验 CSRF，列表/详情按契约设置缓存头并避免泄露管理字段。

## 验收要求

工作包完成定义：

- 分类查询、新增、编辑、排序、启停、版本冲突和权限负向用例通过。
- 停用分类的历史关联与新建选择行为通过集成测试。
- 路由注册后接口可运行，数据库无需结构变更。

父任务验收原文：

> 分类停用后不可新选但历史关联保留；讲师只能管理本人课程；`OFFLINE` 仅管理员可编辑；所有响应包含 `sensitivity`

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_categories*.py -q
uv run ruff check app tests/test_categories*.py
uv run mypy app
```

至少覆盖：启用/全量查询、名称唯一、排序非负、版本冲突、停用后不可新选、历史关联保留、无权限、不存在、CSRF。

交付报告：

```text
工作包：P0-04A
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
契约验证：version、404/403、历史关联、缓存头
遗留问题：无 / 具体说明
```
