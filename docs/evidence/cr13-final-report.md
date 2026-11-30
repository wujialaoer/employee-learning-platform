# CR-13 播放页交互修复与十分制评分最终报告

- 日期：2026-11-30
- 结果：**PASS（自动化、真实服务闭环与认证态浏览器流程）**
- 范围：用户提出的 7 项播放页 bug、全局十分制评分、评论清空与自回复、跨制品同步
- 数据库：Podman MariaDB 13.0.2，独立测试库 `elp_e2e_20261129`
- Alembic head：`0006_rating_ten_and_self_reply`
- 当前状态：等待用户复核；未提交、未推送、未打标签、未冻结

## 1. 7 项问题修复结果

| 编号 | 问题 | 修复结果 |
|---|---|---|
| 1 | AI 助手展开过大、遮罩影响左侧、预设按钮过多、说明文字不清晰 | 改为右侧 380px 非遮罩面板；移除预设问题按钮；说明文字改为高对比白色并增加半透明底色；发送请求严格使用当前课程 ID；支持打开/关闭 |
| 2 | 评分改为十星且每人每门课程仅一次 | 全局升级为 1～10 星；平均分显示在星星后；数据库唯一约束 + 服务端创建一次语义；重复提交返回 `409 RATING_ALREADY_EXISTS`；存量五分制评分等比例迁移 |
| 3 | 评论发布成功后输入框未清空 | 评论成功后清空输入与错误；失败保留草稿；审计 32 个含表单的 Vue 文件，未发现其他同类确定性缺陷 |
| 4 | 评论/回复开放度不足 | 讲师可回复本人课程根评论；评论作者可回复自己的根评论；数据库触发器、API 权限、前端按钮和测试同步 |
| 5 | 简介下学习辅助卡片、多角色验收卡片多余 | 播放页移除简介下学习辅助卡片和讲师/多角色展示卡片，仅保留课程简介、评分操作与评论区 |
| 6 | 评分区英文展示 | 移除 `COURSE RATING`、`COURSE COMMENTS` 等评分/评论英文眉题，全局课程卡片和统计保持中文口径 |
| 7 | 评分与评论 Tab 与位置不合理 | 移除“评分与评论”Tab；评论区直接放到课程简介下；评分操作移到简介右上角并复用现有评分组件 |

## 2. 数据库与迁移

- `course_ratings.rating` 约束由 `1～5` 调整为 `1～10`。
- 新增 Alembic `0006_rating_ten_and_self_reply`：
  - 检测旧五分制约束后，将存量评分 `rating = rating * 2`。
  - 添加十分制约束。
  - 替换评论回复触发器，允许课程讲师或父评论作者回复。
- canonical SQL 全新安装、冒烟、约束和恢复完整性检查通过。
- 全新 Alembic 升级至 `0006_rating_ten_and_self_reply` 通过。
- 旧数据库迁移验证：22 条评分平均分由 `4.9545` 迁移为 `9.9091`，范围 `8～10`；作者自回复触发器通过。
- 基线保持 **26 表 / 248 字段 / 52 触发器 / 6 视图**。

## 3. 后端实现

- 评分请求范围 `1～10`。
- 评分从 UPSERT 改为一次性创建；重复评分返回 `409 RATING_ALREADY_EXISTS`。
- 评分分布返回 `1～10` 十个键。
- 课程详情新增 `viewerCapabilities.canReplyComments`。
- 回复接口允许 `course:reply:own` 或 `review:create`，并校验“课程讲师或父评论作者”。
- 讲师管理列表仍仅返回本人课程根评论。
- 统计平均分自动使用新的十分制数据，不改变百分比禁用和时区口径。

## 4. 前端实现

- AI 助手：`el-drawer` 设置 `:modal="false"`、宽度 380px，移除示例问题，增强副标题对比度。
- 评分：十星单选、平均分在星星后、已评分后隐藏表单并显示“不可修改”。
- 课程卡片：全局十星展示。
- 评论：发布成功调用 `reset()` 清空输入；失败不清空。
- 自回复：作者本人评论显示“回复”按钮，回复成功刷新列表。
- 播放页：移除 Tab、学习辅助卡片和讲师卡片；评论区移到简介下；评分组件移到简介右上角。
- 评分/评论英文眉题已移除。

## 5. 自动化与真实服务结果

| 检查 | 结果 |
|---|---|
| 后端主集 | 482 passed，2 skipped |
| 分类真实 MariaDB 专项 | 26 passed |
| 用户管理真实 MariaDB 专项 | 17 passed |
| 后端合计 | **525 passed，2 skipped** |
| 前端 Vitest | **33 文件，368 passed** |
| 前端 type-check | 通过 |
| 前端 production build | 通过 |
| Ruff / mypy | 通过；mypy 140 source files |
| 演示数据脚本测试 | 21 passed |
| OpenAPI 全接口矩阵 | **84 passed，0 skipped，80 个唯一操作** |
| 五角色真实业务闭环 | **15/15 passed**，含本地 ASR、GLM 摘要/重点时间戳/实时问答 |
| 前端路由矩阵 | 30/30（路由未变化，沿用已验证矩阵） |
| 数据库安装/冒烟/约束/恢复完整性 | 通过；26 / 248 / 52 / 6 |
| Alembic 全新升级与旧数据迁移 | 通过 |
| Word 技术方案 | V2.7，revision 30，版本 `401165dd1e741677261cdf3ce4723b06c455a8eefb7e9add13b8945e76118542`；保存后回读一致，check_document 0 项 |
| 最终静态检查 | `git diff --check`、3 个证据 JSON、84 个 Markdown 文件表格一致性、密钥模式扫描均通过 |

## 6. 认证态浏览器验收

通过真实 Web 容器与 Chrome CDP 完成：

- AI 面板展开后 `.el-overlay=0`、宽度 `380px`、预设按钮数量 0。
- AI 面板打开时左侧章节目录仍可切换。
- 副标题计算颜色为 `rgb(255, 255, 255)`。
- 页面无“评分与评论”Tab、无学习辅助卡片、无讲师/多角色卡片。
- 课程评论区位于课程简介下方。
- 平均评分展示 10 颗星，评分区无英文眉题。
- 评论发布成功后输入框值为空。
- 评论作者可回复自己的评论。
- 十分制评分提交后表单消失，显示“我的评分：10 分（不可修改）”。
- AI 发送请求地址包含当前课程 ID。

截图：

- `docs/evidence/cr13-ui-20261130.png`
- `docs/evidence/cr13-ai-drawer-20261130.png`

## 7. 测试中发现并修正的问题

| 问题 | 修正 |
|---|---|
| MariaDB 不支持 `ALTER TABLE ... DROP CHECK` | 改用 `DROP CONSTRAINT` |
| 约束测试预期错误码过窄 | 改为匹配约束名 `ck_course_ratings_rating` |
| Web Dockerfile 未复制完整 Nginx 配置 | 增加 `COPY preparation/deploy/nginx/nginx.conf /etc/nginx/nginx.conf` |
| E2E 脚本读取不存在的 `Actor.user_id` | 改为 `Actor.user['id']` |
| API 矩阵首次运行跳过实时 AI | 设置 `E2E_TEST_AI=1` 后复验，84/84、0 跳过 |
| 浏览器验收用视频标题判断切换失败 | 改为检查目录选中状态，避免同标题视频误判 |

## 8. 安全与残余项

- 未在代码、报告、日志或截图中记录真实密码、Session ID、CSRF Token、MinIO 密钥或 AI API Key。
- AI 密钥曾意外出现在工具输出中，已停止继续传播；**用户应在正式演示或提交前轮换该密钥**。
- 未完成的人工验收：Native Browser 可见 surface、Edge、屏幕阅读器、键盘全路径、200% 缩放。
- 未执行 Git 提交、推送、打标签或冻结。

## 9. 证据索引

- `docs/evidence/business-e2e-20261130.md/json`
- `docs/evidence/api-matrix-20261130.md/json`
- `docs/evidence/frontend-route-matrix-20261130.md`
- `docs/evidence/cr13-ui-20261130.png`
- `docs/evidence/cr13-ai-drawer-20261130.png`
- `docs/evidence/code-review-10-rounds.md`
- `preparation/企业员工学习平台_完整技术方案20261126.docx`
