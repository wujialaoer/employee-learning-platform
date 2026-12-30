# 1222 核心闭环真实全栈端到端（E2E）测试报告

- **执行时间（UTC）**：`2026-12-25T15:20:04.793546+00:00` ～ `2026-12-25T15:20:27.772258+00:00`
- **测试入口**：Nginx 反向代理 `http://127.0.0.1:18080` + 私有 Silo `http://127.0.0.1:19001` + MariaDB 13.0.2 + FFmpeg Worker
- **总体结论**：**8 / 8 项全部通过（0 失败）**

| 编号 | 全流程验收环节 | 结果 | 耗时 (ms) | 关键实测指标 |
|---|---|---|---|---|
| `E2E-01` | 全栈健康检查、Nginx SPA 代理与数据库 1222 基线核验 | **PASS** | 53 | `tables=19`, `views=5`, `triggers=38`, `alembicHead=0008_contract_1222_core`, `health=UP` |
| `E2E-02` | 登录认证、首次登录强制改密拦截与旧会话吊销 | **PASS** | 881 | `unlockedAccounts=['e2e_admin', 'e2e_lec_a', 'e2e_lec_b', 'e2e_emp1', 'e2e_emp2']`, `oldSessionRevoked=True` |
| `E2E-03` | 三角色权限隔离、CSRF 校验、分类启停与空草稿物理删除 | **PASS** | 82 | `categoryId=cf1bfd01-dd54-4092-82ed-9f64088edfc0`, `emptyDraftDeleted=True` |
| `E2E-04` | Silo Presigned POST 真实直传、Worker FFmpeg 元数据/封面提取与审核驳回重提通过 | **PASS** | 5132 | `courseAId=be8ddb6c-b630-4d99-8cb5-572919f3ffbc`, `v1DurationSec=10`, `v2DurationSec=10`, `coverStatus=READY`, `courseBId=fdf4e7e0-1d1c-4542-88fd-8a72b58659f8` |
| `E2E-05` | 私有视频经 Nginx Range 206 流式播放、签名封面 200/304 与未授权拦截 | **PASS** | 78 | `range206Bytes=1024`, `coverEtag304=True`, `unauthorizedBlocked=True` |
| `E2E-06` | 真实时钟断点续播、幂等/序号冲突、两章完成汇总与不回退校验 | **PASS** | 16516 | `courseStatus=COMPLETED`, `completedVideos=2`, `totalVideos=2`, `neverReverted=True` |
| `E2E-07` | 评分、多评论、3 层回复、讲师回复标识及管理员隐藏/恢复评分联动 | **PASS** | 131 | `initialAvg=6.0`, `hiddenAvg=10.0`, `restoredAvg=6.0`, `replyDepthVerified=3` |
| `E2E-08` | 学习统计（管理员全量 vs 讲师本人、零百分比）与下架/重新上架闭环 | **PASS** | 101 | `adminCourseCount=3`, `lecturerACourseCount=2`, `adminCompletedLearners=1`, `offlineThenRepublishVerified=True` |

## 真实浏览器多角色前后端联调验证（`http://127.0.0.1:18080`）

| 分组 | 覆盖页面与流程 | 实测结论 | 关键核验点 |
|---|---|---|---|
| 第 1 组 | 登录页与首次强制改密（`PUB-01` / `COM-01`） | **PASS** | 无注册/找回密码/第三方登录/角色切换；`e2e_browser_pw` 自动跳 `/change-password`；3 个密码框均无显隐切换、无个人资料编辑；改密后进入工作台并可访问 `/courses` |
| 第 2 组 | 员工端全链路（`EMP-01`～`EMP-05`、`SYS-01`、`SYS-02`） | **PASS** | 顶栏角色隔离（无搜索/铃铛/审批徽标）、面包屑固定标注 `内部培训 · 权限隔离 · 过程留痕`；封面图正常加载；课程详情见 3 层嵌套回复与“讲师回复”；播放页 `<video>` 走 `/api/v1/courses/.../stream` 返回 `206`、右侧仅章节目录无 AI/测验；`/my-learning` 展示分类、完成视频数与“复习课程”且无 `%`；越权 `/admin/course-audits` 跳 `/403`，未知路径跳 `/404` 显示“资源不存在或不可见” |
| 第 3 组 | 讲师端全链路（`LEC-01`～`LEC-06`） | **PASS** | 工作台与我的课程仅展示本人课程；`LEC-03` 严格仅“基本信息 / 章节与视频 / 预览与审核”3 Tab；`/lecturer/comments` 正常展示多层回复与讲师徽标；`/lecturer/statistics` 仅本人课程、无趋势图/学员明细/`%` |
| 第 4 组 | 管理端全链路（`ADM-01`～`ADM-07`） | **PASS** | 工作台含全量指标与近期审核记录；审核列表、全部课程、分类管理（明确无删除按钮）均正常；`/admin/comments` 现场完成“隐藏（必填原因+确认）→ 已隐藏 → 恢复（明确提示重新计入平均评分）→ 公开”闭环；`/admin/statistics` 展示全量指标与纯人数状态分布、无趋势图/学员明细抽屉/`%` |
| 控制台与网络 | 全链路 JS 控制台与网络观测 | **PASS** | 零未预期 JS 控制台报错；零未预期 4xx/5xx 业务请求（仅未登录首屏预期 `/users/me` 401 及离开播放页时浏览器中止视频流 `ERR_ABORTED`） |
