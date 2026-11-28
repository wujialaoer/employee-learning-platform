# P0-18A 统计公共范围、概况与趋势后端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-18 核心统计后端 |
| 父任务依赖 | P0-14、P0-16 |
| 波次 / 执行域 | W10 / BE |
| 开发前置 | P0-14C、P0-16A |
| 联调前置 | — |
| 必读契约 | API §14.1～§14.5；数据库统计口径、Asia/Shanghai 分日、公开评价过滤 |

## 目标

实现统计范围、时间/指标公共逻辑、管理员工作台、讲师/管理员概况和学习趋势，保证与底表对账且避免 N+1。

## 文件边界

可新建或修改：

- `elp-api/app/api/v1/statistics.py`
- `elp-api/app/api/v1/admin_dashboard.py`
- `elp-api/app/schemas/statistics.py`
- `elp-api/app/services/statistics/common.py`
- `elp-api/app/services/statistics/dashboards.py`
- `elp-api/tests/test_statistics_overview*.py`

只读或禁改：

- P0-18B 课程统计、P0-14C 进度、P0-16A 评价、P0-09B 审核记录。
- `app/api/v1/router.py`、`app/main.py`、`app/core/config.py`。
- 数据库、前端和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 统一数据范围：讲师强制本人课程，管理员全量，员工 403。
- [ ] `GET /admin/dashboard` 返回待审核、课程/发布/学习人数、状态分布、待处理评价和最近审核记录。
- [ ] `GET /management/statistics/overview` 返回范围、日期、指标、状态分布、课程排行、对比和评价摘要。
- [ ] `GET /management/statistics/trends` 按 Asia/Shanghai 分日，补齐无数据日期为 0，最大 366 天。
- [ ] 学习人数按 DISTINCT 有效会话用户；学习次数按有效会话；完成视频按用户+视频唯一记录。
- [ ] 评价数/平均分只统计 VISIBLE；预览、审核和本人预览不计学习数据。
- [ ] 时间过滤作用于学习/完成/评价事件，当前状态按截止时间统计。
- [ ] 所有查询参数化、排序白名单、批量聚合，避免 N+1。
- [ ] 不输出 `progressPercent/completionRate` 或课程完成百分比。

## 验收要求

工作包完成定义：

- 概况、趋势、管理员工作台、角色范围、时区、对账和 N+1 检查通过。
- 14C/16A 联调后数据与底表一致；工作包才可完成。

父任务验收原文：

> 学习人数/次数/完成数/评价数与底表对账；讲师范围强制限定本人课程；按 Asia/Shanghai 分日；避免 N+1；不输出完成百分比

## 测试与证据

```bash
cd elp-api
uv run pytest tests/test_statistics_overview*.py -q
uv run ruff check app tests/test_statistics_overview*.py
uv run mypy app
```

至少覆盖：角色范围、DISTINCT/唯一计数、隐藏评价、时区边界、无数据补零、366 天上限、预览排除、对账和查询计数。

交付报告：

```text
工作包：P0-18A
变更文件：
自动化验证：pytest / Ruff / mypy 命令 + 结果
对账验证：学习/完成/评价指标与底表一致
性能验证：无 N+1、参数化、排序白名单
遗留问题：无 / 具体说明
```
