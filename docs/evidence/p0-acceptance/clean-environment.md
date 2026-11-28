# 干净环境部署验收

日期：2026-11-28

## 环境

- 项目名：`elp_p0_acceptance`；独立命名卷，不绑定 MariaDB/MinIO 正式宿主目录。
- 镜像：API/Worker/Web 从当前仓库构建；MariaDB `13.0.2`；MinIO `RELEASE.2025-09-07T16-13-09Z`；Nginx `1.28-alpine`。
- 端口：Web `127.0.0.1:18080`，MinIO `19002/19003`；数据库不发布宿主端口。
- 临时 Compose/Dockerfile 位于 `/tmp/elp-p0-acceptance-20261128/`，用于把仓库内 Nginx、MariaDB、MinIO 初始化配置复制进镜像，规避默认 Machine 宿主 bind mount 限制。
- 验收容器设置 `NO_PROXY=minio,mariadb,api,web,127.0.0.1,localhost`，避免宿主注入代理影响容器间依赖；未修改正式 Compose。

## 结果

- `podman-compose config`、`up -d --build`：退出 0。
- Web/API/MariaDB/MinIO 健康；`migrate`、`minio-init` 退出 0；Worker 心跳 `RUNNING`。
- `GET /api/v1/health` 经 Nginx 返回 `UP/UP/UP`；`/healthz` 返回 `ok`。
- 第二次 `down` 后 `up -d` 成功，迁移仍为 `0002_curriculum_freeze`，数据库标记与已引用视频对象保留。
- MinIO 未引用的 `persistence-marker.txt` 在 Worker 启动清理时被删除，属于预期孤儿对象清理；随后写入的 marker 与课程引用视频经重启保留。

## 清理

临时容器已停止；仅删除本轮创建的命名卷。未停止既有 `elp-w1-db-20261127`，未执行 `down -v`，未触碰正式数据目录。
