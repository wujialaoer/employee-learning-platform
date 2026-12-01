# P0-22A 干净环境部署验收

| 项目 | 内容 |
|---|---|
| 父任务 | P0-22 P0 验收与冻结 |
| 父任务依赖 | P0-21 |
| 波次 / 执行域 | W15 / OPS/QA |
| 开发前置 | P0-21A、P0-21B、P0-21C |
| 联调前置 | — |
| 必读契约 | AGENTS.md §6/§8；API §19.5；Compose、迁移、MinIO 初始化、备份恢复与数据库测试脚本 |

## 目标

从干净环境重复启动完整容器链路，验证迁移、数据库基线、MinIO、Worker、核心 API、前端和恢复完整性。

## 文件边界

可新建或修改：

- `preparation/scripts/verify_p0.sh`
- `docs/evidence/p0-acceptance/clean-environment.md`
- `docs/evidence/p0-acceptance/database-baseline.md`
- `docs/evidence/p0-acceptance/deployment-log.md`

只读或禁改：

- 业务实现、生产 Compose 覆盖、真实 `.env`、证书和共享基础设施。
- MariaDB/MinIO 正式宿主目录；验证使用独立空库/测试 Bucket。
- `docs/PROGRESS.md` 由 P0-22B 汇总。

## 实施清单

- [ ] 使用仓库配置和本地忽略配置启动，记录镜像/版本/命令，不提交真实密钥。
- [ ] 执行 `podman-compose config` 和 `up -d --build`；R-10 仍存在时使用已接受的可见配置覆盖方案。
- [ ] 验证 web/API/MariaDB/MinIO 健康，migrate/minio-init 退出 0，Worker 心跳正常。
- [ ] 迁移连续执行两次幂等；排除 `alembic_version` 后确认 26 表/248 字段/52 触发器/6 视图。
- [ ] 独立空库执行 01_smoke、02_constraints；恢复库只执行 03_restore_integrity，不运行约束测试。
- [ ] 验证 Bucket 私有、CORS、POST policy、Range、封面缓存头和 Nginx 透传。
- [ ] 重建容器后验证 MariaDB/MinIO 数据持久化；同一宿主目录不得双实例写入。
- [ ] 验证核心 API、前端静态页、Worker 处理和学习闭环；记录清理过程。
- [ ] 不执行 `down -v`、恢复覆盖、凭据轮换或停止共享服务，除非用户另行确认。

## 验收要求

工作包完成定义：

- 干净环境连续两次可重复启动，迁移/MinIO/数据库基线/核心链路通过。
- 恢复完整性、持久化、健康检查和清理证据完整；P0-21 全部通过后才可完成。

父任务验收原文：

> P0 核心闭环及学习辅助全部通过；无未说明的高危缺陷；部署可从干净环境重复启动；范围外功能未混入；版本冻结并记录证据

## 测试与证据

```bash
# 仓库根目录执行（podman-compose.yml 与 Dockerfile 均在根目录）
podman-compose config
podman-compose up -d --build
podman-compose ps
```

数据库按 AGENTS.md 的一次性独立容器流程执行 01/02/03；真实恢复库只运行 03。保存完整命令、退出码和脱敏日志。

交付报告：

```text
工作包：P0-22A
变更文件：
部署验证：Compose config/up/ps、健康检查、迁移幂等
数据库验证：26/248/52/6、01/02/03、UTC、InnoDB、无孤儿
媒体验证：Bucket、CORS、policy、Range、缓存头、持久化
清理：临时容器/测试库/测试 Bucket
遗留问题：无 / 具体说明
```
