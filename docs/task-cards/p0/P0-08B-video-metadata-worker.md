# P0-08B 视频元数据 Worker

| 项目 | 内容 |
|---|---|
| 父任务 | P0-08 Worker 元数据、自动封面与学习辅助 |
| 父任务依赖 | P0-06、PR-06 |
| 波次 / 执行域 | W6 / WRK |
| 开发前置 | P0-08A |
| 联调前置 | P0-06B |
| 必读契约 | API §9.8、§5.4、§19.2；数据库 `videos` READY/冻结触发器、`media_jobs` |

## 目标

实现异步 FFprobe 元数据提取，成功写入 READY 与时长/宽/高，失败只影响视频处理状态，不阻塞后续独立媒体任务。

## 文件边界

可新建或修改：

- `elp-api/app/services/media/metadata.py`
- `elp-api/app/services/media/ffmpeg.py`
- `elp-api/tests/test_video_metadata*.py`

只读或禁改：

- P0-08A 队列/心跳/清理、P0-06B 上传和 `models/media_job.py`。
- P0-08C 封面、P0-08D 转写、P0-08E 学习辅助文件。
- `app/core/config.py`、数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 从 `MINIO_INTERNAL_ENDPOINT` 流式下载原始视频到 Worker 临时目录，不把完整视频读入内存。
- [ ] 使用 ffprobe 获取时长、宽度、高度和必要编码信息；校验均为正数且文件可解析。
- [ ] 在同一事务把视频从 `PROCESSING` 置为 `READY`，写入 `durationSec/width/height`，清空 `failure_reason`。
- [ ] READY 后时长/宽/高冻结，状态不得回退为 `FAILED/PROCESSING/UPLOADING`。
- [ ] 元数据失败且视频尚未 READY 时置为 `FAILED`，写入脱敏失败原因；不得把 AI/ASR/封面失败写成视频失败。
- [ ] READY 后通过队列接口创建封面任务；普通课程创建学习辅助任务，敏感课程只允许元数据和封面。
- [ ] 任务幂等、重试和终态遵循 P0-08A；临时文件在成功/失败/取消路径清理。
- [ ] API 请求线程不调用 ffprobe 或 FFmpeg。

## 验收要求

工作包完成定义：

- 正常 MP4、损坏文件、非 MP4、超时、重试和重复任务测试通过。
- READY 写入、元数据冻结、失败不回退和下游任务触发正确。
- P0-06B 上传联调完成后，工作包才可完成。

父任务验收原文：

> API 不同步处理媒体；`READY` 后时长/宽/高冻结且不可回退为 `FAILED`；封面派生字段可在 `PENDING_REVIEW/PUBLISHED` 回写且不递增 `version`；封面失败使用占位图或保留旧封面；封面接口鉴权、ETag、404/410 行为正确，`Cache-Control: private, max-age=300, must-revalidate` 经反向代理透传不被覆盖；普通课程异步生成学习辅助并带来源与“AI 生成内容仅供参考”；敏感课程在 API、Worker、数据库三层阻断且不写 AI 日志；ASR/摘要/预置问答失败只影响学习辅助状态，不阻断审核、播放或进度保存；临时文件清理、任务幂等与 `raw/`/`derived/` 孤儿对象重试清理通过

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_video_metadata*.py -q
uv run ruff check app tests/test_video_metadata*.py
uv run mypy app
```

至少使用真实小 MP4 和 ffprobe 夹具验证：READY、宽高时长、损坏文件、重复任务、冻结、失败原因脱敏、临时文件清理。

交付报告：

```text
工作包：P0-08B
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
媒体验证：真实 ffprobe、READY、冻结、失败路径
联调记录：P0-06B 上传 → 元数据 → 下游任务
遗留问题：无 / 具体说明
```
