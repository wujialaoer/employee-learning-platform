# P0-21B 媒体与并发回归

| 项目 | 内容 |
|---|---|
| 父任务 | P0-21 安全、性能、无障碍与兼容回归 |
| 父任务依赖 | P0-20 |
| 波次 / 执行域 | W14 / QA |
| 开发前置 | P0-20A、P0-20B |
| 联调前置 | — |
| 必读契约 | API §8.7、§8.9、§9.8、§12.2；数据库幂等、sequence、配额和媒体任务约束 |

## 目标

回归 Range、上传、配额、幂等、全局 sequence、Worker 重试和学习辅助失败降级，验证并发与异常路径不破坏长期数据。

## 文件边界

可新建或修改：

- `elp-api/tests/media_concurrency/`
- `elp-web/tests/unit/media-concurrency/`
- `docs/evidence/p0-regression/media-concurrency.md`

只读或禁改：

- 业务实现；发现缺陷交对应工作包所有者。
- 生产数据库/MinIO 正式目录、真实媒体和 `.env`。
- `docs/PROGRESS.md`。

## 实施清单

- [ ] 使用独立 MariaDB 13.0.2 和 MinIO 测试 Bucket，不复用生产/演示持久目录。
- [ ] Range 覆盖 200/206/416、suffix、If-Range、非法/多段、响应头和鉴权零字节。
- [ ] 上传覆盖 policy、CORS、大小/类型、配额预占/释放、新幂等键重传和重复确认。
- [ ] 进度覆盖并发同序号、重复 eventId、STALE、超前序号、跨会话和完成不回退。
- [ ] Worker 覆盖并发领取、租约、重试上限、终态不可复活、24 小时上传清理和孤儿对象重试。
- [ ] 学习辅助覆盖 ASR/摘要失败、超时、降级、敏感课程和 READY 视频不受影响。
- [ ] 验证异常恢复不删除长期进度、审核记录、评价处置和操作日志。
- [ ] 记录并发数量、运行时长、数据库断言和对象存储状态。

## 验收要求

工作包完成定义：

- 全部媒体/并发负向用例通过，无重复累计、乱序覆盖、配额泄漏或终态复活。
- 证据来自独立环境，可重复执行。

父任务验收原文：

> CSRF/越权/资源隐藏/日志脱敏通过；Range、全局 sequence、幂等和配额负向用例通过；敏感课程三层阻断、ASR/摘要失败降级与纯文本 XSS 负向测试通过；核心流程可键盘完成；1280～1440 与 200% 缩放无严重遮挡

## 测试与证据

```bash
cd elp-api
uv run pytest tests/media_concurrency -q
uv run ruff check tests/media_concurrency
cd ../elp-web
npm test -- tests/unit/media-concurrency
```

至少记录真实 Range/上传/Worker/数据库并发结果；不得在真实恢复库运行约束测试。

交付报告：

```text
工作包：P0-21B
变更文件：
自动化验证：命令 + 结果
并发验证：Range、上传、sequence、Worker、配额
异常恢复：长期数据保留与重试清理
缺陷：编号、等级、处置、复测结果
遗留问题：无 / 具体说明
```
