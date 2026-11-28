# P0-21A 安全回归证据

日期：2026-11-28

## 已执行

```bash
cd elp-api
uv run pytest tests/test_auth_backend.py tests/test_profile.py tests/test_course_access.py \
  tests/test_courses.py tests/test_course_audit.py tests/test_progress_api.py \
  tests/test_progress_events.py tests/test_learning_assist.py tests/test_video_stream.py \
  tests/test_video_stream_service.py tests/test_video_uploads.py tests/test_media_queue.py \
  tests/test_object_cleanup.py -q
# 194 passed

cd ../elp-web
npm test -- tests/unit/auth-api.spec.ts tests/unit/auth-components.spec.ts \
  tests/unit/auth-form.spec.ts tests/unit/auth-redirect.spec.ts tests/unit/client.spec.ts \
  tests/unit/permission.spec.ts tests/unit/router.spec.ts tests/unit/profile.spec.ts \
  tests/unit/course-reviews.spec.ts tests/unit/learning-assist.spec.ts \
  tests/unit/admin-reviews.spec.ts tests/unit/admin-course-management.spec.ts \
  tests/unit/progress-sync.spec.ts
# 153 passed
```

覆盖：Session/CSRF 缺失与无效、登录轮换、强制改密、权限并集、资源归属、非公开 404/模块 403、Range 鉴权零字节、eventId/sequence/会话冲突、敏感课程 API/Worker/数据库阻断、纯文本 XSS、安全回跳、Token 不落存储、无 P1 路由。

仓库文本扫描：私钥、AWS Access Key、OpenAI 风格 Key、Bearer Token 模式均为 0 命中； `.env`、二进制、依赖目录不纳入扫描。前端 `src/**/*.vue` 的 `v-html`、`progressPercent`、`completionRate` 扫描均为 0 命中。

## 未执行

- 五账号认证态浏览器登录、键盘与读屏矩阵。
- 真实日志采集后的密码/哈希/Session/CSRF/MinIO/AI Key 脱敏复核。
- 生产 Nginx/CORS 与外部 ASR/AI 真实凭据环境。

结论：自动化安全回归通过；浏览器与生产环境项不得标记完成。高危缺陷 0（已执行范围内）。
