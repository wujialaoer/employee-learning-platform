# P0-08E 学习辅助生成与读取

| 项目 | 内容 |
|---|---|
| 父任务 | P0-08 Worker 元数据、自动封面与学习辅助 |
| 父任务依赖 | P0-06、PR-06 |
| 波次 / 执行域 | W7 / WRK/BE |
| 开发前置 | P0-08A、P0-08D |
| 联调前置 | P0-08B、P0-04B |
| 必读契约 | API §12.1、§12.2、§19.4；数据库 `learning_assist_contents`、敏感课程约束；Q-02 |

## 目标

实现课程摘要、预置问答、来源引用、学习辅助状态读取和失败降级；敏感课程在 API、Worker、数据库三层阻断且不写 AI 日志。

## 文件边界

可新建或修改：

- `elp-api/app/services/media/assistance.py`
- `elp-api/app/services/providers/ai.py`
- `elp-api/app/api/v1/learning_assist.py`
- `elp-api/app/schemas/learning_assist.py`
- `elp-api/tests/test_learning_assist*.py`

只读或禁改：

- P0-08A 队列、P0-08D 转写、P0-04B 课程敏感性服务、P0-06B 媒体任务模型。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`、`.env`。
- P1 实时 AI 问答、数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 普通课程在视频 READY、内容版本变化或有效视频集合变化后创建/复用 `LEARNING_ASSIST` 任务。
- [ ] Worker 执行前再次检查敏感性；敏感课程不调用外部 AI、不生成内容、不写 `ai_question_logs`。
- [ ] 使用 08D 转写生成摘要和预置问答，答案附章节/视频来源引用。
- [ ] 所有生成内容标注免责声明“AI 生成内容仅供参考”。
- [ ] 外部 AI 调用设置超时、限流、输入/输出长度和降级；Q-02 未确认前只实现适配器和失败状态，不提交真实密钥。
- [ ] 结果写入 `learning_assist_contents`，需要保留的转写/摘要写入 `derived/`。
- [ ] `GET /courses/{courseId}/learning-assist` 仅允许可学习的已发布课程，返回 `PENDING/PROCESSING/READY/EMPTY/FAILED/DISABLED`。
- [ ] 敏感课程直接返回 `DISABLED` 且不返回生成内容；无有效视频返回 `EMPTY`。
- [ ] ASR/摘要/问答失败只更新学习辅助状态，不改变 READY 视频，不阻断审核、播放或进度。
- [ ] 不实现 P1 实时问答接口或日志。

## 验收要求

工作包完成定义：

- 摘要、问答、来源、免责声明、六种状态和失败降级测试通过。
- API 入队前、Worker 执行前、数据库写入三层敏感阻断通过，且无 AI 日志。
- P0-08B、P0-04B 联调完成；真实 AI 验收需 Q-02 决策。

父任务验收原文：

> API 不同步处理媒体；`READY` 后时长/宽/高冻结且不可回退为 `FAILED`；封面派生字段可在 `PENDING_REVIEW/PUBLISHED` 回写且不递增 `version`；封面失败使用占位图或保留旧封面；封面接口鉴权、ETag、404/410 行为正确，`Cache-Control: private, max-age=300, must-revalidate` 经反向代理透传不被覆盖；普通课程异步生成学习辅助并带来源与“AI 生成内容仅供参考”；敏感课程在 API、Worker、数据库三层阻断且不写 AI 日志；ASR/摘要/预置问答失败只影响学习辅助状态，不阻断审核、播放或进度保存；临时文件清理、任务幂等与 `raw/`/`derived/` 孤儿对象重试清理通过

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_learning_assist*.py -q
uv run ruff check app tests/test_learning_assist*.py
uv run mypy app
```

至少覆盖：生成成功/空/失败、来源引用、免责声明、敏感三层阻断、无 AI 日志、超时/限流、状态读取、非公开 404、无权限 403。

交付报告：

```text
工作包：P0-08E
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
契约验证：六种状态、来源、免责声明、敏感阻断、失败降级
外部服务：Q-02 状态与真实/模拟验证结果
遗留问题：无 / 具体说明
```
