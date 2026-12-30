# 企业员工学习平台后端 API 接口设计

> 文档性质：后端接口与业务契约设计，不包含实现代码。  
> 更新日期：2026-12-30（已同步最新 1222 收缩版 25 份高保真设计稿、数据库设计与全栈实装基线）  
> 唯一范围基准：[吴振禾毕业论文（设计）任务书1222.docx](../thesis/吴振禾毕业论文（设计）任务书1222.docx)、[吴振禾开题报告1222.docx](../thesis/吴振禾开题报告1222.docx)、[企业员工学习平台_前端页面规划.md](<企业员工学习平台_前端页面规划.md>)、`docs/ui-design/`（25 份只读静态设计稿）。  
> 适用范围：基于 B/S 架构的企业员工学习平台毕业设计核心闭环系统。

> **1222 同步与功能收缩说明**：本文档已严格以任务书 1222 与开题报告 1222 为基准完成功能收缩，共保留 **53 个核心 API 操作**，并与最新 25 份只读静态设计稿（`docs/ui-design/`）、[前端页面规划](<企业员工学习平台_前端页面规划.md>)及[数据库设计](<企业员工学习平台_数据库设计20261126.md>)三方同步对齐：剔除了两份文档未要求的能力（学习辅助与转音频/ASR/摘要/预置问答、实时 AI 问答、课程敏感性分级 `sensitivity`、选做测验、用户与账号管理、`PATCH /users/me` 资料编辑、学习趋势接口、单课程统计详情接口、单课程学员明细接口、单学员跨课程统计明细接口），并按用户确认**保留评论区全员可相互回复、不限制评论与回复条数（支持多层/多条回复）**；评价处置口径统一为任务书 1222 原文：**“隐藏评价仅管理端可见，恢复后重新进入公开列表并计入平均评分”**。同时将对象存储服务名称统一为 **Silo**（`pgsty/silo`，兼容 S3 协议，环境变量沿用 `MINIO_*`）。仓库运行代码（`elp-api/`、`elp-web/`）、`database/` SQL 脚本、`AGENTS.md` 与自动化测试均已同步落地至 1222 基线。

---

## 1. 设计目标与边界

### 1.1 设计目标

1. 前端页面规划（1222 基准版）中的每个页面均有明确的接口支撑。
2. 后端统一校验“角色 + 资源归属 + 资源状态”，不依赖前端隐藏按钮。
3. 打通课程分类与课程管理、审核与上下架、私有视频播放与进度汇总、评价回复与处置、学习统计的核心业务闭环。
4. 视频进度以服务端数据库为长期事实，杜绝客户端临时数据导致的统计不一致。
5. 严格控制范围，剔除任务书 1222 与开题报告 1222 之外的扩展接口。

### 1.2 核心接口范围

| 模块 | 内容 | 说明 |
|---|---|---|
| 健康检查 | `GET /health` | 公开探活 |
| 认证与改密 | `GET /auth/csrf`、登录、退出、只读 `GET /users/me`、修改密码（含首次强制改密） | 不提供注册、找回密码、第三方登录、资料编辑 |
| 分类管理 | 启用分类查询、管理员分类查询/新增/编辑/排序/启停 | 不提供删除分类 |
| 学员课程与学习 | 学习工作台、我的学习、课程中心、课程详情、学习会话、私有视频 Range 流、进度读取与保存、评分与评价 | 不输出课程完成百分比 |
| 课程与媒体管理 | 教学工作台、课程 CRUD（含空草稿删除）、提交审核、课程预览与预览流、章节与视频管理、Silo 签名直传与完成确认、自动封面刷新与读取 | Worker 异步处理元数据与自动封面 |
| 评价回复与处置 | 评论区全员可相互回复（多层/多条无限回复）、讲师集中查看本人课程评价、管理员隐藏/恢复 | 隐藏评价仅管理端可见、不计入平均评分，恢复后重新计入 |
| 课程审核与上下架 | 平台工作台、审核列表、审核详情、通过/驳回、下架/重新上架 | 审核记录只追加 |
| 学习统计 | 统计概况、课程统计列表（学习人数、学习次数、完成人数等） | 管理员全量、讲师本人课程，不输出课程完成百分比 |

### 1.3 关键设计结论

| 项目 | 设计结论 |
|---|---|
| 接口风格 | RESTful JSON API，统一前缀 `/api/v1` |
| 认证方式 | 服务端 Session；会话 Cookie 与预登录 CSRF 绑定 Cookie 均仅 HttpOnly，业务 CSRF Token 仅存前端内存 |
| 对象存储 | 私有 **Silo**（`pgsty/silo`，兼容 S3 协议），环境变量沿用 `MINIO_*`；API/Worker 使用内网端点，签名直传使用公开端点 |
| 视频上传 | 短期 presigned POST + `FormData` 单次直传；后端校验并写入 `media_jobs`，不支持 PUT/分片/断点续传 |
| 视频播放 | 私有 MP4 经 API 鉴权后的流式接口播放，支持 HTTP Range，未授权不返回任何字节 |
| 媒体异步任务 | `media_jobs` 以原子唯一键去重，仅保留 `VIDEO_METADATA` 与 `COVER_EXTRACT` 两类核心任务，由独立 Worker 异步执行 |
| 角色模型 | 管理员、讲师、员工；统一用户可拥有多个角色，权限取并集 |
| 讲师权限 | 仅可管理本人课程及集中查看本人课程评价管理列表；访问其他讲师已发布课程时按普通学员处理（可参与评论与相互回复） |
| 课程状态 | `DRAFT`、`PENDING_REVIEW`、`PUBLISHED`、`REJECTED`、`OFFLINE` |
| 学习状态 | `NOT_STARTED`、`IN_PROGRESS`、`COMPLETED`；只展示数量，**禁止输出课程完成百分比** |
| 评价处置口径 | 全员可相互回复、不限制评论与回复条数（支持多层/多条回复）；隐藏评价仅管理端可见，恢复后重新进入公开列表并计入平均评分 |
| 学习统计 | 后端按 `Asia/Shanghai` 聚合；管理员看全量，讲师仅看本人课程，学员只看本人进度 |

### 1.4 明确剔除的接口范围（1222 范围外）

本文档不再包含以下接口及其字段/错误码/权限代码：

- 学习辅助：`GET /courses/{courseId}/learning-assist` 及转音频、`ASR`、摘要、预置问答、`LEARNING_ASSIST` 任务。
- 实时 AI 问答：`POST /courses/{courseId}/ai/questions`、`ai_question_logs`、`AI_ASSISTANCE_DISABLED`、`AI_SERVICE_UNAVAILABLE`。
- 课程敏感性分级：`sensitivity`（`NORMAL/SENSITIVE`）字段与三层 AI 阻断逻辑。
- 选做测验：`/quizzes/available`、`/courses/{courseId}/quiz*`、`/quiz-attempts/*`、`/management/courses/{courseId}/quiz*`、`/management/quiz-statistics`。
- 用户与账号管理：`/roles`、`/admin/users*`。
- 个人资料编辑：`PATCH /users/me`。
- 统计扩展：`/management/statistics/trends`、`/management/statistics/courses/{courseId}`、`/management/statistics/courses/{courseId}/learners`、`/management/statistics/learners/{userId}`。
- 公告中心、部门管理、证书、积分、推荐算法。

---

## 2. 通用接口约定

### 2.1 基础协议

- 基础路径：`/api/v1`；各接口清单省略该前缀（如 `/courses` 完整路径为 `/api/v1/courses`）。
- 业务接口使用 `application/json; charset=utf-8`，文本编码 UTF-8。
- 时间使用 ISO 8601（如 `2026-12-25T08:30:00Z`）；数据库存 UTC `DATETIME(6)`，统计日期 `YYYY-MM-DD` 按 `Asia/Shanghai` 聚合。
- 实体 ID 使用 UUID 字符串（`CHAR(36)`），不暴露数据库自增 ID；封面 `coverId` 为应用层不透明版本化令牌。
- 列表排序字段使用白名单，SQL 必须参数化。

### 2.2 认证与 CSRF

1. 登录前调用公开 `GET /auth/csrf`，服务端返回 `csrfToken`、`expiresAt` 并设置仅 HttpOnly 的绑定 Cookie `elp_pre_csrf`（`HttpOnly=true`、生产 `Secure=true`、`SameSite=Lax`、`Path=/`）。
2. `POST /auth/login` 必须携带 `X-CSRF-Token` 与 `elp_pre_csrf` 匹配；缺失返回 `403 CSRF_TOKEN_MISSING`，无效/过期返回 `403 CSRF_TOKEN_INVALID`。
3. 登录成功后轮换 Session 与 CSRF，旧预登录 Token 立即失效。
4. 页面刷新后通过 `GET /users/me` 恢复内存中的 `csrfToken`、角色权限、`mustChangePassword` 和 `homePath`。
5. 所有 `POST`、`PUT`、`PATCH`、`DELETE` 必须校验 `X-CSRF-Token`。
6. 退出登录、修改密码（或停用/角色变更）使相关旧会话失效。

### 2.3 统一响应结构

成功响应：

```json
{
  "code": "OK",
  "message": "success",
  "data": {},
  "requestId": "req_01JAZ8Y7V6M4F3Q2"
}
```

失败响应：

```json
{
  "code": "VALIDATION_ERROR",
  "message": "请求参数校验失败",
  "data": null,
  "errors": [{ "field": "title", "message": "课程名称不能为空" }],
  "requestId": "req_01JAZ8Y7V6M4F3Q2"
}
```

视频流、封面字节流与对象存储直传不使用 JSON 包络；任何响应均不返回堆栈、SQL、密钥或内部地址。

### 2.4 分页、筛选与排序

分页参数：`page`（默认 1）、`pageSize`（默认 20，最大 100）。响应结构：`{ items, total, page, pageSize, totalPages }`。

- 关键词去除首尾空格，最大长度 100；时间范围须满足 `开始 <= 结束`。
- 空列表返回 `200` 与空 `items`，不返回 `404`。

### 2.5 幂等与并发控制

以下写操作**必填 `Idempotency-Key` 请求头**（作用域为“用户 + 接口路径 + Idempotency-Key”，保留至少 24 小时）：

- 创建课程（`POST /management/courses`）
- 初始化视频上传（`POST /management/courses/{courseId}/videos/uploads`）
- 刷新自动封面（`POST /management/courses/{courseId}/cover/refresh`）
- 提交课程审核（`POST /management/courses/{courseId}/submit`）
- 审核通过/驳回（`POST /admin/courses/{courseId}/audit/decision`）
- 上架/下架（`PATCH /admin/courses/{courseId}/status`）
- 评价隐藏/恢复（`POST /admin/comments/{commentId}/moderation`）

规则：相同键与请求体返回首次结果；不同请求体返回 `409 IDEMPOTENCY_CONFLICT`；清单内缺失返回 `400 INVALID_REQUEST`。清单之外不新增必填幂等键。

可编辑资源（分类、课程、章节、视频、评价处置）使用整数 `version` 乐观锁：更新须携带当前 `version`，冲突返回 `409 VERSION_CONFLICT` 与最新 `version`；新建不传 `version`。Worker 异步回写的封面派生字段豁免课程内容锁且不递增课程 `version`。

### 2.6 缓存策略

- 反向代理（Nginx）须原样透传上游 `Cache-Control` 与 `ETag`，不得统一覆盖为 `no-store`。
- 登录、个人会话（`GET /users/me`）、学习会话、进度、统计、管理接口与健康检查：`Cache-Control: no-store`。
- 视频流与预览视频流：`Cache-Control: private, no-cache` 与 `ETag`，支持 `If-Range`。
- 自动封面：`Cache-Control: private, max-age=300, must-revalidate` 与 `ETag`（占位图可为 `private, max-age=3600`）。

### 2.7 健康检查

`GET /api/v1/health`：公开接口，无需 Session/CSRF，`Cache-Control: no-store`。成功返回 `200`（`status=UP`、`database=UP`、`objectStorage=UP`），致命依赖不可用返回 `503 SERVICE_UNAVAILABLE`。

---

## 3. 角色、权限与资源归属

### 3.1 权限代码

| 权限代码 | 管理员 | 讲师 | 员工 | 约束 |
|---|---:|---:|---:|---|
| `profile:self` | 是 | 是 | 是 | 仅本人只读会话信息与改密 |
| `course:learn` | 否 | 是 | 是 | 仅已发布课程 |
| `review:create` | 否 | 是 | 是 | 对本人可访问的已发布课程发表评分、多条评论及多层/多条相互回复 |
| `course:create` | 是 | 是 | 否 | 管理员可代建课程 |
| `course:manage:own` | 否 | 是 | 否 | 仅本人课程 |
| `course:manage:all` | 是 | 否 | 否 | 管理员全量 |
| `course:audit` | 是 | 否 | 否 | 仅管理员 |
| `course:reply:own` | 否 | 是 | 否 | 讲师集中查看本人课程评价管理列表（回复接口本身已开放给具备 `course:learn` + `review:create` 的全部登录用户） |
| `category:manage` | 是 | 否 | 否 | 仅管理员 |
| `review:moderate` | 是 | 否 | 否 | 仅管理员（隐藏/恢复评价） |
| `stats:own-courses` | 是 | 是 | 否 | 讲师仅本人课程 |
| `stats:all` | 是 | 否 | 否 | 管理员全量 |

多角色用户权限取并集；管理员角色不自动拥有学员学习权限。

### 3.2 资源归属校验

| 场景 | 后端规则 |
|---|---|
| 员工访问课程 | 仅 `PUBLISHED` |
| 讲师访问本人非公开课程 | 仅管理/预览接口可访问 |
| 讲师访问其他讲师课程 | 仅 `PUBLISHED`，按普通学员处理 |
| 讲师编辑课程 | 必须 `course.lecturerId == 当前用户ID`，且状态为 `DRAFT/REJECTED` |
| 用户相互回复评价 | 具备 `course:learn` 与 `review:create` 的登录用户均可对已发布课程的评论或回复发起多层/多条回复（不限制条数）；本人课程讲师回复在展示层标注“讲师回复” |
| 讲师查看统计 | 只聚合本人课程数据 |
| 管理员审核、上下架、评价处置 | 可操作全量资源 |
| 学员查看进度 | 只能查看本人数据 |

对普通学员不可见的非公开资源统一返回 `404 COURSE_NOT_FOUND`（封面 `404 COVER_NOT_FOUND`，其它资源 `404 NOT_FOUND`），避免资源枚举；角色无权访问管理模块返回 `403 FORBIDDEN`。

### 3.3 首次登录强制改密

当 `user.mustChangePassword=true` 时，仅允许以下接口：

- `GET /auth/csrf`
- `GET /users/me`
- `POST /users/me/password`
- `POST /auth/logout`

其他业务接口统一返回 `403 FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED`。修改密码成功后清除标记、失效全部旧会话并轮换当前 Session 与 CSRF。

---

## 4. 页面与接口映射

| 页面编号 | 页面 | 主要接口 |
|---|---|---|
| PUB-01 | 登录页 | `GET /auth/csrf`、`POST /auth/login`、`POST /auth/logout` |
| COM-01 | 修改密码页 | `GET /users/me`、`POST /users/me/password`、`POST /auth/logout` |
| EMP-01 | 学习工作台 | `GET /users/me`、`GET /me/learning/dashboard` |
| EMP-02 | 课程中心 | `GET /categories`、`GET /courses` |
| EMP-03 | 课程详情 | `GET /courses/{courseId}`、`GET/PUT /courses/{courseId}/rating`、`GET/POST /courses/{courseId}/comments` |
| EMP-04 | 课程学习页 | `POST /courses/{courseId}/learning-sessions`、视频流、进度读取与保存、评分与评价 |
| EMP-05 | 我的学习 | `GET /me/learning/courses` |
| LEC-01 | 教学工作台 | `GET /management/dashboard` |
| LEC-02 | 我的课程 | `GET /management/courses`、删除空草稿、提交审核 |
| LEC-03 | 课程编辑页 | 课程、章节、视频、上传、封面刷新接口、提交审核 |
| LEC-04 | 课程预览 | `GET /management/courses/{courseId}/preview`、预览视频流 |
| LEC-05 | 评价与回复管理 | `GET /management/comments`、`POST /management/comments/{commentId}/replies` |
| LEC-06 | 课程统计 | `GET /management/statistics/overview`、`GET /management/statistics/courses` |
| ADM-01 | 平台工作台 | `GET /admin/dashboard` |
| ADM-02 | 课程审核列表 | `GET /admin/course-audits` |
| ADM-03 | 课程审核详情 | `GET /admin/courses/{courseId}/audit`、审核决策、上下架 |
| ADM-04 | 全部课程管理 | `/management/courses/*`、`PATCH /admin/courses/{courseId}/status` |
| ADM-05 | 课程分类管理 | `GET/POST /admin/categories`、`PATCH /admin/categories/{categoryId}` |
| ADM-06 | 评价内容管理 | `GET /admin/comments`、`POST /admin/comments/{commentId}/moderation` |
| ADM-07 | 学习数据统计 | `GET /management/statistics/overview`、`GET /management/statistics/courses`（管理员全量） |
| SYS-01 | 无权限页 | 后端返回 `403` |
| SYS-02 | 页面不存在 | 后端返回 `404` |
| SYS-03 | 网络异常页 | 前端状态页 |

### 4.1 路由、权限守卫与刷新回跳

与前端页面规划 4.6 节完全一致（共 **24 条显式路由**，另含根路径 `/` 重定向）：

| 路由 | 页面 | 权限守卫 |
|---|---|---|
| `/login` | 登录页 | 公开；已登录按 `homePath` 跳转 |
| `/change-password` | 修改密码 / 强制改密 | 已登录；`mustChangePassword=true` 时拦截所有业务路由 |
| `/courses` | 课程中心 | `course:learn` |
| `/courses/:courseId` | 课程详情 | `course:learn`；非公开返回 `404 COURSE_NOT_FOUND` |
| `/courses/:courseId/learn` | 课程学习页 | `course:learn`；服务端校验发布状态 |
| `/my-learning` | 我的学习 | `course:learn` |
| `/employee/dashboard` | 学习工作台 | `course:learn` |
| `/lecturer/dashboard` | 教学工作台 | `course:manage:own` |
| `/lecturer/courses` | 我的课程 | `course:manage:own` 或 `course:manage:all` |
| `/lecturer/courses/new` | 创建课程 | `course:create` |
| `/lecturer/courses/:courseId/edit` | 课程编辑页 | 归属校验；`DRAFT/REJECTED` 讲师可编辑，`OFFLINE` 仅管理员可编辑 |
| `/lecturer/courses/:courseId/preview` | 课程预览 | 归属校验；不计入进度与统计 |
| `/lecturer/comments` | 评价与回复管理 | `course:reply:own` |
| `/lecturer/statistics` | 课程统计 | `stats:own-courses` |
| `/admin/dashboard` | 平台工作台 | `stats:all` |
| `/admin/course-audits` | 课程审核列表 | `course:audit` |
| `/admin/courses/:courseId/audit` | 课程审核详情 | `course:audit` |
| `/admin/courses` | 全部课程管理 | `course:manage:all` |
| `/admin/categories` | 课程分类管理 | `category:manage` |
| `/admin/comments` | 评价内容管理 | `review:moderate` |
| `/admin/statistics` | 学习数据统计 | `stats:all` |
| `/403` | 无权限页 | 已登录视图 |
| `/404` | 页面不存在 | 已登录视图（统一“资源不存在或不可见”） |
| `/network-error` | 网络异常页 | 公开状态页 |

管理员编辑课程复用 `/lecturer/courses/:courseId/edit`。刷新时先通过 `GET /users/me` 恢复状态；未登录跳转 `/login?redirect={站内路径}`，禁止开放重定向。

---

## 5. 通用数据模型与状态

### 5.1 用户

```json
{
  "id": "3f2a9c1e-5b7d-4e8a-9c2f-1d6b8a4e7f01",
  "username": "employee",
  "displayName": "示例员工",
  "status": "ENABLED",
  "roles": [{ "code": "employee", "name": "员工" }],
  "permissions": ["profile:self", "course:learn", "review:create"],
  "mustChangePassword": false,
  "createdAt": "2026-12-01T00:00:00Z"
}
```

用户状态：`ENABLED`、`DISABLED`。`roles` 为对象数组 `[{code,name}]`；不返回密码、密码哈希、会话 ID。

### 5.2 分类

```json
{
  "id": "8a3f6c1e-9d2b-4e7a-b5c8-3f0e6a1d9b06",
  "name": "技术基础",
  "sortOrder": 10,
  "enabled": true,
  "courseCount": 12,
  "version": 3,
  "createdAt": "2026-12-01T00:00:00Z"
}
```

### 5.3 课程状态

| 状态 | 含义 | 学员可见 | 讲师可执行（本人课程） | 管理员可执行 |
|---|---|---:|---|---|
| `DRAFT` | 草稿 | 否 | 编辑、预览、提交、删空草稿 | 查看、编辑、预览、提交、删空草稿 |
| `PENDING_REVIEW` | 待审核 | 否 | 仅查看，内容锁定 | 审核详情、通过、驳回 |
| `PUBLISHED` | 已发布 | 是 | 学习、统计、回复评价；内容锁定 | 下架；修改需先下架 |
| `REJECTED` | 已驳回 | 否 | 查看原因、修改、重提 | 查看、编辑、提交 |
| `OFFLINE` | 已下架 | 否 | 仅查看，不可编辑或重提 | 编辑、重提；未修改且版本已批准时重新上架 |

允许的状态流转：

```text
DRAFT / REJECTED --讲师或管理员提交--> PENDING_REVIEW
PENDING_REVIEW --管理员通过--> PUBLISHED
PENDING_REVIEW --管理员驳回--> REJECTED
PUBLISHED --管理员下架--> OFFLINE
OFFLINE --管理员重新提交--> PENDING_REVIEW
OFFLINE --管理员直接重新发布（REPUBLISH，approvedVersion == version）--> PUBLISHED
```

状态不匹配返回 `409 INVALID_STATE_TRANSITION`；驳回原因必填；每次流转写入不可变审核记录。

### 5.4 视频处理状态

`UPLOADING`、`PROCESSING`、`READY`、`FAILED`。元数据由 Worker 异步提取，对外只读；`READY` 后 `durationSec`、`width`、`height` 冻结，修正需重新上传新视频记录。

### 5.5 学习状态

`NOT_STARTED`、`IN_PROGRESS`、`COMPLETED`。所有对外学习响应只包含 `status`、`completedVideoCount`、`totalVideoCount` 及业务时间/时长字段，**禁止输出 `progressPercent`、`completionRate` 等课程完成百分比**。

### 5.6 自动封面

```json
{
  "status": "READY",
  "url": "/api/v1/files/course-covers/cov_01JAZ8Y7V6M4F3Q2",
  "sourceVideoId": "4b8e1c6a-7d3f-4925-8a0e-9f2c5b7d3e09",
  "updatedAt": "2026-12-25T08:00:00Z"
}
```

封面状态：`PENDING`、`READY`、`PLACEHOLDER`。从首个启用且 `READY` 视频第一帧提取，由 Worker 异步写入 `covers/` 前缀并豁免课程内容锁、不递增课程 `version`。失败保留旧封面，无可用封面时返回 `PLACEHOLDER`，不阻断课程保存和审核。

---

## 6. 认证与改密接口

### 6.1 接口清单

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/auth/csrf` | 公开 | 获取预登录 CSRF Token，设置 HttpOnly 绑定 Cookie |
| POST | `/auth/login` | 公开（须带 `X-CSRF-Token`） | 账号密码登录，无注册 |
| POST | `/auth/logout` | 已登录 | 注销当前会话 |
| GET | `/users/me` | 全部角色 | 只读获取当前用户、权限、强制改密标记及 `csrfToken`/`sessionExpiresAt`/`homePath` |
| POST | `/users/me/password` | 全部角色 | 修改密码，首次登录强制使用 |

*(已剔除 `PATCH /users/me` 显示名称修改接口。)*

### 6.2 登录

- `GET /auth/csrf` 返回 `{ csrfToken, expiresAt }` 并 `Set-Cookie: elp_pre_csrf`（HttpOnly）。
- `POST /auth/login` 请求 `{ username, password }`，响应 `{ user, csrfToken, sessionExpiresAt, homePath }`。
- 预置 `admin`、`lecturer`、`employee` 主账号及 `lecturer2`、`multi_role` 演示账号，初始化 `mustChangePassword=true`。
- 失败码：`401 INVALID_CREDENTIALS`、`403 ACCOUNT_DISABLED`、`403 CSRF_TOKEN_MISSING/INVALID`、`429 RATE_LIMITED`。登录成功轮换 Session 与 CSRF。

### 6.3 获取当前用户

`GET /users/me` 响应 `Cache-Control: no-store`，返回 5.1 用户模型并附带 `csrfToken`、`sessionExpiresAt`、`homePath`。调用不轮换 Session 与 CSRF；未登录返回 `401 UNAUTHENTICATED`；`mustChangePassword=true` 仍允许调用。

### 6.4 修改密码

`POST /users/me/password` 请求 `{ currentPassword, newPassword }`（建议 8～64 位含字母和数字）。成功后清除 `mustChangePassword`，使所有旧会话失效并轮换当前 Session ID 与 CSRF，响应 `Cache-Control: no-store` 返回 `{ csrfToken, sessionExpiresAt, mustChangePassword: false }`。

---

## 7. 分类接口

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/categories` | 已登录 | 获取启用分类，用于课程中心筛选和课程编辑 |
| GET | `/admin/categories` | `category:manage` | 获取全部分类（含停用） |
| POST | `/admin/categories` | `category:manage` | 新增分类（`name`、`sortOrder`、`enabled`） |
| PATCH | `/admin/categories/{categoryId}` | `category:manage` | 编辑、排序、启停（须携带 `version`） |

规则：名称唯一（1～50 字）；`sortOrder` 非负整数；`PATCH` 冲突返回 `409 VERSION_CONFLICT`；不存在返回 `404 NOT_FOUND`；停用后从学员筛选与讲师新增选项移除，已有课程保留原关联；不提供删除接口。

---

## 8. 学员端课程与学习接口

### 8.1 接口清单

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/me/learning/dashboard` | `course:learn` | 学习工作台 |
| GET | `/me/learning/courses` | `course:learn` | 我的学习列表 |
| GET | `/courses` | `course:learn` | 已发布课程中心 |
| GET | `/courses/{courseId}` | `course:learn` | 课程详情与章节目录 |
| POST | `/courses/{courseId}/learning-sessions` | `course:learn` | 创建或复用有效学习会话 |
| GET | `/courses/{courseId}/videos/{videoId}/stream` | `course:learn` | 私有视频流（支持 HTTP Range） |
| GET | `/courses/{courseId}/videos/{videoId}/progress` | `course:learn` | 读取服务端视频进度与 `nextSequence` |
| PUT | `/courses/{courseId}/videos/{videoId}/progress` | `course:learn` | 保存播放进度 |
| GET | `/courses/{courseId}/rating` | `course:learn` | 获取可见评分概况与本人评分 |
| PUT | `/courses/{courseId}/rating` | `review:create` | 提交课程评分（1～10 分） |
| GET | `/courses/{courseId}/comments` | `course:learn` | 获取公开评价列表与讲师回复 |
| POST | `/courses/{courseId}/comments` | `review:create` | 发布课程评论 |

### 8.2 学习工作台

`GET /me/learning/dashboard` 返回 `{ user: { displayName }, summary: { learningCourseCount, completedCourseCount, completedVideoCount }, continueLearning, recentCourses }`。无记录时 `continueLearning=null`、`recentCourses=[]`。不返回必修任务、截止日期或课程完成百分比。

### 8.3 我的学习

查询参数：`tab`（`learning`/`completed`）、`keyword`、`categoryId`、`sort`（`recent_desc`/`recent_asc`，默认 `recent_desc`）、`page`、`pageSize`。每项含课程信息（`id`、`title`、`category`、`lecturer`）、封面、`status`、`completedVideoCount`、`totalVideoCount`、`lastLearnedAt`、`nextVideoId`、`action`（`CONTINUE`/`REVIEW`）。

### 8.4 课程中心

查询参数：`keyword`、`categoryId`、`sort`（`latest`/`recentlyLearned`/`rating`）、`page`、`pageSize`。只返回 `PUBLISHED` 课程。卡片字段含 `id`、`title`、`summary`、`category`、`lecturer`、`cover`、`videoCount`、`totalDurationSec`、`learnerCount`、`averageRating`、`ratingCount`、`learning`、`capabilities`（`canLearn`、`canViewDetail`、`canRate`、`canComment`、`canReplyComments`）。*(不含 `sensitivity`、`quizEnabled`、`canTakeQuiz`。)*

### 8.5 课程详情

`GET /courses/{courseId}` 返回 `{ course, learning, chapters, viewerCapabilities }`。只返回启用章节与启用视频，非公开课程返回 `404 COURSE_NOT_FOUND`。`viewerCapabilities` 为 `{ canLearn, canRate, canComment, canReplyComments, canManageCourse }`（不含 `quiz`、`canTakeQuiz`）。

### 8.6 创建学习会话

请求 `{ videoId?, sessionKey }`，响应 `{ sessionId, sessionKey, nextSequence, expiresAt, currentVideo, learning, playback }`。

- 同一用户、同一课程、同一 `sessionKey` 在滑动超时 `LEARNING_SESSION_TTL_SECONDS`（默认 1800 秒）内复用会话，不重复计学习次数。
- 新 `sessionKey` 创建会话时旧会话立即失效（旧会话事件返回 `409 SESSION_SUPERSEDED`）。
- `sequence` 按“用户 + 课程 + 视频”跨会话全局递增，`nextSequence = last_sequence + 1`。
- 已完成视频返回 `recommendedStartSec=0`、`startMode=FROM_START`、`resumePositionSec`。
- 预览与审核不调用此接口。

### 8.7 视频流

`GET /courses/{courseId}/videos/{videoId}/stream`：

- 支持可选 `Range`（单段）与 `If-Range`；完整返回 `200`，范围返回 `206`（`Accept-Ranges: bytes`、`Content-Range`、`Content-Length`、`Content-Type: video/mp4`、`ETag`、`Cache-Control: private, no-cache`）；非法范围返回 `416 RANGE_NOT_SATISFIABLE` 与 `Content-Range: bytes */{总长度}`。
- 后端先完成会话、权限、发布状态与视频归属/启用/`READY` 校验，再通过 `MINIO_INTERNAL_ENDPOINT` 读取私有 Silo 对象；鉴权失败绝不返回任何视频字节（不可见返回 `404 COURSE_NOT_FOUND` 或 `404 NOT_FOUND`，无权返回 `403 FORBIDDEN`）。
- Nginx 须保留 `Range`、`If-Range` 并关闭响应缓冲。

### 8.8 查询与保存视频进度

- `GET .../progress` 返回 `{ videoId, status, positionSec, durationSec, validWatchedSec, completed, lastSequence, nextSequence, progressVersion, updatedAt }`。
- `PUT .../progress` 请求 `{ sessionId, eventId, sequence, positionSec, watchedDeltaSec, clientOccurredAt }`，返回同上并含 `processingResult`（`APPLIED`/`STALE`）。
- 规则：`eventId` 全局唯一，重复事件返回首次结果；仅 `sequence == nextSequence` 应用，较小/已处理记 `STALE`，超前返回 `409 SEQUENCE_CONFLICT`；有效观看按连续正向播放、服务端接收时间与允许倍速交叉校验；完成公式固定 `min(validWatchedSec, durationSec) / durationSec >= completionThresholdRatio`（默认 `0.90`，由环境变量 `LEARNING_COMPLETION_THRESHOLD_RATIO` 配置）；已完成不回退；学习进度事件是唯一允许自动顺序重放的写请求。

### 8.9 课程评分与评价（1222 口径）

- `GET /courses/{courseId}/rating` 返回 `{ summary: { averageRating, ratingCount, ratingDistribution }, myRating }`。
- `PUT /courses/{courseId}/rating` 请求 `{ rating }`（范围 1～10，一人一课一条评分，提交后不可修改，重复提交返回 `409 RATING_ALREADY_EXISTS`）。
- `GET /courses/{courseId}/comments` 返回分页公开评价列表及其多层/多条回复树；**`HIDDEN` 评价不返回给公开列表（其下回复一并隐藏）**。
- `POST /courses/{courseId}/comments` 请求 `{ content }`（1～500 字，纯文本保存，前端防 XSS）；**同一用户可对同一课程发布多条评论，不限制评论条数**。
- **1222 核心口径**：**隐藏评价仅管理端可见，不进入公开列表，也不计入 `averageRating`、`ratingCount` 及 `ratingDistribution`；管理员恢复后重新进入公开列表并重新计入平均评分。**

---

## 9. 讲师与管理员课程管理接口

### 9.1 接口清单

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/management/dashboard` | 讲师 | 教学工作台 |
| GET | `/management/courses` | `course:manage:own` 或 `course:manage:all` | 我的课程或全部课程 |
| POST | `/management/courses` | `course:create` | 创建课程草稿（`Idempotency-Key` 必填） |
| GET | `/management/courses/{courseId}` | 归属校验 | 课程编辑详情 |
| PATCH | `/management/courses/{courseId}` | 归属校验 | 修改课程基本信息（须携带 `version`） |
| DELETE | `/management/courses/{courseId}` | 归属校验 | 删除无业务依赖的 `DRAFT` 空草稿 |
| POST | `/management/courses/{courseId}/submit` | 归属校验 | 提交审核（`version` + `Idempotency-Key`） |
| GET | `/management/courses/{courseId}/preview` | 归属校验 | 课程预览 |
| GET | `/management/courses/{courseId}/videos/{videoId}/preview-stream` | 归属校验 | 非公开课程视频预览流 |
| POST | `/management/courses/{courseId}/chapters` | 归属校验 | 新增章节 |
| PATCH | `/management/courses/{courseId}/chapters/{chapterId}` | 归属校验 | 编辑、排序、启停章节（须携带 `version`） |
| DELETE | `/management/courses/{courseId}/chapters/{chapterId}` | 归属校验 | 删除章节 |
| POST | `/management/courses/{courseId}/videos/uploads` | 归属校验 | 初始化 Silo presigned POST 上传（`Idempotency-Key` 必填） |
| POST | `/management/courses/{courseId}/videos/{videoId}/upload-complete` | 归属校验 | 确认上传完成，异步处理元数据与封面 |
| GET | `/management/courses/{courseId}/videos/{videoId}` | 归属校验 | 查询视频处理状态 |
| PATCH | `/management/courses/{courseId}/videos/{videoId}` | 归属校验 | 编辑视频标题、排序、启用状态（须携带 `version`） |
| DELETE | `/management/courses/{courseId}/videos/{videoId}` | 归属校验 | 删除视频 |
| POST | `/management/courses/{courseId}/cover/refresh` | 归属校验 | 重新提取自动封面（`Idempotency-Key` 必填） |
| GET | `/files/course-covers/{coverId}` | 已登录 + 课程访问权 | 读取版本化自动封面 |
| GET | `/files/course-covers/placeholder` | 已登录 | 读取统一占位图 |

### 9.2 工作台与课程列表

- `GET /management/dashboard`：统计本人课程各状态数、待回复评价数与最近课程。
- `GET /management/courses`：筛选 `keyword`、`categoryId`、`status`、`submittedFrom`、`submittedTo`、分页。讲师强制限定本人课程；列表返回 `completedVideoRecordCount` 与 `validVideoCount`（非完成百分比）。

### 9.3 创建、编辑与删除空草稿

- 创建/编辑字段：`title`（1～100）、`categoryId`、`summary`（1～5000）；管理员创建可指定拥有讲师角色的 `lecturerId`。（不含 `sensitivity`。）
- 详情返回 `id`、`title`、`categoryId`、`summary`、`lecturer`、`status`、`version`、`rejectionReason`、`cover`、`chapters`、`videos`、`capabilities`、`submittedAt`、`reviewedAt`。（不含 `sensitivity`、`learningAssist`、`quiz`、`canManageQuiz`。）
- 权限与锁：`DRAFT/REJECTED` 讲师可编辑；`OFFLINE` 仅管理员可编辑（写入 `action=EDIT` 审核记录）；`PENDING_REVIEW/PUBLISHED` 内容锁定（封面派生字段除外）。
- 删除空草稿（`DELETE /management/courses/{courseId}`）：仅 `DRAFT` 且无任何章节、视频、媒体任务、审核、学习、评分或评价依赖；非草稿返回 `409 INVALID_STATE_TRANSITION`，存在依赖返回 `409 COURSE_NOT_EMPTY`；删除前写不可变 `COURSE_DELETE` 操作日志。

### 9.4 提交审核

`POST /management/courses/{courseId}/submit`（须 `version` 与 `Idempotency-Key`），事务内校验：

1. 基本信息（名称、分类、简介）完整；
2. 至少一个启用章节；
3. 每个启用章节至少一个启用且 `READY` 的视频；
4. 无启用 `UPLOADING/PROCESSING/FAILED` 视频；
5. 视频元数据完整；
6. 自动封面为 `READY` 或 `PLACEHOLDER`。

任一项不满足返回 `422 COURSE_NOT_READY` 并在 `errors` 逐项说明。

### 9.5 课程预览与预览视频流

`GET /management/courses/{courseId}/preview` 与 `GET /management/courses/{courseId}/videos/{videoId}/preview-stream` 仅限课程所属讲师或管理员；响应头与 Range 规则同 8.7；**不创建学习会话，不计入学习次数、个人进度或统计**。

### 9.6 章节管理

- 标题 1～100，同课程排序唯一；响应 `data` 返回 `{ chapter, courseVersion }`（删除返回 `{ courseVersion }`）。
- 课程一旦存在学习记录，禁止新增/删除章节与视频及修改 `enabled`，违反返回 `409 COURSE_HAS_LEARNING_HISTORY`；标题与排序仍可按状态权限调整。
- 删除/重排章节后重新计算首个有效视频并触发自动封面更新。

### 9.7 视频上传与管理

- **初始化上传**（`POST /management/courses/{courseId}/videos/uploads`，`Idempotency-Key` 必填）：请求 `{ chapterId, title, fileName, sizeBytes, contentType }`，响应 `{ videoId, uploadId, status: "UPLOADING", uploadUrl, uploadMethod: "POST", fileField: "file", expiresAt, formFields, minSizeBytes, maxSizeBytes, quotaBytes, usedBytes }`。
  - 对象键由服务端生成，固定前缀 `raw/{lecturerId}/{videoId}/{fileName}`（封面为 `covers/`）。
  - 签名基于公开端点 `MINIO_PUBLIC_ENDPOINT`，`formFields` 签名字段为 `x-amz-signature`，策略强制 `content-length-range`、对象键和 `Content-Type: video/mp4`。
  - 事务内原子预占用户配额；超配额返回 `413 STORAGE_QUOTA_EXCEEDED`，过小/过大返回 `413 UPLOAD_TOO_SMALL/LARGE`，类型不符返回 `415 UNSUPPORTED_MEDIA_TYPE`。
  - 24 小时未完成 `UPLOADING` 由 Worker 清理并释放配额。
- **确认上传完成**（`POST .../upload-complete`）：重新校验对象存在、真实类型、大小与对象键；置为 `PROCESSING` 并写 `media_jobs`（唯一键 `(type, resource_id, content_version)` 去重），返回 `202 Accepted`。Worker 异步执行 `VIDEO_METADATA` 与 `COVER_EXTRACT`。*(不再入队 `ASR` / `LEARNING_ASSIST` 任务。)*
- **视频编辑与删除**：`PATCH` 仅接受 `title`、`sortOrder`、`enabled`、`version`，携带元数据字段返回 `400 VALIDATION_ERROR`；删除仅限可编辑且无学习记录课程，事务内取消/删除任务、删行、释放配额并记录清理日志，提交后异步删除对象。

### 9.8 自动封面更新与读取

- `POST /management/courses/{courseId}/cover/refresh`（`Idempotency-Key` 必填）：创建/复用 `COVER_EXTRACT` 异步任务，返回 `202 { jobId, status }`。Worker 回写豁免内容锁，不递增课程 `version`。
- `GET /files/course-covers/{coverId}`：按课程访问权鉴权，无权或不存在返回 `404 COVER_NOT_FOUND`，已被替换/失效返回 `410 COVER_GONE`；成功返回 `image/jpeg`、`ETag` 与 `Cache-Control: private, max-age=300, must-revalidate`。
- `GET /files/course-covers/placeholder`：登录即读，返回 `image/svg+xml` 与 `Cache-Control: private, max-age=3600`。

---

## 10. 评价回复与管理接口

### 10.1 接口清单

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/management/comments` | `course:reply:own` | 讲师查看本人课程评价 |
| POST | `/management/comments/{commentId}/replies` | `course:learn` + `review:create` | 全员相互回复（支持多层/多条无限回复） |
| GET | `/admin/comments` | `review:moderate` | 管理员查询全部评价（含隐藏） |
| POST | `/admin/comments/{commentId}/moderation` | `review:moderate` | 隐藏或恢复评价（须 `version` + `Idempotency-Key`） |

### 10.2 讲师评价列表与全员无限回复

- `GET /management/comments` 支持 `courseId`、`replied`、`createdFrom`、`createdTo`、`page`、`pageSize`，仅返回讲师本人课程的评价及回复。
- `POST /management/comments/{commentId}/replies` 请求 `{ content }`（1～1000 字，纯文本）；所有具备 `course:learn` 与 `review:create` 且对目标已发布课程有访问权的登录用户，均可对根评论或任意层级回复继续发布多条回复，不限制回复条数；不要求 `Idempotency-Key`，须通过 CSRF 校验。本人课程讲师发布的回复在展示层标注“讲师回复”。
- 讲师访问其他讲师已发布课程时按普通学员处理：可调用上述回复接口参与相互回复，但不可调用管理列表（`/management/comments` 仍仅限本人课程）和管理员处置接口。
- *(实现备注：本文档与[数据库设计](<企业员工学习平台_数据库设计20261126.md>)均已按需求放开“多层/多条无限回复”；仓库既有运行代码与旧迁移触发器若仍限制回复仅一层，后续实施时需同步调整触发器与树形序列化逻辑。)*

### 10.3 管理员评价隐藏与恢复

- `GET /admin/comments` 支持 `keyword`、`courseId`、`moderationStatus`（`VISIBLE/HIDDEN`）、`createdFrom`、`createdTo`、分页。
- `POST /admin/comments/{commentId}/moderation`（`Idempotency-Key` 必填）：请求 `{ action: "HIDE" | "RESTORE", reason, version }`。
- 规则：
  - `HIDE` 原因必填；须携带当前处置版本，冲突返回 `409 VERSION_CONFLICT`；状态不允许返回 `409 INVALID_STATE_TRANSITION`。
  - 不物理删除评价，处置记录只追加。
  - **1222 口径**：**`HIDE` 后评价仅管理端可见（不进入公开评价列表，其回复亦不公开），且不计入平均评分、评分数量及评分分布；`RESTORE` 后重新进入公开列表并重新计入平均评分。**

---

## 11. 管理员课程审核接口

### 11.1 接口清单

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/admin/dashboard` | `stats:all` | 平台工作台 |
| GET | `/admin/course-audits` | `course:audit` | 待审核及审核历史 |
| GET | `/admin/courses/{courseId}/audit` | `course:audit` | 审核详情 |
| POST | `/admin/courses/{courseId}/audit/decision` | `course:audit` | 审核通过或驳回（`version` + `Idempotency-Key`） |
| PATCH | `/admin/courses/{courseId}/status` | `course:manage:all` | 下架或重新上架（`version` + `Idempotency-Key`） |

### 11.2 平台工作台与审核列表/详情

- `GET /admin/dashboard` 返回 `{ summary: { pendingReviewCount, courseCount, publishedCourseCount, learnerCount, pendingModerationCount }, learningStatusDistribution: { notStartedCount, inProgressCount, completedCount }, recentAuditRecords }`（`pendingModerationCount` 为当前 `HIDDEN` 待处置评价数；`recentAuditRecords` 每项含 `courseTitle`、`lecturer`、`action`、`fromStatus`、`toStatus`、`courseVersion`、`createdAt`）。
- `GET /admin/course-audits` 支持 `keyword`、`lecturerId`、`categoryId`、`status`、`submittedFrom`、`submittedTo`、分页；每项返回课程信息（含 `lecturer`、`category`）、当前课程 `version`、`submittedAt`、`status`、`reviewedAt`。
- `GET /admin/courses/{courseId}/audit` 返回完整预览数据、自动封面状态、章节/视频与元数据、提交人/时间、历次审核记录与当前课程 `version`。（不含 `sensitivity`、`learningAssist`。）

### 11.3 审核决策与上下架

- `POST /admin/courses/{courseId}/audit/decision`：仅 `PENDING_REVIEW` 可执行，`action` 为 `APPROVE`/`REJECT`；`REJECT` 原因必填；`APPROVE` 事务内重跑 9.4 全部发布校验，不满足返回 `422 COURSE_NOT_READY`。
- `PATCH /admin/courses/{courseId}/status`：`action` 为 `OFFLINE`（仅 `PUBLISHED`）或 `REPUBLISH`（仅 `OFFLINE` 且 `approvedVersion == version` 未修改）。下架后学员访问课程详情、视频流和封面分别返回 `404 COURSE_NOT_FOUND`、`404 COURSE_NOT_FOUND` 和 `404 COVER_NOT_FOUND`，历史进度保留。
- 所有审核、编辑下架课程、上下架和重提均写入不可变审核记录。

---

## 12. 学习统计接口

### 12.1 接口清单

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/management/statistics/overview` | `stats:own-courses` 或 `stats:all` | 统计概况 |
| GET | `/management/statistics/courses` | `stats:own-courses` 或 `stats:all` | 课程统计列表 |

*(已剔除 `/trends`、`/courses/{courseId}`、`/courses/{courseId}/learners`、`/learners/{userId}` 扩展接口。)*

### 12.2 数据范围与统计口径

- 讲师调用时服务端强制限定 `lecturerId = 当前用户ID`；管理员查看全量；员工返回 `403 FORBIDDEN`；不提供部门维度。
- 统计日期按 `Asia/Shanghai` 聚合（默认往前 29 天共 30 天，最大 366 天）。
- 指标口径：
  - **学习人数**（`learnerCount`）：统计范围内产生有效学习会话的去重用户数。
  - **学习次数**（`learningSessionCount`）：有效学习会话数（同一会话超时内刷新不重复计数）。
  - **学习中人数**（`inProgressLearnerCount`）：已开始但未完成全部有效视频的去重用户数。
  - **完成人数**（`completedLearnerCount`）：已完成全部有效视频的去重用户数。
  - **已完成视频总数**（`completedVideoCount`）：用户与视频的唯一完成记录数。
  - **评分数量 / 平均评分**（`ratingCount` / `averageRating`）：**按 1222 口径仅统计当前未隐藏的可见评价**；隐藏评价不计入，恢复后重新计入。
- 预览、审核与讲师本人预览不计入任何统计；停用视频不计入有效视频总数；**禁止输出 `progressPercent`、`completionRate` 等课程完成百分比**。

### 12.3 统计概况与课程统计列表

- `GET /management/statistics/overview`：查询参数 `dateFrom`、`dateTo`、`courseId`、`categoryId`、`lecturerId`。返回 `{ scope, dateRange, metrics, learningStatusDistribution, commentSummary }`。（不含 `courseRankings`、`completedCourseComparison`。）
- `GET /management/statistics/courses`：查询参数 `keyword`、`courseId`、`categoryId`、`lecturerId`、`dateFrom`、`dateTo`、`sort`（`learnerCount`/`completedLearnerCount`/`completedVideoCount`/`averageRating`）、分页。返回课程维度 `{ courseId, courseTitle, category, lecturer, status, learnerCount, learningSessionCount, inProgressLearnerCount, completedLearnerCount, completedVideoCount, ratingCount, averageRating }`。

---

## 13. 错误码设计

| HTTP 状态 | `code` | 说明 |
|---|---|---|
| 400 | `VALIDATION_ERROR` | 参数格式或业务字段校验失败 |
| 400 | `INVALID_REQUEST` | 请求结构非法或必填 `Idempotency-Key` 缺失 |
| 401 | `UNAUTHENTICATED` | 未登录或会话已过期 |
| 401 | `INVALID_CREDENTIALS` | 账号或密码错误 |
| 403 | `FORBIDDEN` | 角色无权访问该模块 |
| 403 | `CSRF_TOKEN_MISSING` | 写请求缺少 `X-CSRF-Token` |
| 403 | `CSRF_TOKEN_INVALID` | CSRF Token 不匹配、过期或已失效 |
| 403 | `ACCOUNT_DISABLED` | 账号已停用 |
| 403 | `FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED` | 首次登录尚未修改密码 |
| 404 | `NOT_FOUND` | 非课程、非封面资源不存在或不可见（章节、视频、分类、评价、学习进度） |
| 404 | `COURSE_NOT_FOUND` | 课程不存在或对当前用户不可见 |
| 404 | `COVER_NOT_FOUND` | 封面不存在、对象缺失或无权访问 |
| 409 | `VERSION_CONFLICT` | 乐观锁版本冲突 |
| 409 | `RATING_ALREADY_EXISTS` | 当前用户已提交评分，不可重复提交 |
| 409 | `SEQUENCE_CONFLICT` | 进度序号超前 |
| 409 | `SESSION_SUPERSEDED` | 学习会话已被新会话替代 |
| 409 | `COURSE_HAS_LEARNING_HISTORY` | 课程已有学习记录，禁止变更结构或启停状态 |
| 409 | `COURSE_NOT_EMPTY` | 草稿存在业务依赖，无法删除 |
| 409 | `IDEMPOTENCY_CONFLICT` | 幂等键与请求体不一致 |
| 409 | `INVALID_STATE_TRANSITION` | 当前状态不允许该操作 |
| 410 | `COVER_GONE` | 旧版本封面已失效或被替换 |
| 413 | `UPLOAD_TOO_SMALL` / `UPLOAD_TOO_LARGE` | 上传文件大小超出策略范围 |
| 413 | `STORAGE_QUOTA_EXCEEDED` | 用户总存储配额不足 |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | 不支持的视频格式（仅 `video/mp4`） |
| 416 | `RANGE_NOT_SATISFIABLE` | 视频 Range 请求越界 |
| 422 | `COURSE_NOT_READY` | 课程不满足提交审核/通过条件 |
| 422 | `VIDEO_METADATA_INVALID` | 文件损坏或无法解析为有效视频元数据 |
| 429 | `RATE_LIMITED` | 触发限流 |
| 500 | `INTERNAL_ERROR` | 服务端内部错误（不泄露堆栈/SQL/内部地址） |
| 503 | `SERVICE_UNAVAILABLE` | 数据库或对象存储等依赖暂不可用 |

*(已剔除 `AI_ASSISTANCE_DISABLED`、`AI_SERVICE_UNAVAILABLE`、`QUIZ_NOT_ENABLED`、`ATTEMPT_*`、`QUIZ_*`、`COURSE_NOT_PUBLISHED` 等已收缩模块错误码。)*

---

## 14. 关键业务流程的接口契约

### 14.1 课程发布流程

```text
POST /management/courses                          -> 创建 DRAFT
POST /management/courses/{courseId}/chapters      -> 创建章节
POST /management/courses/{courseId}/videos/uploads -> 签发 Silo presigned POST
(浏览器 FormData 直传 Silo)
POST /management/courses/{courseId}/videos/{videoId}/upload-complete -> Worker 异步提取元数据与封面
GET  /management/courses/{courseId}/preview       -> 讲师预览（不计入统计）
POST /management/courses/{courseId}/submit        -> 转为 PENDING_REVIEW
POST /admin/courses/{courseId}/audit/decision     -> APPROVE 转为 PUBLISHED / REJECT 转为 REJECTED
PATCH /admin/courses/{courseId}/status            -> OFFLINE 下架 / REPUBLISH 重新上架
```

### 14.2 员工学习流程

```text
GET  /courses                                           -> 浏览已发布课程
GET  /courses/{courseId}                                -> 查看详情与个人状态
POST /courses/{courseId}/learning-sessions              -> 创建或复用学习会话
GET  /courses/{courseId}/videos/{videoId}/stream        -> 私有视频 Range 流
GET  /courses/{courseId}/videos/{videoId}/progress      -> 读取 lastPosition 与 nextSequence
PUT  /courses/{courseId}/videos/{videoId}/progress      -> 保存进度并由后端汇总状态
```

### 14.3 评价、讲师回复与管理处置流程

```text
PUT  /courses/{courseId}/rating                         -> 员工提交课程评分（1～10）
POST /courses/{courseId}/comments                       -> 员工提交课程评论（不限制条数）
GET  /management/comments                               -> 讲师查看本人课程评价
POST /management/comments/{commentId}/replies           -> 全员（含讲师与学员）多层/多条无限相互回复
POST /admin/comments/{commentId}/moderation             -> 管理员 HIDE（隐藏不计入均分）/ RESTORE（恢复并重新计入均分）
GET  /courses/{courseId}/comments                       -> 学员查看公开评价与多层回复树
GET  /courses/{courseId}/rating                         -> 学员查看仅含可见评价的平均评分
```

---

## 15. 安全与部署要求

### 15.1 认证与数据安全

- 密码使用 Argon2id 哈希存储；会话 ID 为高熵随机值，服务端仅存哈希。
- 所有 SQL 参数化；排序/筛选/状态使用白名单；用户内容按纯文本存储与输出防 XSS。
- 关键操作写入不可变操作日志、审核记录、进度事件与评价处置记录，日志脱敏不记录密码、会话 ID、CSRF Token 或密钥。
- 不信任客户端传入的 `lecturerId`、`userId` 或完成状态字段。

### 15.2 媒体与对象存储（Silo）安全

- Silo Bucket 保持私有；对象键由服务端生成，固定前缀 `raw/`（原始视频）与 `covers/`（自动封面）。
- `upload-complete` 重新校验对象存在、真实类型、大小与对象键；元数据只读且 `READY` 后冻结。
- presigned POST 签名基于公开端点 `MINIO_PUBLIC_ENDPOINT`，API/Worker 使用内网端点 `MINIO_INTERNAL_ENDPOINT`。
- 视频流返回任何字节前必须完成鉴权；Nginx 透传 `Range`、`If-Range`、`Cache-Control`、`ETag` 并关闭视频响应缓冲。

### 15.3 运行环境与部署（对齐任务书 1222）

- 前端：Node.js 26、Vue 3、TypeScript、Element Plus、Vitest。
- 后端：Python 3.14、FastAPI、SQLAlchemy、PyMySQL、pytest；Worker 包含 FFmpeg，队列复用数据库 `media_jobs`（不引入 Redis / Kubernetes）。
- 数据库：MariaDB（InnoDB，`utf8mb4_0900_ai_ci`，服务器默认时区 `+00:00`）。
- 对象存储：**Silo**（`pgsty/silo`，兼容 S3 协议），环境变量沿用 `MINIO_*`。
- 关键配置：`DATABASE_URL`、`MINIO_INTERNAL_ENDPOINT`、`MINIO_PUBLIC_ENDPOINT`、`MINIO_BUCKET`、`CORS_ALLOWED_ORIGINS`、`TRUSTED_HOSTS`、`AUTH_SECRET`、`LEARNING_COMPLETION_THRESHOLD_RATIO`（默认 `0.90`）、`LEARNING_SESSION_TTL_SECONDS`（默认 `1800`）。真实密钥不提交仓库。
- 生产环境强制 HTTPS、`Secure` Cookie、显式 `TRUSTED_HOSTS`、独立 `AUTH_SECRET`、`DEBUG=false`。

---

## 16. 核心接口验收清单（对齐任务书 1222）

- [ ] **登录与首次改密**：预置账号可登录、`GET /auth/csrf` 与 `X-CSRF-Token` 校验完整、无注册/找回密码/第三方登录；首次未改密拦截所有业务接口（`403 FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED`）；改密后失效旧会话并轮换 Session 与 CSRF。
- [ ] **角色权限与资源归属**：员工仅访问 `PUBLISHED`；讲师仅管理本人课程与查看本人课程评价管理列表，访问他人已发布课程按普通学员处理（可参与评论与相互回复）；多角色取并集；非公开课程返回 `404 COURSE_NOT_FOUND`，模块无权返回 `403 FORBIDDEN`。
- [ ] **课程审核与上下架流转**：分类增改排序启停正常；空草稿可删；`DRAFT/REJECTED -> PENDING_REVIEW -> PUBLISHED/REJECTED`、`PUBLISHED -> OFFLINE`、`OFFLINE -> PENDING_REVIEW/REPUBLISH` 流转正确；`OFFLINE` 仅管理员可编辑/重提；发布校验 `422 COURSE_NOT_READY`；有学习记录结构冻结 `409 COURSE_HAS_LEARNING_HISTORY`。
- [ ] **私有视频上传与播放**：Silo presigned POST 单次直传、配额预占与 24h 清理正常；Worker 异步提取元数据与封面；视频流与预览流支持 Range/`If-Range`/`416`，未授权不返回任何字节；封面鉴权、`ETag`/缓存透传与 `404/410` 回退正常。
- [ ] **学习进度记录与汇总**：会话超时复用与互踢（`409 SESSION_SUPERSEDED`）；全局 `nextSequence` 与 `409 SEQUENCE_CONFLICT`；幂等 `eventId`；有效观看按服务端时间和连续正向播放计算；已完成默认从头播放并保留完成态；**所有响应不含课程完成百分比**。
- [ ] **评价、无限回复与隐藏恢复**：员工可提交评分与多条评论，所有具备 `course:learn` + `review:create` 的登录用户可多层/多条无限相互回复；**隐藏评价仅管理端可见、不计入公开列表及平均评分；恢复后重新进入公开列表并计入平均评分**；处置记录只追加。
- [ ] **学习统计口径**：`GET /management/statistics/overview` 与 `GET /management/statistics/courses` 正确统计学习人数、学习次数、完成人数等；管理员看全量、讲师仅看本人课程；预览不计入统计；**不输出课程完成百分比**。
- [ ] **范围收缩校验**：文档与 API 契约中不包含 AI 问答、学习辅助、课程敏感性、选做测验、用户管理、资料编辑、趋势/学员明细/单学员明细接口。

---

## 17. 工作进程与后端实施阶段（对齐任务书 1222）

| 阶段 | 起止时间 | 核心后端工作 |
|---|---|---|
| 1 | 2026.11.30—2026.12.07 | 确认选题 |
| 2 | 2026.12.08—2026.12.31 | 文献检索、需求分析、技术路线与开题报告 |
| 3 | 2027.01.01—2027.01.31 | 总体架构、数据库、API 契约、权限矩阵设计；完成需求分析与系统设计章节 |
| 4 | 2027.02.01—2027.02.15 | 中期检查材料汇总与整改（2月10日前提交，2月15日前完成整改） |
| 5 | 2027.02.16—2027.02.28 | 完成核心业务闭环接口与联调（认证/权限、课程/审核/Silo、Range/进度、评价/统计），形成论文初稿 |
| 6 | 2027.03.01—2027.03.10 | 执行核心功能与权限测试、结果分析与整改，形成论文修改稿 |
| 7 | 2027.03.11—2027.03.21 | 核查论文格式、引用、图表、接口文档与实现描述一致性，完成定稿 |
| 8 | 2027.03.22—2027.04.15 | 整理验收材料（3月25日前），完成答辩准备与答辩 |
