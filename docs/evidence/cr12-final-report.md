# CR-12 评分与评论区拆分最终报告

> 后续说明：本报告保留 CR-12 完成时点的验证快照。十分制评分、作者自回复与播放页布局调整后的最终候选结果以 `docs/evidence/cr13-final-report.md` 为准。

- 日期：2026-11-30
- 结果：**PASS（自动化、真实服务闭环与认证态浏览器流程）**
- 决策依据：用户确认“保留独立评分”“讲师多次回复”
- 数据库：Podman MariaDB 13.0.2，独立测试库 `elp_e2e_20261129`
- 对象存储：Podman MinIO，私有 Bucket `elp-e2e-media`
- 当前状态：等待用户复核；未提交、未推送、未打标签、未冻结

## 1. 最终业务契约

| 对象 | 契约 |
|---|---|
| 独立评分 | 一人一课一条评分，评分值 1～5，可修正；评分不含评价正文 |
| 根评论 | 同一用户可对同一课程发布多条评论，不限制条数 |
| 讲师回复 | 每一条根评论可有多条讲师回复；仅课程讲师可回复本人课程评论 |
| 回复层级 | 仅一层，禁止对回复继续回复 |
| 评论处置 | 管理员可隐藏或恢复根评论；隐藏评论及其回复不进入公开列表 |
| 作者可见性 | 评论作者可在公开列表中看到自己被隐藏的根评论 |
| 统计隔离 | 评分统计只聚合 `course_ratings`，不受评论隐藏/恢复影响 |
| 权限代码 | 保留 `review:create`、`course:reply:own`、`review:moderate`，未引入新权限码 |

## 2. 数据与迁移

- 新增 `course_ratings`、`course_comments`、`course_comment_moderation_records`。
- `course_comments.parent_id` 自引用，根评论为 `NULL`，讲师回复指向根评论。
- 删除旧 `course_reviews`、`review_replies`、`review_moderation_records`。
- Alembic head：`0005_split_ratings_comments`。
- 旧数据迁移：
  - 旧评分保留为独立评分。
  - 旧评价正文迁移为根评论。
  - 旧回复迁移为子评论。
  - 旧处置记录迁移为追加式评论处置记录。
- 数据库基线：**26 张业务表、248 个字段、52 个命名触发器、6 个视图**。
- canonical SQL 全新安装、冒烟、约束和恢复完整性检查通过。
- 全新 Alembic 升级和旧评价结构迁移均通过。

## 3. 后端实现

| 范围 | 结果 |
|---|---|
| 评分 | `GET/PUT /courses/{courseId}/rating`，UPSERT 保持一人一课一条 |
| 评论 | `GET/POST /courses/{courseId}/comments`，无限根评论 |
| 讲师回复 | `GET /management/comments`、`POST /management/comments/{commentId}/replies` |
| 管理员处置 | `GET /admin/comments`、`POST /admin/comments/{commentId}/moderation` |
| 公开列表 | 批量读取回复，避免 N+1；隐藏根评论仅作者可见 |
| 越权与隐藏 | 非本人课程讲师不能回复；回复不能指向回复；跨课程父子关系被拒绝 |
| 审计 | 隐藏/恢复写入追加式记录，使用既有幂等与版本冲突机制 |
| 统计 | 课程目录、工作台和统计接口改用 `ratingCount`；评论处置不再影响评分聚合 |

## 4. 前端实现

- 课程详情与学习页拆分为独立“评分”和“评论”区域。
- 评分区只展示评分操作与评分人数，不包含评价正文。
- 评论区支持同一用户连续发布多条评论。
- 讲师评论管理页支持对同一条评论多次回复。
- 管理员评论管理页支持隐藏/恢复、二次确认、失败反馈和幂等重放。
- 用户内容继续按纯文本渲染，不使用 `v-html`。
- 路由更新为 `/lecturer/comments`、`/admin/comments`，旧评价路由已移除。
- 课程卡片和统计页统一使用“评分人数”，不再展示旧评价数量口径。

## 5. 全量回归结果

| 检查 | 结果 |
|---|---|
| 后端主集 | 481 passed，2 skipped |
| 分类真实 MariaDB 专项 | 26 passed |
| 用户管理真实 MariaDB 专项 | 17 passed |
| 后端合计 | **524 passed，2 skipped** |
| 前端 Vitest | **33 文件，366 passed** |
| 前端 type-check | 通过 |
| 前端 production build | 通过 |
| Ruff / mypy | 通过；mypy 140 source files |
| 演示数据脚本测试 | 21 passed |
| OpenAPI 全接口矩阵 | **82 passed，0 skipped，80 个唯一操作** |
| 前端路由矩阵 | **30/30 passed** |
| 五角色真实业务闭环 | **15/15 passed** |
| 数据库安装/冒烟/约束/恢复完整性 | 通过；26 / 248 / 52 / 6 |
| Alembic 全新升级与旧数据迁移 | 通过 |
| Word 技术方案 | V2.6，revision 26，保存后回读一致，check_document 0 项 |
| 最终静态检查 | `git diff --check`、3 个证据 JSON、83 个 Markdown 文件表格一致性、密钥模式扫描均通过 |

真实业务闭环覆盖：五账号直接入库、强制改密、CSRF 轮换、分类与用户管理、讲师建课上传、Worker 元数据/封面、本地 ASR、GLM 摘要/重点时间戳/实时问答、审核发布、Range 播放、学习进度、独立评分、无限评论、多条讲师回复、越权拒绝、管理员隐藏/恢复、敏感课程 AI 阻断、统计对账和 MinIO 终态对账。

## 6. 认证态浏览器流程

| 角色 | 流程 | 结果 |
|---|---|---|
| 学员 | 评分、发布第一条评论、发布第二条评论 | PASS |
| 讲师 | 查看本人课程两条评论，对同一评论连续发布两条回复 | PASS |
| 管理员 | 隐藏根评论、恢复根评论 | PASS |
| 评论作者 | 查看自己被隐藏的评论，确认评分仍存在且评分人数不变 | PASS |

浏览器流程通过真实 Web 容器和 API 执行，未使用模拟业务接口。

## 7. 测试中发现并修正的问题

| 问题 | 修正 |
|---|---|
| 业务脚本仍期望 Alembic `0004` 与 250 字段 | 更新为 `0005_split_ratings_comments` 与 248 字段 |
| 旧评价约束测试把评论隐藏视为评分隐藏 | 按新契约改为隐藏评论不影响评分人数 |
| 演示种子仍断言 250 字段 | 更新为当前 248 字段基线，21 项演示脚本测试复验通过 |
| API/前端规划残留 `canReview` 或旧评论表字段名 | 改为 `canRate`/`canComment` 与 `course_comments.moderation_version`，并明确评论处置不影响评分聚合 |
| Web 测试镜像把完整 Nginx 配置放入 `conf.d/default.conf` | 改为覆盖 `/etc/nginx/nginx.conf` |
| API 容器重建后网络别名丢失 | 显式恢复 `api` 网络别名并复验 Nginx 代理 |
| 前端多评论测试在提交完成前点击 disabled 按钮 | 调整等待顺序并复验 |
| Word 末尾仍保留 CR-10 旧计数和“外部 AI 待配置”表述 | 同步为 CR-12 最终计数与真实 AI 验收结论 |

## 8. 安全与残余项

- 未在代码、报告、日志或截图中记录真实密码、Session ID、CSRF Token、MinIO 密钥或 AI API Key。
- 测试账号直接写入独立测试库，密码仅存在测试进程内存。
- 根目录 `keys` 已加入 `.gitignore`，未暂存；`glm.py` 已移除硬编码密钥。
- **AI 密钥曾意外出现在工具输出中，用户应在正式演示或提交前轮换。**
- 评论处置审计记录按设计不可删除；浏览器验收创建的一条隐藏评论及处置记录保留在独立测试库中。
- `elp_w3a_test`、`elp_w3b_test`、`elp_cr12_test`、`elp_cr12_alembic`、`elp_cr12_legacy` 已清理；`elp_e2e_20261129` 与独立 Bucket 保留供复核。
- 未完成的人工验收：Native Browser 可见 surface、Edge、屏幕阅读器、键盘全路径、200% 缩放。
- 未执行 Git 提交、推送、打标签或冻结。

## 9. 证据索引

- `docs/evidence/business-e2e-20261130.md/json`
- `docs/evidence/api-matrix-20261130.md/json`
- `docs/evidence/frontend-route-matrix-20261130.md`
- `docs/evidence/code-review-10-rounds.md`
- `docs/evidence/cr11-final-report.md`
- `docs/evidence/ui-refactor-20261130.md`
- `docs/evidence/glm-flow-20261130.md/json`
- `preparation/企业员工学习平台_完整技术方案20261126.docx`
