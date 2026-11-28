# P0-08D 转音频与 ASR Worker

| 项目 | 内容 |
|---|---|
| 父任务 | P0-08 Worker 元数据、自动封面与学习辅助 |
| 父任务依赖 | P0-06、PR-06 |
| 波次 / 执行域 | W6 / WRK |
| 开发前置 | P0-08A |
| 联调前置 | P0-08B |
| 必读契约 | API §12.2、§19.4；数据库敏感课程 AI 约束、`media_jobs`；Q-02 |

## 目标

实现视频转音频、ASR 适配、转写清洗分段和临时文件清理，为摘要/预置问答提供稳定转写输入。

## 文件边界

可新建或修改：

- `elp-api/app/services/media/transcription.py`
- `elp-api/app/services/media/audio.py`
- `elp-api/app/services/providers/asr.py`
- `elp-api/tests/test_transcription*.py`

只读或禁改：

- P0-08A 队列、P0-08B 元数据、P0-08E 摘要/问答文件。
- `app/core/config.py`、`.env`、数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 仅对普通课程执行；API 入队后 Worker 执行前再次检查 `courses.sensitivity`，敏感课程立即终止且不写 AI 日志。
- [ ] 使用 FFmpeg 输出 16kHz 单声道 WAV 或 FLAC，流式处理，不把大视频完整读入内存。
- [ ] ASR provider 通过独立适配器调用，设置超时、限流、输入/输出长度和重试策略。
- [ ] Q-02 未确认前只实现适配器、配置读取和失败降级，不硬编码或提交真实密钥。
- [ ] 转写文本清洗、分段并保留来源所需的章节/视频定位信息。
- [ ] 需要保留的转写写入 `derived/` 前缀；临时音频在成功、失败和取消路径清理。
- [ ] ASR 失败只更新媒体任务/学习辅助状态，不改变已 READY 视频，不阻断审核、播放或进度。
- [ ] 任务重试保持幂等，不重复写派生对象或累计统计。

## 验收要求

工作包完成定义：

- 音频转换、provider 适配、清洗分段、超时/失败降级和临时清理测试通过。
- 敏感课程执行前阻断且无 AI 日志；真实服务验收需 Q-02 决策完成。
- P0-08B 合并并联调后，工作包才可完成。

父任务验收原文：

> API 不同步处理媒体；`READY` 后时长/宽/高冻结且不可回退为 `FAILED`；封面派生字段可在 `PENDING_REVIEW/PUBLISHED` 回写且不递增 `version`；封面失败使用占位图或保留旧封面；封面接口鉴权、ETag、404/410 行为正确，`Cache-Control: private, max-age=300, must-revalidate` 经反向代理透传不被覆盖；普通课程异步生成学习辅助并带来源与“AI 生成内容仅供参考”；敏感课程在 API、Worker、数据库三层阻断且不写 AI 日志；ASR/摘要/预置问答失败只影响学习辅助状态，不阻断审核、播放或进度保存；临时文件清理、任务幂等与 `raw/`/`derived/` 孤儿对象重试清理通过

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_transcription*.py -q
uv run ruff check app tests/test_transcription*.py
uv run mypy app
```

至少覆盖：真实小视频转音频、provider 成功/超时/限流/失败、敏感课程、清洗分段、派生对象、临时清理、重试幂等。

交付报告：

```text
工作包：P0-08D
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
媒体验证：FFmpeg 音频格式、临时清理
契约验证：敏感课程、失败降级、无 AI 日志、Q-02 状态
遗留问题：无 / 具体说明
```
