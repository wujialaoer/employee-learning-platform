# UI-03 上中下布局改造与全角色页面回归

- 日期：2026-11-30
- 结果：**PASS**
- 环境：Podman Web `http://127.0.0.1:8081` + API `http://127.0.0.1:8001`
- 说明：仅改造现有功能，未新增公告、推荐、积分等范围外能力，未保留无效按钮。

## 1. 全局外壳

- 顶部 Header：平台品牌、角色导航、课程搜索、待办/通知入口、用户菜单。
- 次级面包屑：首页 / 角色工作台 / 当前页面。
- 中部主内容：统一页面标题、卡片、表格、表单、分页、空态与失败态。
- 底部页脚：内部使用、数据安全、合规可追溯和版本信息。
- 课程播放页与考试页保留专注布局，弱化角色导航。

## 2. 三角色页面 DOM 回归

检查项：全局 Header、面包屑、页脚存在；无左侧栏；无空文本/无名称按钮；无 `href="#"`；无横向溢出。

| 角色 | 页面 | 结果 |
|---|---|---|
| 学员 | `/employee/dashboard` | PASS |
| 学员 | `/courses` | PASS |
| 学员 | `/courses/:courseId` | PASS |
| 学员 | `/courses/:courseId/learn` | PASS |
| 学员 | `/my-learning` | PASS |
| 学员 | `/quizzes` | PASS |
| 学员 | `/profile` | PASS |
| 学员 | `/change-password` | PASS |
| 讲师 | `/lecturer/dashboard` | PASS |
| 讲师 | `/lecturer/courses` | PASS |
| 讲师 | `/lecturer/courses/new` | PASS |
| 讲师 | `/lecturer/courses/:courseId/edit` | PASS |
| 讲师 | `/lecturer/courses/:courseId/preview` | PASS |
| 讲师 | `/lecturer/reviews` | PASS |
| 讲师 | `/lecturer/statistics` | PASS |
| 管理员 | `/admin/dashboard` | PASS |
| 管理员 | `/admin/course-audits` | PASS |
| 管理员 | `/admin/courses/:courseId/audit` | PASS |
| 管理员 | `/admin/courses` | PASS |
| 管理员 | `/admin/categories` | PASS |
| 管理员 | `/admin/reviews` | PASS |
| 管理员 | `/admin/statistics` | PASS |
| 管理员 | `/admin/users` | PASS |

## 3. 关键交互

| 用例 | 结果 |
|---|---|
| 普通课程学习页显示右下角 AI 浮动图标 | PASS |
| 点击图标展开 AI 聊天面板，输入框与发送按钮可用 | PASS |
| 关闭 AI 面板后恢复浮动图标 | PASS |
| 改密页 3 个密码框、0 个文本框、无显示密码切换按钮 | PASS |
| 未交卷测验通过 `courseId` 深链进入恢复页 | PASS |
| 点击“恢复作答”后加载题目导航与答题卡 | PASS |

## 4. 桌面视口

使用本机 Chrome 无头模式设置 `1440×900` 视口：

| 页面 | 横向宽度 | 结果 |
|---|---:|---|
| 学员工作台 | `scrollWidth=1440` | PASS |
| 课程播放学习页 | `scrollWidth=1440` | PASS |

真实截图：

- `docs/evidence/ui-refactor-20261130/learner-dashboard.png`
- `docs/evidence/ui-refactor-20261130/course-learn.png`

## 5. 自动化回归

| 检查 | 结果 |
|---|---|
| 前端 Vitest | 33 文件，368 passed |
| 前端 type-check | 通过 |
| 前端 production build | 通过 |
| 后端 pytest | 525 passed，2 skipped |
| 全接口矩阵 | 84 passed，0 skipped，80 个唯一操作 |
| Ruff | All checks passed |
| mypy | 140 source files，无问题 |

## 6. 残余验收项

- Native Browser 可见 surface 未附着，本轮使用 DOM、Chrome 无头模式和自动化组件测试，不声明人工视觉验收完成。
- Edge、屏幕阅读器、键盘全路径和 200% 缩放仍待用户补证。
