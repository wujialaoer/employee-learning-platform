# P0-20C 演示脚本与脱敏种子

| 项目 | 内容 |
|---|---|
| 父任务 | P0-20 跨服务集成与演示数据 |
| 父任务依赖 | P0-10、P0-15、P0-17、P0-19 |
| 波次 / 执行域 | W1 / OPS |
| 开发前置 | G0、PR-08 |
| 联调前置 | P0-20A |
| 必读契约 | TASKS PR-08/P0-20；API §17；数据库初始化与演示数据约束 |

## 目标

准备可重复执行的演示脚本和虚构/脱敏种子，为后续全链路集成与五账号演示提供稳定数据。本卡只完成脚本与数据基线，不提前声明 P0-20 父任务完成。

## 文件边界

可新建或修改：

- `preparation/database/demo/seed_demo.py`
- `preparation/database/demo/scenarios.json`
- `preparation/database/demo/README.md`
- `preparation/scripts/demo/run_demo.sh`
- `preparation/scripts/demo/reset_demo.sh`
- `preparation/scripts/demo/verify_demo.py`

只读或禁改：

- `preparation/.env`、真实媒体、备份、生产数据库和 MinIO 正式目录。
- canonical schema、Alembic、API/前端实现和 `docs/PROGRESS.md`。
- 不在脚本中硬编码真实口令、密码哈希、Session、CSRF、MinIO 或 AI 密钥。

## 实施清单

- [ ] 种子包含 `admin`、`lecturer`、`employee`、`lecturer2`、`multi_role` 五个账号，初始口令仅从本地环境变量注入。
- [ ] 包含普通/敏感课程和 `DRAFT/PENDING_REVIEW/PUBLISHED/REJECTED/OFFLINE` 五种状态。
- [ ] 包含分类、章节、视频、学习会话、进度事件、评价、回复、审核记录和统计对账所需示例。
- [ ] 所有人物、课程、评论和业务数据均为虚构或脱敏；不复制真实用户内容。
- [ ] 重复执行返回已存在或按明确策略更新，不破坏已有学习记录和追加式审计。
- [ ] 提供独立测试库执行参数和清理脚本；禁止默认指向开发库、演示库或生产库。
- [ ] 提供五账号演示步骤：建课→上传→学习辅助→审核→学习→评价→回复→统计。
- [ ] 异常恢复脚本不得删除长期进度、审核记录、评价处置记录或操作日志。

## 验收要求

工作包完成定义：

- 脚本在独立空测试库可重复执行两次，第二次不重复插入业务主记录。
- 五账号、多状态、普通/敏感课程和统计对账数据齐全。
- 静态检查与语法检查通过，仓库内无真实密钥或媒体数据。
- P0-20A 使用该脚本完成真实全链路联调后，才能验收父任务。

父任务验收原文：

> 使用五个种子账号完成建课→上传→学习辅助→审核→学习→评价→回复→统计；异常恢复不破坏长期进度；演示数据可重复初始化

## 测试与证据

```bash
python3 -m py_compile preparation/database/demo/seed_demo.py preparation/scripts/demo/verify_demo.py
sh -n preparation/scripts/demo/run_demo.sh preparation/scripts/demo/reset_demo.sh
```

必须额外在独立 MariaDB 13.0.2 测试库执行两次初始化，记录账号、课程状态、数据量和重复执行结果；不得在真实恢复库运行约束测试。

交付报告：

```text
工作包：P0-20C
变更文件：
自动化验证：语法 + 两次独立库初始化结果
数据/安全验证：虚构、脱敏、无真实密钥、无真实媒体
联调记录：P0-20A 使用场景与结果
遗留问题：无 / 具体说明
```
