# P0-02B 个人中心、主动改密与退出

| 项目 | 内容 |
|---|---|
| 父任务 | P0-02 登录、改密与个人中心前端 |
| 父任务依赖 | P0-01、PR-05 |
| 波次 / 执行域 | W3 / FE |
| 开发前置 | P0-03A |
| 联调前置 | P0-01A |
| 必读契约 | 前端 §4.6、§6.7、§6.8、§7.2、§12；API §6.3、§6.4 |

## 目标

实现个人资料查看与显示名称编辑、主动修改密码和退出登录，确保版本冲突、Session/CSRF 轮换和用户数据清理符合契约。

## 文件边界

可新建或修改：

- `elp-web/src/pages/ProfileView.vue`
- `elp-web/src/api/profile/profile.ts`
- `elp-web/src/api/profile/types.ts`
- `elp-web/src/api/session/logout.ts`
- `elp-web/src/components/profile/ProfileForm.vue`
- `elp-web/src/router/modules/profile.ts`
- `elp-web/tests/unit/profile*.test.ts`

只读或禁改：

- P0-02A 的 `LoginView.vue`、`ChangePasswordView.vue`、`components/auth/ChangePasswordForm.vue`；主动改密复用其组件。
- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`、`src/api/types.ts`。
- 后端、数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 从 `GET /users/me` 展示账号、显示名称、角色、权限、状态、强制改密标记、会话到期时间和创建时间。
- [ ] 只允许编辑 `displayName`；提交携带当前 `version`，提交中禁用按钮。
- [ ] `409 VERSION_CONFLICT` 提示“数据已被他人修改”，重新加载后由用户确认再次提交，不静默覆盖。
- [ ] 主动改密复用 P0-02A 表单；成功后更新内存 CSRF 和会话到期时间，当前用户无需重新登录。
- [ ] 退出调用 `POST /auth/logout`，成功后清理内存 Session/CSRF、页面业务状态、sessionStorage 学习键和按用户隔离的待同步数据。
- [ ] 退出或切换账号后不得残留旧用户课程、进度或评价草稿。
- [ ] 覆盖加载、空数据、保存中、成功、失败、网络异常和会话过期状态。
- [ ] `/profile` 路由由本卡提供路由模块，交 P0-03B/整合所有者注册；不直接改中央路由表。
- [ ] 不出现头像上传、通知设置或其他范围外入口。

## 验收要求

工作包完成定义：

- 个人资料读取、显示名称修改、版本冲突、主动改密和退出清理通过。
- 改密响应轮换 Session/CSRF 后，内存令牌立即更新。
- 退出后刷新受保护页面必须回到登录页，旧用户数据不可恢复。
- 路由注册和真实 API 联调完成后，工作包才可完成。

父任务验收原文：

> 登录无注册/找回入口；CSRF 仅存内存；改密深链和刷新正确，响应轮换 Session/CSRF 后更新内存令牌；个人资料只允许修改显示名称并携带 `version`

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/profile*.test.ts
npm run build
```

浏览器必须验证：资料加载、名称保存、版本冲突重载、主动改密、退出后深链刷新、旧用户数据清理、键盘操作。

交付报告：

```text
工作包：P0-02B
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：资料、改密、退出、刷新、键盘
安全验证：内存令牌、用户隔离清理、无越权字段编辑
遗留问题：无 / 具体说明
```
