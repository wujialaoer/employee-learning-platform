# P0-08C 自动封面与封面读取

| 项目 | 内容 |
|---|---|
| 父任务 | P0-08 Worker 元数据、自动封面与学习辅助 |
| 父任务依赖 | P0-06、PR-06 |
| 波次 / 执行域 | W6 / WRK/BE |
| 开发前置 | P0-08A |
| 联调前置 | P0-08B、P0-04B |
| 必读契约 | API §5.6、§9.10、§9.11、§2.6；数据库封面派生字段与发布门槛触发器 |

## 目标

实现首个有效视频封面提取、占位图、刷新接口和鉴权读取，支持版本化 coverId、ETag/304、404/410 和私有缓存透传。

## 文件边界

可新建或修改：

- `elp-api/app/services/media/covers.py`
- `elp-api/app/services/cover_tokens.py`
- `elp-api/app/api/v1/files.py`
- `elp-api/tests/test_covers*.py`

只读或禁改：

- P0-08A 队列、P0-08B 元数据、P0-04B 课程服务、P0-06B 幂等服务。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、Nginx 共享配置。
- 数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `POST /management/courses/{courseId}/cover/refresh` 要求 `Idempotency-Key`，只创建/复用 `COVER_EXTRACT` 任务并返回 202。
- [ ] 只从首个有效视频提取封面，不接受图片上传；对象键由服务端生成并使用 `covers/` 前缀。
- [ ] 使用 FFmpeg 提取 JPEG；失败时保留旧封面，无旧封面时使用 `PLACEHOLDER`。
- [ ] 成功回写 `cover_status/cover_object_key/source_video_id`，在 `PENDING_REVIEW/PUBLISHED` 下不递增课程 `version`。
- [ ] 锁定状态处理期间不得回写 `PENDING`，必须保持 `READY/PLACEHOLDER`；成功后原子替换。
- [ ] `GET /files/course-covers/placeholder` 固定路由优先于动态 `{coverId}`，返回 SVG 占位图。
- [ ] 动态封面按课程访问权鉴权；不可见或不存在返回 `404 COVER_NOT_FOUND`，旧 coverId 失效返回 `410 COVER_GONE`。
- [ ] coverId 是绑定课程、对象键、来源视频和版本的不透明令牌；前端不得拼接 MinIO 地址。
- [ ] 返回 `Content-Type`、`ETag` 和 `Cache-Control: private, max-age=300, must-revalidate`；条件请求命中返回 304。
- [ ] 占位图可用 `private, max-age=3600`；Nginx 不得覆盖上游缓存头。

## 验收要求

工作包完成定义：

- 封面提取、失败保留/占位、刷新幂等、锁定状态回写和版本不变测试通过。
- 鉴权、ETag/304、404/410、缓存头和 Nginx 透传通过联调。
- P0-08B、P0-04B 合并并联调后，工作包才可完成。

父任务验收原文：

> API 不同步处理媒体；`READY` 后时长/宽/高冻结且不可回退为 `FAILED`；封面派生字段可在 `PENDING_REVIEW/PUBLISHED` 回写且不递增 `version`；封面失败使用占位图或保留旧封面；封面接口鉴权、ETag、404/410 行为正确，`Cache-Control: private, max-age=300, must-revalidate` 经反向代理透传不被覆盖；普通课程异步生成学习辅助并带来源与“AI 生成内容仅供参考”；敏感课程在 API、Worker、数据库三层阻断且不写 AI 日志；ASR/摘要/预置问答失败只影响学习辅助状态，不阻断审核、播放或进度保存；临时文件清理、任务幂等与 `raw/`/`derived/` 孤儿对象重试清理通过

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_covers*.py -q
uv run ruff check app tests/test_covers*.py
uv run mypy app
```

至少覆盖：真实封面提取、无有效视频、失败占位、旧封面保留、锁定回写、coverId、ETag/304、404/410、缓存头、Nginx 透传和对象前缀。

交付报告：

```text
工作包：P0-08C
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
媒体/API 联调：封面、占位图、ETag、304、404/410
代理验证：私有缓存头透传
遗留问题：无 / 具体说明
```
