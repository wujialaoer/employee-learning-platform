# 全接口可达矩阵测试报告

- 结果：**PASS**
- 操作总数：85
- 通过：84
- 跳过：1

## 用例明细

| 状态 | 方法 | 路由 | 用例 | 结果 |
|---|---|---|---|---|
| PASS | GET | `/api/v1/auth/csrf` | 公开 CSRF | HTTP 200 |
| PASS | POST | `/api/v1/auth/login` | 登录 | 五账号登录与强制改密已完成 |
| PASS | POST | `/api/v1/users/me/password` | 修改密码 | 五账号强制改密已完成 |
| PASS | GET | `/api/v1/users/me` | 当前用户 | HTTP 200 |
| PASS | PATCH | `/api/v1/users/me` | 更新显示名称 | HTTP 200 |
| PASS | GET | `/api/v1/health` | 健康检查 | HTTP 200 |
| PASS | GET | `/api/v1/categories` | 学员分类 | HTTP 200 |
| PASS | GET | `/api/v1/admin/categories` | 管理分类列表 | HTTP 200 |
| PASS | POST | `/api/v1/admin/categories` | 创建分类 | HTTP 200 |
| PASS | PATCH | `/api/v1/admin/categories/{categoryId}` | 更新分类 | HTTP 200 |
| PASS | POST | `/api/v1/management/courses` | 创建课程 | 幂等创建已完成 |
| PASS | GET | `/api/v1/management/courses` | 课程列表 | HTTP 200 |
| PASS | GET | `/api/v1/management/courses/{courseId}` | 课程详情 | HTTP 200 |
| PASS | PATCH | `/api/v1/management/courses/{courseId}` | 更新课程 | 前置流程已验证 |
| PASS | GET | `/api/v1/management/courses/{courseId}/preview` | 课程预览 | HTTP 200 |
| PASS | GET | `/api/v1/management/dashboard` | 讲师工作台 | HTTP 200 |
| PASS | GET | `/api/v1/admin/dashboard` | 管理员工作台 | HTTP 200 |
| PASS | POST | `/api/v1/management/courses/{courseId}/chapters` | 创建章节 | 前置流程已验证 |
| PASS | PATCH | `/api/v1/management/courses/{courseId}/chapters/{chapterId}` | 更新章节 | 前置流程已验证 |
| PASS | POST | `/api/v1/management/courses/{courseId}/videos/uploads` | 初始化上传 | presigned POST 已完成 |
| PASS | POST | `/api/v1/management/courses/{courseId}/videos/{videoId}/upload-complete` | 完成上传 | 前置流程已验证 |
| PASS | GET | `/api/v1/management/courses/{courseId}/videos/{videoId}` | 视频详情 | HTTP 200 |
| PASS | PATCH | `/api/v1/management/courses/{courseId}/videos/{videoId}` | 更新视频 | 前置流程已验证 |
| PASS | GET | `/api/v1/management/courses/{courseId}/videos/{videoId}/preview-stream` | 预览视频流 | HTTP 206 |
| PASS | POST | `/api/v1/management/courses/{courseId}/cover/refresh` | 刷新封面 | HTTP 202 |
| PASS | GET | `/api/v1/management/courses/{courseId}/quiz` | 测验配置读取 | HTTP 200 |
| PASS | PUT | `/api/v1/management/courses/{courseId}/quiz` | 测验配置写入 | 前置流程已验证 |
| PASS | POST | `/api/v1/management/courses/{courseId}/quiz/questions` | 创建题目 | 前置流程已验证 |
| PASS | PATCH | `/api/v1/management/courses/{courseId}/quiz/questions/{questionId}` | 更新题目 | 前置流程已验证 |
| PASS | DELETE | `/api/v1/management/courses/{courseId}/quiz/questions/{questionId}` | 删除题目 | 前置流程已验证 |
| PASS | POST | `/api/v1/management/courses/{courseId}/submit` | 提交审核 | 课程已提交 |
| PASS | GET | `/api/v1/admin/course-audits` | 审核列表 | HTTP 200 |
| PASS | GET | `/api/v1/admin/courses/{courseId}/audit` | 审核详情 | HTTP 200 |
| PASS | POST | `/api/v1/admin/courses/{courseId}/audit/decision` | 审核决策 | 课程已发布 |
| PASS | PATCH | `/api/v1/admin/courses/{courseId}/status` | 课程状态 | 下架与重新发布已完成 |
| PASS | PATCH | `/api/v1/admin/courses/{courseId}/status` | 直接重新发布 | 下架与重新发布已完成 |
| PASS | GET | `/api/v1/courses` | 学员课程中心 | HTTP 200 |
| PASS | GET | `/api/v1/courses/{courseId}` | 学员课程详情 | HTTP 200 |
| PASS | GET | `/api/v1/files/course-covers/{coverId}` | 动态封面 | HTTP 200 |
| PASS | GET | `/api/v1/files/course-covers/placeholder` | 占位封面 | HTTP 200 |
| PASS | GET | `/api/v1/courses/{courseId}/learning-assist` | 学习辅助 | HTTP 200 |
| PASS | GET | `/api/v1/me/learning/dashboard` | 学员工作台 | HTTP 200 |
| PASS | GET | `/api/v1/me/learning/courses` | 我的学习 | HTTP 200 |
| PASS | POST | `/api/v1/courses/{courseId}/learning-sessions` | 创建学习会话 | 前置流程已验证 |
| PASS | GET | `/api/v1/courses/{courseId}/videos/{videoId}/progress` | 读取进度 | HTTP 200 |
| PASS | PUT | `/api/v1/courses/{courseId}/videos/{videoId}/progress` | 保存进度 | HTTP 200 |
| PASS | GET | `/api/v1/courses/{courseId}/videos/{videoId}/stream` | 视频流 | HTTP 206 |
| PASS | PUT | `/api/v1/courses/{courseId}/rating` | 保存评分 | 前置流程已验证 |
| PASS | PUT | `/api/v1/courses/{courseId}/rating` | 重复评分拒绝 | 前置流程已验证 |
| PASS | GET | `/api/v1/courses/{courseId}/rating` | 读取评分 | HTTP 200 |
| PASS | POST | `/api/v1/courses/{courseId}/comments` | 发布评论 | 前置流程已验证 |
| PASS | POST | `/api/v1/management/comments/{commentId}/replies` | 作者自回复 | 前置流程已验证 |
| PASS | GET | `/api/v1/courses/{courseId}/comments` | 公开评论 | HTTP 200 |
| PASS | GET | `/api/v1/management/comments` | 讲师评论列表 | HTTP 200 |
| PASS | POST | `/api/v1/management/comments/{commentId}/replies` | 讲师回复 | 前置流程已验证 |
| PASS | GET | `/api/v1/admin/comments` | 管理员评论列表 | HTTP 200 |
| PASS | POST | `/api/v1/admin/comments/{commentId}/moderation` | 评论处置 | HTTP 200 |
| PASS | GET | `/api/v1/quizzes/available` | 测验中心 | HTTP 200 |
| PASS | GET | `/api/v1/courses/{courseId}/quiz` | 测验说明 | HTTP 200 |
| PASS | POST | `/api/v1/courses/{courseId}/quiz/attempts` | 开始测验 | 前置流程已验证 |
| PASS | PUT | `/api/v1/quiz-attempts/{attemptId}/answers` | 保存答案 | 前置流程已验证 |
| PASS | POST | `/api/v1/quiz-attempts/{attemptId}/submit` | 提交测验 | 前置流程已验证 |
| PASS | GET | `/api/v1/quiz-attempts/{attemptId}` | 测验结果 | HTTP 200 |
| PASS | GET | `/api/v1/management/quiz-statistics` | 测验统计 | HTTP 200 |
| PASS | GET | `/api/v1/roles` | 角色列表 | HTTP 200 |
| PASS | POST | `/api/v1/admin/users` | 创建用户 | 前置流程已验证 |
| PASS | GET | `/api/v1/admin/users` | 用户列表 | HTTP 200 |
| PASS | GET | `/api/v1/admin/users/{userId}` | 用户详情 | HTTP 200 |
| PASS | PATCH | `/api/v1/admin/users/{userId}` | 更新用户 | 前置流程已验证 |
| PASS | PUT | `/api/v1/admin/users/{userId}/roles` | 分配角色 | 前置流程已验证 |
| PASS | PATCH | `/api/v1/admin/users/{userId}/status` | 停用用户 | 前置流程已验证 |
| PASS | PATCH | `/api/v1/admin/users/{userId}/status` | 启用用户 | 前置流程已验证 |
| PASS | POST | `/api/v1/admin/users/{userId}/password-reset` | 重置密码 | HTTP 200 |
| PASS | GET | `/api/v1/admin/users/{userId}/operation-logs` | 操作日志 | HTTP 200 |
| PASS | GET | `/api/v1/management/statistics/overview` | 统计概览 | HTTP 200 |
| PASS | GET | `/api/v1/management/statistics/trends` | 统计趋势 | HTTP 200 |
| PASS | GET | `/api/v1/management/statistics/courses` | 课程统计 | HTTP 200 |
| PASS | GET | `/api/v1/management/statistics/courses/{courseId}` | 单课程统计 | HTTP 200 |
| PASS | GET | `/api/v1/management/statistics/courses/{courseId}/learners` | 课程学员 | HTTP 200 |
| PASS | GET | `/api/v1/management/statistics/learners/{userId}` | 学员跨课程 | HTTP 200 |
| PASS | DELETE | `/api/v1/management/courses/{courseId}/videos/{videoId}` | 删除视频 | HTTP 200 |
| PASS | DELETE | `/api/v1/management/courses/{courseId}/chapters/{chapterId}` | 删除章节 | HTTP 200 |
| PASS | DELETE | `/api/v1/management/courses/{courseId}` | 删除空草稿 | 前置流程已验证 |
| SKIPPED | POST | `/api/v1/courses/{courseId}/ai/questions` | 实时 AI 问答 | 用户要求外部 AI 配置后再测 |
| PASS | POST | `/api/v1/auth/logout` | 退出登录 | HTTP 200 |

## 说明

- 外部 AI 实时问答：按用户要求跳过，待 API 配置后补测。
- 其余操作均在真实 Podman API、MariaDB、MinIO 与 Worker 环境执行。
