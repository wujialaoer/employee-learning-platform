# P0-20A 后端与 Worker 全链路集成

| 项目 | 内容 |
|---|---|
| 父任务 | P0-20 跨服务集成与演示数据 |
| 父任务依赖 | P0-10、P0-15、P0-17、P0-19 |
| 波次 / 执行域 | W12 / QA/BE |
| 开发前置 | BE-CORE |
| 联调前置 | P0-20C |
| 必读契约 | API §17、TASKS P0-20、AGENTS.md §8；Compose 与独立数据库/MinIO 测试基线 |

## 目标

使用真实 API、MariaDB、MinIO 和 Worker 完成五账号核心闭环及异常恢复集成测试，不依赖前端页面。

## 文件边界

可新建或修改：

- `elp-api/tests/integration/test_p0_flow.py`
- `elp-api/tests/integration/test_p0_recovery.py`
- `elp-api/tests/integration/conftest.py`
- `elp-api/tests/integration/fixtures/`

只读或禁改：

- 业务实现文件；发现缺陷时记录并交对应工作包所有者修复。
- `preparation/database/demo/` 由 P0-20C 维护。
- 生产数据库、MinIO 正式目录、`.env`、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 使用 P0-20C 虚构种子和独立 MariaDB 13.0.2/MinIO 测试环境。
- [ ] 五账号完成建课→上传→元数据/封面/学习辅助→审核→学习会话/Range/进度→评价→回复→统计。
- [ ] 覆盖敏感课程三层阻断、ASR/摘要失败降级、封面失败占位和审核不阻断。
- [ ] 覆盖上传失败新幂等键重传、配额释放、孤儿对象清理和 Worker 重试。
- [ ] 覆盖重复/乱序/超前进度、旧会话、完成不回退和异常恢复不破坏长期进度。
- [ ] 对账学习人数/次数/完成数/评价数，确认预览和审核不计学习数据。
- [ ] 测试可重复初始化、清理和运行；不在测试日志输出真实密钥或 Token。
- [ ] 输出每一步请求、状态码、关键响应和数据库断言证据。

## 验收要求

工作包完成定义：

- 全链路正向与异常恢复测试通过，五账号角色行为正确。
- 演示数据可重复初始化，长期进度/审计/处置记录不被恢复流程破坏。
- P0-20C 联调完成后，工作包才可完成。

父任务验收原文：

> 使用五个种子账号完成建课→上传→学习辅助→审核→学习→评价→回复→统计；异常恢复不破坏长期进度；演示数据可重复初始化

## 测试与证据

```bash
cd elp-api
uv run pytest tests/integration/test_p0_flow.py tests/integration/test_p0_recovery.py -q
uv run ruff check tests/integration
uv run mypy app
```

集成测试必须使用独立环境，记录容器/数据库/MinIO 配置、命令、结果和清理过程。

交付报告：

```text
工作包：P0-20A
变更文件：
自动化验证：集成测试命令 + 结果
环境验证：MariaDB 13.0.2、MinIO、Worker、独立数据
对账验证：学习/评价/统计与底表一致
异常恢复：上传、Worker、进度、会话
遗留问题：无 / 具体说明
```
