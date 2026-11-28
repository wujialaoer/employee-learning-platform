# 部署联调日志

日期：2026-11-28

## MinIO

- Bucket `elp-p0-media` 私有，匿名 GET 返回 403。
- `OPTIONS` 预检返回 204。
- 应用用户、策略、版本控制和 7 天非当前版本生命周期由 canonical `init.sh` 建立。

## Nginx

通过 `http://127.0.0.1:18080` 使用真实认证会话验证：

```text
Range bytes=0-9 → 206，10 字节，Content-Range 正确
Range + If-Range 不匹配 → 200，完整 2326 字节
Range bytes=999999- → 416，Content-Range: bytes */2326
签名封面 → 200，Cache-Control: private, max-age=300, must-revalidate
If-None-Match → 304
```

## 持久化

- 数据库分类标记与 Alembic 版本在 `down/up` 后保留。
- MinIO 已引用 MP4 在重启后保留；未引用 marker 被 Worker 孤儿清理删除，符合设计。
- Worker 心跳文件状态为 `RUNNING`。

## 残留

- 外部 ASR/AI 未配置。
- 五账号认证态浏览器主路径仍待用户登录验收。
