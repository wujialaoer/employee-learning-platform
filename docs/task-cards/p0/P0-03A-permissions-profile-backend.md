# P0-03A 权限与个人资料后端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-03 权限并集与路由守卫 |
| 父任务依赖 | P0-01 |
| 波次 / 执行域 | W2 / BE |
| 开发前置 | P0-01A |
| 联调前置 | — |
| 必读契约 | API §3.1～§3.3、§6.3、§16；数据库角色与用户模型 |

## 目标

实现统一权限并集、`users/me`、个人资料更新和 `homePath` 计算，使登录、刷新恢复和后续所有授权使用同一口径。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/users.py`
- `elp-api/app/schemas/users.py`
- `elp-api/app/services/permissions.py`
- `elp-api/app/services/profile.py`
- `elp-api/tests/test_permissions*.py`
- `elp-api/tests/test_profile*.py`

只读或禁改：

- P0-01A 的 `models/user.py`、`models/role.py`、`models/session.py`、`services/session.py`。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`app/models/__init__.py`。
- 前端、数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 权限固定为 API §3.1 清单；多角色取并集，管理员不自动获得 `course:learn/review:create`。
- [ ] `lecturer` 拥有学员能力；`lecturer2` 访问他人已发布课程时按学员处理。
- [ ] `GET /users/me` 返回 UUID、对象数组 `roles`、`permissions`、`mustChangePassword`、`version`、`csrfToken`、`sessionExpiresAt`、`homePath` 等契约字段。
- [ ] `GET /users/me` 设置 `Cache-Control: no-store`，不返回密码、哈希、Session ID 或 HttpOnly Cookie。
- [ ] `PATCH /users/me` 只允许修改 `displayName`，必须携带当前 `version`；冲突返回 `409 VERSION_CONFLICT` 和最新版本。
- [ ] `homePath` 由服务端按权限并集计算，登录与 `users/me` 使用同一函数。
- [ ] 强制改密白名单与 P0-01A 保持一致；未登录/过期返回 `401 UNAUTHENTICATED`。
- [ ] 所有后续服务通过统一权限依赖校验角色、资源归属和状态，不以角色名替代权限代码。

## 验收要求

工作包完成定义：

- 单角色、多角色、管理员无学员角色、讲师访客等权限用例通过。
- `users/me` 的字段、缓存头、版本冲突和强制改密行为通过契约测试。
- 登录响应与 `users/me` 的 `permissions/homePath` 完全一致。
- 路由由整合所有者注册后，前端可完成刷新恢复联调。

父任务验收原文：

> 多角色权限取并集；管理员不自动获得学员权限；`lecturer2` 可按学员访问他人已发布课程；越权页面和 API 分别返回正确状态

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_permissions*.py tests/test_profile*.py -q
uv run ruff check app tests/test_permissions*.py tests/test_profile*.py
uv run mypy app
```

至少覆盖：`multi_role` 并集、仅管理员无学员权限、`lecturer2` 学员能力、`users/me` 刷新、显示名称版本冲突、强制改密白名单、响应字段白名单。

交付报告：

```text
工作包：P0-03A
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
契约验证：roles、permissions、homePath、version、no-store
联调记录：登录与 users/me 口径一致
遗留问题：无 / 具体说明
```
