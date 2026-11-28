# P0-21A 安全回归

| 项目 | 内容 |
|---|---|
| 父任务 | P0-21 安全、性能、无障碍与兼容回归 |
| 父任务依赖 | P0-20 |
| 波次 / 执行域 | W14 / QA |
| 开发前置 | P0-20A、P0-20B |
| 联调前置 | — |
| 必读契约 | AGENTS.md §4/§6/§8；API §19；前端 §16.1、§16.7、§16.10 |

## 目标

执行 P0 安全负向回归，覆盖 CSRF、越权、资源隐藏、日志脱敏、XSS、敏感课程三层阻断和真实密钥扫描。

## 文件边界

可新建或修改：

- `elp-api/tests/security/`
- `elp-web/tests/unit/security/`
- `docs/evidence/p0-regression/security.md`

只读或禁改：

- 业务实现；发现缺陷时记录并交对应工作包所有者修复。
- 生产配置、真实 `.env`、数据库/MinIO 正式目录和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 验证登录和所有写请求 CSRF 缺失/无效/轮换，学习进度重放与业务写不重放。
- [ ] 验证三角色、多角色并集、讲师本人/他人、管理员全量和员工已发布课程边界。
- [ ] 验证非公开课程/封面/视频 404 隐藏，模块无权 403，鉴权失败 Range 零字节。
- [ ] 扫描日志和响应中的密码、哈希、Session ID、CSRF、MinIO/AI 密钥、堆栈、SQL 和内部地址。
- [ ] 对评论、回复、简介、驳回/处置原因和 AI 输出注入 XSS payload，确认纯文本且无外部请求。
- [ ] 验证敏感课程 API 入队前、Worker 执行前、数据库写入三层阻断，且无 AI 日志。
- [ ] 验证回跳只允许站内路径，Token 不进入 URL/localStorage/sessionStorage/IndexedDB。
- [ ] 扫描仓库和证据文件，确认无真实密钥、口令或未脱敏截图。

## 验收要求

工作包完成定义：

- 全部安全负向用例通过，高危问题为 0；中低危问题有明确处置或验收说明。
- 证据可复现，包含命令、环境、预期/实际和缺陷编号。

父任务验收原文：

> CSRF/越权/资源隐藏/日志脱敏通过；Range、全局 sequence、幂等和配额负向用例通过；敏感课程三层阻断、ASR/摘要失败降级与纯文本 XSS 负向测试通过；核心流程可键盘完成；1280～1440 与 200% 缩放无严重遮挡

## 测试与证据

```bash
cd elp-api
uv run pytest tests/security -q
uv run ruff check tests/security
cd ../elp-web
npm run type-check
npm test -- tests/unit/security
npm run build
```

额外执行日志/响应字段检查、回跳负向、敏感课程和仓库密钥扫描，记录结果。

交付报告：

```text
工作包：P0-21A
变更文件：
自动化验证：命令 + 结果
安全验证：CSRF、越权、404/403、脱敏、XSS、敏感阻断
缺陷：编号、等级、处置、复测结果
遗留问题：无 / 具体说明
```
