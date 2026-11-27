# P0-03B 权限 Store 与路由守卫

| 项目 | 内容 |
|---|---|
| 父任务 | P0-03 权限并集与路由守卫 |
| 父任务依赖 | P0-01 |
| 波次 / 执行域 | W3 / FE |
| 开发前置 | P0-03A |
| 联调前置 | P0-02A |
| 必读契约 | 前端 §3.1、§4.6、§7.3、§12；API §3.1～§3.3、§4.1 |

## 目标

建立前端统一会话恢复、权限并集、路由 Guard、按钮权限和 403/404 分流；所有页面只消费权限结果，不自行推断角色。

## 文件边界

可新建或修改：

- `elp-web/src/stores/user.ts`
- `elp-web/src/router/index.ts`
- `elp-web/src/router/modules/core.ts`
- `elp-web/src/composables/usePermission.ts`
- `elp-web/src/components/common/PermissionGate.vue`
- `elp-web/src/utils/safeRedirect.ts`
- `elp-web/tests/unit/router*.test.ts`
- `elp-web/tests/unit/permission*.test.ts`

只读或禁改：

- `src/api/client.ts`、`src/api/types.ts`、`src/App.vue`、`src/main.ts`。
- P0-02A/P0-02B 的页面与领域 API 文件；只约定 Store 和 Guard 接口。
- 后端、数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 扩展用户 Store：保存 `status`、`sessionExpiresAt`，提供恢复会话、权限判断、清空会话和 CSRF 内存同步。
- [ ] 应用启动或刷新受保护路由时调用 `GET /users/me`，未恢复前不得仅凭本地状态放行。
- [ ] 路由元数据使用 API 权限代码；多角色取并集，管理员不自动获得学员权限。
- [ ] `mustChangePassword=true` 时，除 `/change-password`、`/profile` 和必要认证页外统一跳转改密页。
- [ ] 未登录跳转 `/login?redirect={编码后的站内路径}`；登录/改密后只允许站内回跳。
- [ ] 模块无权访问进入 `/403`；资源不可见统一进入 `/404`，避免区分“不存在”和“无权查看”。
- [ ] 会话过期、停用或 CSRF 失效时清理内存业务状态；用户主动写请求不自动重放。
- [ ] 提供 `PermissionGate` 和 `hasPermission`，页面按钮与菜单使用同一权限代码。
- [ ] 建立 P0 路由模块注册机制；后续页面卡提供路由模块，由本卡/整合所有者统一注册。
- [ ] 不注册 P1 路由，不渲染 P1 占位入口。

## 验收要求

工作包完成定义：

- 管理员、讲师、员工、`lecturer2`、`multi_role` 的路由分流与权限并集测试通过。
- 刷新、深链、强制改密、403、404、会话过期和安全回跳通过浏览器验证。
- 前端 Guard 不替代后端授权；越权 API 仍由服务层返回正确状态。
- P0-02A 登录/改密联调完成后，工作包才可完成。

父任务验收原文：

> 多角色权限取并集；管理员不自动获得学员权限；`lecturer2` 可按学员访问他人已发布课程；越权页面和 API 分别返回正确状态

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/router*.test.ts tests/unit/permission*.test.ts
npm run build
```

浏览器必须验证：五账号首页分流、受保护路由刷新、改密深链、无权限模块、资源 404、外域 redirect 拒绝、P1 路由不注册。

交付报告：

```text
工作包：P0-03B
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：五账号、刷新、深链、403/404、回跳
安全验证：权限并集、内存会话、无 P1 入口
遗留问题：无 / 具体说明
```
