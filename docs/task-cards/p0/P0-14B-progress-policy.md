# P0-14B 有效观看与完成策略

| 项目 | 内容 |
|---|---|
| 父任务 | P0-14 进度事件引擎后端 |
| 父任务依赖 | P0-13 |
| 波次 / 执行域 | W8 / BE |
| 开发前置 | P0-13A |
| 联调前置 | — |
| 必读契约 | API §8.9、§4.4；数据库完成与有效观看口径；`LEARNING_COMPLETION_THRESHOLD_RATIO` |

## 目标

实现纯函数有效观看增量、完成阈值和完成不回退策略，不访问数据库或 HTTP。

## 文件边界

可新建或修改：

- `elp-api/app/services/progress_policy.py`
- `elp-api/app/schemas/progress_policy.py`
- `elp-api/tests/test_progress_policy*.py`

只读或禁改：

- P0-14A 事件仓储、P0-14C API/汇总、P0-13A 会话文件。
- `app/core/config.py`、数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 单次有效增量按 `min(watchedDeltaSec, max(positionSec-上一个有效位置,0), 允许倍速上限×服务端经过秒数)` 计算。
- [ ] 拖动、跳转、暂停、负向位置和超倍速部分不计有效观看。
- [ ] 重复观看按新的播放周期继续累计，`validWatchedSec` 可超过视频时长。
- [ ] 完成公式固定为 `min(validWatchedSec, durationSec) / durationSec >= completionThresholdRatio`。
- [ ] 阈值从服务端配置读取，默认 0.90，校验 `0 < ratio <= 1`；durationSec 必须为正数。
- [ ] 已完成状态不回退；再次播放只更新位置和累计观看，不清除完成时间。
- [ ] 客户端时间不进入策略；输入只使用服务端接收时间和播放位置。
- [ ] 不返回课程完成百分比，不直接写库。

## 验收要求

工作包完成定义：

- 连续播放、 seek、暂停、倍速、重复观看、阈值边界和完成不回退表驱动测试通过。
- 策略无副作用，可被 14A 在事务中调用；P0-13A 联调后才可完成。

父任务验收原文：

> 跨会话 `nextSequence` 连续；重复事件返回首次结果；乱序不覆盖；有效观看可超过时长；完成使用 `min(validWatchedSec, durationSec) / durationSec >= completionThresholdRatio`；完成状态不回退

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_progress_policy*.py -q
uv run ruff check app tests/test_progress_policy*.py
uv run mypy app
```

至少覆盖：公式最小值、0/负增量、seek、暂停、超速、重复周期、90% 边界、duration=0 拒绝、完成不回退、无百分比。

交付报告：

```text
工作包：P0-14B
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
策略验证：有效增量、倍速、重复观看、阈值、不回退
遗留问题：无 / 具体说明
```
