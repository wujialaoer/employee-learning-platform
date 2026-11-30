# 前端路由未登录矩阵

- 日期：2026-11-30
- 环境：Podman Web `http://127.0.0.1:8081`
- 结果：**30 / 30 PASS**

| 请求路由 | 期望落地 | 实际落地 | 结果 |
|---|---|---|---|
| `/admin/dashboard` | `/login` | `/login` | PASS |
| `/admin/course-audits` | `/login` | `/login` | PASS |
| `/admin/courses/:courseId/audit` | `/login` | `/login` | PASS |
| `/admin/courses` | `/login` | `/login` | PASS |
| `/admin/categories` | `/login` | `/login` | PASS |
| `/admin/comments` | `/login` | `/login` | PASS |
| `/admin/statistics` | `/login` | `/login` | PASS |
| `/admin/users` | `/login` | `/login` | PASS |
| `/` | `/login` | `/login` | PASS |
| `/change-password` | `/login` | `/login` | PASS |
| `/403` | `/403` | `/403` | PASS |
| `/404` | `/404` | `/404` | PASS |
| `/network-error` | `/network-error` | `/network-error` | PASS |
| `/announcements` | `/404` | `/404` | PASS |
| `/courses/:courseId/learn` | `/login` | `/login` | PASS |
| `/lecturer/courses/:courseId/preview` | `/login` | `/login` | PASS |
| `/courses` | `/login` | `/login` | PASS |
| `/courses/:courseId` | `/login` | `/login` | PASS |
| `/employee/dashboard` | `/login` | `/login` | PASS |
| `/my-learning` | `/login` | `/login` | PASS |
| `/lecturer/comments` | `/login` | `/login` | PASS |
| `/lecturer/statistics` | `/login` | `/login` | PASS |
| `/lecturer/dashboard` | `/login` | `/login` | PASS |
| `/lecturer/courses` | `/login` | `/login` | PASS |
| `/lecturer/courses/new` | `/login` | `/login` | PASS |
| `/lecturer/courses/:courseId/edit` | `/login` | `/login` | PASS |
| `/profile` | `/login` | `/login` | PASS |
| `/quizzes` | `/login` | `/login` | PASS |
| `/quizzes/attempts/:attemptId` | `/login` | `/login` | PASS |
| `/login` | `/login` | `/login` | PASS |

认证态页面由前端 33 个测试文件、368 项 Vitest 与真实 API 矩阵共同覆盖；CR-12 完成评分/多条评论/讲师多次回复/管理员处置流程，CR-13 进一步通过真实 Web 容器完成 AI 非遮罩面板、左侧目录切换、评论成功清空、作者自回复、十分制一次性评分与当前课程 AI 请求验证。Native Browser 可见 surface 未附着，本轮不声明认证态截图、Edge、读屏或 200% 缩放人工验收完成。
