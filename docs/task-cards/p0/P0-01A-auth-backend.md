# P0-01A 认证后端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-01 认证后端 |
| 父任务依赖 | PR-04、PR-08 |
| 波次 / 执行域 | W1 / BE |
| 开发前置 | G0 |
| 联调前置 | — |
| 必读契约 | API §2.2、§3.3、§6、§16、§19.1；数据库 `users`、`roles`、`user_roles`、`sessions` |

## 目标

实现服务端 Session 认证和强制改密后端：公开预登录 CSRF、登录/退出、Argon2id、限流、会话与 CSRF 轮换、旧会话失效和强制改密白名单。不得引入 JWT 或公开注册。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/auth.py`
- `elp-api/app/schemas/auth.py`
- `elp-api/app/services/auth.py`
- `elp-api/app/services/session.py`
- `elp-api/app/services/password.py`
- `elp-api/app/core/security.py`
- `elp-api/app/models/user.py`
- `elp-api/app/models/role.py`
- `elp-api/app/models/session.py`
- `elp-api/tests/test_auth*.py`

只读或禁改：

- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`app/models/__init__.py`：由整合所有者登记。
- `app/services/permissions.py`、`app/api/v1/users.py`：归 P0-03A。
- 数据库 canonical SQL、Alembic、前端文件和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `GET /auth/csrf` 公开返回 `csrfToken/expiresAt`，设置仅 HttpOnly 的 `elp_pre_csrf`，响应 `no-store`。
- [ ] `POST /auth/login` 校验 `X-CSRF-Token`；缺失/无效分别返回 `403 CSRF_TOKEN_MISSING/CSRF_TOKEN_INVALID`。
- [ ] 使用 Argon2id 校验密码；错误凭据 `401 INVALID_CREDENTIALS`，停用账号 `403 ACCOUNT_DISABLED`，限流 `429 RATE_LIMITED`。
- [ ] 登录成功创建服务端 Session，轮换 Session ID 与 CSRF；Cookie 仅 HttpOnly，按配置设置 Secure/SameSite。
- [ ] 登录响应返回用户、`roles`、`permissions`、`mustChangePassword`、`csrfToken`、`sessionExpiresAt`、`homePath`，不返回密码、哈希或 Session ID。
- [ ] `POST /auth/logout` 校验 CSRF 并撤销当前会话。
- [ ] `POST /users/me/password` 校验当前密码和密码策略；成功后清除强制改密标记，撤销该用户全部旧会话并重建当前 Session/CSRF。
- [ ] 未改密用户只允许 `GET /auth/csrf`、`GET/PATCH /users/me`、`POST /users/me/password`、`POST /auth/logout`；其他业务接口返回 `403 FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED`。
- [ ] 日志只记录 `requestId`、操作结果和脱敏账号标识，不记录密码、哈希、Session ID 或 CSRF Token。

## 验收要求

工作包完成定义：

- 认证正向流程和全部负向用例通过；五个种子账号可登录。
- 登录、改密、退出后旧 Session/CSRF 均失效，当前改密会话可无感重建。
- 统一响应、错误码、Cookie 和 `Cache-Control` 符合契约。
- 路由由整合所有者注册后，`/api/v1/health` 与认证接口可同时运行。

父任务验收原文：

> 登录 CSRF 缺失/无效/轮换测试通过；旧 Session/CSRF 失效；改密后所有旧会话（含当前旧会话）失效并重建当前 Session/CSRF；种子账号登录成功；未改密业务接口返回 `403 FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED`

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_auth*.py -q
uv run ruff check app tests/test_auth*.py
uv run mypy app
```

至少覆盖：CSRF 缺失/无效/过期、错误密码、停用账号、限流、登录轮换、退出失效、改密全会话失效、强制改密白名单、响应脱敏。

交付报告：

```text
工作包：P0-01A
变更文件：
自动化验证：命令 + 结果
契约/安全验证：CSRF、Cookie、轮换、脱敏、负向用例
联调记录：路由注册与健康检查
遗留问题：无 / 具体说明
```
