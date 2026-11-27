# P0-13B 私有视频 Range 流

| 项目 | 内容 |
|---|---|
| 父任务 | P0-13 学习会话与视频流后端 |
| 父任务依赖 | P0-08、P0-11 |
| 波次 / 执行域 | W4 / BE |
| 开发前置 | P0-04B |
| 联调前置 | P0-08B、P0-09B |
| 必读契约 | API §2.6、§8.7、§9.6；数据库 `courses`、`course_chapters`、`videos`；Nginx Range 配置 |

## 目标

实现学员流和讲师/管理员预览流，先鉴权再读取 MinIO 私有对象，正确返回单段 Range、条件请求和错误响应。学习会话创建/替代由 P0-13A 承接。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/video_stream.py`
- `elp-api/app/services/video_stream.py`
- `elp-api/app/services/video_access.py`
- `elp-api/app/services/range_parser.py`
- `elp-api/tests/test_video_stream*.py`
- `elp-api/tests/test_range_parser*.py`

只读或禁改：

- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`app/db/session.py`。
- P0-04B/P0-06A/P0-08B/P0-09B/P0-13A 的文件。
- Nginx 共享配置：先验证既有配置；如需修改，交整合所有者处理。
- 数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] `GET /courses/{courseId}/videos/{videoId}/stream` 校验 Session、`course:learn`、课程发布状态、视频归属、启用和 READY 状态。
- [ ] `GET /management/courses/{courseId}/videos/{videoId}/preview-stream` 仅允许本人讲师或管理员，允许非公开课程，不计学习数据。
- [ ] 鉴权失败不得读取对象或返回任何视频字节；不可见课程 `404 COURSE_NOT_FOUND`，视频不可用 `404 NOT_FOUND`，无权限 `403`，未登录 `401`。
- [ ] 使用 `MINIO_INTERNAL_ENDPOINT` 流式读取，不把内部地址、对象键或长期密钥返回浏览器。
- [ ] 支持无 Range、`bytes=start-end`、`bytes=start-`、`bytes=-suffix`；多段 Range 返回 `416`。
- [ ] `If-Range` 不匹配时忽略 Range 并返回 `200` 完整资源。
- [ ] 返回 `Accept-Ranges`、`Content-Range`、`Content-Length`、`Content-Type: video/mp4`、`ETag`、`Cache-Control: private, no-cache`。
- [ ] `416` 返回 `Content-Range: bytes */{总长度}` 且无视频字节；成功响应为二进制，不使用 JSON 包络。
- [ ] ETag 由视频 ID 和内容版本派生；重新上传生成新视频记录后变化。
- [ ] 验证 Nginx 保留 `Range/If-Range` 并关闭视频响应缓冲，不覆盖上游缓存头。

## 验收要求

工作包完成定义：

- 200/206/416、Range 边界、`If-Range`、响应头和零字节鉴权失败测试通过。
- 学员流与预览流权限、READY/启用/归属校验和预览不写学习数据通过。
- P0-08B、P0-09B 合并并联调后，工作包才可完成。

父任务验收原文：

> 30 分钟内同键复用；新会话替代旧会话；200/206/416、`Content-Range`、`Accept-Ranges` 正确；未授权不返回任何字节

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_video_stream*.py tests/test_range_parser*.py -q
uv run ruff check app tests/test_video_stream*.py tests/test_range_parser*.py
uv run mypy app
```

单元测试使用 botocore Stubber 或等价对象桩；集成测试使用独立 MinIO 测试 Bucket，覆盖真实 206/416、鉴权失败零字节、`If-Range`、预览隔离和 Nginx 透传。

交付报告：

```text
工作包：P0-13B
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
集成验证：独立 MinIO Range/鉴权/预览隔离
代理验证：Nginx Range 与缓存头透传
遗留问题：无 / 具体说明
```
