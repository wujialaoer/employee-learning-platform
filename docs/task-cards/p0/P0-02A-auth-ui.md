# P0-02A 登录与强制改密前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-02 登录、改密与个人中心前端 |
| 父任务依赖 | P0-01、PR-05 |
| 波次 / 执行域 | W2 / FE |
| 开发前置 | P0-01A |
| 联调前置 | P0-03A |
| 必读契约 | 前端 §4.6、§7.1、§11.4、§12；API §2.2、§3.3、§6 |

## 目标

把现有登录和修改密码占位页实现为完整表单，接通认证 API、内存 CSRF、强制改密和站内回跳。本卡不负责个人资料页和退出入口。

## 文件边界

可新建或修改：

- `elp-web/src/pages/LoginView.vue`
- `elp-web/src/pages/ChangePasswordView.vue`
- `elp-web/src/api/auth/auth.ts`
- `elp-web/src/api/auth/types.ts`
- `elp-web/src/components/auth/LoginForm.vue`
- `elp-web/src/components/auth/ChangePasswordForm.vue`
- `elp-web/tests/unit/auth*.test.ts`

只读或禁改：

- `src/stores/user.ts`、`src/router/index.ts`：归 P0-03B。
- `src/api/client.ts`、`src/api/types.ts`：只调用既有 `setCsrfToken/clearCsrfToken/ApiError`。
- 后端、数据库、共享布局和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 进入登录页和每次提交前调用 `GET /auth/csrf`，Token 只存内存，不读取 HttpOnly Cookie。
- [ ] 登录表单包含账号、密码、显示/隐藏密码、基础校验、提交中和失败状态。
- [ ] 登录写请求携带 `X-CSRF-Token`；CSRF 失效时刷新 Token 并提示用户重新提交，不自动重放。
- [ ] 登录成功用响应中的新 `csrfToken` 更新内存，并按服务端 `homePath` 或安全站内 `redirect` 跳转。
- [ ] 回跳只允许站内路径，拒绝 `//`、外域 URL 和协议相对地址。
- [ ] 强制改密页校验当前密码、新密码和确认密码；成功后更新内存 CSRF、清除强制改密状态并回跳原站内目标。
- [ ] 覆盖 `401 INVALID_CREDENTIALS`、`403 ACCOUNT_DISABLED`、`403 CSRF_TOKEN_*`、`429 RATE_LIMITED`、`409 VERSION_CONFLICT` 和网络异常。
- [ ] 登录页不出现注册、找回密码、第三方登录或角色选择器。
- [ ] 所有用户内容按纯文本渲染，错误提示支持 `aria-live`，表单具备可见标签和键盘焦点。

## 验收要求

工作包完成定义：

- 登录、强制改密、改密后深链回跳和刷新恢复通过浏览器验证。
- CSRF 不进入 URL、localStorage、sessionStorage 或日志。
- 写请求不自动重放；按钮防重复提交；错误状态完整。
- P0-03A 合并并完成真实登录/改密联调后，工作包才可完成。

父任务验收原文：

> 登录无注册/找回入口；CSRF 仅存内存；改密深链和刷新正确，响应轮换 Session/CSRF 后更新内存令牌；个人资料只允许修改显示名称并携带 `version`

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/auth*.test.ts
npm run build
```

浏览器必须验证：登录失败、CSRF 失效后重提、强制改密成功回跳、改密页刷新、未登录访问受保护路由、无外域重定向。

交付报告：

```text
工作包：P0-02A
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：登录、改密、深链、刷新、键盘操作
安全验证：CSRF 内存、回跳白名单、无自动重放
遗留问题：无 / 具体说明
```
