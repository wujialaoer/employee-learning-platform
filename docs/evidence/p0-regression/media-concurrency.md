# P0-21B 媒体与并发回归证据

日期：2026-11-28

## 已执行

- `uv run pytest tests/test_video_stream.py tests/test_video_stream_service.py -q`：12 passed。
- `uv run pytest tests/test_progress_events.py tests/test_progress_api.py tests/test_progress_policy.py -q`：22 passed。
- `P0_INTEGRATION=1 uv run pytest tests/integration/test_p0_flow.py tests/integration/test_p0_recovery.py -q`：2 passed。
- 独立 `mariadb:13.0.2` 与 MinIO latest，tmpfs 数据，测试 Bucket `elp-p0-media`；临时容器已停止并自动清理。

覆盖：200/206/416、suffix、If-Range、非法/多段、响应头、鉴权零字节；presigned POST、失败后新幂等键重传、配额释放、孤儿对象清理；并发同序号、重复 eventId、STALE、超前序号、跨会话、完成不回退；Worker 领取、租约重试、终态失败、封面占位、ASR/AI 失败降级、READY 视频不受影响。

真实联调缺陷：异步工作线程中 MinIO 可能忽略 Range，导致 206 携带完整对象。已增加 API 有界读取器，并补充“上游返回完整对象”的单元回归；最终代码上集成 2 项复跑通过。

## 未执行

- 浏览器 CORS 预检：当前 MinIO `PutBucketCORS` 返回 `NotImplemented`。
- Nginx Range/If-Range/缓存头真实透传。
- 大文件与高并发压测（未授权硬阈值，且本机未提供生产规模数据）。

结论：已执行媒体/并发回归通过；CORS/Nginx/规模压测保留为验收阻塞。
