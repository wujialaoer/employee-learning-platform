# 企业员工学习平台后端 API 接口设计

> 文档性质：后端接口与业务契约设计，不包含实现代码。  
> 设计依据：《企业员工学习平台_前端页面规划.md》（2026-11-27）、《企业员工学习平台_完整技术方案20261126.docx》（V2.3，2026-11-27 修订）。
> 适用范围：企业员工学习平台毕业设计首版及已确认的 P1 增强功能。  
> 更新日期：2026-11-27

---

## 1. 设计目标与边界

### 1.1 设计目标

1. 前端页面规划中的每个可用页面都有明确的接口支撑。
2. 后端统一校验“角色 + 资源归属 + 资源状态”，不依赖前端隐藏按钮。
3. 课程发布、视频学习、进度同步、评分/评论/回复、审核和统计形成完整业务闭环。
4. 视频进度以服务端记录为长期事实，避免前端临时数据造成统计不一致。
5. AI、测验等增强功能与核心学习流程解耦，不阻断视频播放和进度保存。
6. P0、P1、P2 范围清晰，未确认的公告、部门等能力不提前建设接口。

### 1.2 首版接口范围

| 范围 | 内容 | 说明 |
|---|---|---|
| P0 | 登录与强制改密、个人资料、课程管理、章节视频、自动封面、转音频/ASR/摘要/预置问答、审核、课程学习、进度、独立评分、无限评论、分类、核心统计 | 必须实现并参与验收 |
| P1 | 实时 AI 问答、选做测验、用户管理、统计明细 | 核心稳定后实现 |
| P2 | 公告中心、部门管理 | 本设计不提供接口 |

### 1.3 关键设计结论

| 项目 | 设计结论 |
|---|---|
| 接口风格 | RESTful JSON API，统一前缀 `/api/v1` |
| 认证方式 | 服务端 Session；会话标识和预登录 CSRF 绑定 Cookie 均仅 HttpOnly，业务 CSRF Token 仅保存在前端内存 |
| 视频播放 | 私有 MP4 资源通过带权限校验的流式接口播放，支持 HTTP Range |
| 视频上传 | 浏览器以签名 POST FormData 单次直传对象存储；后端初始化、校验并异步处理，不支持分片续传 |
| MinIO 访问 | Bucket 私有；API/Worker 使用内部端点，签名直传使用浏览器公开端点 |
| 容器化部署 | 演示环境采用 Podman Compose；Node.js 仅构建，Nginx、API、Worker、MariaDB、MinIO 分服务运行 |
| 媒体任务 | `media_jobs` 以原子唯一键去重；元数据、封面、转音频、ASR、摘要和预置问答属 P0，统一由独立 Worker 异步执行；实时 AI 问答属 P1；API 不同步提取 |
| 课程敏感性 | `NORMAL` 或 `SENSITIVE`；敏感课程禁用学习辅助和 AI 问答，数据库与服务端拒绝生成内容及写入 AI 日志 |
| 角色模型 | 管理员、讲师、员工；统一用户可拥有多个角色，权限取并集 |
| 讲师权限 | 仅可管理本人课程；访问其他讲师已发布课程时按普通学员处理 |
| 课程状态 | 草稿、待审核、已发布、已驳回、已下架 |
| 学习状态 | 未开始、学习中、已完成；只展示数量，不展示课程完成百分比 |
| 测验 | 选做、允许重复作答、不设必过分、不向学员展示正确答案和解析 |
| AI | 按课程隔离，故障时降级，不影响核心学习接口 |
| 统计 | 后端统一聚合；管理员看全量，讲师只看本人课程，学员只看本人记录 |

### 1.4 前端规划中的口径统一

前端规划与接口设计统一采用以下测验结果口径：

- 学员结果页只展示得分、本人提交的答案和每题得分。
- 不返回 `correctAnswer`、`correctOptionIds`、`answerExplanation` 等正确答案或解析字段。
- 测验成绩不计入视频学习状态和核心学习统计。

---

## 2. 通用接口约定

### 2.1 基础协议

- 基础路径：`/api/v1`。本文各接口清单中的路径均省略该前缀，例如 `/courses` 的完整请求路径为 `/api/v1/courses`；响应中返回给前端的资源地址（如封面 `url`）为含基础路径的站内绝对路径。
- 业务接口使用 `application/json; charset=utf-8`。
- 文本编码统一为 UTF-8。
- 时间使用 ISO 8601，例如 `2026-11-26T08:30:00Z`。
- 统计日期使用 `YYYY-MM-DD`，按平台配置时区 `Asia/Shanghai` 聚合。
- 实体 ID 使用 UUID 字符串（数据库 `CHAR(36)`），不暴露数据库自增 ID；本文 JSON 示例中的用户、课程、章节、视频、分类、评分、评论、测验作答等 ID 均为 UUID 形态。
- 例外：封面 `coverId` 是应用层生成的不透明版本化令牌，不是数据库 UUID 主键（见 9.11）；`requestId` 为服务端追踪标识，`sessionKey`、`eventId` 为 UUID。
- 列表排序字段使用白名单，禁止将客户端传入的字符串直接作为排序字段。

### 2.2 认证与 CSRF

1. 登录前先调用公开 `GET /auth/csrf`。服务端生成预登录 CSRF Token，并在响应中返回 `csrfToken`、`expiresAt`，同时设置仅 HttpOnly（浏览器 JavaScript 不可读）的预登录绑定 Cookie `elp_pre_csrf`：
   - `HttpOnly=true`
   - `Secure=true`（生产环境）
   - `SameSite=Lax`（同源部署）；跨站部署时按实际域名配置。
   - `Path=/`，短期有效。
2. `POST /auth/login` 必须携带 `X-CSRF-Token`，其值必须与 `elp_pre_csrf` 绑定 Cookie 匹配。请求头缺失返回 `403 CSRF_TOKEN_MISSING`，不匹配、过期或已使用返回 `403 CSRF_TOKEN_INVALID`。预登录状态使用签名或服务端短期状态校验，不新增业务表。
3. 登录成功后，服务端生成随机会话 ID，设置会话 Cookie，并轮换预登录 CSRF Token 与绑定 Cookie；响应返回新的登录后 `csrfToken`。旧预登录 Token 立即失效，不得复用。
4. 会话 Cookie 仅 HttpOnly；登录后 CSRF Token 与会话绑定，前端只保存在内存。页面刷新后通过 `GET /users/me` 恢复当前有效 CSRF Token、角色权限、`mustChangePassword` 和 `homePath`，完整响应契约见 6.3。
5. 前端不读取、不持久化会话 ID 或 HttpOnly Cookie，不将令牌放入 URL、查询参数或本地业务日志。
6. 所有 `POST`、`PUT`、`PATCH`、`DELETE` 请求必须携带 `X-CSRF-Token`，包括登录、退出、进度保存和幂等写操作；服务端逐请求校验，不能只依赖前端拦截。
7. 退出登录、修改密码、管理员重置密码、停用账号后，服务端立即使相关会话失效。
8. 角色变更后重新加载权限；为简化首版实现，角色变更使该用户全部旧会话失效。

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
  "errors": [
    {
      "field": "title",
      "message": "课程名称不能为空"
    }
  ],
  "requestId": "req_01JAZ8Y7V6M4F3Q2"
}
```

说明：

- `requestId` 由服务端生成，用于日志排查。
- 业务错误同时返回正确的 HTTP 状态码和稳定的 `code`。
- 不向前端返回异常堆栈、SQL、对象存储密钥或内部服务地址。
- 视频流和对象存储直传响应不使用上述 JSON 包裹结构。

### 2.4 分页、筛选与排序

分页参数：

| 参数 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `page` | integer | 1 | 页码，从 1 开始 |
| `pageSize` | integer | 20 | 每页条数，最大 100 |

分页响应：

```json
{
  "items": [],
  "total": 0,
  "page": 1,
  "pageSize": 20,
  "totalPages": 0
}
```

通用规则：

- 关键词去除首尾空格，最大长度 100。
- 所有时间范围必须满足 `开始时间 <= 结束时间`。
- 排序默认使用稳定字段，通常为 `createdAt DESC, id DESC`。
- 空列表返回 `200` 和空 `items`，不返回 `404`。

### 2.5 幂等与并发控制

以下写操作要求 `Idempotency-Key` 请求头，对应接口契约中逐一标注「必填」：

- 创建课程（`POST /management/courses`）。
- 初始化视频上传（`POST /management/courses/{courseId}/videos/uploads`）。
- 刷新自动封面（`POST /management/courses/{courseId}/cover/refresh`）。
- 提交课程审核（`POST /management/courses/{courseId}/submit`）。
- 审核通过、驳回（`POST /admin/courses/{courseId}/audit/decision`）、上架、下架（`PATCH /admin/courses/{courseId}/status`）。
- 创建测验作答记录（`POST /courses/{courseId}/quiz/attempts`，P1）。
- 提交测验（`POST /quiz-attempts/{attemptId}/submit`，P1）。
- 评论违规处理（`POST /admin/comments/{commentId}/moderation`）。
- 管理员重置密码（`POST /admin/users/{userId}/password-reset`，P1）。

幂等规则：

- 键的作用域为“用户 + 接口路径 + Idempotency-Key”。
- 服务端保存请求体摘要和首次响应，保留期至少 24 小时。
- 相同键、相同请求体返回首次结果。
- 相同键、不同请求体返回 `409 IDEMPOTENCY_CONFLICT`。
- 清单内操作缺失 `Idempotency-Key` 时返回 `400 INVALID_REQUEST`，不执行业务写入。
- 清单之外的写操作不新增幂等键要求。评分使用 `PUT` 新增且每人每门课程仅一次；评论和回复均为新增操作，不限制条数，均不要求 `Idempotency-Key`，但必须通过 CSRF 校验。

课程、章节、视频、分类、测验、测验作答、用户和评论处置等可编辑资源使用整数 `version` 做乐观锁：

- 更新请求必须携带当前 `version`；新建资源不传 `version`，服务端从 `0` 开始。
- 服务端更新时校验版本，版本不一致返回 `409 VERSION_CONFLICT`。
- 冲突响应返回最新 `version`，前端刷新后由用户确认是否覆盖。
- 评论处置使用根评论处置版本（数据库 `course_comments.moderation_version`），与评论内容版本分离。
- Worker 异步回写的封面派生字段不参与乐观锁，也不递增课程 `version`（见 5.6）。

### 2.6 缓存策略

- 缓存策略由 API 按接口设置；反向代理（Nginx）必须原样透传上游 `Cache-Control` 和 `ETag`，不得对 `/api/v1/` 统一覆盖为 `no-store`，也不得追加公共缓存。
- 登录、个人资料（含 `GET /users/me`）、学习会话、进度、统计和管理接口：`Cache-Control: no-store`。
- 课程列表和课程详情可短时私有缓存，但不得缓存不同用户的个人学习状态，不得使用 `public`。
- 视频流和预览视频流不得使用公共长期缓存，统一返回 `Cache-Control: private, no-cache` 与 `ETag`，支持 `If-Range` 条件请求；Range 不支持时返回 `416 RANGE_NOT_SATISFIABLE` 和 `Content-Range: bytes */{总长度}`。
- 自动封面属于课程资源，使用封面版本化缓存键和 `ETag`，按 9.11 节返回 `Cache-Control: private, max-age=300, must-revalidate`、`Content-Type` 和 `404 COVER_NOT_FOUND`/`410 COVER_GONE` 行为；该私有缓存头必须透传到浏览器，不被代理改写。

### 2.7 健康检查

```text
GET /api/v1/health
```

- 公开接口，不需要 Session 或 CSRF，供容器健康检查、部署探活和运维监控使用。
- 成功返回 `200` 和统一包络，`data` 包含 `status=UP`、`database=UP`、`objectStorage=UP`；任一致命依赖不可用返回 `503 SERVICE_UNAVAILABLE`，对应字段为 `DOWN`。
- 响应 `Cache-Control: no-store`；不返回连接字符串、内部地址、账号、密钥、堆栈或 SQL。
- 健康检查只验证依赖连通性，不执行迁移、媒体处理或写操作。

```json
{
  "code": "OK",
  "message": "success",
  "data": {
    "status": "UP",
    "database": "UP",
    "objectStorage": "UP"
  },
  "requestId": "req_01JAZ8Y7V6M4F3Q2"
}
```

---

## 3. 角色、权限与资源归属

### 3.1 权限代码

| 权限代码 | 管理员 | 讲师 | 员工 | 约束 |
|---|---:|---:|---:|---|
| `profile:self` | 是 | 是 | 是 | 仅本人 |
| `course:learn` | 否 | 是 | 是 | 仅已发布课程 |
| `review:create` | 否 | 是 | 是 | 仅本人可访问的已发布课程 |
| `quiz:take` | 否 | 是 | 是 | 仅已发布且开启测验的课程 |
| `course:create` | 是 | 是 | 否 | 管理员可代建课程 |
| `course:manage:own` | 否 | 是 | 否 | 仅本人课程 |
| `course:manage:all` | 是 | 否 | 否 | 管理员全量 |
| `course:audit` | 是 | 否 | 否 | 仅管理员 |
| `course:reply:own` | 否 | 是 | 否 | 仅本人课程评论 |
| `category:manage` | 是 | 否 | 否 | 仅管理员 |
| `review:moderate` | 是 | 否 | 否 | 仅管理员 |
| `stats:own-courses` | 是 | 是 | 否 | 讲师仅本人课程 |
| `stats:all` | 是 | 否 | 否 | 管理员全量 |
| `quiz:manage:own` | 是 | 是 | 否 | 讲师仅本人课程；管理员全量 |
| `user:manage` | 是 | 否 | 否 | P1 |

多角色用户的权限为所拥有角色权限的并集。管理员角色不自动包含普通学员权限；只有同时拥有员工或讲师角色时才可进入课程学习视图。

### 3.2 资源归属校验

| 场景 | 后端规则 |
|---|---|
| 员工访问课程 | 仅 `PUBLISHED` |
| 讲师访问本人非公开课程 | 仅管理接口可访问 |
| 讲师访问其他讲师课程 | 仅 `PUBLISHED`，按普通学员处理 |
| 讲师编辑课程 | 必须 `course.lecturerId == 当前用户ID` |
| 讲师回复评论 | 与其它具备课程访问权的用户相同：需要 `course:learn` 与 `review:create`，不要求课程归属；本人课程的回复在展示层标注“讲师回复” |
| 用户回复评论 | 必须登录并具备 `course:learn` 与 `review:create`，根评论属于已发布课程 |
| 讲师配置测验 | 必须为本人课程 |
| 讲师查看统计 | 只聚合本人课程及本人课程学员数据 |
| 管理员审核、下架、评论管理 | 可操作全量资源 |
| 学员查看进度、测验记录 | 只能查看本人数据 |

对普通学员隐藏的非公开课程，直接访问返回 `404 COURSE_NOT_FOUND`，不暴露课程是否存在。404 错误码按资源类型统一：课程场景用 `COURSE_NOT_FOUND`，封面场景用 `COVER_NOT_FOUND`，其它资源用 `NOT_FOUND`。角色本身无权访问管理模块时返回 `403 FORBIDDEN`。

### 3.3 首次登录强制改密

当 `user.mustChangePassword=true` 时，仅允许以下接口：

- `GET /auth/csrf`
- `GET /users/me`
- `PATCH /users/me`
- `POST /users/me/password`
- `POST /auth/logout`

其他业务接口统一返回：

```text
403 FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED
```

修改密码成功后，服务端清除强制改密标记并重新建立会话。

---

## 4. 页面与接口映射

| 页面编号 | 页面 | 优先级 | 主要接口 |
|---|---|---|---|
| PUB-01 | 登录页 | P0 | `GET /auth/csrf`、`POST /auth/login`、`POST /auth/logout` |
| EMP-01 | 学习工作台 | P0 | `GET /users/me`、`GET /me/learning/dashboard` |
| EMP-02 | 课程中心 | P0 | `GET /categories`、`GET /courses` |
| EMP-03 | 课程详情 | P0 | `GET /courses/{courseId}`、`GET/PUT /courses/{courseId}/rating`、`GET/POST /courses/{courseId}/comments`；`GET /courses/{courseId}/quiz` 为 P1 |
| EMP-04 | 课程学习页 | P0 | `POST /courses/{courseId}/learning-sessions`、视频流、进度读取与保存、学习辅助内容；实时 AI 问答为 P1 |
| EMP-05 | 我的学习 | P0 | `GET /me/learning/courses` |
| EMP-06 | 学习辅助内容 | P0 | `GET /courses/{courseId}/learning-assist` |
| QUIZ-01 | 测验中心 | P1 | `GET /quizzes/available` |
| QUIZ-02 | 测验答题页 | P1 | 创建作答、保存答案、交卷 |
| QUIZ-03 | 测验结果页 | P1 | `GET /quiz-attempts/{attemptId}` |
| LEC-01 | 教学工作台 | P0 | `GET /management/dashboard` |
| LEC-02 | 我的课程 | P0 | `GET /management/courses`、提交审核、课程统计 |
| LEC-03 | 课程编辑页 | P0/P1 | 课程、章节、视频、封面、测验配置接口 |
| LEC-04 | 课程预览 | P0 | `GET /management/courses/{courseId}/preview`、预览视频流 |
| LEC-05 | 评论管理 | P0 | `GET /management/comments`、`POST /management/comments/{commentId}/replies` |
| LEC-06 | 课程统计 | P0 | `GET /management/statistics/*` |
| LEC-07 | 测验管理 | P1 | `/management/courses/{courseId}/quiz/*`、测验统计 |
| ADM-01 | 平台工作台 | P0 | `GET /admin/dashboard` |
| ADM-02 | 课程审核列表 | P0 | `GET /admin/course-audits` |
| ADM-03 | 课程审核详情 | P0 | 审核详情、审核决策、上下架 |
| ADM-04 | 全部课程管理 | P0 | `/management/courses/*`、`/admin/courses/{courseId}/status` |
| ADM-05 | 课程分类管理 | P0 | `/admin/categories` |
| ADM-06 | 评论内容管理 | P0 | `/admin/comments`、评论处置 |
| ADM-07 | 学习数据统计 | P0 | `/management/statistics/*`（管理员全量） |
| ADM-08 | 用户与账号管理 | P1 | `/admin/users/*`、`/roles` |
| ADM-09 | 统计明细 | P0/P1 | 课程学员明细为 P0（`/management/statistics/courses/{courseId}/learners`）；单学员跨课程明细为 P1（`/management/statistics/learners/{userId}`） |
| COM-01 | 个人中心 | P0 | `GET/PATCH /users/me`、修改密码 |
| SYS-01 | 无权限页 | P0 | 后端返回 `403`，前端展示状态页 |
| SYS-02 | 页面不存在 | P0 | 后端返回 `404`，前端展示状态页 |
| EXT-01 | AI 问答助手 | P1 | `POST /courses/{courseId}/ai/questions` |
| EXT-02 | 公告中心 | P2 | 不提供接口 |
| EXT-03 | 部门管理 | P2 | 不提供接口 |

### 4.1 路由、权限守卫与刷新回跳

技术方案中未展开的前端路由在本节补齐，前后端使用同一路径；本表与前端页面规划、Word 技术方案 §4.3 的路由清单完全一致：

| 路由 | 页面 | 权限守卫 | 优先级 |
|---|---|---|---|
| `/login` | 登录页 | 公开；已登录用户按后端 `homePath` 返回工作台 | P0 |
| `/change-password` | 强制改密与主动改密 | 已登录；`mustChangePassword=true` 时业务路由全部重定向至此 | P0 |
| `/profile` | 个人中心 | 已登录，`profile:self`；仅本人资料 | P0 |
| `/courses` | 课程中心 | `course:learn`；只展示已发布课程 | P0 |
| `/courses/:courseId` | 课程详情 | `course:learn`；非公开课程返回 `404 COURSE_NOT_FOUND` | P0 |
| `/courses/:courseId/learn` | 课程学习页 | `course:learn`；服务端校验课程发布状态、章节视频启用与归属 | P0 |
| `/my-learning` | 我的学习 | `course:learn`；仅本人学习记录 | P0 |
| `/quizzes` | 测验中心 | `quiz:take`；只展示已发布且开启测验的课程 | P1 |
| `/quizzes/attempts/:attemptId` | 测验答题页与结果页 | `quiz:take`；仅本人作答，未交卷展示答题视图，已交卷展示结果视图 | P1 |
| `/employee/dashboard` | 学习工作台 | `course:learn` | P0 |
| `/lecturer/dashboard` | 教学工作台 | `course:manage:own` | P0 |
| `/lecturer/courses` | 我的课程 | `course:manage:own` 或 `course:manage:all`；讲师强制限定本人课程 | P0 |
| `/lecturer/courses/new` | 创建课程 | `course:create`；管理员与讲师按权限创建 | P0 |
| `/lecturer/courses/:courseId/edit` | 课程编辑页 | 归属校验；`DRAFT/REJECTED` 讲师可编辑，`OFFLINE` 仅管理员可编辑 | P0/P1 |
| `/lecturer/courses/:courseId/preview` | 课程预览 | 归属校验；预览不计入学习次数、个人进度和统计 | P0 |
| `/lecturer/comments` | 评论管理 | `course:reply:own`；仅本人课程根评论 | P0 |
| `/lecturer/statistics` | 课程统计 | `stats:own-courses`；讲师仅本人课程 | P0 |
| `/admin/dashboard` | 平台工作台 | 管理员权限（`course:audit`、`stats:all`） | P0 |
| `/admin/course-audits` | 课程审核列表 | `course:audit` | P0 |
| `/admin/courses/:courseId/audit` | 管理员课程审核详情 | `course:audit`；服务端再次校验课程与审核状态 | P0 |
| `/admin/courses` | 全部课程管理 | `course:manage:all` | P0 |
| `/admin/categories` | 课程分类管理 | `category:manage` | P0 |
| `/admin/comments` | 评论内容管理 | `review:moderate` | P0 |
| `/admin/statistics` | 学习数据统计 | `stats:all` | P0 |
| `/admin/users` | 用户与账号管理 | `user:manage` | P1 |
| `/403` | 无权限页 | 已登录视图；保留原目标路径用于返回 | P0 |
| `/404` | 页面不存在 | 已登录视图；保留原目标路径用于返回 | P0 |
| `/network-error` | 网络异常与重试 | 公开状态页；仅保留安全站内回跳目标 | P0 |

路由范围说明：

- 当前 P1 候选已注册 `/quizzes`、`/quizzes/attempts/:attemptId` 和 `/admin/users`；课程编辑页的测验设置标签随 P1-04 交付。入口仍受角色、课程发布状态、测验开启状态和后端资源归属校验。
- 学习辅助内容属 P0，作为课程学习页内标签；实时 AI 问答助手属 P1，作为学习页抽屉或浮层；二者不单独建立路由。讲师测验管理在课程编辑页 P1 标签内完成。
- 课程学员明细（P0）与单学员跨课程明细（P1）在统计页内以抽屉或二级区域展示，不新增路由。
- 管理员编辑课程复用 `/lecturer/courses/:courseId/edit`，由服务端按 `course:manage:all` 与课程状态放行，不另建管理员编辑路由。

守卫与回跳规则：

- 路由权限、按钮权限和后端权限使用同一权限代码；后端仍校验角色、资源归属和状态，守卫不能替代服务端授权。
- 刷新时先恢复服务端会话和 `GET /users/me`，再按权限、`mustChangePassword` 和后端 `homePath` 渲染；不得仅凭本地缓存角色放行。
- 未登录访问受保护路由时跳到 `/login?redirect={编码后的原路径}`；登录或强制改密成功后只允许跳回站内目标，禁止开放重定向。
- `mustChangePassword=true` 时仅允许个人资料、修改密码、退出登录和必要的认证接口；其他路由（含刷新后深链）统一跳转 `/change-password`。
- 多角色账号按权限并集进入后端 `homePath`，不提供角色切换器；拥有员工或讲师角色时可进入普通学员视图。
- 会话过期或账号停用时清理页面内存状态并回到登录页；恢复后回跳登录前保存的站内业务路径，不保存任何令牌到 URL 或本地存储。
- 直接访问他人非公开课程返回 `404 COURSE_NOT_FOUND`，前端跳转 `/404`；已登录但无模块权限返回 `403 FORBIDDEN`，前端跳转 `/403`。

---

## 5. 通用数据模型与状态

### 5.1 用户

```json
{
  "id": "3f2a9c1e-5b7d-4e8a-9c2f-1d6b8a4e7f01",
  "username": "employee",
  "displayName": "示例员工",
  "status": "ENABLED",
  "roles": [
    {
      "code": "employee",
      "name": "员工"
    }
  ],
  "permissions": [
    "profile:self",
    "course:learn",
    "review:create",
    "quiz:take"
  ],
  "mustChangePassword": false,
  "version": 0,
  "createdAt": "2026-11-01T00:00:00Z"
}
```

用户状态：`ENABLED`、`DISABLED`。

字段约定：

- `id` 为 UUID 字符串；`roles` 固定为对象数组 `[{code,name}]`，登录响应、`GET /users/me` 和用户管理响应统一使用该结构，不返回字符串数组。
- `permissions` 为该用户全部角色权限并集的权限代码字符串数组；`version` 用于用户资料和角色分配的乐观锁。
- 用户模型不返回密码、密码哈希、会话 ID 或 CSRF Token；`GET /users/me` 在统一响应包络内额外返回 `csrfToken`、`sessionExpiresAt` 和 `homePath`，完整契约见 6.3。

### 5.2 分类

```json
{
  "id": "8a3f6c1e-9d2b-4e7a-b5c8-3f0e6a1d9b06",
  "name": "技术基础",
  "sortOrder": 10,
  "enabled": true,
  "courseCount": 12,
  "version": 3,
  "createdAt": "2026-11-01T00:00:00Z"
}
```

`version` 为分类乐观锁版本，编辑请求必须携带当前值，冲突返回 `409 VERSION_CONFLICT`（见 7.2）；`courseCount` 为服务端聚合的关联课程数，只读。

### 5.3 课程状态

| 状态 | 含义 | 学员可见 | 讲师可执行 | 管理员可执行 |
|---|---|---:|---|---|
| `DRAFT` | 草稿 | 否 | 本人课程可编辑、预览、提交 | 可查看、编辑、预览、提交 |
| `PENDING_REVIEW` | 待审核 | 否 | 本人课程仅可查看，内容锁定 | 审核详情、通过、驳回 |
| `PUBLISHED` | 已发布 | 是 | 可学习、统计、回复本人课程评论；内容不可编辑 | 下架；内容需先下架再编辑 |
| `REJECTED` | 已驳回 | 否 | 本人课程可查看原因、修改、重新提交 | 可查看、编辑、提交 |
| `OFFLINE` | 已下架 | 否 | 本人课程仅可查看，不可编辑或重新提交 | 可编辑、重新提交审核；未修改且版本已批准时可重新上架 |

允许的状态流转：

```text
DRAFT / REJECTED --讲师或管理员提交--> PENDING_REVIEW
PENDING_REVIEW --管理员通过--> PUBLISHED
PENDING_REVIEW --管理员驳回--> REJECTED
PUBLISHED --管理员下架--> OFFLINE
OFFLINE --管理员重新提交--> PENDING_REVIEW
OFFLINE --管理员直接重新发布（REPUBLISH，当前版本已审核通过且内容未修改）--> PUBLISHED
```

说明：

- 状态集合固定为 `DRAFT/PENDING_REVIEW/PUBLISHED/REJECTED/OFFLINE`，不新增状态；上表与数据库触发器允许的转换和 11.5、11.6 的动作表一致。
- 重新审核通过复用 `PENDING_REVIEW --> PUBLISHED`，不定义额外转换。
- `OFFLINE --> PUBLISHED` 对应 11.6 的 `REPUBLISH` 动作，要求当前版本已审核通过（`approvedVersion = version`）且下架后内容未修改；管理员修改过下架课程后必须走 `OFFLINE --> PENDING_REVIEW --> PUBLISHED`。
- 当前状态不允许该动作时返回 `409 INVALID_STATE_TRANSITION`。
- 驳回原因必填，并通过课程详情返回给讲师。
- 每次提交、通过、驳回、下架、重新上架均写入不可变审核记录。
- 首版不设计“已发布内容直接覆盖”；管理员需要修改已发布课程时，先下架再编辑并重新审核。

### 5.4 视频处理状态

| 状态 | 含义 |
|---|---|
| `UPLOADING` | 已初始化上传，等待文件上传完成 |
| `PROCESSING` | 正在校验文件并提取时长、分辨率等元数据 |
| `READY` | 元数据完整，可预览或播放 |
| `FAILED` | 文件或元数据处理失败 |

视频 `PROCESSING/READY/FAILED` 只表示媒体文件与元数据处理状态；学习辅助处理使用 5.7 的独立状态，AI 或 ASR 失败不回写为视频 `FAILED`。

视频时长、宽高、编码等元数据由 Worker 异步提取，对外接口只读，不提供覆盖式元数据编辑接口：

- `UPLOADING`、`PROCESSING` 期间元数据字段为 `null` 或不完整，前端展示处理中状态，不接受客户端写入。
- 进入 `READY` 后 `durationSec`、`width`、`height` 冻结，任何接口不得修改；`FAILED` 时通过 `failureReason` 说明原因。
- 元数据确有错误时必须重新上传文件并生成新的视频记录，由 Worker 重新提取；旧视频按 9.9 的删除规则处理，课程已有学习记录时禁止删除或停用，需要修订结构时新建课程。
- 视频编辑接口（9.9）只接受标题、排序和启用状态，不接受时长、宽高等元数据字段。

### 5.5 学习状态

| 状态 | 含义 |
|---|---|
| `NOT_STARTED` | 无有效学习记录 |
| `IN_PROGRESS` | 已开始但尚未完成全部有效视频 |
| `COMPLETED` | 全部有效视频均已完成 |

课程和视频均使用上述状态。所有对外学习响应只包含：

- `status`
- `completedVideoCount`
- `totalVideoCount`
- 视频时长、最近学习时间等业务字段

不包含 `progressPercent`、`completionRate` 等课程完成百分比字段。

### 5.6 自动封面

```json
{
  "status": "READY",
  "url": "/api/v1/files/course-covers/cov_01JAZ8Y7V6M4F3Q2",
  "sourceVideoId": "4b8e1c6a-7d3f-4925-8a0e-9f2c5b7d3e09",
  "updatedAt": "2026-11-26T08:00:00Z"
}
```

封面状态：`PENDING`、`READY`、`PLACEHOLDER`。`url` 中的 `coverId` 是应用层生成的不透明版本化令牌（示例形如 `cov_01JAZ8Y7V6M4F3Q2`），不是数据库 UUID 主键，也不暴露对象键；`sourceVideoId` 为视频 UUID。

规则：

- 从排序后第一个 `enabled=true` 且 `READY` 的视频第一帧提取。
- 首个有效视频被替换、删除或重新排序时重新提取；刷新接口与自动触发共用 `media_jobs` 原子唯一键，重复请求不创建重复任务。
- 封面提取由 Worker 异步执行，API 只写入任务和读取状态，不在请求线程调用 FFmpeg。
- 提取失败时优先保留上一张可用封面；没有可用封面时使用统一占位图。
- 课程没有有效视频时直接使用统一占位图，`status=PLACEHOLDER`，且不保留已失效的 `sourceVideoId`。
- 封面失败不阻断课程保存，提交审核时允许 `READY` 或 `PLACEHOLDER`。
- 封面派生字段 `cover_status`、`cover_object_key`、`source_video_id` 由 Worker 异步回写，豁免课程内容锁：允许在 `PENDING_REVIEW`、`PUBLISHED` 状态更新，不计入 `content_changed`，不递增课程 `version`，也不要求客户端携带 `version`；回写不改变课程状态和审核结论，发布门槛仍为 `READY/PLACEHOLDER`。
- 封面对象键由服务端生成并固定使用 `covers/` 前缀，与 MinIO 应用用户策略一致（见 9.8）。
- 不提供自定义封面上传接口；封面读取契约见 9.11 节。

### 5.7 学习辅助状态

状态：`DISABLED`、`PENDING`、`PROCESSING`、`READY`、`EMPTY`、`FAILED`。

- 敏感课程返回 `DISABLED`。
- 未生成完成时返回处理状态，不返回空摘要伪装为成功。
- `READY` 时返回摘要和预置问答。
- 所有 AI 生成内容附带 `AI 生成内容仅供参考` 标识。

---

## 6. 认证与个人中心接口

### 6.1 接口清单

| 方法 | 路径 | 优先级 | 权限 | 说明 |
|---|---|---|---|---|
| GET | `/auth/csrf` | P0 | 公开 | 获取预登录 CSRF Token，并设置仅 HttpOnly 的绑定 Cookie |
| POST | `/auth/login` | P0 | 公开，必须带 `X-CSRF-Token` | 账号密码登录，不提供注册 |
| POST | `/auth/logout` | P0 | 已登录 | 注销当前会话 |
| GET | `/users/me` | P0 | 全部角色 | 获取当前资料、角色、权限和强制改密标记，并恢复 `csrfToken`、`sessionExpiresAt`、`homePath` |
| PATCH | `/users/me` | P0 | 全部角色 | 修改本人显示名称 |
| POST | `/users/me/password` | P0 | 全部角色 | 修改密码，首次登录强制使用 |

### 6.2 登录

#### 获取预登录 CSRF Token

`GET /auth/csrf` 响应 `data`：

```json
{
  "csrfToken": "服务端生成的预登录CSRF令牌",
  "expiresAt": "2026-11-26T08:15:00Z"
}
```

同时通过 `Set-Cookie` 设置 `elp_pre_csrf`，仅 HttpOnly，前端不读取该 Cookie。登录页每次提交前先取得 Token，并以 `X-CSRF-Token` 请求头提交；缺失或无效分别返回 `403 CSRF_TOKEN_MISSING`、`403 CSRF_TOKEN_INVALID`。

#### 账号密码登录

`POST /auth/login` 请求：

```json
{
  "username": "employee",
  "password": "用户输入的密码"
}
```

请求头：`X-CSRF-Token: {GET /auth/csrf 返回的 Token}`。

响应 `data`：

```json
{
  "user": {
    "id": "3f2a9c1e-5b7d-4e8a-9c2f-1d6b8a4e7f01",
    "username": "employee",
    "displayName": "示例员工",
    "status": "ENABLED",
    "roles": [
      {
        "code": "employee",
        "name": "员工"
      }
    ],
    "permissions": ["profile:self", "course:learn", "review:create", "quiz:take"],
    "mustChangePassword": false,
    "version": 0
  },
  "csrfToken": "服务端生成的CSRF令牌",
  "sessionExpiresAt": "2026-11-26T10:00:00Z",
  "homePath": "/employee/dashboard"
}
```

规则：

- 默认账号由初始化配置预置，不提供公开注册；`admin`、`lecturer`、`employee` 三个主账号以及 `lecturer2`、`multi_role` 两个演示账号初始化时均设置 `mustChangePassword=true`，初始密码只保存在项目初始化配置中。
- `lecturer2` 用于演示讲师访问其他讲师已发布课程；`multi_role` 同时拥有讲师和员工角色，用于 P0 演示多角色权限并集，不依赖 P1 用户管理页面。
- `user` 使用 5.1 用户模型，`roles` 为对象数组 `[{code,name}]`，`permissions` 为角色权限并集的权限代码数组。
- 登录成功由后端按角色权限并集计算 `homePath`，前端不实现角色选择器；`GET /users/me` 使用同一 `homePath` 计算口径。
- 登录成功轮换 CSRF Token 和绑定 Cookie，响应中的 `csrfToken` 为登录后新值；旧预登录 Token 失效。
- 账号或密码错误返回 `401 INVALID_CREDENTIALS`。
- 账号停用返回 `403 ACCOUNT_DISABLED`。
- 对登录接口按账号和 IP 限流。
- 登录响应不返回明文密码或密码哈希。

### 6.3 个人资料

#### 获取当前用户

`GET /users/me` 响应 `data`（位于 2.3 统一响应包络内）：

```json
{
  "id": "3f2a9c1e-5b7d-4e8a-9c2f-1d6b8a4e7f01",
  "username": "employee",
  "displayName": "示例员工",
  "status": "ENABLED",
  "roles": [
    {
      "code": "employee",
      "name": "员工"
    }
  ],
  "permissions": ["profile:self", "course:learn", "review:create", "quiz:take"],
  "mustChangePassword": false,
  "version": 0,
  "createdAt": "2026-11-01T00:00:00Z",
  "csrfToken": "服务端生成的当前会话CSRF令牌",
  "sessionExpiresAt": "2026-11-26T10:00:00Z",
  "homePath": "/employee/dashboard"
}
```

规则：

- 字段与 5.1 用户模型一致，并额外返回 `csrfToken`、`sessionExpiresAt`、`homePath`，供前端刷新后恢复内存中的令牌、角色权限、强制改密标记和落地页。
- 响应头 `Cache-Control: no-store`，反向代理不得覆盖。
- 不返回密码、密码哈希、会话 ID 或 HttpOnly Cookie 内容。
- 未登录或会话过期返回 `401 UNAUTHENTICATED`；前端清理内存状态并跳转 `/login?redirect={编码后的站内路径}`。
- `csrfToken` 是当前会话绑定的有效令牌，只保存在前端内存，不写入 URL、localStorage、sessionStorage 或日志；调用本接口不轮换会话和令牌。
- `roles` 为对象数组 `[{code,name}]`，`permissions` 为角色权限并集；`homePath` 由服务端按角色权限并集计算，与登录响应同一口径。
- `mustChangePassword=true` 时本接口仍允许调用（见 3.3），前端据此跳转 `/change-password`；账号停用或角色变更后旧会话已失效，本接口返回 `401 UNAUTHENTICATED`。
- `version` 为用户记录乐观锁版本，管理员编辑资料、分配角色以及本人 `PATCH /users/me` 修改显示名称时都必须校验（见 15.5）；冲突返回 `409 VERSION_CONFLICT` 和最新 `version`。

#### 修改显示名称

`PATCH /users/me` 请求：

```json
{
  "displayName": "新的显示名称",
  "version": 3
}
```

只允许修改显示名称。用户名、角色、账号状态、创建时间不允许自助修改。请求必须携带从 `GET /users/me` 取得的当前 `version`，冲突返回 `409 VERSION_CONFLICT` 和最新版本。成功后返回更新后的 5.1 用户模型，不返回 `csrfToken`。

### 6.4 修改密码

请求：

```json
{
  "currentPassword": "当前密码",
  "newPassword": "符合策略的新密码"
}
```

规则：

- 校验当前密码。
- 建议密码策略为 8～64 位，至少包含字母和数字，可由项目配置调整。
- 成功后清除 `mustChangePassword`，使所有旧会话（包括当前旧会话）失效；服务端重新建立当前会话并轮换 Session ID 与 CSRF，用户无需重新登录，其他设备需重新认证。
- 响应 `Cache-Control: no-store`，`data` 返回轮换后的 `csrfToken`、`sessionExpiresAt` 和 `mustChangePassword=false`；前端只把新令牌保存在内存。
- 管理员重置密码使用独立接口，不调用此接口。

响应 `data`：

```json
{
  "csrfToken": "轮换后的新 CSRF 令牌",
  "sessionExpiresAt": "2026-11-26T10:00:00Z",
  "mustChangePassword": false
}
```

---

## 7. 分类接口

### 7.1 接口清单

| 方法 | 路径 | 优先级 | 权限 | 说明 |
|---|---|---|---|---|
| GET | `/categories` | P0 | 已登录 | 获取启用分类，用于课程中心和课程编辑 |
| GET | `/admin/categories` | P0 | `category:manage` | 获取全部分类，包含停用分类 |
| POST | `/admin/categories` | P0 | `category:manage` | 新增分类 |
| PATCH | `/admin/categories/{categoryId}` | P0 | `category:manage` | 编辑、排序、启用或停用 |

### 7.2 请求与响应

新增分类：

```json
{
  "name": "职业技能",
  "sortOrder": 20,
  "enabled": true
}
```

更新分类：

```json
{
  "name": "职业技能",
  "sortOrder": 15,
  "enabled": false,
  "version": 3
}
```

规则：

- 分类名称唯一，长度 1～50。
- `sortOrder` 为非负整数。
- `PATCH` 必须携带当前 `version`（见 5.2），版本不一致返回 `409 VERSION_CONFLICT` 并返回最新 `version`；新增分类不传 `version`，服务端从 `0` 开始。
- 分类不存在时返回 `404 NOT_FOUND`；无 `category:manage` 权限返回 `403 FORBIDDEN`。
- 停用分类后从学员筛选和讲师可新增分类选项中移除。
- 已有课程保留原分类关联并可显示分类名称，但不可新选择该分类。
- 不提供删除分类接口，避免破坏课程历史关联。

---

## 8. 学员端课程与学习接口

### 8.1 接口清单

| 方法 | 路径 | 优先级 | 权限 | 说明 |
|---|---|---|---|---|
| GET | `/me/learning/dashboard` | P0 | `course:learn` | 学习工作台 |
| GET | `/me/learning/courses` | P0 | `course:learn` | 我的学习列表 |
| GET | `/courses` | P0 | `course:learn` | 已发布课程中心 |
| GET | `/courses/{courseId}` | P0 | `course:learn` | 课程详情和目录 |
| POST | `/courses/{courseId}/learning-sessions` | P0 | `course:learn` | 创建或复用有效学习会话 |
| GET | `/courses/{courseId}/videos/{videoId}/stream` | P0 | `course:learn` | 视频流，支持 Range |
| GET | `/courses/{courseId}/videos/{videoId}/progress` | P0 | `course:learn` | 读取服务端视频进度 |
| PUT | `/courses/{courseId}/videos/{videoId}/progress` | P0 | `course:learn` | 保存播放进度 |
| GET | `/courses/{courseId}/rating` | P0 | `course:learn` | 课程评分概况与本人评分 |
| PUT | `/courses/{courseId}/rating` | P0 | `review:create` | 新增本人评分，每人每门课程仅一次 |
| GET | `/courses/{courseId}/comments` | P0 | `course:learn` | 公开评论与所有登录用户回复 |
| POST | `/courses/{courseId}/comments` | P0 | `review:create` | 发布评论，不限制条数 |

### 8.2 学习工作台

`GET /me/learning/dashboard` 响应 `data`：

```json
{
  "user": {
    "displayName": "示例员工"
  },
  "summary": {
    "learningCourseCount": 2,
    "completedCourseCount": 1,
    "completedVideoCount": 7
  },
  "continueLearning": {
    "courseId": "5e8a2c7f-1b9d-4f3a-8c6e-0d4b7a9f2e05",
    "courseTitle": "示例课程",
    "cover": {
      "status": "READY",
      "url": "/api/v1/files/course-covers/cov_01JAZ8Y7V6M4F3Q2"
    },
    "videoId": "0d5f8a2c-6e1b-4739-b8d4-3a7c9e1f5b10",
    "videoTitle": "第三章 示例视频",
    "lastPositionSec": 183,
    "action": "CONTINUE"
  },
  "recentCourses": [
    {
      "courseId": "7e2a9c4f-1b8d-4e63-9a5c-3f7b2d8e1a30",
      "courseTitle": "安全生产规范",
      "cover": {
        "status": "PLACEHOLDER",
        "url": "/api/v1/files/course-covers/placeholder"
      },
      "status": "IN_PROGRESS",
      "completedVideoCount": 2,
      "totalVideoCount": 6,
      "lastLearnedAt": "2026-11-25T08:00:00Z",
      "nextVideoId": "b3f8a1d6-9c4e-4275-8b1f-6a2d9c5e7b32",
      "action": "CONTINUE"
    }
  ]
}
```

规则：

- 优先返回最近学习且存在未完成视频的课程。
- 全部完成时 `action=REVIEW`，文案由前端显示为“复习课程”。
- 无学习记录时 `continueLearning=null`，`recentCourses=[]`。
- `recentCourses` 按最近学习时间倒序返回，字段与 8.3 我的学习列表项一致：课程 ID、名称、封面、`status`、`completedVideoCount`、`totalVideoCount`、`lastLearnedAt`、`nextVideoId`、`action`。
- 不返回必修任务、截止日期或课程完成百分比。

### 8.3 我的学习

查询参数：

| 参数 | 说明 |
|---|---|
| `tab` | `learning` 或 `completed` |
| `keyword` | 课程名称搜索 |
| `categoryId` | 分类筛选 |
| `sort` | `recent`，按最近学习时间倒序 |
| `page`、`pageSize` | 分页 |

只返回已经开始学习的课程。每项包含：

- 课程 ID、名称、自动封面、讲师、分类。
- `status`。
- `completedVideoCount`、`totalVideoCount`。
- `lastLearnedAt`。
- 下一个学习视频 ID 和推荐动作。

### 8.4 课程中心

查询参数：

| 参数 | 说明 |
|---|---|
| `keyword` | 课程名称或简介搜索 |
| `categoryId` | 分类 ID |
| `sort` | `latest`、`recentlyLearned`、`rating` |
| `page`、`pageSize` | 分页 |

课程卡片：

```json
{
  "id": "5e8a2c7f-1b9d-4f3a-8c6e-0d4b7a9f2e05",
  "title": "示例课程",
  "sensitivity": "NORMAL",
  "summary": "课程简介摘要",
  "category": {
    "id": "8a3f6c1e-9d2b-4e7a-b5c8-3f0e6a1d9b06",
    "name": "技术基础"
  },
  "lecturer": {
    "id": "2f6b1c9e-8d4a-4f21-9b7c-3e5a0d8f1c22",
    "displayName": "示例讲师"
  },
  "cover": {
    "status": "READY",
    "url": "/api/v1/files/course-covers/cov_01"
  },
  "videoCount": 8,
  "totalDurationSec": 7200,
  "learnerCount": 36,
  "averageRating": 4.6,
  "ratingCount": 12,
  "quizEnabled": true,
  "learning": {
    "status": "IN_PROGRESS",
    "completedVideoCount": 3,
    "totalVideoCount": 8,
    "lastLearnedAt": "2026-11-25T08:00:00Z",
    "nextVideoId": "b4d6f8a0-2c4e-4a6f-9b8d-7e1c3a5f9b72",
    "action": "CONTINUE"
  },
  "capabilities": {
    "canLearn": true,
    "canViewDetail": true,
    "canRate": true,
    "canComment": true,
    "canReplyComments": true,
    "canTakeQuiz": true
  }
}
```

规则：

- 只返回 `PUBLISHED` 课程。
- `recentlyLearned` 排序只对有本人学习记录的课程生效；无记录课程排在后面。
- 未开始、学习中、已完成分别返回 `START`、`CONTINUE`、`REVIEW`。
- 讲师访问其他讲师课程时，响应与员工一致，不返回管理能力。

### 8.5 课程详情

`GET /courses/{courseId}` 响应 `data`：

```json
{
  "course": {
    "id": "5e8a2c7f-1b9d-4f3a-8c6e-0d4b7a9f2e05",
    "title": "示例课程",
    "sensitivity": "NORMAL",
    "summary": "完整课程简介",
    "category": {
      "id": "8a3f6c1e-9d2b-4e7a-b5c8-3f0e6a1d9b06",
      "name": "技术基础"
    },
    "lecturer": {
      "id": "2f6b1c9e-8d4a-4f21-9b7c-3e5a0d8f1c22",
      "displayName": "示例讲师"
    },
    "cover": {
      "status": "READY",
      "url": "/api/v1/files/course-covers/cov_01"
    },
    "videoCount": 8,
    "totalDurationSec": 7200,
    "learnerCount": 36,
    "averageRating": 4.6,
    "ratingCount": 12,
    "publishedAt": "2026-11-20T00:00:00Z"
  },
  "learning": {
    "status": "IN_PROGRESS",
    "completedVideoCount": 3,
    "totalVideoCount": 8,
    "nextVideoId": "b4d6f8a0-2c4e-4a6f-9b8d-7e1c3a5f9b72",
    "action": "CONTINUE"
  },
  "chapters": [
    {
      "id": "4b8e1c6a-7d3f-4925-8a0e-9f2c5b7d3e09",
      "title": "第一章",
      "sortOrder": 1,
      "videos": [
        {
          "id": "9c1e7a52-3b6d-4e8f-a012-7d4c9b2e6f30",
          "title": "第一节 示例视频",
          "durationSec": 600,
          "sortOrder": 1,
          "status": "COMPLETED",
          "lastPositionSec": 600
        }
      ]
    }
  ],
  "quiz": {
    "enabled": true,
    "title": "课程测验",
    "questionCount": 10,
    "totalScore": 100
  },
  "viewerCapabilities": {
    "canLearn": true,
    "canRate": true,
    "canComment": true,
    "canReplyComments": true,
    "canTakeQuiz": true,
    "canManageCourse": false
  }
}
```

规则：

- 只返回启用章节和启用视频。
- 非公开课程对普通学员返回 `404 COURSE_NOT_FOUND`；无 `course:learn` 权限返回 `403 FORBIDDEN`。
- 目录中的视频状态来自服务端进度。
- 测验未开启时 `quiz=null`，前端不展示入口。
- 课程创建、编辑、详情、审核及列表响应均包含 `sensitivity=NORMAL|SENSITIVE`；敏感课程可正常学习，但学习辅助和 AI 问答为 `DISABLED`。
- 讲师查看本人已发布课程时可返回 `canManageCourse=true`，但管理操作仍走管理接口。

### 8.6 创建学习会话

请求：

```json
{
  "videoId": "a2d4f6b8-1c3e-4a5d-8b7f-6e9c0d2a4b61",
  "sessionKey": "浏览器sessionStorage中的UUID"
}
```

`videoId` 可省略。省略时服务端按以下顺序选择：

1. 最近学习且未完成的视频。
2. 第一个未开始的有效视频。
3. 全部完成时返回第一个有效视频，动作设为复习。

响应 `data`：

```json
{
  "sessionId": "6e8f0a2c-4d6b-4f8a-9c1e-3b5d7f2a9c83",
  "sessionKey": "浏览器UUID",
  "nextSequence": 13,
  "expiresAt": "2026-11-26T09:00:00Z",
  "currentVideo": {
    "id": "a2d4f6b8-1c3e-4a5d-8b7f-6e9c0d2a4b61",
    "chapterId": "5d9f2a7c-4e1b-4c6d-9a3f-8b2e7d1c6a40",
    "title": "第二章 示例视频",
    "durationSec": 900
  },
  "learning": {
    "status": "IN_PROGRESS",
    "completedVideoCount": 3,
    "totalVideoCount": 8
  },
  "playback": {
    "completed": false,
    "startMode": "RESUME",
    "recommendedStartSec": 183,
    "resumePositionSec": 183
  }
}
```

已完成视频的响应：

```json
{
  "nextSequence": 736,
  "playback": {
    "completed": true,
    "startMode": "FROM_START",
    "recommendedStartSec": 0,
    "resumePositionSec": 735
  }
}
```

规则：

- 已完成视频默认 `recommendedStartSec=0`。
- 前端提供“继续上次位置”按钮时，直接使用 `resumePositionSec` 跳转，不改变完成状态。
- 同一用户、同一课程、同一 `sessionKey` 在会话有效期内复用会话，避免刷新重复统计学习次数；有效期采用滑动空闲超时，由环境变量 `LEARNING_SESSION_TTL_SECONDS` 配置，默认 `1800` 秒（30 分钟），服务端按 `expires_at = last_activity_at + TTL` 计算并在有效活动后延长。
- 超过 `LEARNING_SESSION_TTL_SECONDS` 未活动后创建新会话，并使旧会话失效；过期判定只使用服务端时间。
- 同一用户同一课程使用新的 `sessionKey` 创建会话时，旧会话立即失效，防止跨会话旧请求覆盖进度。
- `sequence` 是“同一用户/课程/视频的全局单调序号”，不属于单个学习会话；以 `video_progress.last_sequence` 为唯一长期事实，跨会话继续递增。
- 创建或恢复会话时，对当前视频返回 `nextSequence=last_sequence+1`；新会话从该值开始，绝不从 1 重放。切换视频时使用目标视频自己的 `nextSequence`。
- 切换章节或视频不创建新的学习会话。
- 本人课程预览不调用此接口，不计入学习次数和个人进度。

### 8.7 视频流

```text
GET /courses/{courseId}/videos/{videoId}/stream
```

请求头：

```text
Range: bytes=0-1048575
If-Range: "{上次响应的ETag}"
```

- `Range` 可选，缺失时返回完整资源；支持单段 `bytes=start-end`、`bytes=start-`、`bytes=-suffix`，不支持多段 Range。
- `If-Range` 可选，携带上次响应的 `ETag`；校验不一致时忽略 `Range` 并返回 `200` 完整资源，避免拼接不同版本的字节。

响应头（`206` 示例）：

```text
HTTP/1.1 206 Partial Content
Accept-Ranges: bytes
Content-Range: bytes 0-1048575/104857600
Content-Length: 1048576
Content-Type: video/mp4
ETag: "video-4b8e1c6a-7d3f-4925-8a0e-9f2c5b7d3e09-v1"
Cache-Control: private, no-cache
```

响应规则：

- 支持 `Accept-Ranges: bytes`。
- 完整资源返回 `200`，`Content-Length` 为对象总长度。
- 范围请求返回 `206`，并返回 `Content-Range: bytes {start}-{end}/{总长度}` 和本次实际返回字节数 `Content-Length`。
- 范围格式非法或起始位置超过资源长度时返回 `416 RANGE_NOT_SATISFIABLE`，并设置 `Content-Range: bytes */{总长度}`，不返回视频字节。
- `Content-Type` 固定为服务端校验后的 `video/mp4`，不采用客户端声明值；`ETag` 由视频 ID 与内容版本派生，重新上传生成新视频记录后 `ETag` 变化。
- 缓存统一 `Cache-Control: private, no-cache`，不得使用 `public` 或长期 `max-age`，反向代理不得覆盖。
- 响应体为二进制视频字节，不使用 2.3 的 JSON 包络；鉴权和 Range 错误仍返回统一 JSON 错误结构。

鉴权与失败行为：

- 后端先校验会话、课程发布状态、视频归属和启用状态，再通过 `MINIO_INTERNAL_ENDPOINT` 读取私有对象存储资源；鉴权失败不得返回任何视频字节，不得先返回 `200/206` 再中断。
- 课程对当前用户不可见（非公开课程，或他人草稿、待审核、驳回、下架课程）返回 `404 COURSE_NOT_FOUND`；课程可见但视频不属于该课程、已停用或非 `READY` 时返回 `404 NOT_FOUND`。
- 无 `course:learn` 权限返回 `403 FORBIDDEN`；未登录或会话过期返回 `401 UNAUTHENTICATED`；未完成强制改密返回 `403 FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED`。
- 浏览器不直接获得永久公开视频 URL，也不使用 `minio:9000` 等容器内部地址。
- Nginx 保留 `Range`、`If-Range` 请求头并关闭视频响应缓冲，确保 `206`、`Content-Range`、`Accept-Ranges` 和 `Content-Length` 正确。
- 不在 URL 中传递登录令牌。
- 视频元数据由前端播放器加载完成后，再调用进度查询接口。
- 学员通过本接口播放计入学习次数和个人进度；预览、审核和讲师本人课程预览使用 9.6 的 `preview-stream`，不计入学习次数、个人进度和统计。

### 8.8 查询视频进度

`GET /courses/{courseId}/videos/{videoId}/progress` 响应：

```json
{
  "videoId": "a2d4f6b8-1c3e-4a5d-8b7f-6e9c0d2a4b61",
  "status": "IN_PROGRESS",
  "positionSec": 183,
  "durationSec": 900,
  "validWatchedSec": 210,
  "completed": false,
  "lastSequence": 12,
  "nextSequence": 13,
  "progressVersion": 12,
  "updatedAt": "2026-11-26T08:30:20Z"
}
```

无记录时：

```json
{
  "videoId": "a2d4f6b8-1c3e-4a5d-8b7f-6e9c0d2a4b61",
  "status": "NOT_STARTED",
  "positionSec": 0,
  "durationSec": 900,
  "validWatchedSec": 0,
  "completed": false,
  "lastSequence": 0,
  "nextSequence": 1,
  "progressVersion": 0,
  "updatedAt": null
}
```

### 8.9 保存视频进度

请求：

```json
{
  "sessionId": "6e8f0a2c-4d6b-4f8a-9c1e-3b5d7f2a9c83",
  "eventId": "9c0d1e2f-3a4b-4c5d-9e6f-7a8b9c0d1e2f",
  "sequence": 13,
  "positionSec": 198.4,
  "watchedDeltaSec": 15.2,
  "clientOccurredAt": "2026-11-26T08:30:20Z"
}
```

响应：

```json
{
  "videoId": "a2d4f6b8-1c3e-4a5d-8b7f-6e9c0d2a4b61",
  "status": "IN_PROGRESS",
  "positionSec": 198.4,
  "durationSec": 900,
  "validWatchedSec": 225.2,
  "completed": false,
  "lastSequence": 13,
  "nextSequence": 14,
  "processingResult": "APPLIED",
  "progressVersion": 13,
  "updatedAt": "2026-11-26T08:30:21Z"
}
```

进度规则：

1. 正常播放时建议每 15～30 秒保存一次；暂停、拖动、切换视频前立即保存。
2. `eventId` 全局唯一。服务端先查询首次处理记录：重复 `eventId` 不插入重复行、不重复累计，直接返回首次 `processingResult` 和当时响应；因此旧事件重试仍可取得首次结果。
3. `sequence` 是同一用户/课程/视频的全局单调序号。仅 `sequence=nextSequence` 的新事件可应用；较小或已处理序号记为 `STALE`，不更新进度并返回当前 `nextSequence`；大于 `nextSequence` 返回 `409 SEQUENCE_CONFLICT` 且不落行，前端先查询进度再重放。
4. `progress_events.processing_result` 仅允许 `APPLIED` 或 `STALE`。`STALE` 事件每个 `eventId` 只保存一次；重复请求返回首次结果。
5. 同一用户同一课程只允许一个活动学习会话；创建新会话后旧会话失效，旧会话的新事件返回 `409 SESSION_SUPERSEDED`，不得覆盖长期进度。跨会话序号不重置，新会话从服务端 `nextSequence` 开始。P0 不支持同一账号多设备同时播放：第二台设备创建会话时替代第一台，不采用“多设备最后事件覆盖”策略。
6. `durationSec` 以服务端视频元数据为准，客户端不得修改视频真实时长。
7. 有效观看只计算连续正向播放。服务端以相邻已接受事件的服务端接收时间、播放位置和客户端申报增量交叉校验，单次有效增量取 `min(watchedDeltaSec, max(positionSec-上一个有效位置,0), 允许倍速上限×服务端经过秒数)`；拖动、跳转、暂停及超出允许倍速的部分不计。重复观看按新的播放周期继续累计，`validWatchedSec` 可超过 `durationSec`。
8. 所有学习时间以服务端 `received_at`/`updated_at` 为准，`clientOccurredAt` 只用于审计展示，不参与排序、会话过期或单调时间判断；课程和视频最近学习时间只增不减。
9. 进度记录包含单调递增的 `progressVersion`（映射数据库 `video_progress.version`），每次接受 `APPLIED` 新事件后加 1，`STALE` 或重复事件不递增；查询和保存响应均返回该版本，仅用于前端识别响应新旧，不是客户端提交的并发锁。
10. 完成状态只能由后端计算，前端不上报 `completed`；完成公式为 `min(validWatchedSec, durationSec) / durationSec >= completionThresholdRatio`。
11. 已完成视频保持完成状态，再次播放或恢复位置不会清除。
12. 进度保存失败不返回播放器错误；前端显示同步失败并保留待同步事件。`syncStatus` 仅由前端根据请求和离线状态维护，API 不返回或持久化该字段。
13. 离线事件恢复网络后按 `nextSequence` 顺序重放；退出登录或切换账号时前端清空旧账号待同步数据。
14. 不同用户、课程、视频的进度记录严格隔离。
15. 学习进度事件是唯一允许自动重放的写请求：断网、`SEQUENCE_CONFLICT` 或 CSRF 失效后，前端刷新 Token/查询 `nextSequence`，再按原 `eventId` 顺序重放；登录、资料、课程、评分、评论、审核等用户主动业务写请求不自动重放，必须由用户重新提交。

完成判定公式固定为 `min(validWatchedSec, durationSec) / durationSec >= completionThresholdRatio`。`completionThresholdRatio` 由环境变量 `LEARNING_COMPLETION_THRESHOLD_RATIO` 配置，默认 `0.90`，即有效观看达到视频总时长的 90% 视为完成；学习会话有效期由 `LEARNING_SESSION_TTL_SECONDS` 配置，默认 `1800` 秒（30 分钟）。启动时校验 `0 < completionThresholdRatio <= 1` 且会话 TTL 为正整数，非法配置拒绝启动。调整配置只改变阈值和会话时长，接口结构不变，且任何学习响应都不得输出 `progressPercent`、`completionRate` 或课程完成百分比字段。

### 8.10 独立评分

`GET /courses/{courseId}/rating` 返回评分概况和本人评分；`PUT /courses/{courseId}/rating` 新增本人评分，每人每门课程仅可提交一次。

```json
{
  "summary": {
    "averageRating": 9.2,
    "ratingCount": 12,
    "ratingDistribution": {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0, "6": 0, "7": 1, "8": 2, "9": 3, "10": 6}
  },
  "myRating": 10
}
```

评分请求：`{"rating": 10}`。规则：

- 评分范围 1～10，一人一课一条评分，提交后不可修改；重复提交返回 `409 RATING_ALREADY_EXISTS`。
- 评分不包含评价正文，也不受评论隐藏/恢复影响。
- 无 `course:learn` 权限返回 403；课程非公开返回 404。

### 8.11 无限评论与多层角色回复

`GET /courses/{courseId}/comments` 支持 `page`、`pageSize`；`POST /courses/{courseId}/comments` 发布评论。

```json
{
  "items": [
    {
      "id": "b3e7c9a1-5d2f-4c8b-9e6a-1f4d7c2b8e50",
      "user": {"id": "7c3e9a10-2b5d-4c8f-a6e1-9d4b7f2c8e03", "displayName": "示例学员"},
      "content": "课程内容清晰，受益匪浅。",
      "replies": [
        {
          "id": "c4f8d0b2-6e3f-4d9a-8f2c-1a7b6d5e4c93",
          "user": {"id": "8d4faf21-3c6e-4b8a-9f3d-2e8c7a6b5d94", "displayName": "示例讲师"},
          "content": "感谢您的反馈。",
          "createdAt": "2026-11-25T08:00:00Z"
        }
      ],
      "createdAt": "2026-11-24T08:00:00Z",
      "moderationStatus": "VISIBLE"
    }
  ],
  "total": 12,
  "page": 1,
  "pageSize": 20,
  "totalPages": 1
}
```

评论请求：`{"content": "课程内容清晰，受益匪浅。"}`。规则：

- 同一用户可对同一课程发布多条评论，不限制评论条数；内容长度 1～500。
- 所有具备课程访问权和评论权限的登录用户都可对每条根评论发布多条回复，不限制回复条数；回复内容长度 1～1000。
- 回复仅一层，数据库触发器校验父子课程一致且父评论为根评论。
- 评论和回复按纯文本处理，前端展示时防止 XSS。
- 隐藏根评论不进入公开列表，其回复也不在公开列表展示；作者本人仍可见自己的隐藏评论。
- 评论隐藏/恢复不影响评分聚合。

---

## 9. 讲师与管理员课程管理接口

### 9.1 接口清单

| 方法 | 路径 | 优先级 | 权限 | 说明 |
|---|---|---|---|---|
| GET | `/management/dashboard` | P0 | 讲师 | 教学工作台 |
| GET | `/management/courses` | P0 | `course:manage:own` 或 `course:manage:all` | 我的课程或全部课程 |
| POST | `/management/courses` | P0 | `course:create` | 创建课程草稿 |
| GET | `/management/courses/{courseId}` | P0 | 归属校验 | 课程编辑详情 |
| PATCH | `/management/courses/{courseId}` | P0 | 归属校验 | 修改课程基本信息 |
| DELETE | `/management/courses/{courseId}` | P0 | 归属校验 | 删除无业务依赖的空草稿课程 |
| POST | `/management/courses/{courseId}/submit` | P0 | 归属校验 | 提交审核 |
| GET | `/management/courses/{courseId}/preview` | P0 | 归属校验 | 课程预览 |
| GET | `/management/courses/{courseId}/videos/{videoId}/preview-stream` | P0 | 归属校验 | 非公开课程视频预览 |
| POST | `/management/courses/{courseId}/chapters` | P0 | 归属校验 | 新增章节 |
| PATCH | `/management/courses/{courseId}/chapters/{chapterId}` | P0 | 归属校验 | 编辑、排序、启停章节 |
| DELETE | `/management/courses/{courseId}/chapters/{chapterId}` | P0 | 归属校验 | 删除章节 |
| POST | `/management/courses/{courseId}/videos/uploads` | P0 | 归属校验 | 初始化视频上传 |
| POST | `/management/courses/{courseId}/videos/{videoId}/upload-complete` | P0 | 归属校验 | 确认上传完成并异步处理 |
| GET | `/management/courses/{courseId}/videos/{videoId}` | P0 | 归属校验 | 查询视频处理状态 |
| PATCH | `/management/courses/{courseId}/videos/{videoId}` | P0 | 归属校验 | 编辑视频标题、排序、启用状态 |
| DELETE | `/management/courses/{courseId}/videos/{videoId}` | P0 | 归属校验 | 删除视频 |
| POST | `/management/courses/{courseId}/cover/refresh` | P0 | 归属校验 | 重新提取自动封面 |

### 9.2 教学工作台

`GET /management/dashboard` 响应 `data`：

```json
{
  "summary": {
    "courseCount": 8,
    "draftCount": 2,
    "pendingReviewCount": 1,
    "publishedCount": 3,
    "rejectedCount": 1,
    "pendingReplyCount": 4
  },
  "recentCourses": [
    {
      "courseId": "5e8a2c7f-1b9d-4f3a-8c6e-0d4b7a9f2e05",
      "courseTitle": "示例课程",
      "status": "PUBLISHED",
      "cover": {
        "status": "READY",
        "url": "/api/v1/files/course-covers/cov_01JAZ8Y7V6M4F3Q2"
      },
      "validVideoCount": 8,
      "completedVideoRecordCount": 168,
      "submittedAt": "2026-11-20T08:00:00Z",
      "rejectionReason": null
    }
  ]
}
```

只统计当前讲师本人课程。管理员使用 `/admin/dashboard`。`recentCourses` 按最近提交或更新时间倒序返回本人课程，字段与 9.3 管理列表项一致；`completedVideoRecordCount` 与 `validVideoCount` 是数量，不是课程完成百分比。

### 9.3 我的课程与全部课程

查询参数：

| 参数 | 说明 |
|---|---|
| `keyword` | 课程名称 |
| `categoryId` | 分类 |
| `status` | 课程状态 |
| `submittedFrom`、`submittedTo` | 提交时间范围 |
| `page`、`pageSize` | 分页 |

权限：

- 讲师传入的 `lecturerId` 即使存在也会被忽略，服务端强制使用当前用户 ID。
- 管理员可查询全部课程和全部讲师。
- 列表项返回自动封面、分类、状态、视频数量、学习人数、已完成视频记录数、提交时间、审核时间、驳回原因和可用操作。

管理列表使用独立字段表示聚合完成记录和课程视频数量，避免与学员端同名字段混淆：

- `completedVideoRecordCount`：该课程产生的已完成学员视频记录总数。
- `validVideoCount`：当前课程的有效视频总数。

页面可标签为“已完成视频记录数 / 课程视频数”，二者不是课程完成百分比。

### 9.4 创建与编辑课程

```text
POST /management/courses
Idempotency-Key: 必填
```

创建请求：

```json
{
  "title": "示例课程",
  "categoryId": "8a3f6c1e-9d2b-4e7a-b5c8-3f0e6a1d9b06",
  "summary": "课程简介",
  "sensitivity": "NORMAL"
}
```

`sensitivity` 仅允许 `NORMAL` 或 `SENSITIVE`，省略时默认 `NORMAL`。

管理员创建时可额外传入 `lecturerId`，且目标用户必须拥有讲师角色。讲师创建时 `lecturerId` 必须由服务端设置为当前用户，忽略客户端传入值。

更新请求：

```json
{
  "title": "示例课程",
  "categoryId": "8a3f6c1e-9d2b-4e7a-b5c8-3f0e6a1d9b06",
  "summary": "更新后的课程简介",
  "sensitivity": "NORMAL",
  "version": 1
}
```

课程编辑详情 `data`：

```json
{
  "id": "5e8a2c7f-1b9d-4f3a-8c6e-0d4b7a9f2e05",
  "title": "示例课程",
  "categoryId": "8a3f6c1e-9d2b-4e7a-b5c8-3f0e6a1d9b06",
  "summary": "课程简介",
  "sensitivity": "NORMAL",
  "lecturer": {
    "id": "2f6b1c9e-8d4a-4f21-9b7c-3e5a0d8f1c22",
    "displayName": "示例讲师"
  },
  "status": "DRAFT",
  "version": 3,
  "rejectionReason": null,
  "cover": {
    "status": "PLACEHOLDER",
    "url": "/api/v1/files/course-covers/placeholder"
  },
  "chapters": [
    {
      "id": "2c7e5a9f-4b1d-48e6-9a3c-7f2e8b5d1a07",
      "title": "第一章",
      "sortOrder": 1,
      "enabled": true,
      "version": 1
    }
  ],
  "videos": [
    {
      "id": "4b8e1c6a-7d3f-4925-8a0e-9f2c5b7d3e09",
      "chapterId": "2c7e5a9f-4b1d-48e6-9a3c-7f2e8b5d1a07",
      "title": "第一节 示例视频",
      "fileName": "lesson-01.mp4",
      "sizeBytes": 104857600,
      "durationSec": null,
      "width": null,
      "height": null,
      "status": "PROCESSING",
      "enabled": true,
      "sortOrder": 1,
      "version": 1,
      "failureReason": null
    }
  ],
  "learningAssist": {
    "status": "PENDING"
  },
  "quiz": null,
  "capabilities": {
    "canEdit": true,
    "canSubmit": false,
    "canPreview": true,
    "canViewStats": false,
    "canManageQuiz": true
  },
  "submittedAt": null,
  "reviewedAt": null
}
```

校验：

- 课程名称长度 1～100。
- 课程简介长度 1～5000。
- `sensitivity` 仅允许 `NORMAL`、`SENSITIVE`；创建、编辑、详情、预览和审核响应均返回该字段。
- 分类必须存在且启用；编辑已有课程时允许保留当前已停用分类。
- 课程改为 `SENSITIVE` 时，服务端在同一事务中取消未完成的学习辅助/AI 生成任务，删除 `learning_assist_contents` 与 `ai_question_logs` 行并按隐私策略清理派生内容；API 根据课程敏感级别派生返回 `DISABLED`，不为敏感课程创建或保留学习辅助行。数据库拒绝敏感课程的生成内容、AI 日志和 AI 媒体任务写入。改回 `NORMAL` 后按当前内容版本重新生成。
- 只有 `DRAFT`、`REJECTED` 允许讲师编辑。
- 管理员可编辑 `DRAFT`、`REJECTED`、`OFFLINE`。
- `PENDING_REVIEW`、`PUBLISHED` 内容锁定；Worker 异步回写的封面派生字段 `cover_status/cover_object_key/source_video_id` 豁免该锁，不递增课程 `version`（见 5.6）。
- 章节/视频的新增、删除、排序和启停会由数据库触发器递增父课程 `version`；子资源操作成功后，前端必须重新读取课程详情或使用接口返回的最新 `version`，后续课程基本信息 `PATCH` 不得继续使用旧版本。
- `NORMAL` 课程的标题、简介、分类、讲师或敏感性等作者内容变化后，服务端按新 `version` 立即使旧学习辅助失效并重新调度；未变化的视频 ASR 结果可按视频版本复用，学习辅助不得停留在旧版本的 `PENDING`。
- 管理员编辑 `OFFLINE` 课程时写入 `action=EDIT` 的不可变审核记录（`from_status=to_status=OFFLINE`）；讲师编辑 `DRAFT/REJECTED` 不产生审核记录，只写操作日志。
- 详情中的 `chapters`、`videos` 字段与 9.7、9.8 的模型一致；`UPLOADING/PROCESSING` 视频的 `durationSec`、`width`、`height` 为 `null`，`READY` 后冻结只读。

#### 9.4.1 删除空草稿课程

```text
DELETE /management/courses/{courseId}
```

仅 `DRAFT` 课程可删除，且必须没有任何章节、视频、媒体任务、审核记录、学习会话、学习记录、视频进度、评分、评论或测验。讲师只能删除本人空草稿，管理员可删除任意空草稿；越权访问返回 `404 COURSE_NOT_FOUND`。非草稿返回 `409 INVALID_STATE_TRANSITION`，存在业务依赖返回 `409 COURSE_NOT_EMPTY`。删除前写入不可变 `COURSE_DELETE` 操作日志，成功后返回 `{ "courseId": "…", "deleted": true }`。已提交、已发布、已驳回或已下架课程不提供物理删除，以保留审核和学习历史。

### 9.5 提交审核

```text
POST /management/courses/{courseId}/submit
Idempotency-Key: 必填
```

请求：

```json
{
  "version": 8
}
```

提交前服务端校验：

1. 课程名称、分类、简介完整。
2. 至少一个启用章节；空课程不允许提交。
3. 每个启用章节至少一个启用且 `READY` 的视频。
4. 不存在 `UPLOADING`、`PROCESSING`、`FAILED` 的启用视频。
5. 视频时长、分辨率等必要元数据完整。
6. 自动封面为 `READY` 或 `PLACEHOLDER`。
7. 课程内容可正常预览。

提交与审核通过必须在同一事务内按当前版本重新校验全部条件，避免校验后内容变化；任一项不满足均返回 `422 COURSE_NOT_READY`，并在 `errors` 中返回具体章节或视频问题。前端预校验只用于提示，不能替代服务端校验。

规则：

- 讲师可提交 `DRAFT`、`REJECTED` 状态的本人课程；管理员还可提交 `OFFLINE` 课程，用于下架修改后的重新审核。
- 提交成功后状态变为 `PENDING_REVIEW`，内容锁定。
- 测验是否开启、题目是否完整不参与课程审核校验。
- AI 学习辅助处理中或失败不阻断核心课程审核。

### 9.6 课程预览

`GET /management/courses/{courseId}/preview` 返回：

- 课程基本信息、自动封面、简介、状态。
- 启用章节和视频目录。
- 视频处理状态。
- 学习辅助处理状态。
- 当前操作者的可见范围和管理能力。
- 审核记录和驳回原因。

讲师只能预览本人课程；管理员可预览全部课程。预览不创建学习会话、不写入个人学习进度、不计入学习统计。

#### 预览视频流

```text
GET /management/courses/{courseId}/videos/{videoId}/preview-stream
```

请求头与响应头与 8.7 学员视频流一致：可选 `Range`、`If-Range`；响应 `200`（完整资源）、`206`（范围请求）、`416 RANGE_NOT_SATISFIABLE`，返回 `Accept-Ranges: bytes`、`Content-Range`、`Content-Length`、`Content-Type: video/mp4`、`ETag` 和 `Cache-Control: private, no-cache`；`416` 时设置 `Content-Range: bytes */{总长度}` 且不返回视频字节。响应体为二进制字节，不使用 JSON 包络。

鉴权与计数规则：

- 仅讲师本人课程或管理员可调用；服务端校验课程归属、视频归属、启用状态和处理状态，允许预览 `DRAFT`、`REJECTED`、`OFFLINE` 等非公开课程。
- 鉴权失败不得返回任何视频字节：课程不存在或当前用户无权查看该课程返回 `404 COURSE_NOT_FOUND`；课程可见但视频不属于该课程、已停用或非 `READY` 返回 `404 NOT_FOUND`；无管理模块权限返回 `403 FORBIDDEN`；未登录或会话过期返回 `401 UNAUTHENTICATED`。
- 讲师访问其他讲师课程时按普通学员处理，只能使用 8.7 的已发布课程视频流，不能调用本接口。
- 预览、审核和讲师本人课程预览不创建学习会话、不写入视频进度、不计入学习次数、个人进度和任何统计口径。
- 对象读取使用 `MINIO_INTERNAL_ENDPOINT`，浏览器不接触私有对象键，不在 URL 中传递登录令牌；Nginx 保留 `Range`、`If-Range` 并关闭响应缓冲。

### 9.7 章节管理

新增章节：

```json
{
  "title": "第一章",
  "sortOrder": 1,
  "enabled": true
}
```

更新章节：

```json
{
  "title": "第一章 基础内容",
  "sortOrder": 2,
  "enabled": true,
  "version": 1
}
```

规则：

- 章节标题长度 1～100。
- 同一课程内排序值唯一。
- 删除章节前必须确认；删除章节对其下每个视频执行 9.9 的清理流程（取消/删除 `media_jobs`、删除资源行、释放配额并记录对象清理日志），不只删除数据库行。
- 只有可编辑状态的课程允许新增、修改、删除章节。
- 一旦课程存在学习记录，课程结构冻结：禁止新增/删除章节、新增/删除视频以及修改章节或视频的 `enabled`；标题和排序仍可调整。这里的“学习记录”包括任一 `learning_sessions`、`course_learning_records` 或 `video_progress` 行（`progress_events` 必然关联会话）。违反时返回 `409 COURSE_HAS_LEARNING_HISTORY`，需要修订课程结构时必须新建课程。
- 删除或重新排序章节后，后端重新计算首个有效视频并触发封面更新。
- 新增章节、修改章节标题、排序或启停后，后端按最新课程版本重新调度封面与学习辅助；章节标题变化也会使预置问答来源标题重新生成。

章节写操作响应 `data` 统一为 `{"chapter": ChapterData, "courseVersion": 最新父课程版本}`；删除章节返回 `{"courseVersion": 最新父课程版本}`。前端在继续编辑课程基本信息前必须使用该版本或重新读取课程详情。

### 9.8 视频上传

#### 初始化上传

```text
POST /management/courses/{courseId}/videos/uploads
Idempotency-Key: 必填
```

请求：

```json
{
  "chapterId": "4b8e1c6a-7d3f-4925-8a0e-9f2c5b7d3e09",
  "title": "第一节 示例视频",
  "fileName": "lesson-01.mp4",
  "sizeBytes": 104857600,
  "contentType": "video/mp4"
}
```

响应 `data`：

```json
{
  "videoId": "4b8e1c6a-7d3f-4925-8a0e-9f2c5b7d3e09",
  "uploadId": "6d3a8c1f-7e9b-4254-b8d6-9f2c5a7e1b27",
  "status": "UPLOADING",
  "uploadUrl": "对象存储服务签名的临时POST地址",
  "uploadMethod": "POST",
  "fileField": "file",
  "expiresAt": "2026-11-26T08:15:00Z",
  "formFields": {
    "key": "raw/9b4e7f01-3a6c-4d2e-8f5b-7c1d9a3e6f03/4b8e1c6a-7d3f-4925-8a0e-9f2c5b7d3e09/lesson-01.mp4",
    "Content-Type": "video/mp4",
    "policy": "对象存储POST策略",
    "x-amz-algorithm": "AWS4-HMAC-SHA256",
    "x-amz-credential": "签名凭据",
    "x-amz-date": "20261126T080000Z",
    "x-amz-signature": "POST签名"
  },
  "minSizeBytes": 1,
  "maxSizeBytes": 2147483648,
  "quotaBytes": 21474836480,
  "usedBytes": 3221225472
}
```

规则：

- 首版支持 MP4，不提供转码、直播、HLS、DRM。
- 初始化接口只返回 `uploadMethod=POST`、`uploadUrl` 和 `formFields`，不再返回 PUT 地址或 `requiredHeaders`。前端使用 `FormData` 原样提交全部 `formFields`，最后追加 `fileField` 指定的文件字段。
- `formFields` 的键名是 S3/MinIO presigned POST 协议字段，签名字段固定为 `x-amz-signature`，不是 `signature`；前端不得改写、重命名、增删字段或调整大小写，否则 MinIO 会拒绝直传。
- POST 策略强制 `content-length-range` 大小范围、对象键和 `Content-Type`；响应返回 `minSizeBytes`、`maxSizeBytes`。小于最小值返回 `413 UPLOAD_TOO_SMALL`，超过最大值返回 `413 UPLOAD_TOO_LARGE`，类型不符返回 `415 UNSUPPORTED_MEDIA_TYPE`。
- 首版为单次 POST 上传，不支持分片、断点续传或并行分片；失败后释放旧预占，使用新的 `Idempotency-Key` 重新初始化并重传。相同幂等键仅返回首次上传契约。
- 对象存储对象键由服务端生成，不使用客户端原始路径，禁止路径穿越。前缀固定为三类，与 `preparation/deploy/minio/init.sh` 中应用用户策略允许的前缀一致：原始视频 `raw/`、派生音频/转写/摘要 `derived/`、封面 `covers/`；`videos/` 等其它前缀会被 MinIO 策略拒绝写入。
- 原始视频对象键形如 `raw/{讲师UUID}/{视频UUID}/{文件名}`，实体段使用 UUID；派生对象与封面对象同样由服务端生成，分别落在 `derived/` 和 `covers/` 前缀下，浏览器不得自行拼接或改写对象键。
- 上传地址为短期、单对象、限定大小和类型的签名 POST 地址，不是平台登录令牌。
- 签名必须基于浏览器可访问的 `MINIO_PUBLIC_ENDPOINT` 生成；不得返回 `minio:9000` 等 Compose 内部地址，也不得签名后替换主机。
- MinIO Bucket 保持私有并配置 CORS，允许平台前端来源、`POST/OPTIONS`、`Content-Type` 和签名策略所需请求头；浏览器不携带平台 Cookie，不保存 MinIO 长期密钥。
- 每个用户增加总存储配额，按该用户全部保留的原始视频对象及 `UPLOADING` 预占容量汇总；初始化时在事务内原子预占，失败重传或清理时释放。超过配额返回 `413 STORAGE_QUOTA_EXCEEDED`，派生媒体不计入用户原始视频配额。
- 初始化响应返回 `quotaBytes`（用户总存储配额，字节）和 `usedBytes`（当前占用，字节，含 `UPLOADING` 状态的预占），供上传区展示总配额与当前占用。二者与上一条的原子预占/释放同源：本次预占成功后 `usedBytes` 已包含本次 `sizeBytes`，失败重传释放或 24 小时超时清理后数值回落；配额不足时返回 `413 STORAGE_QUOTA_EXCEEDED`，不创建视频记录也不预占。
- 不提供独立配额查询接口；前端使用初始化响应中的配额字段，重新初始化后以最新响应为准。
- 上传进度由浏览器 `FormData` 上传进度提供，不由后端 JSON 接口模拟。Worker 每 24 小时清理超时 `UPLOADING`：取消任务、删除不完整对象，将视频 `status` 置为 `FAILED`、`failure_reason` 置为 `UPLOAD_EXPIRED`，并释放配额。

#### 确认上传完成

```text
POST /management/courses/{courseId}/videos/{videoId}/upload-complete
```

```json
{
  "uploadId": "6d3a8c1f-7e9b-4254-b8d6-9f2c5a7e1b27"
}
```

服务端：

1. 校验对象存在、真实类型、大小和对象键（必须与初始化签发的 `raw/` 对象键一致），不只信任客户端声明。对象缺失或对象键不匹配返回 `404 NOT_FOUND`，真实类型不是 `video/mp4` 返回 `415 UNSUPPORTED_MEDIA_TYPE`，大小超出策略范围返回 `413 UPLOAD_TOO_SMALL` 或 `413 UPLOAD_TOO_LARGE`，文件损坏或无法解析为有效视频返回 `422 VIDEO_METADATA_INVALID`。
2. 将视频状态设为 `PROCESSING`，创建元数据任务并写入 `media_jobs`；任务以 `(type, resource_id, content_version)` 的原子唯一键去重。
3. 独立 Worker 领取任务，异步提取时长、分辨率、编码等元数据。
4. 处理成功设为 `READY`，失败设为 `FAILED`；API 不执行 FFmpeg、ASR、封面提取或摘要生成等同步媒体处理。
5. 视频 `READY` 后，普通课程创建课程学习辅助任务；敏感课程只允许元数据和封面任务，学习辅助及 AI 生成任务由服务端和数据库拒绝。如果该视频同时成为首个有效视频，再创建自动封面任务。
6. 学习辅助任务失败只更新课程学习辅助状态，不改变视频 `READY`，不阻断审核、播放和进度保存。

重复调用本接口不要求 `Idempotency-Key`：服务端按 `uploadId`、视频当前状态和 `media_jobs` 唯一键保证幂等；已进入 `PROCESSING/READY/FAILED` 时返回当前处理状态，不重复创建任务、不重复扣减配额、不重复累计统计。

接口返回 `202 Accepted`，前端轮询 `GET /management/courses/{courseId}/videos/{videoId}`。

视频处理状态响应：

```json
{
  "id": "9c1e7a52-3b6d-4e8f-a012-7d4c9b2e6f30",
  "chapterId": "4b8e1c6a-7d3f-4925-8a0e-9f2c5b7d3e09",
  "title": "第一节 示例视频",
  "fileName": "lesson-01.mp4",
  "sizeBytes": 104857600,
  "durationSec": 600,
  "width": 1920,
  "height": 1080,
  "status": "READY",
  "enabled": true,
  "sortOrder": 1,
  "version": 1,
  "failureReason": null
}
```

### 9.9 视频编辑与删除

更新请求：

```json
{
  "title": "更新后的视频标题",
  "sortOrder": 2,
  "enabled": true,
  "version": 1
}
```

规则：

- 视频标题长度 1～100。
- 同一章节内排序值唯一。
- 更新必须携带当前 `version`，版本不一致返回 `409 VERSION_CONFLICT`。
- 编辑接口只接受标题、排序和启用状态；时长、宽高等元数据只读，由 Worker 提取，`UPLOADING/PROCESSING` 期间为 `null`，`READY` 后冻结，不提供覆盖式修正（见 5.4）。请求携带元数据字段时返回 `400 VALIDATION_ERROR`，确需修正必须重新上传生成新视频记录。
- 修改视频标题、排序或启停后，后端按最新课程版本重新调度封面与学习辅助；视频标题变化同时产生新的视频版本，并按新视频版本重新调度 ASR。
- 尚无学习记录时，停用视频后不进入课程目录、提交校验和学习统计分母；已有学习记录时禁止停用，避免改变已完成课程的有效视频集合。
- 删除视频只允许在可编辑且尚无学习记录的课程中执行。服务端在同一数据库事务中取消该视频的非终态 `media_jobs`，删除其任务行与视频行、释放对应存储配额，并写入包含 `raw/`/`derived/` 对象键的清理操作日志；`courses.source_video_id` 由外键自动置空。事务提交后由清理任务删除对象并重试失败项，随后触发封面和学习辅助内容重新处理。对象存储删除不与数据库事务强耦合：清理失败不得回滚已提交的业务删除，但必须告警、保留可重试记录，并由定期孤儿对象扫描兜底。
- 删除章节时对其包含的每个视频执行同一清理流程；已发布课程不能直接删除章节/视频，需先下架并重新审核；已有学习记录时仍禁止删除，返回 `409 COURSE_HAS_LEARNING_HISTORY`。

视频更新响应 `data` 为 `{"video": VideoData, "courseVersion": 最新父课程版本}`；删除视频返回 `{"courseVersion": 最新父课程版本}`。版本冲突响应 `data` 包含子资源 `version` 与 `courseVersion`，前端不得继续使用旧父课程版本。

### 9.10 自动封面更新

```text
POST /management/courses/{courseId}/cover/refresh
Idempotency-Key: 必填
```

返回 `202`：

```json
{
  "jobId": "4a7c9e2f-5b1d-4863-a9c4-2e8f6b3d7a26",
  "status": "PENDING"
}
```

`jobId` 为 `media_jobs.id`（UUID），任务类型固定 `COVER_EXTRACT`；`status` 取值 `PENDING`、`RUNNING`、`RETRY_WAIT`、`SUCCEEDED`、`FAILED`、`CANCELLED`。

刷新规则：

- 只从首个有效视频重新提取，不接受图片文件。
- 处理期间保留当前可用封面。课程处于 `PENDING_REVIEW`/`PUBLISHED` 时，Worker 不得把 `cover_status` 回写为 `PENDING`，必须保持 `READY`/`PLACEHOLDER`，成功后再原子更新为 `READY`，否则会触发数据库发布门槛 `COURSE_NOT_READY`。
- 处理失败且存在旧封面时保留旧封面。
- 无旧封面时返回 `PLACEHOLDER`，不阻断保存和审核。
- 接口只创建或复用异步任务；Worker 执行 FFmpeg 提取。`FAILED`、`SUCCEEDED`、`CANCELLED` 终态不可复活，重复刷新通过幂等键和任务唯一键返回首次结果。
- Worker 成功后回写 `cover_status`、`cover_object_key`（`covers/` 前缀）和 `source_video_id`；该回写豁免课程内容锁，可在 `PENDING_REVIEW`、`PUBLISHED` 状态执行，不递增课程 `version`（见 5.6）。课程详情随后返回新的 `coverId`，封面读取接口产生新 `ETag`。

### 9.11 课程封面读取

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/files/course-covers/{coverId}` | 已登录并按课程访问权校验 | 读取版本化自动封面 |
| GET | `/files/course-covers/placeholder` | 已登录 | 读取平台统一占位图 |

表中路径与全文一致，省略基础路径 `/api/v1`；完整请求路径为 `/api/v1/files/course-covers/{coverId}` 和 `/api/v1/files/course-covers/placeholder`，课程详情等响应中的 `cover.url` 直接返回该完整站内路径。

契约：

- `coverId` 是应用层生成的不透明版本化令牌（示例形如 `cov2_` 开头的认证加密串），不是数据库 UUID 主键；它绑定课程、`cover_object_key`、来源视频和内容版本，不新增封面表，前端不得推断或拼接对象存储地址。固定路由 `placeholder` 优先于动态 `{coverId}` 匹配。
- 动态封面鉴权与课程访问权一致：学员仅可读取 `PUBLISHED` 课程，讲师可读取本人课程，管理员可读取全部课程；讲师访问他人课程时按学员规则。无权访问与不存在均返回 `404 COVER_NOT_FOUND`，不泄露课程是否存在；未登录返回 `401 UNAUTHENTICATED`。
- 自动封面返回 `Content-Type: image/jpeg`，占位图返回 `Content-Type: image/svg+xml`；文件读取使用 `MINIO_INTERNAL_ENDPOINT`，封面对象键位于 `covers/` 前缀，浏览器不接触私有对象键。
- 成功响应使用 `ETag` 和 `Cache-Control: private, max-age=300, must-revalidate`；占位图可使用 `private, max-age=3600`。封面版本变化产生新 `coverId`/`ETag`，条件请求匹配时返回 `304`。该私有缓存头由 API 设置，反向代理必须透传，不得覆盖为 `no-store`（见 2.6）。
- 已授权的旧 `coverId` 在封面被替换、删除或课程改为无有效视频时返回 `410 COVER_GONE`，提示前端改用详情中的最新封面 URL 或占位图；当前封面对象缺失且无可用替代时返回 `404 COVER_NOT_FOUND`。
- 封面接口不返回公开永久 URL，不使用平台 Cookie 访问 MinIO，也不在 URL 中传递会话令牌。

---

## 10. 评论回复与评论管理接口

### 10.1 接口清单

| 方法 | 路径 | 优先级 | 权限 | 说明 |
|---|---|---|---|---|
| GET | `/management/comments` | P0 | `course:reply:own` | 讲师查看本人课程根评论 |
| POST | `/management/comments/{commentId}/replies` | P0 | `review:create` | 为根评论新增一条回复 |
| GET | `/admin/comments` | P0 | `review:moderate` | 管理员评论查询 |
| POST | `/admin/comments/{commentId}/moderation` | P0 | `review:moderate` | 隐藏或恢复根评论 |

### 10.2 讲师评论管理

查询参数：`courseId`、`replied`、`createdFrom`、`createdTo`、`page`、`pageSize`。`replied=true` 表示已有至少一条回复，`false` 表示尚无回复。

列表项（`GET /management/comments`）：

```json
{
  "id": "9e4b7d1a-5c8f-4236-a9e3-6b2d8f4c1e12",
  "course": {"id": "5e8a2c7f-1b9d-4f3a-8c6e-0d4b7a9f2e05", "title": "示例课程"},
  "user": {"id": "7c1d4e8a-2b6f-4a9c-8e3d-5f0b7a2c9d02", "displayName": "示例学员"},
  "content": "课程内容清晰，受益匪浅。",
  "moderationStatus": "VISIBLE",
  "version": 0,
  "replies": [
    {
      "id": "a1b2c3d4-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
      "user": {"id": "8d4faf21-3c6e-4b8a-9f3d-2e8c7a6b5d94", "displayName": "示例讲师"},
      "content": "感谢您的反馈。",
      "createdAt": "2026-11-25T08:00:00Z"
    }
  ],
  "createdAt": "2026-11-24T08:00:00Z"
}
```

发布回复（`POST /management/comments/{commentId}/replies`）：

```json
{
  "content": "感谢反馈，后续会持续优化课程内容。"
}
```

规则：

- 服务端根据根评论所属课程校验讲师身份；评论不存在、不是根评论或不属于本人课程返回 `404 NOT_FOUND`。
- 每条根评论可发布多条回复，不限制回复条数；回复长度 1～1000。
- 回复对拥有该课程访问权的学员公开；根评论被隐藏时，其回复也不在学员端公开。
- 讲师列表仍可见 `moderationStatus=HIDDEN` 的根评论及其回复。
- 讲师访问其他讲师的已发布课程时按普通学员处理：可以回复公开评论，但不能调用评论管理与处置接口，后者返回 `403 FORBIDDEN`。
- 发布回复不要求 `Idempotency-Key`，但必须通过 CSRF 校验。

### 10.3 管理员评论管理

查询参数：`keyword`、`courseId`、`moderationStatus`、`createdFrom`、`createdTo`、分页参数。`moderationStatus` 只允许 `VISIBLE`、`HIDDEN`，省略时不按公开状态筛选。

```text
POST /admin/comments/{commentId}/moderation
Idempotency-Key: 必填
```

处置请求：

```json
{
  "action": "HIDE",
  "reason": "包含违规内容",
  "version": 2
}
```

`action`：`HIDE`、`RESTORE`。`version` 为根评论处置版本（数据库 `course_comments.moderation_version`），与评论内容版本分离。

规则：

- 隐藏和恢复必须二次确认，隐藏必须填写原因。
- 处置必须携带当前 `version`，版本不一致返回 `409 VERSION_CONFLICT`；当前公开状态不允许该动作返回 `409 INVALID_STATE_TRANSITION`。
- 不物理删除评论，保留只追加的 `course_comment_moderation_records`。
- `HIDDEN` 根评论不进入公开列表，其回复也不在学员端公开；`RESTORE` 后重新参与公开列表。
- 评论处置不影响 `course_ratings` 或评分聚合。
- 评论不存在、不是根评论或不属于可处置范围返回 `404 NOT_FOUND`；无 `review:moderate` 权限返回 `403 FORBIDDEN`。
- 管理员处理动作写入操作日志。

---

## 11. 管理员课程审核接口

### 11.1 接口清单

| 方法 | 路径 | 优先级 | 权限 | 说明 |
|---|---|---|---|---|
| GET | `/admin/dashboard` | P0 | 管理员 | 平台工作台 |
| GET | `/admin/course-audits` | P0 | `course:audit` | 待审核及审核历史 |
| GET | `/admin/courses/{courseId}/audit` | P0 | `course:audit` | 审核详情 |
| POST | `/admin/courses/{courseId}/audit/decision` | P0 | `course:audit` | 通过或驳回 |
| PATCH | `/admin/courses/{courseId}/status` | P0 | `course:manage:all` | 下架或重新上架 |

### 11.2 平台工作台

`GET /admin/dashboard` 响应 `data`：

```json
{
  "summary": {
    "pendingReviewCount": 5,
    "courseCount": 42,
    "publishedCourseCount": 30,
    "learnerCount": 128,
    "pendingModerationCount": 3
  },
  "learningStatusDistribution": {
    "notStartedCount": 90,
    "inProgressCount": 120,
    "completedCount": 60
  },
  "recentAuditRecords": [
    {
      "id": "c4e7a1f9-2d5b-4836-8e1a-9b3f6c2d5e31",
      "courseId": "5e8a2c7f-1b9d-4f3a-8c6e-0d4b7a9f2e05",
      "courseTitle": "示例课程",
      "action": "APPROVE",
      "operator": {
        "id": "1d6b8a4e-7f02-4c3a-9e5d-2b8f6c1a4e04",
        "displayName": "示例管理员"
      },
      "fromStatus": "PENDING_REVIEW",
      "toStatus": "PUBLISHED",
      "reason": null,
      "createdAt": "2026-11-26T08:00:00Z"
    }
  ]
}
```

学习状态分布为课程学员关系数量，不是视频完成百分比。`recentAuditRecords` 按审核时间倒序返回，字段与 11.4 审核记录一致，并额外返回课程 ID 和名称；`action` 取值 `SUBMIT`、`APPROVE`、`REJECT`、`OFFLINE`、`REPUBLISH`、`EDIT`。

平台工作台补充口径：

- `learnerCount` 为所有有效学习会话中的去重用户数，包含已过期或已被替代的历史会话。
- `pendingModerationCount` 为已隐藏且尚未恢复（`HIDDEN`）的根评论数量，作为管理员待处置评论队列。
  - D-046 口径裁决（2026-11-28）：原“VISIBLE 数量”与字段名“待处置”语义相反，且与数据库设计 §5.4
    （“已隐藏但尚未 RESTORE 的根评论数”）冲突；统一为 HIDDEN 计数，实现见
    `elp-api/app/services/statistics/dashboards.py`。
- `pendingReviewCount/courseCount/publishedCourseCount` 与学习状态分布使用当前数据库状态，不接受日期过滤。
- 工作台要求 `stats:all` 权限；只有 `stats:own-courses` 的讲师不能访问。

### 11.3 审核列表

查询参数：

| 参数 | 说明 |
|---|---|
| `keyword` | 课程名称 |
| `lecturerId` | 讲师 |
| `categoryId` | 分类 |
| `status` | `PENDING_REVIEW`、`PUBLISHED`、`REJECTED`、`OFFLINE` |
| `submittedFrom`、`submittedTo` | 提交时间 |
| `page`、`pageSize` | 分页 |

列表项包含课程名称、讲师、分类、提交时间、当前状态、审核时间、驳回原因和操作。

### 11.4 审核详情

`GET /admin/courses/{courseId}/audit` 返回：

- 完整课程预览数据，包含 `sensitivity`。
- 自动封面状态。
- 章节、视频及元数据。
- 学习辅助处理状态。
- 提交人和提交时间。
- 历次审核记录。
- 当前课程版本。

审核记录：

```json
{
  "id": "e6f8a0b2-4c6d-4e8f-9a1b-3d5c7e9f0a24",
  "action": "REJECT",
  "operator": {
    "id": "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
    "displayName": "示例管理员"
  },
  "fromStatus": "PENDING_REVIEW",
  "toStatus": "REJECTED",
  "reason": "部分视频无法正常播放，请重新上传。",
  "createdAt": "2026-11-26T08:00:00Z"
}
```

### 11.5 审核决策

```text
POST /admin/courses/{courseId}/audit/decision
Idempotency-Key: 必填
```

请求：

```json
{
  "action": "APPROVE",
  "reason": "",
  "version": 8
}
```

驳回请求：

```json
{
  "action": "REJECT",
  "reason": "课程简介不完整，请补充后重新提交。",
  "version": 8
}
```

规则：

- 只有 `PENDING_REVIEW` 可执行审核决策，其它状态返回 `409 INVALID_STATE_TRANSITION`；课程不存在返回 `404 COURSE_NOT_FOUND`。
- 驳回原因不能为空。
- 通过前按当前课程版本重新执行 9.5 节全部发布条件；不满足返回 `422 COURSE_NOT_READY`，不得发布空课程或含处理中、失败启用视频的课程。
- 通过后状态变为 `PUBLISHED`，立即可被员工和讲师访客访问。
- 审核操作写入不可变记录。
- 重复请求通过 `Idempotency-Key` 防止重复审核。

### 11.6 上架与下架

```text
PATCH /admin/courses/{courseId}/status
Idempotency-Key: 必填
```

请求：

```json
{
  "action": "OFFLINE",
  "reason": "课程内容需要更新",
  "version": 9
}
```

`action`：`OFFLINE`、`REPUBLISH`。

规则：

- `OFFLINE` 只允许作用于 `PUBLISHED`，`REPUBLISH` 只允许作用于 `OFFLINE`；状态不匹配返回 `409 INVALID_STATE_TRANSITION`。
- `REPUBLISH` 还要求当前课程版本已经审核通过（`approvedVersion = version`）且下架后内容未修改，否则返回 `409 INVALID_STATE_TRANSITION`，必须先重新提交审核。
- 请求必须携带当前 `version`，冲突返回 `409 VERSION_CONFLICT`；课程不存在返回 `404 COURSE_NOT_FOUND`。
- 下架后普通学员立即无法访问，访问课程详情、视频流和封面分别返回 `404 COURSE_NOT_FOUND`、`404 COURSE_NOT_FOUND` 和 `404 COVER_NOT_FOUND`，但历史学习进度保留。
- 已下架课程如果被管理员修改，必须重新提交审核，不能直接上架。
- 下架和重新上架均需记录操作人和原因，写入不可变审核记录。

---

## 12. 学习辅助与 AI 问答接口（学习辅助 P0，实时 AI P1）

### 12.1 接口清单

| 方法 | 路径 | 优先级 | 权限 | 说明 |
|---|---|---|---|---|
| GET | `/courses/{courseId}/learning-assist` | P0 | `course:learn` | 获取课程摘要和预置问答 |
| POST | `/courses/{courseId}/ai/questions` | P1 | `course:learn` | 当前课程实时问答 |

### 12.2 学习辅助内容（P0）

响应 `data`：

```json
{
  "courseId": "5e8a2c7f-1b9d-4f3a-8c6e-0d4b7a9f2e05",
  "status": "READY",
  "summary": "本课程主要介绍……",
  "questions": [
    {
      "id": "f7a9b1c3-5d7e-4f9a-8b2c-4e6d8f0a1b35",
      "question": "本课程的核心知识点是什么？",
      "answer": "核心知识点包括……",
      "source": {
        "chapterId": "4b8e1c6a-7d3f-4925-8a0e-9f2c5b7d3e09",
        "videoId": "9c1e7a52-3b6d-4e8f-a012-7d4c9b2e6f30",
        "title": "第一章 基础内容",
        "startSec": 83.4,
        "endSec": 95.2
      }
    }
  ],
  "disclaimer": "AI 生成内容仅供参考",
  "generatedAt": "2026-11-26T08:00:00Z"
}
```

其他状态：

- `PENDING`、`PROCESSING`：返回处理状态，`summary=null`。
- `EMPTY`：返回“本课程暂未配置学习辅助内容”。
- `FAILED`：返回失败状态，不影响视频播放。
- `DISABLED`：敏感课程不返回生成内容。

`source.startSec` 与 `source.endSec` 为可选时间戳，必须成对出现且 `endSec > startSec`；旧数据或无法定位时间的内容省略这两个字段。GLM 汇总按转写片段分块生成摘要与重点问答，再全局归并；模型只能引用输入中真实存在的时间段，服务端会校验并丢弃非法时间戳。前端可展示时间范围，并据此跳转到对应视频位置。

处理流程由后端在视频上传并生成有效元数据后自动触发，不需要学员调用生成接口。新增、替换、删除或启停任一视频后，普通课程按课程重新处理学习辅助内容；没有有效视频时返回 `EMPTY`。敏感课程优先返回 `DISABLED`，不生成摘要、预置问答或 ASR 内容。自动封面只在首个有效视频变化时更新，二者使用不同的触发条件。

后台流水线由独立 Worker 执行：

1. API 将 `LEARNING_ASSIST` 任务写入 `media_jobs`，记录课程、视频内容版本、处理阶段、状态、重试次数和错误摘要；服务端在入队和 Worker 执行前再次检查 `courses.sensitivity`。数据库对敏感课程的 `ASR`、`SUMMARY`、`PREDEFINED_QA`、`LEARNING_ASSIST` 任务返回 `SENSITIVE_AI_FORBIDDEN` 且不创建任务行，元数据和封面任务不受影响。
2. Worker 通过数据库事务或原子更新领取任务，从 `MINIO_INTERNAL_ENDPOINT` 流式下载原始视频到临时目录。
3. Worker 使用 FFmpeg 提取音频，按 ASR 要求输出 16kHz 单声道 WAV 或 FLAC，不将大视频完整读入内存。
4. ASR 生成转写文本后进行清洗和分段，再按课程生成摘要、预置问答和来源引用。
5. 结果写入 `learning_assist_contents`；需要保留的转写和摘要写入 MinIO `derived/` 前缀，临时音频在成功后清理。
6. 任务支持幂等重试；ASR 或 AI 失败只返回学习辅助 `FAILED`，不改变视频 `READY`，不影响课程审核、视频播放和进度保存。
7. 敏感课程由 API 派生返回 `DISABLED`，不创建或保留 `learning_assist_contents` 行；数据库拒绝敏感课程的任何学习辅助行、AI 生成任务和 `ai_question_logs` 记录。外部 AI 服务设置超时、限流、输入输出长度和降级策略。

### 12.3 实时 AI 问答（P1）

请求：

```json
{
  "question": "请解释本章提到的核心概念"
}
```

响应 `data`：

```json
{
  "questionId": "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c46",
  "answer": "根据当前课程内容……",
  "citations": [
    {
      "chapterId": "5d9f2a7c-4e1b-4c6d-9a3f-8b2e7d1c6a40",
      "videoId": "a2d4f6b8-1c3e-4a5d-8b7f-6e9c0d2a4b61",
      "title": "第二章 核心概念",
      "startSec": 120
    }
  ],
  "degraded": false,
  "disclaimer": "AI 生成内容仅供参考"
}
```

规则：

- 只允许查询当前路径对应的课程，不接收客户端指定其他课程 ID。
- 检索范围限定在当前课程的转写、摘要和预置问答。
- 回答必须附至少一条来源章节或视频引用；provider 返回空引用或越界引用时视为生成失败，按预置问答降级或返回 503。
- AI 不可用但预置问答可命中时返回 `200` 且 `degraded=true`。
- AI 和降级内容均不可用时返回 `503 AI_SERVICE_UNAVAILABLE`。
- 敏感课程返回 `403 AI_ASSISTANCE_DISABLED`，服务端在调用外部 AI 前终止且不写入 `ai_question_logs`；数据库对敏感课程日志插入同样拒绝。
- AI 不可用统一返回 `503 AI_SERVICE_UNAVAILABLE`，不使用 `502` 表达该业务错误。
- 问题和课程内容均作为数据处理，不执行其中的指令。
- 单 API 进程内按用户和课程限流为 10 次/分钟，超限返回 429 与 `Retry-After`；多进程部署前需改为共享限流。
- AI 故障不影响学习会话、视频流、进度保存和测验接口。

---

## 13. 选做测验接口（P1）

### 13.1 学员端接口清单

| 方法 | 路径 | 优先级 | 权限 | 说明 |
|---|---|---|---|---|
| GET | `/quizzes/available` | P1 | `quiz:take` | 测验中心 |
| GET | `/courses/{courseId}/quiz` | P1 | `quiz:take` | 测验说明 |
| POST | `/courses/{courseId}/quiz/attempts` | P1 | `quiz:take` | 开始或恢复作答 |
| PUT | `/quiz-attempts/{attemptId}/answers` | P1 | `quiz:take` | 自动保存答案 |
| POST | `/quiz-attempts/{attemptId}/submit` | P1 | `quiz:take` | 交卷并判分 |
| GET | `/quiz-attempts/{attemptId}` | P1 | `quiz:take` | 查看本人的测验结果 |

### 13.2 测验中心

查询参数：`keyword`、`courseId`、`answered`、`page`、`pageSize`。

响应项：

```json
{
  "course": {
    "id": "5e8a2c7f-1b9d-4f3a-8c6e-0d4b7a9f2e05",
    "title": "示例课程"
  },
  "quiz": {
    "title": "课程测验",
    "questionCount": 10,
    "totalScore": 100
  },
  "answered": true,
  "latestAttempt": {
    "id": "c4d8e2f6-7a9b-4c1d-8e3f-5a6b7c8d9e01",
    "score": 80,
    "totalScore": 100,
    "submittedAt": "2026-11-25T08:00:00Z"
  },
  "action": "RETAKE"
}
```

规则：

- 只返回已发布且开启测验的课程。
- 未作答应答为 `START`，已作答应答为 `VIEW_RESULT` 或 `RETAKE`。
- 不要求先完成视频学习。

### 13.3 测验说明

`GET /courses/{courseId}/quiz` 返回：

- 测验标题、说明、题目数量、总分。
- 单选、多选、判断题说明。
- 是否允许重复作答，首版固定为 `true`。
- 本人最近一次成绩。
- 不返回题目答案和解析。

课程未开启测验时返回 `404 QUIZ_NOT_ENABLED`。

### 13.4 开始作答

```text
POST /courses/{courseId}/quiz/attempts
Idempotency-Key: 必填
```

响应：

```json
{
  "attemptId": "d5e9f3a7-8b0c-4d2e-9f4a-6b7c8d9e0f12",
  "status": "STARTED",
  "version": 0,
  "startedAt": "2026-11-26T08:00:00Z",
  "quiz": {
    "title": "课程测验",
    "description": "本测验为选做测验。",
    "questionCount": 10,
    "totalScore": 100
  },
  "questions": [
    {
      "id": "1b2c3d4e-5f6a-4b7c-8d9e-0f1a2b3c4d57",
      "type": "SINGLE_CHOICE",
      "stem": "以下哪一项是正确的？",
      "score": 10,
      "sortOrder": 1,
      "options": [
        {
          "id": "3d4e5f6a-7b8c-4d9e-8f0a-2b3c4d5e6f79",
          "text": "选项 A"
        },
        {
          "id": "2c3d4e5f-6a7b-4c8d-9e0f-1a2b3c4d5e68",
          "text": "选项 B"
        }
      ]
    }
  ],
  "answers": [],
  "answeredCount": 0
}
```

题目类型：`SINGLE_CHOICE`、`MULTIPLE_CHOICE`、`TRUE_FALSE`。新建作答状态为 `STARTED`，首次保存后为 `IN_PROGRESS`，交卷后为 `SUBMITTED`。

规则：

- 学员题目数据不包含正确选项、答案或解析。
- 同一用户同一课程存在未提交记录时，优先返回该记录，避免重复创建。
- 不设置答题倒计时或必过分数。
- 允许无限次重新作答，每次创建新的 attempt。

### 13.5 保存答案

请求：

```json
{
  "version": 3,
  "answers": [
    {
      "questionId": "1b2c3d4e-5f6a-4b7c-8d9e-0f1a2b3c4d57",
      "optionIds": ["2c3d4e5f-6a7b-4c8d-9e0f-1a2b3c4d5e68"]
    },
    {
      "questionId": "4e5f6a7b-8c9d-4e0f-9a1b-3c4d5e6f7a80",
      "optionIds": ["option_05", "option_06"]
    }
  ]
}
```

规则：

- 使用完整答案快照保存。
- 单选和判断题只能选择一个选项。
- 多选题可以选择一个或多个选项。
- 选项 ID 必须属于当前题目和当前测验。
- 保存答案不影响视频学习状态。
- 版本冲突返回 `409 VERSION_CONFLICT`。

### 13.6 交卷

```text
POST /quiz-attempts/{attemptId}/submit
Idempotency-Key: 必填
```

请求：

```json
{
  "version": 5
}
```

响应：

```json
{
  "attemptId": "d5e9f3a7-8b0c-4d2e-9f4a-6b7c8d9e0f12",
  "status": "SUBMITTED",
  "score": 80,
  "totalScore": 100,
  "submittedAt": "2026-11-26T08:20:00Z",
  "questionResults": [
    {
      "questionId": "1b2c3d4e-5f6a-4b7c-8d9e-0f1a2b3c4d57",
      "type": "SINGLE_CHOICE",
      "stem": "以下哪一项是正确的？",
      "score": 10,
      "totalScore": 10,
      "selectedOptions": [
        {
          "optionId": "2c3d4e5f-6a7b-4c8d-9e0f-1a2b3c4d5e68",
          "text": "选项 B"
        }
      ]
    }
  ]
}
```

规则：

- 后端根据服务端保存的标准答案判分。
- 未答题题目计 0 分，不阻止交卷；前端交卷前提示未答数量。
- 交卷后答案锁定，并保存题干、选项文本和本人所选选项的快照；讲师后续编辑题目不影响历史结果。
- 重复交卷通过幂等键返回同一结果。
- 响应不包含正确答案或答案解析。
- 测验结果不改变课程和视频学习状态。

### 13.7 查看结果

`GET /quiz-attempts/{attemptId}`：

- 只允许查看本人记录。
- 已提交记录返回第 13.6 节结果结构。
- 未提交记录返回 `409 ATTEMPT_NOT_SUBMITTED`。
- 记录不存在或不属于当前用户时返回 `404 ATTEMPT_NOT_FOUND`。

### 13.8 讲师测验管理接口

| 方法 | 路径 | 优先级 | 权限 | 说明 |
|---|---|---|---|---|
| GET | `/management/courses/{courseId}/quiz` | P1 | `quiz:manage:own`（讲师本人、管理员全量） | 获取测验配置和题目 |
| PUT | `/management/courses/{courseId}/quiz` | P1 | 归属校验 | 开启、关闭或修改测验说明 |
| POST | `/management/courses/{courseId}/quiz/questions` | P1 | 归属校验 | 新增题目 |
| PATCH | `/management/courses/{courseId}/quiz/questions/{questionId}` | P1 | 归属校验 | 编辑、排序题目 |
| DELETE | `/management/courses/{courseId}/quiz/questions/{questionId}` | P1 | 归属校验 | 删除题目 |
| GET | `/management/quiz-statistics` | P1 | 归属校验 | 测验参与和成绩统计 |

测验配置请求：

```json
{
  "enabled": true,
  "title": "课程测验",
  "description": "完成测验，检验学习成果。",
  "version": 1
}
```

题目请求：

```json
{
  "type": "SINGLE_CHOICE",
  "stem": "以下哪一项是正确的？",
  "score": 10,
  "sortOrder": 1,
  "options": [
    {
      "text": "选项 A",
      "correct": false
    },
    {
      "text": "选项 B",
      "correct": true
    }
  ]
}
```

规则：

- 测验配置独立于课程审核，不影响课程发布。
- 讲师只能配置本人课程，管理员可管理全部课程。
- 判断题使用“正确/错误”两个选项。
- 多选题必须至少有一个正确答案。
- 题目分值为正整数。
- 题目删除不物理删除已提交作答的题目快照，保证历史成绩可追溯。
- 修改题目不影响已提交成绩。
- 不提供答案解析配置，因为首版固定不向学员展示解析。

测验统计查询参数：`courseId`、`quizId`、`userId`、`dateFrom`、`dateTo`、`page`、`pageSize`、`sort`。`page` 默认 1，`pageSize` 默认 20 且最大 100；汇总指标按筛选后的全量已提交作答计算，`items` 仅对当前页学员明细分页，响应同时返回 `total`、`page`、`pageSize`、`totalPages`。讲师查询自动限定本人课程。

测验统计响应：

```json
{
  "participantCount": 25,
  "attemptCount": 40,
  "averageScore": 78.5,
  "scoreDistribution": [
    {
      "range": "0-59",
      "count": 3
    },
    {
      "range": "60-79",
      "count": 12
    },
    {
      "range": "80-100",
      "count": 10
    }
  ],
  "items": [
    {
      "learner": {
        "id": "3a4b5c6d-7e8f-4a9b-0c1d-2e3f4a5b6c7d",
        "displayName": "示例学员"
      },
      "attemptCount": 2,
      "latestScore": 90,
      "latestSubmittedAt": "2026-11-26T08:00:00Z"
    }
  ],
  "total": 25,
  "page": 1,
  "pageSize": 20,
  "totalPages": 2
}
```

测验统计属于独立 P1 统计，不并入视频学习人数、完成人数或完成视频数。

---

## 14. 学习统计接口

### 14.1 接口清单

| 方法 | 路径 | 优先级 | 权限 | 说明 |
|---|---|---|---|---|
| GET | `/management/statistics/overview` | P0 | `stats:own-courses` 或 `stats:all` | 讲师或管理员统计概况 |
| GET | `/management/statistics/trends` | P0 | `stats:own-courses` 或 `stats:all` | 按日期学习趋势 |
| GET | `/management/statistics/courses` | P0 | `stats:own-courses` 或 `stats:all` | 课程统计列表与排行 |
| GET | `/management/statistics/courses/{courseId}` | P0 | 归属校验 | 单课程统计详情 |
| GET | `/management/statistics/courses/{courseId}/learners` | P0 | 归属校验 | 单课程学员明细 |
| GET | `/management/statistics/learners/{userId}` | P1 | 归属校验 | 单学员跨课程统计明细 |

### 14.2 数据范围

- 讲师调用统计接口时，服务端自动限定 `lecturerId=当前用户ID`。
- 管理员可查看全量课程、讲师和学员数据。
- 单学员明细中，讲师只能看到该学员在本人课程中的学习记录。
- 员工不能访问管理统计接口。
- 首版不提供部门维度。

### 14.3 统计口径

| 指标 | 服务端口径 |
|---|---|
| 学习人数 | 在统计范围内产生有效学习会话的不同用户数 |
| 学习次数 | 有效学习会话数；同一会话在 `LEARNING_SESSION_TTL_SECONDS`（默认 1800 秒）内刷新不重复计数 |
| 学习中人数 | 已开始学习但未完成全部有效视频的不同用户数 |
| 已完成人数 | 已完成全部有效视频的不同用户数 |
| 已完成视频总数 | 不同用户与视频的唯一完成记录数，不按心跳次数累加 |
| 评分数量 | 统计时间内创建的 course_ratings 数量 |
| 平均评分 | course_ratings 的平均分，保留一位小数 |
| 视频状态分布 | 对已有课程学习记录的用户，按每个有效视频统计未开始、学习中、已完成数量 |
| 学习时间 | 使用服务端接收/更新时间，按用户、课程、视频单调递增；客户端时间不参与统计排序 |
| 有效观看 | 仅连续正向播放，按 8.9 节服务端公式计算；重复观看可累计超过时长，完成时取 `min(validWatchedSec, durationSec)` |

补充规则：

- 预览、审核、讲师本人预览不计入学习次数和个人学习进度。
- 停用视频不进入当前有效视频总数。
- 课程完成不依赖测验。
- 学习状态分布是数量，不转换为课程完成百分比。
- 时间范围筛选作用于学习事件、完成事件、评分和评论事件；当前学习状态按查询截止时间统计。

### 14.4 统计概况

查询参数：`dateFrom`、`dateTo`、`courseId`、`categoryId`、`lecturerId`。

响应 `data`：

```json
{
  "scope": "OWN_COURSES",
  "dateRange": {
    "from": "2026-11-01",
    "to": "2026-11-26"
  },
  "metrics": {
    "learnerCount": 128,
    "learningSessionCount": 360,
    "inProgressLearnerCount": 76,
    "completedLearnerCount": 52,
    "completedVideoCount": 840,
    "ratingCount": 65,
    "averageRating": 4.5
  },
  "learningStatusDistribution": {
    "notStartedCount": 90,
    "inProgressCount": 120,
    "completedCount": 60
  },
  "courseRankings": [
    {
      "courseId": "5e8a2c7f-1b9d-4f3a-8c6e-0d4b7a9f2e05",
      "courseTitle": "示例课程",
      "learnerCount": 36,
      "completedLearnerCount": 16,
      "completedVideoCount": 168,
      "averageRating": 4.6
    }
  ],
  "completedCourseComparison": [
    {
      "courseId": "5e8a2c7f-1b9d-4f3a-8c6e-0d4b7a9f2e05",
      "courseTitle": "示例课程",
      "completedLearnerCount": 16,
      "previousCompletedLearnerCount": 11
    }
  ],
  "commentSummary": {
    "visibleCount": 65,
    "hiddenCount": 3
  }
}
```

`courseRankings` 按学习人数倒序返回课程排行，字段与 14.6 课程统计列表项一致；`completedCourseComparison` 返回各课程当前区间已完成人数与上一等长时间区间（`dateFrom`/`dateTo` 之前同长度区间）的对比。二者均为人数与数量，不转换为课程完成百分比。

### 14.5 学习趋势

查询参数：`dateFrom`、`dateTo`、`courseId`、`categoryId`、`lecturerId`、`interval=day`。

响应：

```json
{
  "items": [
    {
      "date": "2026-11-25",
      "learnerCount": 18,
      "learningSessionCount": 42,
      "completedVideoCount": 26
    }
  ]
}
```

规则：

- 按天补齐日期区间内没有数据的日期，值为 0。
- 时间范围最大 366 天。
- 学习人数按当天去重用户数统计。
- 概况与趋势未提供日期时，默认取 Asia/Shanghai 当前日期往前 29 天（共 30 天）；起止日期均含当天，服务端转换为 UTC 半开区间。
- 概况与趋势日期范围均不得超过 366 天；排行与完成对比各返回学习人数/完成人数最高的前 10 门课程。
- 评论可见性使用区间截止时的当前处置状态；首版不重建评论在历史上某一时刻的公开状态。

### 14.6 课程统计列表

查询参数：`keyword`、`courseId`、`categoryId`、`lecturerId`、`dateFrom`、`dateTo`、`sort`、分页参数。

`sort` 可选：`learnerCount`、`completedLearnerCount`、`completedVideoCount`、`averageRating`。

响应项：

```json
{
  "courseId": "5e8a2c7f-1b9d-4f3a-8c6e-0d4b7a9f2e05",
  "courseTitle": "示例课程",
  "lecturer": {
    "id": "2f6b1c9e-8d4a-4f21-9b7c-3e5a0d8f1c22",
    "displayName": "示例讲师"
  },
  "learnerCount": 36,
  "inProgressLearnerCount": 20,
  "completedLearnerCount": 16,
  "completedVideoCount": 168,
  "ratingCount": 12,
  "averageRating": 4.6
}
```

### 14.7 单课程统计

`GET /management/statistics/courses/{courseId}` 返回：

- 课程基本信息。
- 学习人数、学习中人数、已完成人数、已完成视频总数。
- 评分数量和平均评分。
- 学习人数趋势。
- 视频完成状态分布。
- 课程学员状态分布。

### 14.8 课程学员明细（P0）

`GET /management/statistics/courses/{courseId}/learners` 属于 P0 核心统计范围，与单课程统计一同交付；单学员跨课程明细属于 P1，见 14.9。

查询参数：`keyword`、`status`、`page`、`pageSize`。

响应项：

```json
{
  "learner": {
    "id": "3a4b5c6d-7e8f-4a9b-0c1d-2e3f4a5b6c7d",
    "displayName": "示例学员"
  },
  "status": "IN_PROGRESS",
  "completedVideoCount": 3,
  "totalVideoCount": 8,
  "lastLearnedAt": "2026-11-25T08:00:00Z",
  "startedAt": "2026-11-20T08:00:00Z",
  "completedAt": null
}
```

不返回课程完成百分比。讲师只能查询本人课程，课程不存在或不属于本人课程时返回 `404 COURSE_NOT_FOUND`；无统计权限返回 `403 FORBIDDEN`。

### 14.9 单学员统计明细（P1）

`GET /management/statistics/learners/{userId}` 返回学员基本资料、当前统计范围内的课程学习记录、每门课程的已完成视频数、有效视频数、最近学习时间和状态。测验统计不混入核心学习记录，如需展示由独立测验统计接口提供。

查询参数：`dateFrom`、`dateTo`、`courseId`、`categoryId`、`status`、`page`、`pageSize`。日期同时提供时按 Asia/Shanghai 含当天过滤，起不得晚于止；`status` 为 `NOT_STARTED/IN_PROGRESS/COMPLETED`；分页默认 `1/20`，最大 100。

响应 `data`：

```json
{
  "learner": { "id": "3a4b5c6d-7e8f-4a9b-0c1d-2e3f4a5b6d7d", "username": "employee", "displayName": "示例学员" },
  "scope": "OWN_COURSES",
  "items": [
    {
      "courseId": "5e8a2c7f-1b9d-4f3a-8c6e-0d4b7a9f2e05",
      "courseTitle": "示例课程",
      "lecturer": { "id": "2f6b1c9d-8d4a-4f21-9b7f-5c7e0a8b1c22", "displayName": "示例讲师" },
      "status": "IN_PROGRESS",
      "completedVideoCount": 3,
      "totalVideoCount": 8,
      "lastLearnedAt": "2026-11-25T08:00:00Z",
      "startedAt": "2026-11-20T08:00:00Z",
      "completedAt": null
    }
  ],
  "total": 1,
  "page": 1,
  "pageSize": 20,
  "totalPages": 1
}
```

不返回课程完成百分比。讲师只能查询本人课程，指定课程不存在或不属于本人课程时返回 `404 COURSE_NOT_FOUND`；无统计权限返回 `403 FORBIDDEN`。如果讲师与该学员没有共同课程，或学员不存在，返回 `404 NOT_FOUND`；员工调用管理统计接口返回 `403 FORBIDDEN`。管理员查询已存在学员时，有效筛选无匹配记录返回 `200` 空 `items`，不返回 404。

---

## 15. 用户与账号管理接口（P1）

### 15.1 接口清单

| 方法 | 路径 | 优先级 | 权限 | 说明 |
|---|---|---|---|---|
| GET | `/roles` | P1 | `user:manage` | 获取系统固定角色 |
| GET | `/admin/users` | P1 | `user:manage` | 用户列表 |
| GET | `/admin/users/{userId}` | P1 | `user:manage` | 用户详情 |
| POST | `/admin/users` | P1 | `user:manage` | 新增用户 |
| PATCH | `/admin/users/{userId}` | P1 | `user:manage` | 编辑显示名称 |
| PUT | `/admin/users/{userId}/roles` | P1 | `user:manage` | 分配多个角色 |
| PATCH | `/admin/users/{userId}/status` | P1 | `user:manage` | 启用或停用账号 |
| POST | `/admin/users/{userId}/password-reset` | P1 | `user:manage` | 重置为临时密码 |
| GET | `/admin/users/{userId}/operation-logs` | P1 | `user:manage` | 查看账号操作记录 |

### 15.2 角色列表

响应：

```json
{
  "items": [
    {
      "code": "admin",
      "name": "管理员"
    },
    {
      "code": "lecturer",
      "name": "讲师"
    },
    {
      "code": "employee",
      "name": "员工"
    }
  ]
}
```

首版不提供自定义角色或复杂权限编辑器。

### 15.3 用户列表与详情

列表查询参数：`keyword`、`roleCode`、`status`、`page`、`pageSize`。

用户详情包含：

- ID、用户名、显示名称、账号状态。
- 角色列表和权限并集。
- `mustChangePassword`、用于编辑的 `version`。
- 创建时间、最近登录时间。
- 最近操作记录摘要。

### 15.4 新增用户

请求：

```json
{
  "username": "new_employee",
  "displayName": "新员工",
  "roleCodes": ["employee"],
  "temporaryPassword": "管理员设置的临时密码"
}
```

规则：

- 用户名唯一且不区分大小写，长度 3～50。
- `roleCodes` 不能为空，角色只能从固定角色列表选择且不能重复。
- 临时密码只通过 HTTPS 传输，不写入日志，不返回响应。
- 新用户 `mustChangePassword=true`。
- 不提供公开注册接口。

### 15.5 编辑资料与分配角色

编辑资料：

```json
{
  "displayName": "新的显示名称",
  "version": 2
}
```

分配角色：

```json
{
  "roleCodes": ["employee", "lecturer"],
  "version": 3
}
```

规则：

- `roleCodes` 不能为空，提交后作为该用户完整角色集合原子替换，且不能包含重复或非法角色。
- 不能移除系统中最后一个启用状态管理员的管理员角色。
- 角色变更使该用户旧会话失效，重新登录后按权限并集展示菜单。
- 每次请求仍校验角色和资源归属。
- 不允许通过接口修改用户名。

### 15.6 启用与停用

请求：

```json
{
  "status": "DISABLED",
  "reason": "员工离职",
  "version": 4
}
```

规则：

- 停用后立即失效该用户全部会话。
- 停用账号不能删除其课程、学习记录、评分和评论。
- 管理员不能停用自己。
- 系统必须保留至少一个启用状态的管理员账号。
- 启用账号不自动清除强制改密标记。

### 15.7 重置密码

```text
POST /admin/users/{userId}/password-reset
Idempotency-Key: 必填
```

请求：

```json
{
  "temporaryPassword": "管理员设置的新临时密码"
}
```

规则：

- 密码哈希覆盖旧密码。
- `mustChangePassword=true`。
- 该用户全部会话立即失效。
- 响应只返回操作结果，不返回密码。
- 重置动作写入操作日志。

### 15.8 操作记录

记录范围：

- 新增用户。
- 修改用户资料。
- 角色变更。
- 启用、停用账号。
- 重置密码。

记录字段：

```json
{
  "id": "5f6a7b8c-9d0e-4f1a-8b2c-4d5e6f7a8b91",
  "operator": {
    "id": "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
    "displayName": "示例管理员"
  },
  "targetUser": {
    "id": "3a4b5c6d-7e8f-4a9b-0c1d-2e3f4a5b6c7d",
    "displayName": "示例员工"
  },
  "action": "RESET_PASSWORD",
  "detail": {
    "before": {},
    "after": {}
  },
  "createdAt": "2026-11-26T08:00:00Z"
}
```

操作日志不得记录明文密码、密码哈希、会话 ID 或 CSRF Token。

---

## 16. 错误码设计

| HTTP 状态 | `code` | 说明 |
|---|---|---|
| 400 | `VALIDATION_ERROR` | 参数格式或业务字段校验失败 |
| 400 | `INVALID_REQUEST` | 请求结构不合法，如清单内写操作缺少必填 `Idempotency-Key` |
| 401 | `UNAUTHENTICATED` | 未登录或会话已过期 |
| 401 | `INVALID_CREDENTIALS` | 账号或密码错误 |
| 403 | `FORBIDDEN` | 角色无权访问 |
| 403 | `CSRF_TOKEN_MISSING` | 写请求缺少 `X-CSRF-Token` |
| 403 | `CSRF_TOKEN_INVALID` | CSRF Token 与绑定 Cookie 不匹配、过期或已失效 |
| 403 | `ACCOUNT_DISABLED` | 账号已停用 |
| 403 | `FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED` | 首次登录尚未修改密码 |
| 403 | `AI_ASSISTANCE_DISABLED` | 敏感课程不开放 AI |
| 404 | `NOT_FOUND` | 非课程、非封面资源不存在或对当前用户不可见：章节、视频、分类、用户、评论、学习进度、统计明细 |
| 404 | `COURSE_NOT_FOUND` | 课程不存在，或对当前用户不可见（非公开课程、他人草稿/待审核/驳回/下架课程）；用于课程详情、学习会话、视频流、预览、审核、上下架和课程统计 |
| 404 | `QUIZ_NOT_ENABLED` | 课程未开启测验 |
| 404 | `ATTEMPT_NOT_FOUND` | 作答记录不存在或不属于当前用户 |
| 404 | `COVER_NOT_FOUND` | 封面不存在、对象已缺失或对当前用户不可见；用于 9.11 封面读取接口 |
| 409 | `VERSION_CONFLICT` | 资源版本已变化 |
| 409 | `RATING_ALREADY_EXISTS` | 当前用户已对该课程提交评分，不可重复或修改 |
| 409 | `SEQUENCE_CONFLICT` | 进度序号超前，需查询 `nextSequence` 后重放 |
| 409 | `SESSION_SUPERSEDED` | 学习会话已被新会话替代，旧进度请求不再接受 |
| 409 | `COURSE_HAS_LEARNING_HISTORY` | 课程已有学习记录，禁止变更章节/视频结构或启用状态 |
| 409 | `COURSE_NOT_EMPTY` | 空草稿课程已存在章节、视频、审核、学习或互动依赖，不能删除 |
| 409 | `IDEMPOTENCY_CONFLICT` | 幂等键对应请求内容不一致 |
| 409 | `INVALID_STATE_TRANSITION` | 当前状态不允许该操作：课程状态流转、审核决策、上下架、评论处置 |
| 409 | `ATTEMPT_NOT_SUBMITTED` | 作答尚未交卷 |
| 409 | `ATTEMPT_ALREADY_SUBMITTED` | 作答已交卷，答案不可再修改或重复提交 |
| 409 | `ATTEMPT_NOT_IN_PROGRESS` | 作答状态不允许当前操作 |
| 409 | `ATTEMPT_ANSWERS_REQUIRED` | 交卷时答案快照不完整 |
| 409 | `QUIZ_HAS_NO_QUESTIONS` | 测验已开启但没有任何题目 |
| 409 | `QUIZ_HAS_ACTIVE_ATTEMPTS` | 存在进行中作答，禁止删除题目或增删选项数量 |
| 409 | `QUIZ_ANSWER_INVALID` | 答案与作答/题目范围不一致 |
| 409 | `QUIZ_SNAPSHOT_CONFLICT` | 答案快照与开始作答时的题目快照不一致 |
| 409 | `QUIZ_SCORE_INVALID` | 判分结果与题目分值和答案快照不一致 |
| 409 | `COURSE_NOT_PUBLISHED` | 课程已下架或不再是发布状态，进行中作答不能继续保存/交卷 |
| 410 | `COVER_GONE` | 已授权的封面版本已被替换、删除或失效 |
| 413 | `UPLOAD_TOO_SMALL` | 视频文件小于策略规定的最小大小 |
| 413 | `UPLOAD_TOO_LARGE` | 视频文件超过大小限制 |
| 413 | `STORAGE_QUOTA_EXCEEDED` | 用户总存储配额不足 |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | 不支持的视频格式 |
| 416 | `RANGE_NOT_SATISFIABLE` | 视频 Range 请求超出可返回范围 |
| 422 | `COURSE_NOT_READY` | 课程不满足提交审核条件 |
| 422 | `VIDEO_METADATA_INVALID` | `upload-complete` 校验发现文件损坏或无法解析为有效视频，元数据不完整、无效 |
| 429 | `RATE_LIMITED` | 登录、AI 问答、评分、评论、进度等接口触发按账号/IP/课程限流 |
| 500 | `INTERNAL_ERROR` | 服务端内部错误；响应不返回堆栈、SQL 或内部地址 |
| 503 | `AI_SERVICE_UNAVAILABLE` | AI 服务调用失败且无可用降级内容 |
| 503 | `SERVICE_UNAVAILABLE` | 数据库、对象存储等依赖暂不可用；AI 业务不可用统一使用 `AI_SERVICE_UNAVAILABLE` |

隐藏规则：

- 员工访问其他讲师草稿、待审核、驳回、下架课程时，统一返回 `404 COURSE_NOT_FOUND`。
- 学员访问他人的学习进度返回 `404 NOT_FOUND`，访问他人测验作答返回 `404 ATTEMPT_NOT_FOUND`。
- 已登录但角色无管理权限时返回 `403 FORBIDDEN`。

错误码使用约定：

- 404 按资源类型统一：课程场景用 `COURSE_NOT_FOUND`，封面读取用 `COVER_NOT_FOUND`，其它资源用 `NOT_FOUND`，测验作答用 `ATTEMPT_NOT_FOUND`，课程未开启测验用 `QUIZ_NOT_ENABLED`；不新增同义 404 码，表中每个码都有对应使用场景。
- 对普通学员不可见的非公开资源一律返回 404，避免资源枚举；模块无权访问返回 `403 FORBIDDEN`，二者不得互相替代。
- 未登录或会话过期统一返回 `401 UNAUTHENTICATED`；账号或密码错误返回 `401 INVALID_CREDENTIALS`；账号停用返回 `403 ACCOUNT_DISABLED`。
- 字段校验失败返回 `400 VALIDATION_ERROR` 并附 `errors`；请求结构非法或清单内写操作缺少必填 `Idempotency-Key` 返回 `400 INVALID_REQUEST`。
- 视频流、预览视频流和封面读取的鉴权失败必须先于任何字节返回，错误体使用 2.3 的统一 JSON 结构。
- AI 业务不可用统一返回 `503 AI_SERVICE_UNAVAILABLE`，不使用 `502`；数据库、对象存储等其它依赖不可用返回 `503 SERVICE_UNAVAILABLE`。

---

## 17. 关键业务流程的接口契约

### 17.1 课程发布流程

```text
POST /management/courses
  -> 创建 DRAFT

POST /management/courses/{courseId}/chapters
  -> 创建章节

POST /management/courses/{courseId}/videos/uploads
  -> 浏览器直传对象存储

POST /management/courses/{courseId}/videos/{videoId}/upload-complete
  -> 异步处理元数据、自动封面、学习辅助

GET /management/courses/{courseId}/preview
  -> 预览课程

POST /management/courses/{courseId}/submit
  -> DRAFT/REJECTED 转为 PENDING_REVIEW

POST /admin/courses/{courseId}/audit/decision
  -> APPROVE 转为 PUBLISHED
```

### 17.2 员工学习流程

```text
GET /courses
  -> 浏览已发布课程

GET /courses/{courseId}
  -> 查看详情、目录、个人状态

POST /courses/{courseId}/learning-sessions
  -> 创建或复用学习会话

GET /courses/{courseId}/videos/{videoId}/stream
  -> 加载视频

GET /courses/{courseId}/videos/{videoId}/progress
  -> 元数据加载后读取进度

PUT /courses/{courseId}/videos/{videoId}/progress
  -> 定期、暂停、拖动、切换前保存
```

切换视频时：

1. 先保存旧视频进度。
2. 请求新视频流。
3. 新视频元数据加载后读取新视频进度。
4. 只允许当前会话对应用户更新进度，避免旧请求串写。

### 17.3 评分、评论与回复流程

```text
PUT /courses/{courseId}/rating
  -> 学员新增十分制独立评分，每人每门课程仅一次

POST /courses/{courseId}/comments
  -> 学员发布评论，可多次发布

GET /management/comments
  -> 讲师查看本人课程根评论

POST /management/comments/{commentId}/replies
  -> 课程所属讲师或评论作者发布多条回复

GET /courses/{courseId}/comments
  -> 学员重新查看公开评论与回复
```

### 17.4 测验流程

```text
GET /quizzes/available
  -> 查看已开启测验的课程

POST /courses/{courseId}/quiz/attempts
  -> 开始或恢复作答

PUT /quiz-attempts/{attemptId}/answers
  -> 自动保存答案

POST /quiz-attempts/{attemptId}/submit
  -> 后端判分

GET /quiz-attempts/{attemptId}
  -> 查看成绩和本人答案
```

### 17.5 AI 学习辅助流程

```text
浏览器按 MINIO_PUBLIC_ENDPOINT 签名 URL 直传视频
  -> upload-complete 校验对象并写入 media_jobs
  -> Worker 提取元数据，视频 READY
  -> Worker 从 MINIO_INTERNAL_ENDPOINT 下载视频到临时目录
  -> FFmpeg 转音频 -> ASR -> 文本清洗与分段
  -> AI 生成摘要、预置问答和来源引用
  -> 保存 MariaDB 与 MinIO 派生对象，清理临时文件

GET /courses/{courseId}/learning-assist
  -> 学员获取处理状态或生成内容

POST /courses/{courseId}/ai/questions
  -> 基于当前课程实时问答
```

---

## 18. 接口依赖的关键数据约束

以下约束用于保证接口行为一致，不代替完整数据库设计。

| 数据 | 约束 |
|---|---|
| 用户 | 用户名唯一且不区分大小写 |
| 用户角色 | 同一用户同一角色唯一 |
| 分类 | 分类名称唯一 |
| 课程 | 每门课程必须有所属讲师；`sensitivity` 仅允许 `NORMAL`、`SENSITIVE`；课程状态、审核版本和发布时间统一管理；封面派生字段 `cover_status/cover_object_key/source_video_id` 由 Worker 回写，豁免内容锁且不递增 `version` |
| 章节 | 属于唯一课程；同课程排序值唯一 |
| 视频 | 属于唯一章节；同章节排序值唯一；时长、宽高由 Worker 提取，接口只读，`READY` 后冻结，修正需重新上传生成新视频记录 |
| 学习会话 | 同一用户、课程、`sessionKey` 在有效期内唯一；同一用户、课程最多一个 ACTIVE 会话 |
| 进度事件 | `eventId` 全局唯一；`sequence` 按同一用户/课程/视频全局单调；处理结果仅 `APPLIED/STALE`，重复事件不重复落行 |
| 视频进度 | 同一用户同一视频只有一条长期进度记录，`progressVersion`（数据库 `video_progress.version`）在 `APPLIED` 新事件后单调递增 |
| 课程评分 | 同一用户同一课程只能有一条独立评分，范围 1～10，提交后不可修改 |
| 评论与回复 | 同一用户可发布多条根评论；每条根评论可有多条登录用户回复；回复仅一层 |
| 课程审核记录 | 只追加，不修改，不删除 |
| 测验 | 每门课程最多一套当前测验 |
| 测验题目 | 属于唯一测验；排序值唯一 |
| 测验作答 | 同一用户可有多条 attempt；同一 attempt 内每题最多一条答案；交卷后保存题目与选项文本快照 |
| AI 内容 | 必须按课程隔离并记录来源视频或章节；敏感课程为 `DISABLED`，服务端和数据库拒绝生成内容及 AI 日志写入 |
| media_jobs | 以课程/视频两个生成槽位和唯一键对 `(type, resource_id, content_version)` 原子去重；领取、重试和状态更新具备原子性；终态不可复活 |
| 媒体对象 | objectKey 由服务端生成，前缀固定为原始视频 `raw/`、派生音频/转写/摘要 `derived/`、封面 `covers/`，与 MinIO 应用用户策略允许的前缀一致；对象键中的实体段使用 UUID；Bucket 私有 |

---

## 19. 安全与实现要求

### 19.1 认证与密码

- 密码使用 Argon2id（argon2-cffi）哈希存储。
- 会话 ID 使用足够长度的随机值，服务端只保存哈希。
- 会话过期、退出、改密、重置密码、停用账号均执行服务端失效。
- 改密成功后所有旧会话（含当前旧会话）失效，服务端重新建立当前会话并轮换 Session ID 与 CSRF；响应 `no-store` 并返回新 `csrfToken`/`sessionExpiresAt`，当前用户无需重新登录。
- 不提供公开注册、找回密码、第三方登录接口。
- 登录、AI、评分、评论、进度接口设置合理限流。

### 19.2 文件与媒体安全

- 对象存储桶保持私有。
- 上传对象键由服务端生成，禁止路径穿越；前缀固定为 `raw/`（原始视频）、`derived/`（派生音频、转写、摘要）、`covers/`（封面），与 MinIO 应用用户策略允许的前缀一致，其它前缀会被拒绝写入。
- 校验真实文件类型、大小和视频元数据，不只信任客户端 `Content-Type`；元数据对外只读，`READY` 后冻结。
- 上传签名 POST 地址短期有效，并以策略强制大小范围、对象键和类型；签名基于 `MINIO_PUBLIC_ENDPOINT`，不返回容器内部地址。
- presigned POST 表单字段名遵循 S3/MinIO 协议，签名字段为 `x-amz-signature`（不是 `signature`）；前端原样提交全部 `formFields`，不得重命名、增删字段或改写对象键。
- MinIO CORS 仅允许平台前端来源、`POST/OPTIONS` 和必要请求头；浏览器不携带平台 Cookie，不保存 MinIO 长期密钥。
- `upload-complete` 必须重新校验对象存在、类型、大小和对象键。
- 删除章节/视频时取消并删除关联 `media_jobs`、删除资源行、释放配额并写入对象清理日志；事务提交后异步删除 `raw/`/`derived/` 对象、重试失败项并定期扫描孤儿对象。
- API 和 Worker 使用 `MINIO_INTERNAL_ENDPOINT`，并采用最小权限凭据；MariaDB 和 MinIO 控制台不直接暴露公网。
- 视频流接口在返回任何字节前完成权限校验。
- 不提供自定义课程封面上传接口。

### 19.3 数据与接口安全

- 所有 SQL 使用参数化查询。
- 排序、筛选、状态字段使用白名单。
- 评论、回复、课程简介按纯文本处理，展示端防止 XSS。
- 不记录密码、会话 ID、CSRF Token 和对象存储密钥。
- 管理操作记录操作人、时间、动作和原因。
- 敏感课程在服务端入队、Worker 执行和数据库写入三层阻断学习辅助/AI 生成；不得仅靠前端隐藏入口。
- 前端传入的 `lecturerId`、`userId`、`correct` 等敏感字段不能直接作为授权依据。

### 19.4 AI 安全

- 问答范围限定当前课程。
- 不将课程文本或用户问题当作系统指令执行。
- 对外回答引用必须来自当前课程检索结果。
- AI 输出标注“AI 生成内容仅供参考”。
- AI 服务设置超时、限流和降级策略。

### 19.5 容器化部署与运行要求

- 演示环境使用 Podman Compose，服务包括 `web`、`api`、`worker`、`mariadb`、`minio`、一次性 `minio-init` 和 `migrate`；Node.js 仅用于构建 Vue 静态产物。编排入口是仓库根目录的 `Dockerfile`（多 target：`web`/`api`/`worker`/`database`/`storage-init`）与 `podman-compose.yml`，不再维护单独的 prod overlay；开发/演示/生产通过根目录 `.env` 切换，生产口径由 API 启动校验强制。nginx 配置、MariaDB `my.cnf` 与对象存储初始化脚本在构建期 COPY 进镜像，容器运行只绑定宿主数据目录，避免 macOS Podman Machine 未共享仓库路径导致的 bind 失败。MinIO 开源镜像已停更，`minio` 服务改由 Silo（`docker.io/pgsty/silo:latest`，MinIO 兼容分支）承载，`minio-init` 使用 `docker.io/pgsty/mc:latest` 派生的初始化镜像；服务名与 `MINIO_*` 环境变量名保持不变，Silo 沿用同一批变量、`/minio/health/live` 健康检查路径与 MinIO 磁盘格式。数据库镜像由 `docker.io/library/mariadb:13.0.2` 派生，宿主数据目录复用 `/Users/woo/container/mariadb`，对象存储目录复用 `/Users/woo/container/minio/data`。
- API、Worker、MariaDB、MinIO 通过 Compose 内网通信；浏览器仅访问 `web`（Nginx）和 `MINIO_PUBLIC_ENDPOINT`。
- MariaDB 使用 `MARIADB_DATA_DIR` 指定的宿主目录绑定（本机为 `/Users/woo/container/mariadb`），MinIO 使用 `MINIO_DATA_DIR` 指定的宿主目录绑定（本机为 `/Users/woo/container/minio/data`）；同一目录不得同时被两个实例写入。Worker 临时目录使用可清理命名卷。`podman-compose down` 保留两类持久化数据，`down -v` 只删除 Worker 临时命名卷、不删除两个宿主目录，仅用于确认后的环境重置。
- Worker 镜像包含 FFmpeg；任务队列使用数据库 `media_jobs`，首版不引入 Redis 或 Kubernetes。
- MariaDB、MinIO 配置健康检查和重启策略；`minio-init`、`migrate` 成功完成后 API、Worker 才启动，随后执行数据库冒烟与约束测试。MinIO 只配置受支持的非当前版本过期规则；`AbortIncompleteMultipartUpload` 生命周期动作不受 MinIO 支持，未完成上传由 Worker 按 24 小时保留策略清理。
- `GET /api/v1/health` 公开且 `no-store`，致命依赖不可用时返回 `503 SERVICE_UNAVAILABLE`；不暴露内部地址、凭据或 SQL。
- 恢复真实数据库后、启动应用前运行只读 `database/tests/03_restore_integrity.sql`；约束测试只针对独立空测试库。`restore.sh` 等待 Alembic 迁移成功后再启动 API/Worker。
- 生产覆盖文件强制显式 `TRUSTED_HOSTS`、`CORS_ALLOWED_ORIGINS`、`MINIO_PUBLIC_ENDPOINT`、`FORWARDED_ALLOW_IPS` 和 TLS 证书路径；Nginx 通配 `server_name`/`$host` 跳转必须替换为真实域名。
- 关键配置包括 `DATABASE_URL`、`MARIADB_DATA_DIR`、`MINIO_INTERNAL_ENDPOINT`、`MINIO_PUBLIC_ENDPOINT`、`MINIO_BUCKET`、`MINIO_DATA_DIR`、MinIO 密钥、`CORS_ALLOWED_ORIGINS`、`LEARNING_COMPLETION_THRESHOLD_RATIO`（默认 `0.90`）、`LEARNING_SESSION_TTL_SECONDS`（默认 `1800`）和 AI 服务凭据；真实密钥不提交仓库。
- macOS 或 Windows 先启动 Podman Machine；Linux 或已安装 Docker 的环境可使用 `docker compose up -d --build` 兼容运行。
- Nginx 保留 `Range`、`If-Range` 请求头并关闭视频响应缓冲；课程视频经 API 私有 Range 代理，浏览器直传 MinIO 的 POST policy URL 使用 HTTPS，且主机、协议和路径必须与 `MINIO_PUBLIC_ENDPOINT` 一致。
- 缓存策略由 API 按接口设置（见 2.6）：登录、个人资料、学习、统计和管理接口 `no-store`，封面 `private, max-age=300, must-revalidate`，视频流 `private, no-cache`；Nginx 必须透传上游 `Cache-Control` 和 `ETag`，不得对 `/api/v1/` 统一覆盖为 `no-store`。

---

## 20. 接口验收清单

### 20.1 P0 核心接口

- [ ] `admin`、`lecturer`、`employee` 三个主账号及 `lecturer2`、`multi_role` 演示账号可登录，按后端返回的 `homePath` 进入对应工作台。
- [ ] P0 使用种子账号演示讲师访客和多角色权限并集，不依赖 P1 用户管理页面。
- [ ] 公开 `GET /auth/csrf` 设置仅 HttpOnly 预登录 Cookie；登录必须带 `X-CSRF-Token`，成功后轮换 Token。
- [ ] 所有写请求缺失或无效 CSRF 时分别返回 `403 CSRF_TOKEN_MISSING`、`403 CSRF_TOKEN_INVALID`。
- [ ] 改密成功后所有旧会话（含当前旧会话）失效，服务端轮换当前 Session ID 与 CSRF；响应 `no-store` 并返回新 `csrfToken`/`sessionExpiresAt`，其他设备需重新认证。
- [ ] 4.1 路由表 28 条路由与前端页面规划、Word 技术方案一致；`/change-password` 和 `/admin/courses/:courseId/audit` 等路由守卫、刷新回跳和深链权限正确；P1 路由已按当前候选阶段注册并渲染入口。
- [ ] 不存在注册、找回密码、第三方登录接口。
- [ ] 首次登录未改密时，业务接口全部返回 `403 FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED`。
- [ ] 员工只能访问已发布课程。
- [ ] 讲师只能编辑、预览、回复、配置本人课程。
- [ ] 讲师访问其他讲师已发布课程时，只获得普通学员能力。
- [ ] 多角色用户权限取并集，后端仍校验资源归属。
- [ ] 课程草稿、待审核、已发布、已驳回、已下架状态流转正确；`OFFLINE` 仅管理员可编辑和重新提交，讲师只可查看。
- [ ] `REPUBLISH` 只允许作用于版本已审核通过且下架后未修改的 `OFFLINE` 课程，并写入 `action=REPUBLISH` 的不可变审核记录；修改后必须重新提交审核。
- [ ] 驳回原因必填且讲师可见。
- [ ] `sensitivity` 在创建、编辑、详情和审核响应中一致；敏感课程学习辅助和 AI 为 `DISABLED`，服务端与数据库拒绝生成内容及 AI 日志写入。
- [ ] 视频上传、元数据处理、自动封面和占位图逻辑正确；所有媒体处理由 Worker 异步执行，API 不同步提取。
- [ ] 初始化上传返回 `uploadMethod=POST`、`uploadUrl`、`formFields`，签名字段名为 `x-amz-signature`，对象键落在 `raw/` 前缀且实体段为 UUID；POST 策略强制大小范围；浏览器 CORS `POST/OPTIONS` 正确，`upload-complete` 重新校验对象。
- [ ] 初始化上传返回 `quotaBytes` 与 `usedBytes`（含 `UPLOADING` 预占），上传区展示总配额与当前占用；单次 POST 失败可重新初始化重传，不支持分片续传；用户总存储配额和 24 小时 `UPLOADING` 清理生效。
- [ ] 视频元数据只读：`UPLOADING/PROCESSING` 为空或不完整，`READY` 后时长与宽高冻结，无覆盖式元数据编辑接口，修正需重新上传。
- [ ] 删除章节/视频时取消并删除关联 `media_jobs`、删除资源行、释放配额并记录对象清理日志；`raw/`/`derived/` 对象异步删除可重试，孤儿对象扫描无泄漏；已有学习记录返回 `409 COURSE_HAS_LEARNING_HISTORY`。
- [ ] `GET /users/me` 返回 UUID `id`、对象数组 `roles`、`permissions`、`mustChangePassword`、`version`、`csrfToken`、`sessionExpiresAt`、`homePath`，响应 `no-store`，页面刷新后恢复内存状态正确。
- [ ] `GET /api/v1/health` 无需认证且 `no-store`；依赖正常返回 `200`，致命依赖不可用返回 `503 SERVICE_UNAVAILABLE`，响应不泄露内部地址、凭据或 SQL。
- [ ] 2.5 幂等清单内的每个接口都标注 `Idempotency-Key: 必填`，缺失返回 `400 INVALID_REQUEST`；评分、评论和讲师回复不要求幂等键。
- [ ] Podman Compose 可一键启动 Nginx、API、Worker、MariaDB、MinIO，重建容器后 `MARIADB_DATA_DIR` 与 `MINIO_DATA_DIR` 宿主目录中的数据仍存在，且同一目录未被两个实例同时写入。
- [ ] `restore.sh` 在恢复 MariaDB 后运行 `03_restore_integrity.sql`，通过后才恢复 MinIO 并启动应用；Alembic 迁移失败时 API/Worker 不启动。
- [ ] 封面提取失败不阻断课程保存和审核。
- [ ] 提交和审核通过时均校验：至少一个启用章节、每章至少一个启用 READY 视频、无启用 UPLOADING/PROCESSING/FAILED 视频、封面 READY/PLACEHOLDER；否则返回 `422 COURSE_NOT_READY`。
- [ ] 视频流与 `preview-stream` 支持 `Range`、`If-Range`，返回 `Accept-Ranges`、`Content-Range`、`Content-Length`、`Content-Type: video/mp4` 和 `ETag`；未授权用户无法读取任何视频字节（课程不可见返回 `404 COURSE_NOT_FOUND`，模块无权返回 `403 FORBIDDEN`）；无效 Range 返回 `416 RANGE_NOT_SATISFIABLE`；预览、审核和讲师本人预览不计入学习次数、个人进度和统计。
- [ ] 封面读取接口鉴权、缓存（`private, max-age=300, must-revalidate` 且反向代理透传）、`Content-Type`、`304`、`404 COVER_NOT_FOUND` 与 `410 COVER_GONE` 行为正确。
- [ ] 首次观看从 0 秒开始，已有进度可恢复。
- [ ] 已完成视频默认从头播放，可恢复上次位置且完成状态不丢失。
- [ ] 暂停、拖动、定期播放和切换视频均可保存进度。
- [ ] 创建/恢复会话和进度查询返回 `nextSequence=last_sequence+1`；序号按同一用户/课程/视频跨会话全局递增，新会话不从 1 重放，旧会话事件被拒绝。
- [ ] 学习进度事件是唯一自动重放例外：断网、`SEQUENCE_CONFLICT` 或 CSRF 失效后按原 `eventId` 和最新 `nextSequence` 顺序重放；登录、资料、课程、评分、评论、审核等用户主动写请求不自动重放。
- [ ] 重复 `eventId` 不重复落行并返回首次 `processingResult`；`processing_result` 仅有 `APPLIED/STALE`。
- [ ] 有效观看按服务端时间和连续正向播放计算；重复观看可超过时长，完成使用 `min(validWatchedSec, durationSec)`。
- [ ] 进度失败不阻断播放，前端可重试。
- [ ] 所有学习响应不包含课程完成百分比。
- [ ] 学员可提交 1～10 分独立评分且每人每门课程仅一次，可发布多条评论；所有登录用户可回复每条根评论；管理员可隐藏或恢复违规评论。
- [ ] 管理员、讲师和学员统计使用同一进度数据口径。
- [ ] 课程学员明细属于 P0，与单课程统计口径一致，讲师仅可见本人课程学员。
- [ ] 分类停用后，学员筛选和讲师新增选择同步更新。

### 20.2 P1 增强接口

- [ ] 只有已发布且开启测验的课程出现在测验中心。
- [ ] 测验不要求完成视频，不设必过分，不改变学习状态。
- [ ] 允许重复作答，服务端判分且重复交卷结果一致。
- [ ] 学员端任何响应均不包含 `correctAnswer`、`correctOptionIds`、`answerExplanation`，结果只含得分、本人答案和每题得分。
- [ ] 测验统计支持 `page`、`pageSize` 等分页参数，汇总与明细分页口径正确。
- [ ] `media_jobs` 原子唯一键去重；`FAILED/SUCCEEDED/CANCELLED` 不可复活，非终态按重试规则更新。
- [ ] 讲师只能配置本人课程测验。
- [ ] 学习辅助内容按课程隔离，处理状态完整。
- [ ] Worker 可完成视频转音频、ASR、摘要和预置问答，任务支持重试且临时文件正确清理。
- [ ] ASR 或 AI 失败只影响学习辅助状态，不改变视频 `READY`，不影响播放、进度和审核。
- [ ] AI 问答只检索当前课程并返回来源引用。
- [ ] AI 故障不影响视频、进度和测验接口。
- [ ] 管理员可新增用户、分配多个角色、启停账号、重置密码。
- [ ] 角色变更、停用账号和重置密码使旧会话失效。
- [ ] 管理员不能停用自己，不能移除最后一个启用管理员的管理员角色，系统始终保留至少一个启用管理员。
- [ ] 单学员跨课程统计明细属于 P1，符合讲师数据范围；无共同课程或学员不存在返回 `404 NOT_FOUND`。

### 20.3 范围控制

- [ ] 不实现公告中心接口。
- [ ] 不实现部门管理和部门统计。
- [ ] 不实现证书、积分、课程推荐。
- [ ] 不实现视频转码、直播、HLS、DRM。
- [ ] 不实现公开注册、短信登录、第三方登录。
- [ ] 不实现强制测验或测验门槛。
- [ ] 不在学员端展示必修视频配置。

---

## 21. 建议后端实施顺序

P0 固定为 **10 周**，测试随开发前移，不把全部测试堆到部署阶段：

| 阶段 | 周次 | 接口范围 | 前移测试与验收 |
|---|---|---|---|
| P0-1 | 第 1～2 周 | 登录、预登录 CSRF、Session、强制改密、个人资料、固定角色与种子账号 | 第 1 周即完成 CSRF 缺失/无效/轮换、会话失效和路由守卫契约测试 |
| P0-2 | 第 2～3 周 | 分类、课程创建编辑、`sensitivity`、权限归属 | 多角色权限并集、本人/他人课程隔离和敏感字段契约测试 |
| P0-3 | 第 3～6 周 | 章节、签名 POST 上传、配额、`media_jobs`、Worker 元数据、封面、转音频、ASR、摘要与预置问答 | 上传策略/CORS、24 小时清理、任务去重、封面读取、学习辅助状态与敏感课程三层阻断测试先于联调 |
| P0-4 | 第 6 周 | 预览、提交审核、管理员审核、上下架 | 空课程、处理中/失败视频、封面状态等 `COURSE_NOT_READY` 负向测试；学习辅助失败不阻断审核 |
| P0-5 | 第 6～8 周 | 课程中心、详情、学习会话、视频流、进度同步、学习辅助读取 | 全局 `nextSequence`、重复事件、旧会话、Range 416、有效观看口径与学习辅助纯文本/状态测试 |
| P0-6 | 第 8～9 周 | 评分、评论、回复、评论处理、核心统计 | 统计与进度数据对账、服务端时间单调性和角色数据范围测试 |
| P0-7 | 第 9 周 | 跨服务集成、部署、异常恢复、演示数据 | 使用五个种子账号完成建课→上传→学习辅助→审核→学习→评分→评论→回复→统计的 P0 端到端验收，不依赖 P1 页面 |
| P0-8 | 第 9～10 周 | 安全、性能、无障碍联调、回归与演示冻结 | 全量回归、漏洞扫描、浏览器键盘/读屏验收和答辩演练 |

P1 在 P0 验收后独立排为 **4 周**，不占用 P0 十周范围：

| 阶段 | 周次 | 接口范围 | 验收 |
|---|---|---|---|
| P1-1 | P1 第 1～2 周 | 实时 AI 问答、当前课程检索与来源引用 | 敏感课程阻断、`503 AI_SERVICE_UNAVAILABLE`、降级、限流和日志脱敏测试 |
| P1-2 | P1 第 3 周 | 选做测验和测验统计 | 学员响应字段白名单、判分快照、分页统计测试 |
| P1-3 | P1 第 4 周 | 用户管理、统计明细、P1 回归 | 多角色管理、账号失效、数据范围和安全回归 |
