# 项目进度管理

> 基线日期：2026-11-27  
> 当前阶段：P0 全面复查修复与 P1 增强实施
> 任务定义见 [TASKS.md](TASKS.md)，工程与安全约定见 [AGENTS.md](../AGENTS.md)。  
> 本文件是任务状态、证据、风险、阻塞、决策和周期记录的唯一来源。

## 1. 当前概况

- 需求、页面、API、数据库和部署设计已形成文档。
- 数据库 SQL、初始化数据、约束/冒烟脚本和部署骨架已存在；已在 MariaDB 13.0.2 独立空库完成两遍安装、冒烟、约束和恢复完整性测试，确认 26 表、250 个基础表字段、52 个命名触发器、6 个视图；恢复检查可正确拒绝非 UTC 服务器和孤儿外键行。课程结构冻结遗漏已修复，Alembic `0002_curriculum_freeze` 与 canonical SQL 同步，全新安装、旧基线升级和全新 Alembic 三种路径均通过复验。
- 运行基线已切换为 MariaDB 13.0.2、Python 3.14、Node.js 26 LTS；本地开发可复用实测为 13.0.2 的 `mariadb:latest`，生产与最终验收固定 `mariadb:13.0.2`。Compose、Dockerfile、环境变量示例、Python 3.14 哈希锁文件、Word 技术方案 V2.3 与 16 周实施手册 V1.1 已同步。仓库现有两份 Word：完整技术方案与 16 周实施手册；数据库设计仍以 Markdown 为唯一基线，没有对应 DOCX。
- `elp-api/` 已建立 Python 3.14 + uv 工程：FastAPI 统一响应/健康检查、SQLAlchemy/MinIO、Alembic canonical SQL 基线、Worker 与 pytest/Ruff/mypy；P0 业务接口已实现，P1 实时 AI、测验和用户管理后端已接入共享路由并通过真实 MariaDB 专项测试。
- `elp-web/` 已建立 Node.js 26 + Vue 3/TypeScript/Vite 工程：Router/Pinia/Element Plus/Axios、内存会话、P0 业务页面与 Vitest；P1 实时 AI 抽屉、用户管理和学员明细已实现，测验前端正在收尾。
- web/api/worker 镜像已构建，使用正式数据目录和可见配置覆盖的完整 Compose 链路已验证：web/API/MariaDB/MinIO 健康、Worker 运行、迁移幂等、Bucket 私有、CORS 与生命周期通过；MariaDB 与 MinIO 正式目录分别为 `/Users/woo/container/mariadb`、`/Users/woo/container/minio/data`，同一目录不得被两个实例同时写入。MinIO 初始化已移除不受支持的中断上传生命周期规则，未完成上传由 Worker 清理；默认 Compose 的项目配置文件 bind mount 仍受 R-10 限制。
- 三篇参考文献 PDF 已归档于 `preparation/参考文献/`；16 周实施手册已定制为 V1.1，开题报告框架与文献综述仍按 GRAD-01 完善，PR-01 保持闭环。
- PR-00～PR-09 已完成；W1～W15 已实现并完成自动化回归、真实服务全链路与独立干净环境部署验收。2026-11-28 全面复查发现的 P0 问题已修复，P1-01～P1-07 已全部实现并进入候选验收；后端 453 项（含真实服务集成）、前端 304 项回归通过。认证态浏览器、Edge/读屏/缩放仍未完成，不声明 P0/P1 冻结。

## 2. 状态定义与更新规则

| 状态 | 含义 |
|---|---|
| `TODO` | 未开始 |
| `DOING` | 正在实施 |
| `BLOCKED` | 无法自行继续，已记录原因和所需决策 |
| `REVIEW` | 实现完成，等待验收或复核 |
| `DONE` | 验收标准全部满足，且本文件有可验证证据 |
| `DEFERRED` | 经确认移出当前阶段 |

更新要求：

1. 开始任务时改为 `DOING`；完成实现等待验收时改为 `REVIEW`；验收通过后才改为 `DONE`。
2. `DONE` 必须记录完成日期、验证命令/人工检查、结果和证据位置。
3. 遇到阻塞时记录“现象、影响、已尝试方案、需要谁做什么、下一步检查时间”。
4. 每周追加周期记录，不删除历史；任务状态变化时同步更新本文件汇总。
5. 文档、SQL、API、前端或部署契约变化时，先记录决策，再跨全部受影响层实施。

## 3. 任务状态总表

基线汇总：42 个任务，其中 `DONE=18`、`DOING=18`、`BLOCKED=0`、`TODO=2`、`REVIEW=4`、`DEFERRED=0`。

| ID | 状态 | 最近更新 | 证据或下一步 |
|---|---|---|---|
| PR-00 | `DONE` | 2026-11-27 | 两轮跨制品修复完成；第二轮修正权限代码、进度重放、REPUBLISH、滑动 TTL、progressVersion、删除清理、恢复校验、生产配置与日志脱敏；文档/JSON/路由/权限/错误码一致性与 DOCX 检查通过；证据见 §10.3 |
| PR-01 | `DONE` | 2026-11-27 | 已确认以现有 3 篇 PDF 为参考基线；16 周实施手册已定制入库，开题报告框架与文献综述仍按 GRAD-01 完善，不伪造来源 |
| PR-02 | `DONE` | 2026-11-27 | Python 3.14.10、Node.js 26.13.1（nvm）、npm 11.20.0、Podman 6.2.1 与 MariaDB 13.0.2 已确认；本地 `preparation/.env` 已创建并忽略，管理账号与应用账号的本地口令仅保存在忽略配置中（不在进度文档记录明文），应用账号保留最小权限名称；Python/npm 阿里源与本地前端质量命令通过；MariaDB `elp_app` 登录与 MinIO `elp-media` 私有 Bucket/生命周期已验证；Podman 采用可见配置覆盖验证，R-10 仅影响 PR-06 默认命令 |
| PR-03 | `DONE` | 2026-11-27 | R-12 已闭环：任一 `learning_sessions`、`course_learning_records`（含 `NOT_STARTED`）或 `video_progress` 行均冻结课程结构；canonical SQL、约束正反向用例、Alembic 0002 与数据库文档已同步；MariaDB 13.0.2 全新安装/旧基线升级/全新 Alembic 三条路径的 01/02/03 均 PASSED，26/250/52/6 未变；证据见 §10.5 |
| PR-04 | `DONE` | 2026-11-27 | Python 3.14 + uv 后端脚手架完成；FastAPI 统一响应/requestId/健康检查、SQLAlchemy/MinIO、Worker 入口、Alembic canonical SQL 基线与 14 项 pytest 通过；Ruff/mypy 通过；API 镜像构建并健康 |
| PR-05 | `DONE` | 2026-11-27 | Node.js 26 + Vue 3/TypeScript/Vite 前端脚手架完成；Router/Pinia/Element Plus/Axios、内存会话、基础页面；npm ci、类型检查、5 项 Vitest、构建通过；浏览器结构渲染与同源 API 检查通过 |
| PR-06 | `DONE` | 2026-11-27 | 用户接受可见配置覆盖验证方案；三镜像重建成功，使用正式 MariaDB/MinIO 宿主目录完成全链路：minio-init/migrate 退出 0、web/API/MariaDB/MinIO 健康、Worker 运行、Bucket 私有、CORS、非当前版本生命周期、迁移二次幂等与 26/250/52/6 均通过，临时资源已清理；R-10 仅保留为默认命令限制 |
| PR-07 | `DONE` | 2026-11-27 | uv/pytest/Ruff/mypy 与 Vitest 基线建立；后端 14 项、前端 5 项测试通过；健康检查与前端路由负向/正向用例覆盖；移除未使用的 @vue/test-utils 后 npm audit 为 0 |
| PR-08 | `DONE` | 2026-11-27 | 本地虚构演示数据已导入 `elp` 库：admin/lecturer/employee/lecturer2/multi_role 五账号、普通/敏感课程、DRAFT/PENDING_REVIEW/PUBLISHED/REJECTED/OFFLINE 状态、学习会话/进度/事件、评价/回复与审核记录均齐全；种子脚本位于本地忽略目录，重复执行为 ALREADY_PRESENT；真实视频与生产数据后续按用户任务导入 |
| PR-09 | `DONE` | 2026-11-27 | 自动化准备阶段验收已完成：干净容器链路、健康检查、迁移、MinIO、前端壳、数据库冒烟、质量命令与风险记录均通过；用户于 2026-11-27 明确确认进入 P0，证据见 D-028 与本节周期记录 |
| P0-01 | `DONE` | 2026-11-27 | W1/P0-01A 完成：后端 41 项 pytest、Ruff、mypy 通过；一次性 MariaDB 13.0.2 验证预登录 CSRF、登录轮换、旧会话失效、改密重建和退出；五种子账号真实登录及权限并集/homePath 通过；证据见 §10.7 |
| P0-02 | `DOING` | 2026-11-28 | W2/P0-02A 与 W3/P0-02B 已实现：登录、强制/主动改密、个人资料、显示名称版本锁、退出清理和 `/profile` 路由；前端 118 Vitest、type-check、build 通过；公开路径与未登录深链浏览器通过，认证态浏览器验收待补 |
| P0-03 | `DOING` | 2026-11-28 | W2/P0-03A 与 W3/P0-03B 已实现：权限并集、users/me、个人资料更新、Store、路由守卫、403/404、安全回跳和 `/profile` 保护路由；自动化通过，五账号认证态浏览器矩阵待补 |
| P0-04 | `DONE` | 2026-11-28 | W3/P0-04A、P0-04B 验收通过：分类启用约束与历史保留、讲师本人课程、管理员 `OFFLINE` 编辑、全响应 `sensitivity`、乐观锁、幂等和预览隔离均有契约测试；后端 205 pytest/Ruff/mypy 通过，证据见 §10.8 |
| P0-05 | `DOING` | 2026-11-28 | W4/P0-05A、P0-05B 已实现：讲师工作台、课程列表/创建/编辑、预览目录/播放器与路由模块；前端 127 Vitest、type-check、build 通过；认证态浏览器与预览流/MinIO 联调待补，证据见 §10.11 |
| P0-06 | `DOING` | 2026-11-28 | W4/P0-06A 与 W5/P0-06B 已实现：章节/视频 CRUD、presigned POST、配额预占、对象确认、幂等和元数据任务入队；25 项专项测试通过；真实 MinIO/CORS 联调待补 |
| P0-07 | `DOING` | 2026-11-28 | W5/P0-07A 与 W6/P0-07B 已实现：单次上传、真实进度、处理状态退避轮询、元数据只读和封面回退；11 项专项测试通过；真实 MinIO/认证态浏览器联调待补 |
| P0-08 | `DOING` | 2026-11-28 | W5～W7 的 P0-08A～08E 已实现；本地 MLX Whisper ASR 已接入 Worker，真实 30 秒片段完成 FFmpeg→识别→UTF-8 文本；专项与全量回归通过。外部 AI 与 Linux/GPU 本地 ASR 方案仍待补 |
| P0-09 | `DONE` | 2026-11-28 | W8/P0-09A 与 W9/P0-09B 完成：当前版本就绪复核、提交/通过/驳回、下架/直接重新上架、修改后重审、幂等、不可变审核记录、下架资源隐藏与历史保留；16 项真实 MariaDB 契约测试通过；证据见 §10.16 |
| P0-10 | `DOING` | 2026-11-28 | W10/P0-10A、P0-10B 已实现：平台工作台、审核列表/详情、通过/驳回/下架/重上架、全部课程、分类管理与权限深链；9 项组件测试及路由守卫通过；认证态浏览器验收待补，证据见 §10.17 |
| P0-11 | `DOING` | 2026-11-28 | W4/P0-11A、P0-11B 已实现：已发布课程中心/详情、个人状态、学习工作台和我的学习；9+6 项专项测试通过；P0-09B/P0-14C 已提供后端契约，认证态浏览器与真实媒体联调待补 |
| P0-12 | `DOING` | 2026-11-28 | W5/P0-12A、P0-12B 已实现：课程中心/详情/目录、学习工作台、我的学习、筛选分页和三种学习动作；11 项专项测试通过；认证态浏览器与真实媒体联调待补 |
| P0-13 | `DOING` | 2026-11-28 | W4/P0-13B 与 W7/P0-13A 已实现：私有 Range/预览流、学习会话同键复用、滑动 TTL、新键替代、视频选择与跨会话 nextSequence；36 项专项测试通过；P0-14C 已联调，真实 MinIO/Nginx 待补 |
| P0-14 | `DONE` | 2026-11-28 | W8/P0-14A、P0-14B 与 W9/P0-14C 完成：事件幂等快照、sequence/STALE/冲突、会话校验、同事务汇总、有效观看/倍速/重复周期/完成不回退、查询/保存 DTO 与用户隔离；修复首事件以会话开始时间为策略基准；22 项进度联调测试通过；证据见 §10.16 |
| P0-15 | `DOING` | 2026-11-28 | W8/P0-15C 与 W10/P0-15A、P0-15B 已实现并组合：私有 Range 播放器、断点/完成重播、章节切换、20 秒定时保存、离线队列、序号/会话/CSRF 恢复、视频隔离与学习辅助标签；20 项组件/同步测试通过；真实媒体与认证态浏览器待补，证据见 §10.17 |
| P0-16 | `DOING` | 2026-11-28 | W5/P0-16A 与 W6/P0-16B/16C 已实现：公开评价、讲师回复、管理员隐藏/恢复、独立版本、幂等和不可变处置记录；16 项专项测试通过；17B/17C 管理前端待 W7 |
| P0-17 | `DOING` | 2026-11-28 | W6/P0-17A 与 W7/P0-17B/17C 已实现：学员评论、讲师回复、管理员隐藏/恢复、二次确认、幂等/版本冲突与纯文本 XSS 防护；11 项专项测试通过；认证态浏览器验收待补 |
| P0-18 | `DONE` | 2026-11-28 | W10/P0-18A 与 W11/P0-18B 完成：角色范围、平台工作台、概况/趋势、课程列表排序分页、单课程统计、学员明细、截止状态、公开评价与有界查询；10 项真实 MariaDB 对账/时区/范围/查询次数测试通过；证据见 §10.17～§10.18 |
| P0-19 | `DOING` | 2026-11-28 | W11/P0-19A 与 W12/P0-19B 已实现：讲师/管理员统计、筛选排序分页、趋势/排行/对比、学员明细抽屉、权限与空态/失败；6 项组件测试和路由守卫通过；认证态浏览器验收待补，证据见 §10.18～§10.19 |
| P0-20 | `DOING` | 2026-11-28 | W1/P0-20C 与 W12/P0-20A 完成：独立 MariaDB 13.0.2/MinIO 上五账号建课、上传、元数据/封面、审核、Range、进度、评价/回复/处置、统计和异常恢复均通过；20B 认证态浏览器验收待补，证据见 §10.19 |
| P0-21 | `DOING` | 2026-11-28 | W14 自动化回归已执行：后端安全/媒体子集 194 项、前端安全/纯文本 153 项、仓库密钥模式 0 命中；Chrome/Edge、读屏、缩放与性能人工检查未完成，证据见 §10.20 |
| P0-22 | `DOING` | 2026-11-28 | W15 独立命名卷两次启动、迁移幂等、26/250/52/6、01/02/03、MinIO 私有/CORS、Nginx Range/If-Range/封面缓存、持久化与清理通过；W16 候选报告已整理，浏览器验收阻塞，未冻结/提交，证据见 §10.20 |
| P1-01 | `DONE` | 2026-11-28 | 实时问答后端接入共享路由；课程隔离、服务端引用映射、敏感阻断、预置降级、503/429、脱敏日志和空引用拒绝共 12 项真实 MariaDB 测试通过；外部 AI 仍未配置 |
| P1-02 | `REVIEW` | 2026-11-28 | 学习页 AI 抽屉、纯文本引用、免责声明、错误与迟到响应隔离已实现；15 项专项测试、type-check/build 通过；真实后端与认证态浏览器待联调 |
| P1-03 | `DONE` | 2026-11-28 | 测验配置/题目/开始/保存/交卷/结果/统计接入共享路由；快照、幂等、乐观锁、角色范围、学员答案白名单和并发测试 9 项通过；Ruff/mypy 通过 |
| P1-04 | `REVIEW` | 2026-11-28 | 测验中心、答题/结果、课程入口、讲师配置和独立统计前端已实现并注册路由；前端全量 304 项、type-check/build 通过；真实后端与认证态浏览器待联调 |
| P1-05 | `DONE` | 2026-11-28 | 用户/角色/启停/重置密码/操作日志后端完成；最后管理员并发保护、自停用保护、旧会话撤销和脱敏日志 17 项专项及 80 项认证/资料回归通过 |
| P1-06 | `REVIEW` | 2026-11-28 | 用户管理列表、创建、详情、多角色、启停、重置和只读日志已实现；45 项用户管理/路由测试、type-check/build 通过；真实后端与认证态浏览器待联调 |
| P1-07 | `REVIEW` | 2026-11-28 | 单学员跨课程明细后端 3 项、前端 3 项通过；日期/课程/分类/状态筛选与空列表语义已同步；P0/P1 后端 453 项（含 2 项真实服务集成）和前端 304 项回归通过；人工验收待补 |
| GRAD-01 | `DOING` | 2026-11-27 | 三篇 PDF 已归档；文献综述、开题报告和进度计划仍需整理 |
| GRAD-02 | `TODO` | 2026-11-27 | 等待 GRAD-01；最终稿依赖 P0-22 |
| GRAD-03 | `TODO` | 2026-11-27 | 等待 GRAD-02；如演示 P1，还需等待 P1-07 |

## 4. 既有资产与验证状态

| 资产 | 状态 | 证据 | 尚未验证 |
|---|---|---|---|
| 需求与技术方案 | 已形成 | `preparation/企业员工学习平台_完整技术方案20261126.docx` | 与最终实现的一致性 |
| 前端页面规划 | 已形成 | `preparation/企业员工学习平台_前端页面规划.md` | 浏览器实现、无障碍和兼容性 |
| API 契约 | 已形成 | `preparation/企业员工学习平台_后端API接口设计.md` | 与真实后端的契约测试 |
| 数据库设计 | 已形成并完成兼容验证 | `preparation/企业员工学习平台_数据库设计20261126.md`（唯一基线，无对应 DOCX） | 后续 Alembic 与业务实现一致性 |
| 数据库 SQL 与测试 | 运行时验证通过 | `preparation/database/`；MariaDB 13.0.2 独立空库两遍安装 + 冒烟 + 约束 + `03_restore_integrity.sql`；26/250/52/6；非 UTC/孤儿行负向检查通过；R-12 修复后全新安装/旧基线升级/全新 Alembic 三路径复验通过，证据见 §10.5 | 后续结构变更需重新执行安装、冒烟、约束和恢复完整性检查 |
| 容器与运维骨架 | 镜像与完整链路验证通过 | `preparation/podman-compose.yml`、`preparation/deploy/`；三镜像构建、web/API/MariaDB/MinIO 健康、迁移一次、Bucket 私有、CORS 正确；MariaDB/MinIO 宿主目录绑定已同步 | R-10 已接受为默认命令限制；浏览器按钮点击/截图待用户打开内置 Browser |
| 本地环境示例 | 已形成并完成本地配置 | `preparation/.env.example`、本地忽略的 `preparation/.env` | 无；真实密钥不提交 |
| 参考文献 | 已确认基线 | `preparation/参考文献/` 下 3 篇 PDF；`preparation/毕设16周完整实施手册.docx` V1.1 | 开题报告框架与文献综述 |
| 16 周实施手册 | 已定制并回读校验 | `preparation/毕设16周完整实施手册.docx`；revision 19、516 块、check_document 0 项 | 学校具体日程映射与视觉分页 |
| 后端实现 | P0 已实现，P1 三项后端完成 | `elp-api/`：P0 认证、课程媒体、审核、学习进度、评价、统计与 Worker；P1 实时 AI、测验、用户管理与学员明细已接入共享路由；测试使用真实 MariaDB 13.0.2 | P0 媒体修复收尾、P1 全量回归、真实服务与浏览器联调 |
| 前端实现 | P0/P1 候选已实现 | `elp-web/`：P0 全部业务页面；P1 AI 抽屉、测验中心/答题/结果/配置/统计、用户管理和学员明细均已实现并注册路由；Vitest、类型检查与构建已建立 | P1 认证态浏览器与无障碍联调 |
| 演示业务数据 | 本地已完成 | `preparation/database/demo/seed_local.py`（本地忽略）；`elp` 库含五账号、多状态/敏感课程、学习进度、评价回复与审核记录 | 真实视频与接近生产的数据后续按用户任务导入 |
| 自动化质量体系 | PR-07 完成 | `elp-api/tests/`、`elp-web/tests/unit/`；uv/pytest/Ruff/mypy 与 Vitest | 业务契约、浏览器交互与回归测试随 P0 补齐 |

## 5. 里程碑跟踪

| 里程碑 | 状态 | 目标 | 实际/说明 |
|---|---|---|---|
| M0 设计基线 | `DONE` | PR-00 | 2026-11-26 形成现有设计文档和 SQL 基线 |
| M1 准备完成 | `DONE` | PR-09 | 前后端脚手架、质量基线、本地环境、演示数据与容器链路均已完成；用户于 2026-11-27 确认进入 P0 |
| M2 认证与权限 | `DOING` | P0-03 | 自动化实现与真实 API 回归通过；刷新改密/401 守卫已修复，认证态浏览器待补 |
| M3 课程发布 | `DOING` | P0-10 | 课程、媒体、审核与管理工作台已实现并联调；人工浏览器待补 |
| M4 学习闭环 | `DOING` | P0-15 | 会话、Range、进度、评价与统计已实现；ASR/敏感竞态/配额修复收尾 |
| M5 P0 验收 | `DOING` | P0-22 | 自动化部署验收通过；7 项复查问题修复中，未冻结 |
| M6 P1 验收 | `DOING` | P1-07 | 实时 AI、用户管理已完成，测验前端收尾；全量终验待执行 |
| M7 毕设交付 | `TODO` | GRAD-03 | 未开始 |

## 6. 当前优先级与下一步

建议按以下顺序推进：

1. **P0 复查修复**：非零 Range、会话续期、汇总锁和前端会话守卫已修复；ASR 入队、敏感竞态/派生清理、失败视频配额正在收尾。
2. **P1 增强验收**：实时 AI、测验、用户管理、统计明细前后端已实现，专项与全量自动化回归通过；等待真实候选环境与人工浏览器验收。
3. **最终终验**：P0/P1 全量自动化、真实服务集成、构建、安全与数据库回归；人工浏览器/读屏/缩放缺口单独保留，不伪造通过。
4. **联调遗留**：真实 MinIO/CORS、ASR/AI 服务 Q-02、认证态浏览器、Nginx Range/缓存透传仍需补证。
5. **W2/W3 浏览器遗留**：五账号登录态、403/404、改密和退出清理需授权演示账号补证；公开路径与未登录深链已通过。
6. **GRAD-01**：整理三篇 PDF 的文献综述、开题报告和进度计划；16 周手册已完成定制，继续补齐开题框架与文献内容。

## 7. 风险登记

| 风险 ID | 等级 | 风险 | 影响 | 应对 | 关联任务 |
|---|---|---|---|---|---|
| R-01 | 低 | 数据库基线已在 MariaDB 13.0.2 验证，后续结构仍可能漂移 | 迁移与安装 SQL 不一致或约束回归 | 已通过两遍安装、冒烟和约束测试；后续任何结构变更必须同步 SQL、Alembic、文档和测试并重新验证 | PR-03, PR-04 |
| R-02 | 中 | P0 业务实现已启动，但完整核心闭环尚未形成 | 单模块测试通过不能代表端到端业务可用 | 按 W1～W16 工作包逐项实施，测试随开发前移；共享入口由主代理集成，父任务验收前完成真实联调 | PR-04, PR-05, P0-01～P0-22 |
| R-03 | 低 | Alembic 基线已建立，后续结构仍可能与 canonical SQL 漂移 | 迁移后结构与安装基线不一致 | 首次基线已验证；后续所有结构变更跨 SQL、Alembic、文档和测试同步 | PR-04 |
| R-04 | 中 | 开题报告框架与文献综述尚未完成；16 周实施手册已补充 | 开题、排期和论文依据可能不完整 | 以现有 3 篇 PDF 和已定制手册为基线，继续完成 GRAD-01，不伪造来源 | GRAD-01 |
| R-05 | 中 | MinIO CORS、POST policy 与 Range 联调复杂 | 上传或播放失败，影响核心演示 | 在 P0-06/P0-13 前移负向测试；严格区分公开/内部端点 | P0-06, P0-07, P0-13 |
| R-06 | 高 | 进度并发、全局 sequence 和有效观看口径复杂 | 重复累计、乱序覆盖或统计失真 | 按数据库行锁、eventId、全局序号和服务端时间实现；用并发/重复/跨会话用例验收 | P0-14 |
| R-07 | 中 | P0 ASR/摘要与 P1 实时 AI 依赖外部服务和授权 | 学习辅助或实时问答延期、超时或无法使用真实数据 | P0-08 前确认 ASR/AI 服务、额度、数据授权和降级策略；P1 实时 AI 默认关闭；故障不阻断 P0 核心学习 | P0-08, P1-01, P1-02 |
| R-08 | 中 | 毕业设计范围扩张 | P0 十周无法收敛 | 严格控制 P0/P1/P2 边界；新需求先记录决策并评估排期 | 全部 |
| R-09 | 低 | 本机同时存在 Python 3.14.10 与 3.15，默认解释器可能不是 3.14 | 本地行为与容器行为不同 | 虚拟环境显式使用 Python 3.14；Node.js 26.13.1 已由 nvm 安装并验证；最终验收以容器和锁文件为准 | PR-02, PR-04 |
| R-10 | 低 | 默认 podman machine 仍未挂载项目目录 `/Users/woo/PycharmProjects/...`；直接修改 Machine 挂载未生效，已恢复原配置并重新启动 Redis | 仅影响默认 `podman-compose up` 命令，不影响已验收的覆盖验证方案 | 用户已接受可见配置覆盖验证；正式数据目录保持不变，验证时禁止双实例写入 | PR-06 |
| R-11 | 中 | Worker 没有健康检查 | 进程存活但任务循环卡死时无法被发现 | 需要应用层心跳（心跳文件或健康端点）才有真实信号；仅检查 PID 1 命令行会产生假阳性，故本轮不添加，留到 PR-04/P0-08 与 Worker 实现一并交付 | PR-04, P0-08 |
| R-12 | 低 | 课程结构冻结的数据库覆盖曾遗漏 `NOT_STARTED` 汇总记录和单独 `video_progress`，现已闭环 | 旧库若未执行 Alembic 0002 仍可能允许结构变更 | 8 个结构触发器已按课程范围检查三类学习记录；`0002_curriculum_freeze` 从 canonical SQL 替换受影响触发器；三条数据库路径与正反向约束用例通过，26/250/52/6 未变 | PR-03, P0-04, P0-06, P0-14 |
| R-13 | 低 | 已关闭：ASR/摘要/预置问答阶段冲突 | 原风险为 P0 范围漂移 | 已按用户确认纳入 P0，AGENTS、TASKS、README、API、前端规划与 Word V2.3 同步 | P0-08, P0-15, P1-01, P1-02, GRAD-01 |
| R-14 | 低 | 已关闭：强制改密 CSRF 白名单遗漏 | 原风险为改密流程契约不一致 | 已将公开 `GET /auth/csrf` 同步到 API、AGENTS、前端规划与 Word；实现时补测试 | P0-01, P0-02 |
| R-15 | 低 | 已关闭：幂等键边界不一致 | 原风险为前后端必填/可选歧义 | 已统一以 API §2.5 清单为准并修正前端规划 | P0-04, P1-03, P1-04 |
| R-16 | 低 | 已关闭：文档版本与当前基线过时 | 原风险为误判进度与版本 | AGENTS 基线、前端手册入库说明、API Word 版本已同步，Word 升至 V2.3 | GRAD-01 |

## 8. 待确认事项

| ID | 事项 | 当前默认 | 需要确认的内容 | 影响任务 |
|---|---|---|---|---|
| Q-01 | 开题报告框架与 16 周实施手册 | 16 周实施手册已定制入库；开题报告框架仍待完善 | 无；继续完成文献综述、开题框架和进度计划同步 | GRAD-01 |
| Q-02 | P0 ASR/摘要与 P1 实时 AI 服务 | ASR 支持 remote 与 Apple Silicon local（ModelScope + MLX Whisper）；P1 实时 AI 默认关闭 | 外部 AI 服务提供方、额度、数据授权；Linux/GPU 是否需要 faster-whisper/whisper.cpp 本地后端 | P0-08, P1-01, P1-02 |
| Q-03 | 论文与答辩日期 | 未在仓库中定义 | 具体截止日期、演示时长、是否需要 P1 纳入答辩 | GRAD-01, GRAD-02, GRAD-03 |
| Q-04 | 生产部署 | 首版只要求演示环境可运行；备份脚本不加密，rootless Podman 低端口需额外配置 | 是否有真实域名、服务器和 HTTPS 证书；是否启用备份加密与密钥保管；rootless Podman 是否允许绑定 80/443 或使用可信高端口代理；生产 Nginx 必须替换 `server_name _` 与 `$host` 跳转为真实域名 | PR-06, P0-21 |
| Q-05 | 数据库设计 Word 版本 | 仓库只有 Markdown 基线，不虚构 DOCX | 论文/答辩是否需要额外导出数据库设计 Word；如需，再按 Markdown 生成并同步 | PR-00, GRAD-02 |
| Q-06 | 学习历史冻结的数据库覆盖 | 已确认：任一 `learning_sessions`/`course_learning_records`/`video_progress` 行冻结结构，`NOT_STARTED` 也计入 | 无；canonical SQL、Alembic 0002 与约束测试已复验 | PR-03, P0-04, P0-06, P0-14 |
| Q-07 | ASR/摘要/预置问答所属阶段 | 已确认纳入 P0；实时 AI 问答保留 P1 | 无；AGENTS、TASKS、README、API、前端规划与 Word V2.3 已同步 | P0-08, P0-15, P1-01, P1-02 |
| Q-08 | 强制改密期间 CSRF 白名单 | 已确认允许公开 `GET /auth/csrf` | 无；API、AGENTS、前端规划与 Word 已同步，认证实现时补测试 | P0-01, P0-02 |
| Q-09 | 幂等键边界 | 已确认以 API §2.5 清单为准 | 无；前端规划已移除清单外必填要求，接口实现时按清单测试 | P0-04, P1-03, P1-04 |
| Q-10 | AGENTS 当前基线表述 | 已授权并修正为“前后端脚手架已完成、业务接口与页面尚未实现” | 无；后续随真实业务进度更新 | GRAD-01 |

## 9. 决策记录

| 日期 | 决策 ID | 决策 | 依据 | 影响 |
|---|---|---|---|---|
| 2026-11-26 | D-001 | P0 十周核心闭环，P1 四周增强，P2 暂缓 | 技术方案、前端规划、API 文档 | 全部任务排期 |
| 2026-11-26 | D-002 | 使用服务端 Session + 全链路 CSRF，不使用 JWT 作为业务认证 | API 文档、数据库 Session 模型 | P0-01～P0-03 |
| 2026-11-26 | D-003 | MinIO 私有 Bucket，浏览器签名 POST FormData 单次直传，视频走后端 Range 流 | 技术方案、部署配置 | P0-06～P0-08, P0-13 |
| 2026-11-26 | D-004 | 进度以服务端为事实，sequence 跨会话全局递增，完成按有效观看计算，不展示课程完成百分比 | API、数据库、前端规划 | P0-14, P0-15, P0-18 |
| 2026-11-26 | D-005 | 敏感课程在 API、Worker、数据库三层禁用 AI，不写 AI 日志 | 技术方案、数据库触发器 | P0-04, P1-01, P1-02 |
| 2026-11-26 | D-006 | 数据库基线为 26 表、250 字段、52 触发器、6 视图（形成时仅完成静态检查，运行时验证由 D-009 完成） | 数据库文档、SQL、冒烟脚本 | PR-03, PR-04 |
| 2026-11-27 | D-007 | 任务范围由 `TASKS.md` 唯一维护，状态与证据由 `PROGRESS.md` 唯一维护 | 用户要求建立项目级管理文件 | 后续全部工作 |
| 2026-11-27 | D-008 | 按已接受评审结论同步修复数据库、API、前端规划、Word 技术方案和部署骨架；不虚构运行时验收结果（原文“两份 Word”已于 2026-11-27 更正为仓库实际的一份 Word） | 用户要求全部修复并满足一致性；跨制品复核发现的上传、进度序号、敏感课程、课程结构冻结和恢复脚本问题 | PR-00, PR-03, PR-06 |
| 2026-11-27 | D-009 | 运行基线切换为 MariaDB 13.0.2、Python 3.14、Node.js 26 LTS；数据库兼容问题直接修复并跨制品同步 | 用户明确修改运行目标并授权使用本机 MariaDB 容器测试；MariaDB 13.0.2 实测支持 utf8mb4_0900_ai_ci 别名 | PR-00, PR-02, PR-03, PR-04, PR-05, PR-06 |
| 2026-11-27 | D-010 | 按全量评审结论修复跨制品不一致，口径以下列决策为准：①封面派生字段 `cover_status/cover_object_key/source_video_id` 豁免课程内容锁，允许 Worker 在 `PENDING_REVIEW/PUBLISHED` 回写，不计入 `content_changed`、不要求 `version` 递增，发布门槛仍为 `READY/PLACEHOLDER`；②404 统一为课程 `COURSE_NOT_FOUND`、封面 `COVER_NOT_FOUND`、其它资源 `NOT_FOUND`；③课程学员明细属 P0，单学员跨课程明细属 P1；④视频元数据只读，不提供覆盖式编辑接口，修正需重新上传；⑤对象键前缀固定 `raw/`、`derived/`、`covers/`，与 MinIO 应用用户策略一致；⑥MariaDB 服务器默认时区 `+00:00`，容器 `TZ=Asia/Shanghai` 仅用于日志，统计聚合在应用层按 `Asia/Shanghai`；⑦Nginx 不覆盖上游 `Cache-Control`，缓存策略由 API 按契约设置；⑧仓库仅一份 Word 技术方案，数据库设计以 Markdown 为基线，更正历史记录中“两份 DOCX”的表述 | 用户要求“按顺序全部修复”；AGENTS.md §4 硬契约、TASKS.md 任务范围与 MinIO/Nginx 实际配置 | PR-00, PR-03, PR-06, P0-04～P0-22, P1-05, P1-06 |
| 2026-11-27 | D-011 | 本轮验证与遗留处理口径：①`requirements.in` 为运行时依赖编译源，`requirements.lock.txt` 重生成后 42 个包及全部哈希不变，新增 `requirements-dev.lock.txt`（53 包，含 pytest/Ruff/mypy）；②备份先暂停 MinIO 再取数据库快照，`mariadb-dump --master-data=2` 记录 binlog 坐标，manifest 明确 `consistent=no`，恢复时清理孤儿对象；③Worker 健康检查需要应用级心跳，仅检查 PID 会产生假阳性，故留到 PR-04/P0-08；④冒烟的种子分类断言只适用于全新空库，管理员改过分类的库不用于该断言；⑤本机 podman machine 未挂载宿主目录，PR-06 完整启动标记 BLOCKED，不虚构容器运行结果 | 本轮实测：MariaDB 13.0.2、Compose config、Nginx `nginx -t`、脚本语法、备份 binlog 提取、DOCX 结构检查均通过；R-10 环境阻塞 | PR-02, PR-03, PR-04, PR-06, P0-08 |
| 2026-11-27 | D-012 | 第一轮修复完成后开展第二轮全面检测与修复：只针对当前仓库实际存在的问题，不扩张业务范围；新发现按严重程度排序，跨全部受影响制品同步，并重新执行适用验证 | 用户要求“任务结束后再做一轮检测和修复”；AGENTS.md §7～§9 | PR-00, PR-03, PR-06 |
| 2026-11-27 | D-013 | 第二轮口径：①权限代码不使用 `own/all` 缩写；②学习进度事件是唯一自动重放例外，用户主动业务写请求不自动重放；③课程直接重新发布动作统一为 `REPUBLISH`；④学习会话采用滑动空闲 TTL；⑤`progressVersion` 映射 `video_progress.version`，`syncStatus` 仅前端维护；⑥删除章节/视频在数据库事务内清理任务/资源/配额并写日志，对象存储异步清理重试；⑦新增只读恢复完整性检查，恢复时等待 Alembic 成功；⑧生产 CORS、MinIO 公网端点、TRUSTED_HOSTS、代理 CIDR、TLS 路径强制显式；⑨密码哈希统一 Argon2id，迁移等待日志不输出原始 stderr，MinIO Bucket/生命周期入参增加校验；⑩备份加密、CSP、rootless 低端口与 Nginx 真实域名列为生产前置，不虚构已实现 | 第二轮跨制品复核发现并修复的权限、重放、状态、TTL、版本、删除、恢复、配置、日志与输入校验问题 | PR-00, PR-03, PR-04, PR-06, P0-01～P0-22 |
| 2026-11-27 | D-014 | 前后端脚手架方案：Python 3.14 使用 uv（`pyproject.toml` + `uv.lock`）管理本地与镜像环境，原 `preparation/deploy/api/` pip 依赖锁退役以避免双源；FastAPI 先实现统一响应、requestId、配置、数据库/MinIO 健康检查和 Worker 可运行入口，不提前实现业务接口；Alembic 首个基线直接执行仓库内 canonical SQL 文件并随 API 镜像分发，避免两套结构，`alembic_version` 不计入 26/250/52/6 业务基线；前端使用 Vue 3 + TypeScript + Vite + Router + Pinia + Element Plus + Axios，Session/CSRF 仅存内存；本机无 Node，使用 Node.js 26 容器验证；为避开既有 Podman Machine 无宿主挂载，创建仅临时挂载 Desktop 的独立 machine 做构建/启动/浏览器验证，结束后清理 | 用户明确要求 uv、允许 Podman 拉取启动镜像与临时 Desktop 挂载；PR-04～PR-07 验收要求 | PR-02, PR-04, PR-05, PR-06, PR-07 |
| 2026-11-27 | D-015 | 脚手架联调修正与验证口径：①API 镜像保留 curl 以支持 Compose 健康检查；②MariaDB binlog 场景设置 `log_bin_trust_function_creators=1`，不给应用账号 SUPER；③Alembic 元数据表排除业务计数；④默认 Machine 无宿主挂载且只允许一个 VM，使用命名卷 + `podman cp` 做等价链路，不停止既有 redis/mariadb；⑤MinIO 固定 tag 在 quay/Docker Hub 拉取受限，验证改用可拉取的 MinIO server image（内置 mc）与 JSON 非当前版本生命周期规则，并跳过已失效的 `mc admin user update`；canonical `init.sh` 仍保持固定版本契约，Registry/mc 兼容性作为环境遗留记录，不用临时兼容脚本替换正式基线 | 容器构建与 Compose 实测发现的权限、健康检查、Registry 和 mc 版本问题 | PR-02, PR-04, PR-06 |
| 2026-11-27 | D-016 | MariaDB 与 MinIO 正式数据存储分别改为 `MARIADB_DATA_DIR=/Users/woo/container/mariadb`、`MINIO_DATA_DIR=/Users/woo/container/minio` 宿主目录绑定；仅 `worker_tmp` 保留命名卷。同一目录不得被两个实例同时写入；备份恢复自动识别 MinIO `/data` 的 bind/volume 类型；`down -v` 不删除两个宿主目录 | 用户明确两个正式挂载目录；现有 MariaDB 容器实测绑定前者，MinIO 目录读写挂载通过 | PR-02, PR-06, P0-06, P0-13 |
| 2026-11-27 | D-017 | 本地开发允许复用现有 `mariadb:latest` 及其正式数据目录作为临时替代，但每次使用前必须实测版本为 13.0.2；生产覆盖文件与最终验收固定 `mariadb:13.0.2`。同一数据目录仍不得双实例写入，复用非空目录时 root 密码必须与现有实例一致 | 用户说明两个 MariaDB 镜像中持久化目录属于 latest，并允许开发先替代使用；实测 latest 运行版本为 13.0.2-MariaDB-ubu2604 | PR-02, PR-06 |
| 2026-11-27 | D-018 | MinIO 正式数据目录精确为 `/Users/woo/container/minio/data`；本地开发使用 `docker.io/minio/minio:latest` 及内置 mc，生产覆盖固定 MinIO/mc 版本。MinIO 不支持 `AbortIncompleteMultipartUpload` 生命周期动作，初始化只配置非当前版本 7 天过期，未完成上传由 Worker 按 24 小时策略清理；mc 无 `user update` 时通过删除重建实现账号轮换 | 用户提供本地直接启动命令与真实数据目录；MinIO 官方兼容性文档明确不支持该生命周期动作；完整链路实测初始化曾因此退出 1，修复后连续两次通过 | PR-02, PR-06, P0-06, P0-08 |
| 2026-11-27 | D-019 | API/Worker 镜像使用 `uv sync --frozen --no-dev --no-install-project`，运行时直接从 `/app` 导入源码，不安装项目 wheel；本地 uv 开发流程保持不变 | PyPI 连续两次在拉取 hatchling 元数据时超时；`uv sync --dry-run --no-install-project` 确认无需项目构建后端，随后 API/Worker/Web 三镜像重建成功 | PR-04, PR-06 |
| 2026-11-27 | D-020 | Python 依赖统一使用阿里云 PyPI 镜像，npm 依赖统一使用阿里云 npm 镜像；uv 锁文件重新解析到阿里源，前端通过 `.npmrc` 与 Web 镜像构建使用镜像源 | 用户明确指定镜像地址；`uv lock --check`、npm ci/类型检查/5 项测试/构建及三镜像重建均通过 | PR-02, PR-04, PR-05, PR-06, PR-07 |
| 2026-11-27 | D-021 | PR-01 闭环：以现有三篇 PDF 为参考基线，开题报告框架与 16 周实施手册后续补充，不伪造来源 | 用户明确后续补充 | PR-01, GRAD-01 |
| 2026-11-27 | D-022 | 本地管理账号与应用账号口令仅保存在忽略配置中（不在进度文档记录明文），应用账号保留最小权限名称；Node.js 26 由 nvm 管理；Podman 采用可见配置覆盖验证，直接修改 Machine 挂载未生效且已恢复原配置 | 用户授权选择不影响现有数据的方案；本地 `.env` 已创建并忽略，Redis 数据未受影响 | PR-02, PR-06 |
| 2026-11-27 | D-023 | PR-08 演示数据仅保存在本地忽略目录，使用虚构资料并可重复执行；真实视频与接近生产的数据后续按用户任务导入 | 用户明确暂时本地保存并允许虚构演示资料 | PR-08, P0-20 |
| 2026-11-27 | D-024 | 移除未使用的 `@vue/test-utils` 开发依赖，消除 js-beautify/glob/editorconfig/minimatch 漏洞链；npm 锁文件改为阿里源 | R-12 复核确认该依赖无任何引用；官方 npm audit 从 5 个中危降为 0，前端检查通过 | PR-05, PR-07 |
| 2026-11-27 | D-025 | PR-06 按用户授权的可见配置覆盖方案验收并闭环；PR-09 自动化验收通过后转为 REVIEW，等待用户最终确认 | 完整链路、迁移、MinIO、前端壳、数据库与质量检查均有证据；R-10 降为已接受的默认命令限制 | PR-06, PR-09 |
| 2026-11-27 | D-026 | 课程结构冻结以课程为范围：任一 `learning_sessions`、`course_learning_records`（含 `NOT_STARTED`）或该课程任一 `video_progress` 行存在时，章节/视频新增、删除和 `enabled` 变更均返回 `COURSE_HAS_LEARNING_HISTORY`；标题/排序仍按课程状态允许。canonical SQL 为唯一触发器定义源，Alembic 0002 从中选择并替换受影响的 8 个触发器 | 用户明确确认 AGENTS/数据库文档合同；修复旧触发器只检查会话和 IN_PROGRESS/COMPLETED 汇总记录的遗漏 | PR-03, P0-04, P0-06, P0-14 |
| 2026-11-27 | D-027 | 16 周手册按项目实际基线定制：ASR/摘要/预置问答纳入 P0，实时 AI 保留 P1；强制改密允许公开 `GET /auth/csrf`；幂等键以 API §2.5 清单为准；AGENTS 当前基线修正为脚手架已完成、业务未开始；Word 技术方案升为 V2.3 | 用户逐项确认跨制品冲突，并要求根据其他文件修改、补充 16 周手册及统一信息 | GRAD-01, P0-01～P0-22, P1-01～P1-07 |
| 2026-11-27 | D-028 | 用户明确确认 PR-09 并授权开始 P0 多任务 coding；W1 并行执行 P0-01A 与 P0-20C。P0-20C 只提前准备脚本和脱敏种子，不提前认定 P0-20 父任务完成；共享入口、模型导出和进度记录由主代理统一整合 | 用户“现在开始执行P0多任务，开始coding”；P0_PARALLEL_TASKS.md W1 与任务卡依赖边界 | PR-09, P0-01, P0-20, W2 及后续工作包 |
| 2026-11-27 | D-029 | W1 认证后端与演示脚本验收通过，P0-01 标记 DONE；按顺序启动 W2 的 P0-02A/P0-03A。认证签名密钥当前复用现有非空部署密钥并按认证用途域分隔，未来引入多 API Worker 前必须迁移为独立、持久、共享的密钥配置 | W1 后端/数据库/五账号联调证据；P0_PARALLEL_TASKS.md W2 依赖；P0-01A/P0-20C 任务卡 | P0-01 完成，P0-02/P0-03 进行中，后续并发部署前检查 |
| 2026-11-28 | D-030 | 创建课程及后续重放、详情、预览均为只读或幂等读取，不递增 `version`；初始课程 `version=0` 的首次 `PATCH version=0` 是有效更新。幂等重放必须返回首次 HTTP `201` 和首次响应体，不能把重放降级为 `200` | API §2.5、§9.4 与真实 MariaDB 触发器测试结果；新增 create→replay→detail→preview→PATCH→陈旧 PATCH 回归测试 | P0-04, P0-06, 后续幂等接口 |
| 2026-11-28 | D-031 | 章节/视频写操作统一返回 `{resource, courseVersion}`，删除返回 `{courseVersion}`；版本冲突同时返回子资源 `version` 与 `courseVersion`，前端必须刷新父版本。W4 工作包可实现并通过 mock/隔离库测试，但认证态浏览器、真实 MinIO/Nginx 和跨卡联调未满足前不得标记父任务 DONE | P0-06A 任务卡“返回最新父课程版本”；API §9.7～§9.9；W4 各卡联调前置 | P0-05, P0-06, P0-11, P0-13, W5 及后续联调 |
| 2026-11-28 | D-032 | 进度事件首次处理响应快照使用同事务追加的 `operation_logs.detail_json` 保存并读取，不扩展 `progress_events` 物理结构；重放按首次快照返回，快照缺失视为 409 内部一致性错误。事件存在性读取后先结束 REPEATABLE READ 快照，再锁会话与进度行，避免等待后 1020 | P0-14A 幂等快照要求；数据库事件表无快照字段；MariaDB 13.0.2 并发测试 | P0-14, P0-14C, P0-15B, P0-21B |
| 2026-11-28 | D-033 | 有效观看倍速上限默认 2.0，作为防作弊保守策略；重复观看可在新播放周期继续累计，但完成仍按有效观看封顶到视频时长。该默认值须经后续联调与安全回归确认，不改变 90% 完成阈值契约 | P0-14B 实现与表驱动测试；常规教学播放场景 | P0-14, P0-15A, P0-21B |
| 2026-11-28 | D-034 | 首次进度事件创建 `video_progress` 时，以所学学习会话的 `started_at` 作为策略比较基准，`created_at/updated_at` 仍为服务端当前接收时间；避免首事件自比较后恒为 0。后续事件仍使用上一已接受事件的服务端接收时间。重复 `eventId` 在返回快照前必须匹配用户/课程/视频范围，跨范围碰撞返回 409 且不泄漏他人快照 | P0-14A/P0-14C 真实 API 联调发现首段有效观看为 0；用户隔离与并发恢复安全复核 | P0-14, P0-15B, P0-21B |
| 2026-11-28 | D-035 | 统计默认区间为 Asia/Shanghai 当前日期往前 29 天，日期按本地含当天转换 UTC 半开区间，概况/趋势最大 366 天，排行与对比各取前 10。平台工作台待处理评价为当前 VISIBLE 评价数，学习状态分布为课程学员关系数；评价时间过滤使用当前处置状态，不重建历史公开状态 | API §11.2/§14 未定义默认区间和待处置评价的精确口径；P0-18A 对账测试与前端工作台契约 | P0-10A, P0-18A, P0-19B |
| 2026-11-28 | D-036 | 进度事件网络结果不确定时冻结原 eventId 与请求体；后续观看增量随待处理事件持久化。原事件确认成功后，以服务端返回的 nextSequence 和新 eventId 发送后续增量，避免重复事件忽略新增观看。切换视频时播放器样本必须携带 videoId，父页面忽略已离开视频的卸载样本 | P0-15B 断网/快速切换联调；防止服务端幂等返回首次快照后丢失新增观看或串写新视频 | P0-15A, P0-15B, P0-21B |
| 2026-11-28 | D-037 | Range 流在 API 边界使用有界读取器，即使 MinIO 在异步工作线程忽略 Range 也只返回请求区间；响应长度按区间计算，上游短读视为内部错误。真实集成确认完整对象不能被 206 响应泄漏 | P0-20A 真实 MinIO 联调发现 206 响应携带完整对象；增加服务单元回归 | P0-13, P0-20A, P0-21B |
| 2026-11-28 | D-038 | 用户明确授权先全面检查并修复 P0，再继续执行全部 P1 任务，最后全流程测试并修复 bug。P1 开发可在 P0 自动化基线通过后启动，但 P0-22 不因开发授权而标记 DONE，认证态浏览器/Edge/读屏/缩放和冻结证据仍单独保留；未获授权不提交、打标签或推送 | 用户本轮明确指令；P0 自动化回归、真实服务集成和独立部署已通过 | P0-22, P1-01～P1-07, 最终终验 |
| 2026-11-28 | D-039 | 全面复查发现的 7 项 P0 问题作为修复阻塞：ASR 漏入队、非零 Range 错字节、敏感切换竞态/派生残留、FAILED 视频配额泄漏、进度活动不续期、跨视频汇总并发覆盖、刷新后强制改密/401 守卫缺口。修复必须有专项回归；P1 可并行开发但不得据此声明 P0 验收通过 | 独立代码审查与真实 Range/数据库路径复核 | P0-07, P0-08, P0-13～P0-15, P0-21, P1 全量终验 |
| 2026-11-28 | D-040 | P1 候选实现统一实际状态：实时 AI、用户管理和单学员明细入口已在当前候选页面开放，测验入口随 P1-04 完成后开放；历史“P0 首版不渲染 P1”表述作为 P0 阶段记录保留，不再作为当前候选路由/入口约束。单学员明细对管理员有效筛选无匹配记录时返回 200 空列表，指定课程不可见返回 404 COURSE_NOT_FOUND，讲师无共同课程返回 404 NOT_FOUND | 用户授权继续全部 P1；API §2.4 空列表规则与 §14.9 资源隐藏规则 | P1-01～P1-07, 前端规划, 进度与验收 |
| 2026-11-28 | D-041 | 媒体任务去重槽位仅由 PENDING/RUNNING/RETRY_WAIT 占用，FAILED/SUCCEEDED/CANCELLED 均释放槽位；敏感课程切回普通后创建新 ASR/学习辅助任务，不改写旧终态。canonical SQL 的两个生成列与两个去重触发器同步，Alembic 0003 负责旧库升级 | P0 复查发现 CANCELLED 槽位阻塞重新处理；AGENTS §4.3 终态不可复活与重试新任务契约 | 数据库、Alembic、媒体调度、约束测试与部署验收 |
| 2026-11-28 | D-042 | 候选环境使用独立命名卷绕开 Podman Machine 宿主挂载限制，内部服务显式绕过宿主代理；Web 健康检查使用 wget -Y off。虚构种子的预置问答统一为 id/question/answer/source 契约，真实 HTTP 回归新增学习辅助读取断言 | 独立 Compose 实测发现 bind mount、代理拦截健康检查/MinIO 初始化及旧种子 QA 形状导致 500 | Compose、演示种子、集成测试与最终验收 |
| 2026-11-28 | D-043 | ASR 增加 remote/local 双 provider；local 使用 FFmpeg 16kHz 单声道 WAV + ModelScope + MLX Whisper large-v3-turbo，仅支持 Apple Silicon，模型目录可配置并缓存。MLX/ModelScope 放入可选 local-asr 扩展，避免核心容器拖入 PyTorch/CUDA；本地 provider 与 Worker 共用同一实现，临时演示脚本已按要求删除；Linux/GPU 后续建议 faster-whisper 或 whisper.cpp | 用户要求补充本地语音转文字，本机为 darwin arm64 | ASR provider、配置、Compose、README、测试与部署 |
| 2026-11-28 | D-044 | 按设计需求完成五组只读 code review 并去重：确认 9 项 High、14 项 Medium、2 项 Low。高风险集中在可复用上传签名、上传重试配额泄漏、元数据锁序死锁、Worker 租约 fencing、本地 ASR 超时、过期清理竞态、认证响应竞态、切视频丢进度和讲师发布链路缺入口；本轮只记录，不擅自扩张修复范围 | 用户要求对标现有功能与设计需求进行 code review；五组代理审查后由主代理逐项核对代码 | 后续修复排期、任务状态与回归计划 |
| 2026-11-28 | D-045 | 复查修复轮（3 High + 22 Medium + D-044 增补 #1/#3，26 Low 延后）：①前端补齐讲师“提交审核”入口并恢复 `refreshSessionCsrf` 作用域错误（type-check 曾必失败）；②进度首事件改按事件接收时间播种，首事件 valid=0，静置时间不再折算有效观看；③幂等指纹改 HMAC、重放过期即删并新增 Worker 每日清理、登录限流优先 X-Real-IP 且成功登录清除计数；④新增独立 `AUTH_SECRET`（未配置回退 MINIO 密钥，D-029 兼容）；⑤上传 complete 服务端拷贝到终态键 `raw/…/media.mp4`，presigned 表单重放无法再覆盖已确认视频；⑥锁序统一 C→job→V（metadata 处理器先探测后短持锁、complete_upload 先入队再改视频行）；⑦install.sql 幂等修复旧库 media_jobs 生成列；⑧nginx-tls 启动前占位符守卫；⑨孤儿清理按登记键+LastModified 防误删，derived 重建登记失效；⑩Worker 分发异常隔离；⑪AI 问答两阶段持锁（释放课程行锁后外呼，写日志前重验+触发器兜底）；⑫ASR 确定性错误直接终态；⑬封面刷新对终态任务建新任务；⑭前端 403 会话失效清理浏览器域、重置密码重试重生成幂等键、四处加载竞态 token、网络错误进入 `/network-error`。D-044 复核结论：租约 fencing 已由状态检查+幂等写兜底（不成立）；重试配额泄漏为 24h janitor 有界自愈（降级）；认证响应竞态与切视频丢进度两项原报告无明细，标记待验证。已知一次性影响：部署后存量幂等键指纹换钥，保留期内重放返回 409，换键重试即可 | 用户确认 D-044 修复排期；主代理按批准计划实施并逐项核验 | API 文档 §11.2、`.env.example`、Compose、canonical SQL 已同步；证据见 §12 文件变更记录 |
| 2026-11-28 | D-046 | `pendingModerationCount` 双文档冲突裁决：统一为“已隐藏且尚未恢复（HIDDEN）的评价数”，与字段语义及数据库设计 §5.4 一致；API 文档 §11.2 同步修正，`dashboards.py` 实现同步。若需改回 VISIBLE 口径仅动该一处实现 | 数据库设计 §5.4 与 API 文档原定义相反；按 AGENTS §2 登记后由本轮修复裁决（待项目负责人复核） | 管理员工作台数字语义；统计测试已更新 |

## 10. 周期记录

| 日期 | 任务 ID | 完成工作 | 验证结果 | 问题/风险 | 下一步 |
|---|---|---|---|---|---|
| 2026-11-27 | PR-00, PR-01, GRAD-01 | 复核现有技术方案、前端规划、API、数据库和部署材料；建立项目约定、任务拆分和进度基线 | 文档级复核完成；未执行数据库运行时、容器构建或浏览器测试 | 数据库未运行验证；前后端为空；两份引用资料未找到 | 确认资料范围，准备环境，验证 MySQL 8.4 SQL |
| 2026-11-27 | PR-00, PR-03, PR-06 | 修复评审发现的跨制品不一致，并同步 SQL、测试、Markdown、两份 Word 文档、恢复脚本和进度记录 | Compose 配置、Shell/Python 语法、SQL 静态基线、依赖锁、DOCX 完整性和 Git 空白检查通过；MySQL 运行时、完整镜像构建和浏览器验证未执行 | MySQL 8.4 镜像拉取因 Registry TLS 失败受阻；前后端仍为占位工程 | 网络恢复后执行 PR-03；完成 PR-04/PR-05 后再验证 PR-06；未创建提交 |
| 2026-11-27 | PR-02, PR-03, PR-06 | 切换 MariaDB 13.0.2/Python 3.14/Node.js 26 LTS 基线；修复 MariaDB 触发器与测试兼容问题；更新 Compose、Dockerfile、锁文件、SQL、Markdown、两份 Word 和运维脚本 | 最终逐文件安装两遍；冒烟与约束测试均 PASSED；26/250/52/6 断言通过；Compose 配置、Shell/Python 语法、Git 空白检查通过；Python 3.14 锁文件 42 个包可复现；两份 DOCX 回读且结构检查无问题 | 本地 Python 3.14/Node.js 26 和 `.env` 尚未准备；前后端仍为空，未做完整镜像构建 | 完成 PR-02 本地环境，随后实施 PR-04/PR-05；未创建提交 |
| 2026-11-27 | PR-00, PR-03, PR-06 | 按 D-010/D-011 修复 B1–B4、H1–H12 及中低危跨制品问题：上传签名/对象键、UTC 时区、封面回写锁、Nginx 缓存、TRUSTED_HOSTS、用户契约、乐观锁、P1 边界、404、元数据/配额、READY 冻结、路由/包络、roles、依赖清单、备份与文档 | MariaDB 13.0.2 独立空库两遍安装 + 冒烟 + 约束测试 PASSED，26/250/52/6 不变；dev/prod Compose config、两套 Nginx `nginx -t`、Shell/Python 语法、备份 binlog 坐标提取、DOCX 检查（0 项）、Markdown 结构与空白检查均通过 | R-10：podman machine 未挂载宿主目录，完整 Compose 启动阻塞；Worker 应用级心跳留到 PR-04/P0-08；前后端工程仍未实现 | 修复 Podman Machine 挂载并完成 PR-04/PR-05 后重跑 PR-06；未创建提交 |
| 2026-11-27 | PR-00, PR-03, PR-06 | 按 D-012/D-013 完成第二轮检测与修复：权限代码、进度重放、REPUBLISH、滑动 TTL、progressVersion/syncStatus、删除清理、恢复完整性、生产配置、Argon2id、日志脱敏、MinIO 入参、Web 类型检查与文档验收项 | 两遍安装 + 冒烟 + 约束 + 恢复完整性 PASSED；26/250/52/6；NO PAD=0；非 UTC 与孤儿外键负向检查按预期拒绝；dev/prod Compose config、生产缺省值拒绝、两套 Nginx `nginx -t`、Shell/Python 语法、MinIO 非法入参拒绝、XML、依赖锁、DOCX（revision 43/0 项）、71 个 JSON 示例、26 条路由、15 个权限码、35 个错误码与空白/密钥扫描均通过 | R-10 仍阻塞完整容器启动；备份加密、CSP、rootless 低端口、Nginx 真实域名属生产前置；Worker 心跳待 PR-04/P0-08 | 修复 R-10 并完成 PR-04/PR-05 后做完整容器/浏览器联调；未创建提交 |
| 2026-11-27 | PR-04, PR-05, PR-06, PR-07 | 按 D-014/D-015 搭建 uv/FastAPI 后端与 Vue 3 前端，建立 Alembic SQL 基线、测试与 README 文件树；构建 web/api/worker 镜像并启动独立 Compose 链路 | 后端 Ruff/mypy/14 项 pytest 通过；前端 npm ci、类型检查、5 项 Vitest、构建通过；Compose 内 web/API/MariaDB/MinIO 健康，迁移 `0001_baseline` 仅一次，26/250/52/6 与三套 SQL 测试通过；Bucket 匿名 403、CORS POST/OPTIONS 正确；浏览器结构渲染、控制台 0 错误、同源 `/api/v1/health` 200/no-store | 默认 Machine bind mount 精确命令待 R-10；MinIO 固定 tag Registry 拉取受限，验证用临时兼容脚本；内置 Browser 面板未打开，按钮点击/截图未执行 | 用户打开内置 Browser 后补交互验证；修复 R-10 后复核默认 Compose；未创建提交 |
| 2026-11-27 | PR-02, PR-06 | 按 D-016 将 MariaDB/MinIO 正式数据目录切换为 `/Users/woo/container/mariadb`、`/Users/woo/container/minio` 宿主 bind mount，并添加中文防双写注释；同步 `.env.example`、Compose、备份恢复、Markdown 与 Word 技术方案 | 现有 MariaDB 容器挂载与 MinIO 读写挂载均确认；dev/prod Compose config、全部部署 Shell 语法通过；恢复逻辑支持 MinIO bind/volume；DOCX 保存为 revision 53 且检查 0 项 | 项目目录其余配置文件的默认 Machine bind mount 仍待 R-10；现有 MariaDB 容器占用同一正式目录，未停止；PR-02 的 Node.js 26 与 `.env`、PR-08 演示数据仍未完成 | 用户确认旧 MariaDB 容器处置方式后重跑默认 Compose 与恢复验收，完成 PR-02/PR-08/PR-09；未创建提交 |
| 2026-11-27 | PR-02, PR-06 | 按 D-017 将本地开发 MariaDB 标签改为 `mariadb:latest`，生产覆盖固定 `mariadb:13.0.2`；同步中文注释、AGENTS、README、API 文档与 Word 技术方案 | 实测 latest 为 13.0.2-MariaDB-ubu2604；Compose 解析结果 dev=latest、prod=13.0.2；DOCX 保存为 revision 55 且检查 0 项 | latest 仅作本地开发替代，不降低验收基线；现有容器占用同一数据目录，未停止 | 继续完成 PR-02/PR-06/PR-08/PR-09；未创建提交 |
| 2026-11-27 | PR-00～PR-09 | 执行准备阶段全量检查：后端质量与 Alembic、前端 Node 26 质量、数据库独立回归、镜像构建、Compose/Nginx/脚本、文档结构与密钥扫描 | 后端 14 pytest/Ruff/mypy 通过；Alembic 连续两遍成功且 26/250/52/6；前端 npm ci/type-check/5 Vitest/build/login 路由冒烟通过；MariaDB 安装/冒烟/约束/恢复检查连续两遍通过；三镜像构建、API/Worker 导入、API 503 健康包络、Nginx 语法与静态页冒烟通过；26 路由一致、71 JSON 可解析、Markdown 链接/围栏与 DOCX 检查通过、真实密钥扫描无命中 | PR-01 资料取舍、PR-02 Node/npm 与 `.env`、PR-06 默认 Compose/R-10、PR-08 演示数据、PR-09 总验收仍未完成；前端 npm audit 新增 R-12（5 个中危）；未做完整默认 Compose 启动和浏览器视觉验收 | 先处理 R-10 与旧 MariaDB 容器占用，再完成 PR-02/PR-06/PR-08/PR-09；未创建提交 |
| 2026-11-27 | PR-02, PR-04, PR-06 | 按 D-018/D-019 修正 MinIO 正式数据目录、开发/生产镜像标签、初始化生命周期与账号轮换；API/Worker 改为跳过项目 wheel 安装；使用可见配置覆盖重跑完整链路 | 三镜像重建成功；minio-init 退出 0；web/API/MariaDB/MinIO 健康，Worker 运行；Bucket 匿名 403、CORS POST/OPTIONS、非当前版本 7 天生命周期通过；migrate 二次执行后仍 26/250/52/6 且 alembic_version=1；临时数据库、用户、Bucket、策略和容器均已清理，仅保留既有 redis 与正式数据目录 | 默认 Compose 仍受 R-10 项目文件 bind mount 阻塞；PR-01/PR-02/PR-08/PR-09 未完成；R-12 待处理；未做浏览器视觉验收 | 修复 R-10 或确认可接受覆盖验证方案后关闭 PR-06，再完成 PR-02/PR-08/PR-09；未创建提交 |
| 2026-11-27 | PR-02, PR-04, PR-05, PR-06, PR-07 | 按 D-020 接入阿里云 PyPI/npm 镜像：重生成 uv.lock、增加前端 .npmrc，并同步 Web 镜像构建 | uv lock --check 通过；npm ci、类型检查、5 项 Vitest、构建通过；API/Worker/Web 三镜像使用新锁文件与镜像配置重建成功 | PR-01/PR-02/PR-08/PR-09 仍需人工确认或补充；R-12 仍待处理 | 按人工清单完成剩余准备阶段任务；未创建提交 |
| 2026-11-27 | PR-01, PR-02, PR-05, PR-07, PR-08 | 按 D-021～D-024 闭环 PR-01、完成本地 Node.js 26/nvm 与 `.env`、导入本地虚构演示数据、清理 R-12 | 本机 Node 26.13.1/npm 11.20.0 的前端质量命令通过；`elp` 库含五账号、六门课程（含敏感与五种状态）、学习/评价/审核数据，种子重复执行为 ALREADY_PRESENT；移除未使用的 @vue/test-utils 后官方 npm audit=0；本地 `.env` 与演示脚本均被忽略 | PR-06 仍为 REVIEW，PR-09 待 PR-06 验收；R-10 保留为默认命令限制 | 完成 PR-06 验收后执行 PR-09；未创建提交 |
| 2026-11-27 | PR-02, PR-06, PR-09 | 按 D-025 完成 PR-06 替代方案验收、初始化正式 MinIO 本地 Bucket、验证 MariaDB 应用账号，并将 PR-09 转为 REVIEW | `elp_app` 使用本地忽略配置中的口令可登录 `elp` 并读取五账号；MinIO `elp-media` 为私有、版本化且生命周期正常；Web 镜像按 R-12 清理后的锁文件重建成功；准备阶段自动化验收项全部通过 | 仅剩用户对 PR-09 的最终确认；GRAD-01 文献整理未完成 | 用户确认后进入 P0-01；未创建提交 |
| 2026-11-27 | PR-03 | 按 D-026 修复课程结构冻结：8 个章节/视频触发器改为课程范围检查任一学习会话、任一汇总记录（含 `NOT_STARTED`）或任一视频进度；补充正反向约束用例；新增 Alembic 0002，从 canonical SQL 选择替换受影响触发器；同步数据库 Markdown | MariaDB 13.0.2 一次性无端口容器中，全新 install、旧基线 stamp 0001 后 upgrade、全新 Alembic upgrade 三路径的 01/02/03 全部 PASSED；26/250/52/6；仅 8 个触发器定义变化，全部 52 个触发器语义一致；后端 Ruff/mypy/16 pytest 通过 | 旧数据库必须执行 `alembic upgrade head` 才能获得修复；迁移不提供降级以避免恢复旧遗漏 | 部署/迁移时执行 0002；未创建提交 |
| 2026-11-27 | GRAD-01, PR-00, PR-03 | 按 D-027 定制 16 周实施手册 V1.1，同步 AGENTS/TASKS/README/API/前端规划/Word V2.3；ASR/摘要/预置问答纳入 P0，实时 AI 保留 P1；统一强制改密 CSRF 白名单和幂等键边界；修正文档版本、当前基线与手册入库说明 | 手册 office-docx 保存 revision 19、516 块、check_document 0 项并回读；Word 技术方案 revision 70、642 块、check_document 0 项；API/前端 26 条路由集合一致，32 个页面条目阶段统计为 P0 22/P1 6/混合 2/P2 2；后端 16 pytest、Ruff、mypy 通过；数据库修复证据见 §10.5 | 未进行 Word 视觉分页验证；学校具体日程、PR-09 最终确认、开题框架与文献综述仍待完成 | 完成 GRAD-01 剩余内容；用户确认 PR-09 后进入 P0-01；未创建提交 |
| 2026-11-27 | PR-09, P0-01, P0-20 | 用户确认准备阶段验收并授权 P0 多任务实施；按 W1 启动 P0-01A 认证后端与 P0-20C 演示脚本，记录并行策略和共享文件整合边界 | 进度基线已更新；代码与测试结果待实施后追加 | P0-20C 提前启动属于脚本准备，不代表父任务验收；认证需在真实 MariaDB 会话上联调 | 完成 W1 实现、集成、质量验证和证据记录 |
| 2026-11-27 | P0-01, P0-20, P0-02, P0-03 | 主代理集成 auth 路由/模型/异常处理器；执行认证、演示脚本、数据库和五账号联调；验收 W1 后按顺序启动 W2 P0-02A/P0-03A | 后端 41 pytest/Ruff/mypy 通过；demo 21 pytest、py_compile、sh -n、JSON、Ruff 通过；MariaDB 13.0.2 上 01/02/03 与两轮种子/核验通过；五账号登录、角色并集、homePath 通过；证据见 §10.7 | 认证签名密钥依赖现有部署密钥并限定单 Worker基线；W2 前端 Store 与路由需统一集成，不允许各卡同时改共享入口 | 完成 W2，再启动 W3 P0-02B/P0-03B/P0-04A/P0-04B；未创建提交 |
| 2026-11-27 | P0-02, P0-03, P0-04 | W2 实现并集成 P0-02A/P0-03A；统一错误响应支持可选 data，注册 users 路由，补 Vite `/api` 代理；按顺序启动 W3 P0-03B/P0-04A/P0-04B | 后端 102 pytest/Ruff/mypy；前端 type-check、69 Vitest、build；真实 MariaDB `/users/me`/PATCH/version/409 通过；Vite 代理 CSRF→login→users/me 通过；P0-04A/B 使用独立 elp_w3a_test/elp_w3b_test | P0-02/P0-03 父任务仍有 W3 个人资料/守卫子包；内置 Browser 面板不可见导致登录/改密指针操作未实测，不标记浏览器通过 | 完成 W3 集成与 P0-02B，随后启动 W4；未创建提交 |
| 2026-11-28 | P0-04 | 主代理接手达到 turn 限制的 P0-04B：补齐类型收敛、幂等首次状态重放、路由与模型集成、版本时序回归测试；与已验收 P0-04A 合并完成课程管理后端 | 后端 205 pytest、Ruff、mypy 全部通过；53 项课程/幂等契约测试通过；canonical MariaDB 13.0.2 真实触发器与约束路径执行；应用路由树确认 6 个管理端点注册 | 创建后首次 `PATCH version=0` 成功是正确乐观锁行为；此前脚本把“读取不递增版本”误判为冲突，新增测试覆盖 create→replay→detail→preview→首次 PATCH→陈旧 PATCH 时序 | P0-04 标记 DONE；继续 P0-03B 守卫集成与 P0-02B；未创建提交 |
| 2026-11-28 | P0-02, P0-03 | 修正 P0-02A 两处与员工身份冲突的回跳夹具，统一改为 `/employee/dashboard`；完成 P0-03B Store、权限 Guard、403/404 和安全回跳集成验证 | 前端 110 Vitest、type-check、build 通过；内置 Browser 公开登录表单空值校验、未登录 `/employee/dashboard` 回跳和 `/quizzes` 404 通过 | 五账号登录态、403/404 与改密深链仍需真实账号浏览器验收，不声称已通过 | 按索引执行 P0-02B，并补浏览器认证态证据；未创建提交 |
| 2026-11-28 | P0-02B | 实现个人资料读取、显示名称版本锁、409 草稿保留/重载、主动改密复用、退出清理和 `/profile` 路由模块；同步更新 P0-03B 路由测试 | 前端 118 Vitest、type-check、build 通过；内置 Browser 未登录 `/profile` 回跳通过；真实认证态资料/改密/退出浏览器操作待授权账号补证 | 前端测试环境无 Node 26 原生 localStorage，profile 测试使用内存 Storage 夹具验证平台键清理，不改变生产代码 | P0-02/P0-03 父任务保持 DOING；按索引进入 W4 P0-05A；未创建提交 |
| 2026-11-28 | P0-05, P0-06, P0-11, P0-13 | 按索引完成 W4 六个工作包：讲师课程 UI/预览、章节视频后端、学员课程查询/学习工作台、私有 Range 流；同步 API 写操作响应契约 | 前端 127 Vitest、type-check、build；后端 264 pytest、Ruff、mypy 全通过；专项测试覆盖幂等创建、版本冲突、结构冻结、删除清理、已发布过滤、用户隔离、200/206/416 与预览零写入 | 认证态浏览器、真实 MinIO/Nginx、P0-09B/P0-14C 联调前置未满足，父任务保持 DOING | 按索引进入 W5 P0-06B；未创建提交 |
| 2026-11-28 | P0-06, P0-07, P0-08, P0-12, P0-16 | 按索引完成 W5 六个工作包：上传后端/前端、Worker 队列、学员课程/学习前端、公开评价后端；配额失败项改为不计入占用以匹配清理契约 | 后端 288 pytest、Ruff、mypy；前端 150 Vitest、type-check、build 全通过；上传/队列/清理/评价专项与路由集成通过 | 真实 MinIO/CORS、认证态浏览器和处理模块 08B～08E 尚未联调，父任务保持 DOING | 按索引进入 W6 P0-08B；未创建提交 |
| 2026-11-28 | P0-07, P0-08, P0-16, P0-17 | 按索引完成 W6 七个工作包：元数据/封面/ASR Worker、媒体状态前端、评价回复/处置后端、评论区前端；READY 封面响应接入签名 URL | 后端 316 pytest、Ruff、mypy；前端 159 Vitest、type-check、build 全通过；真实 ffmpeg/ffprobe、ETag/304、404/410、评价版本/幂等/不可变记录与 XSS 测试通过 | Q-02 ASR 服务未确认，真实 MinIO/Nginx 与认证态浏览器未联调，08E/17B/17C 待 W7 | 按索引进入 W7 P0-08E；未创建提交 |
| 2026-11-28 | P0-08, P0-13, P0-17 | 按索引完成 W7 四个工作包：学习辅助生成/读取、学习会话、讲师/管理员评价管理前端；补齐来源/免责声明/六态、同键复用/滑动 TTL/新键替代/nextSequence、处置二次确认/幂等/冲突 | 后端 329 pytest、Ruff、mypy；前端 165 Vitest、type-check、build 全通过；学习辅助 6 项、会话 7 项、评价管理前端 6 项专项通过 | 真实 MinIO/ASR/AI/Nginx 与认证态浏览器未联调，Q-02 仍待服务方决策 | 按索引进入 W8 P0-09A；未创建提交 |
| 2026-11-28 | P0-09, P0-14, P0-15 | 按索引完成 W8 四个工作包：课程就绪校验、进度仓储/事件引擎、有效观看策略、学习辅助面板；进度事件采用追加快照和事务行锁 | 后端 360 pytest、Ruff、mypy；前端 172 Vitest、type-check、build 全通过；就绪 17 项、进度事件 7 项、策略 7 项、面板 7 项专项通过 | 14C API、09B 审核状态机与 15A 学习页尚未组合；真实媒体/认证态浏览器仍待补 | 按索引进入 W9 P0-09B；未创建提交 |
| 2026-11-28 | P0-09, P0-14 | 按索引完成 W9 两个工作包：课程审核/上下架状态机与进度查询/保存 API；修复首事件策略基准和跨用户 eventId 快照隔离 | 后端 384 pytest、Ruff、mypy 通过；审核 16 项、进度 API/事件/策略 22 项专项通过 | 认证态浏览器、真实媒体与 W10 学习页组合仍待补；未创建提交 | 按索引进入 W10 P0-10A |
| 2026-11-28 | P0-10, P0-15, P0-18 | 按索引完成 W10 五个工作包：管理工作台/审核/分类、学习页/播放器、进度离线同步、统计概况/趋势；修复跨视频样本隔离与不确定网络事件增量保留 | 后端 389 pytest、Ruff、mypy；前端 198 Vitest、type-check、build 全通过；管理组件 9 项、学习/同步 20 项、统计 5 项专项通过 | 仅完成公开路径浏览器回跳；认证态页面、真实 Range/MinIO/Nginx 与 ASR/AI 仍待补；未创建提交 | 按索引进入 W11 P0-18B |
| 2026-11-28 | P0-18, P0-19 | 按索引完成 W11 两个工作包：课程统计/学员明细后端与讲师统计前端；统一截止状态、公开评价、角色范围与无百分比口径 | 后端 394 pytest、Ruff、mypy；前端 202 Vitest、type-check、build 全通过；课程统计 5 项、讲师统计 3 项专项通过 | 认证态浏览器与真实数据演示待补；未创建提交 | 按索引进入 W12 P0-19B |
| 2026-11-28 | P0-19, P0-20 | 按索引完成 W12 两个工作包：管理员统计/学员抽屉与真实服务全链路集成；修复异步 Range 完整对象泄漏 | 后端 394 passed+2 integration passed、Ruff、mypy；前端 207 Vitest、type-check、build；管理统计 3 项、Range 12 项通过 | MinIO PutBucketCORS 返回 NotImplemented，浏览器 CORS/Nginx 与认证态 E2E 待补；未创建提交 | 进入 W13 五账号浏览器验收 |
| 2026-11-28 | P0-20 | W13 准备五账号浏览器运行单并完成公开路径回跳检查 | 未登录深链正确回登录；API CSRF 恢复 200 | 认证态登录需要用户亲自完成，禁止 REPL 注入凭据；W13 未完成 | 用户完成登录后执行运行单 |
| 2026-11-28 | P0-21 | W14 执行后端安全/媒体 194 项、前端安全/纯文本 153 项回归与仓库密钥模式扫描 | 全部通过；密钥模式 0 命中；v-html/百分比字段 0 命中 | Chrome/Edge、读屏、缩放、性能人工检查未执行 | 补齐人工验收后方可完成 P0-21 |
| 2026-11-28 | P0-22 | W15 独立命名卷干净部署两次启动，验证迁移、数据库、MinIO、Nginx、持久化与清理 | 26/250/52/6；01/02/03 PASSED；CORS 204；Range 206/200/416、封面 200/304；Worker RUNNING | 外部 ASR/AI 未配置；临时容器/卷已清理，未触碰正式目录 | W16 汇总候选证据，等待浏览器验收 |
| 2026-11-28 | P0-22 | W16 整理候选验收报告、缺陷清单、演示脚本与冻结记录 | 质量命令与自动化证据已引用；高危未关闭缺陷 0（已执行范围） | 浏览器/Edge/读屏/缩放阻塞，未提交、未打标签、未冻结 | 用户完成人工验收并授权后收口 |

历史记录更正（2026-11-27，保留原文不删除）：上表 2026-11-27 第二、三行与 §10.1 中“两份 Word 文档”“两份 DOCX 回读”“DOCX revision 20/15”“两份 Word 设计文档”的表述不准确。在上述历史评审时点，仓库只有一份 Word：`preparation/企业员工学习平台_完整技术方案20261126.docx`；数据库设计只有 Markdown 基线，没有对应 DOCX。本轮已更正 §1、§4 的资产描述，历史周期记录按“不删除历史”规则保留并在此统一更正。后续用户新增并定制 `preparation/毕设16周完整实施手册.docx`，因此当前仓库共有两份 Word；“只有一份 Word”仅适用于上述历史评审时点。

### 10.1 PR-03 验证证据

```text
任务 ID：PR-03
完成日期：2026-11-27
环境：Podman mariadb:latest，实测 13.0.2-MariaDB-ubu2604；一次性容器 elp_verify_main；独立空库 elp_verify；无端口映射
服务器基线：@@global.time_zone=+00:00；@@global.collation_server=utf8mb4_0900_ai_ci；NOW() 与 UTC_TIMESTAMP() 差值 <=1 秒
安装：podman cp preparation/database 到容器 /tmp/preparation/database；在 /tmp/preparation 下连续两遍执行 database/install.sql
安装结果：两次均输出 DATABASE_INSTALL_COMPLETED
冒烟：database/tests/01_smoke.sql
冒烟结果：SCHEMA_SMOKE_TESTS_PASSED
约束：database/tests/02_constraints.sql
约束结果：SCHEMA_CONSTRAINT_TESTS_PASSED
基线断言：26 张基础表、250 个基础表字段、52 个命名触发器、6 个视图，均未变化
新增负向/正向覆盖：PUBLISHED 封面字段单独回写成功且 version 不变；作者内容与封面混合修改拒绝；READY 宽高修改拒绝；READY→FAILED 拒绝；last_watched_at 回退拒绝
初始化幂等：管理员修改分类后重跑安装，分类名称/排序/启停/version/updated_at 保持不变（数据库修复代理独立容器验证）
清理：验证容器已停止；未触碰既有 mariadb/redis 容器与数据卷
证据位置：preparation/database/schema/、preparation/database/tests/、本节周期记录
遗留问题：无数据库运行时阻塞；完整 Compose 镜像构建和业务联调仍待 PR-04/PR-05/PR-06
```

### 10.2 PR-00 / PR-06 修复与验证证据

```text
任务 ID：PR-00, PR-06
完成日期：2026-11-27
变更文件：AGENTS.md、README.md、docs/TASKS.md、docs/PROGRESS.md、preparation/.env.example、preparation/podman-compose.yml、preparation/podman-compose.prod.yml、preparation/deploy/**、preparation/database/**、preparation/企业员工学习平台_后端API接口设计.md、preparation/企业员工学习平台_前端页面规划.md、preparation/企业员工学习平台_数据库设计20261126.md、preparation/企业员工学习平台_完整技术方案20261126.docx、.gitignore、.dockerignore
数据库验证：见 §10.1；SCHEMA_SMOKE_TESTS_PASSED / SCHEMA_CONSTRAINT_TESTS_PASSED；26/250/52/6
Compose 验证：dev podman-compose config exit=0；prod podman-compose -f podman-compose.yml -f podman-compose.prod.yml config exit=0；TRUSTED_HOSTS、LEARNING_COMPLETION_THRESHOLD_RATIO=0.90、LEARNING_SESSION_TTL_SECONDS=1800、--default-time-zone=+00:00、MINIO_LIFECYCLE_NONCURRENT_DAYS=7 均出现在合并结果
Nginx 验证：通过 stdin 将两套配置送入 nginx:stable-alpine-slim，使用临时自签名证书和 --add-host api:127.0.0.1；nginx -t 均 successful
脚本验证：backup.sh、restore.sh、minio/init.sh、api/worker entrypoint、migrate.sh、rotate-app-password.sh 全部 sh -n 通过；wait_for_dependencies.py py_compile 通过
备份验证：MariaDB 13.0.2 实测 mariadb-dump --single-transaction --master-data=2 输出 CHANGE MASTER TO MASTER_LOG_FILE='mysql-bin.000002', MASTER_LOG_POS=790;；backup.sh 的 sed 提取结果 mysql-bin.000002 790
MinIO 生命周期：当时 XML 静态解析通过，包含 abort-incomplete-uploads 与 expire-noncurrent-versions 两条规则；D-018 已据运行时结果更正为仅配置受支持的非当前版本规则
依赖锁：requirements.in 重编译后 42 个包与全部 sha256 哈希不变；requirements-dev.lock.txt 53 包，包含 pytest 9.2.0、Ruff 0.17.6、mypy 2.4.1（该 pip 锁体系已于 D-014 退役，现以 elp-api/pyproject.toml + uv.lock 为唯一依赖源）
DOCX 验证：office-docx apply_ops 39 项内容修复 + 2 项版本元数据修订全部成功；save_document saved=true；最终 revision=37、blockCount=642、size=93824；check_document total=0；回读确认 v-html、x-amz-signature、完成公式、附录 D、V2.1/2026-11-27 等修改已落盘
Markdown 验证：代码围栏、表格列数、重复编号标题、内部章节引用、API/前端 26 条路由集合一致；禁用残留模式扫描与空白检查通过
契约/安全验证：Session+CSRF、资源隐藏 404、私有 Range 流、presigned POST、对象键前缀、封面缓存透传、READY 元数据冻结、版本冲突、P1 首版入口约束均跨文档一致
环境阻塞：podman machine ssh 确认 VM 内不存在 /Users/woo/PycharmProjects/employee-learning-platform，宿主 bind mount 报 statfs no such file or directory；因此未执行 podman-compose up --build，PR-06 标记 BLOCKED
遗留问题：修复 Podman Machine 宿主目录挂载；完成 PR-04/PR-05；Worker 应用级心跳在 PR-04/P0-08 实现；未创建 Git 提交
```

### 10.3 第二轮检测、修复与复验证据

```text
任务 ID：PR-00, PR-03, PR-06
完成日期：2026-11-27
决策依据：D-012/D-013
主要修复：权限码去缩写；进度事件唯一自动重放例外；ONLINE 统一 REPUBLISH；学习会话滑动空闲 TTL；progressVersion 映射与 syncStatus 前端归属；章节/视频删除清理与配额释放；新增 03_restore_integrity.sql；restore.sh 增加归档去重、迁移等待与 minio-init 停止；生产 CORS/MinIO/TRUSTED_HOSTS/代理/TLS 强制显式；Argon2id 统一；迁移日志脱敏；MinIO Bucket/生命周期入参校验；Web 镜像增加 type-check；API 增加 /api/v1/health 契约；同步 TASKS/AGENTS/Word/验收项
数据库正向验证：一次性 MariaDB 13.0.2 容器、独立空库、--default-time-zone=+00:00；install.sql 连续两遍 DATABASE_INSTALL_COMPLETED；01_smoke.sql SCHEMA_SMOKE_TESTS_PASSED；02_constraints.sql SCHEMA_CONSTRAINT_TESTS_PASSED；03_restore_integrity.sql RESTORE_INTEGRITY_TESTS_PASSED；26 表/250 基础表字段/52 触发器/6 视图
数据库负向验证：FOREIGN_KEY_CHECKS=0 注入孤儿 operation_logs 后，03 返回 RESTORE_ORPHAN_FOREIGN_KEY_ROWS；独立 +08:00 服务器上 03 返回 RESTORE_SERVER_TIMEZONE_NOT_UTC
排序规则实测：utf8mb4_0900_ai_ci 下 'a'='a ' 结果为 0（NO PAD），'a'='A' 结果为 1（不区分大小写）
Compose 验证：使用 .env.example 的 dev config exit=0 且 localhost 默认值生效；仅示例配置的 prod config exit=1 并明确拒绝空 FORWARDED_ALLOW_IPS；补齐生产 CORS/MinIO/TRUSTED_HOSTS/代理/TLS 后 prod config exit=0，端口 80/443 与覆盖值正确
Nginx 验证：dev/tls 两套配置通过 stdin 送入 nginx:stable-alpine-slim，临时自签名证书 + --add-host api:127.0.0.1；nginx -t 均 successful
脚本验证：全部部署 Shell 脚本 sh -n 通过；wait_for_dependencies.py py_compile 通过，单 head/多 head/失败脱敏逻辑单元验证通过；restore.sh 合法归档进入环境检查、重复成员与路径遍历归档均按预期拒绝；MinIO 非法 Bucket 与非法生命周期天数均 exit=1；生命周期 XML 解析通过
依赖锁：运行时 42 包、开发 53 包；运行时全部 sha256 哈希均包含在开发锁中
DOCX 验证：office-docx 保存成功，最终 revision=43、blockCount=642、size=94873；check_document total=0；回读确认重放例外、REPUBLISH、滑动 TTL、删除清理、恢复脚本、COVER_GONE、Argon2id、CSP/备份/端口说明已落盘
Markdown/契约验证：7 个 Markdown 文件结构、本地链接、代码围栏、表格列数、空白检查通过；71 个 JSON 示例全部可解析且实体 ID 均为 UUID；API/前端 26 条路由一致；15 个权限码无未定义缩写；35 个错误码前后端覆盖一致
安全/环境：真实密钥扫描无命中；验证容器全部清理，未触碰既有 redis/mariadb；R-10 仍阻塞完整 Compose 启动；未创建 Git 提交
遗留问题：修复 Podman Machine 宿主目录挂载并完成 PR-04/PR-05 后，才能执行完整镜像构建、真实备份恢复与浏览器联调；Worker 应用级心跳在 PR-04/P0-08 实现
```

### 10.4 前后端脚手架与容器链路证据

```text
任务 ID：PR-04, PR-05, PR-06, PR-07
完成日期：2026-11-27
决策依据：D-014/D-015
变更文件：elp-api/（pyproject.toml、uv.lock、app、alembic、tests）、elp-web/（package.json、package-lock.json、src、tests、Vite/TS 配置）、README.md、AGENTS.md、docs/TASKS.md、preparation/deploy/api/Dockerfile、preparation/deploy/worker/Dockerfile、preparation/deploy/mariadb/my.cnf、preparation/database/tests/01_smoke.sql、03_restore_integrity.sql、数据库 Markdown、Word 技术方案
后端验证：uv sync --frozen 成功；uv run ruff check . 通过；uv run mypy app 通过（20 个源文件）；uv run pytest 14 passed
前端验证：Node.js 26 容器 npm ci/npm install 成功；npm run type-check 通过；npm test 5 passed；npm run build 成功（Vite 7.3.8，存在大 chunk 提示但无错误）
Alembic 验证：独立 MariaDB 13.0.2 + DATABASE_URL 执行 upgrade head 成功；current=0001_baseline (head)；第二次 upgrade 无结构变更；排除 alembic_version 后业务表 26、字段 250、触发器 52、视图 6
SQL 验证：Compose 迁移后的 elp 库中 01_smoke.sql、02_constraints.sql、03_restore_integrity.sql 均 PASSED
镜像验证：podman-compose build 成功，生成 localhost/elp-api:local、elp-worker:local、elp-web:local；API 镜像补回 curl 后健康检查通过
Compose 验证：默认 Machine 无宿主挂载，使用临时 podman-compose.verify.yml 将配置注入命名卷；项目 elp_scaffold_verify 中 web/API/MariaDB/MinIO healthy，migrate/minio-init exited 0，worker running
API 验证：GET /api/v1/health 返回 200、Cache-Control: no-store、data 三项 UP；requestId 与 X-Request-ID 一致
MinIO 验证：匿名 GET /elp-media 返回 403；OPTIONS 预检返回 204，Allow-Origin 仅 http://localhost:8080、Allow-Methods POST
浏览器验证：内置 Browser 打开 http://localhost:8080，AX/快照确认标题、中文 lang、脚手架提示与按钮存在；控制台 error/warn 0；浏览器内 fetch('/api/v1/health') 返回 200/no-store/三项 UP
浏览器限制：Native Browser viewport 未附着，AX click 与 screenshot 被策略拒绝；未用脚本点击绕过，待用户打开内置 Browser 后补按钮交互验证
MinIO 环境限制：固定 tag 在 quay.io unauthorized、Docker Hub blob denied/digest mismatch；验证使用可拉取的 MinIO server image 内置 mc、JSON 非当前版本规则并跳过 user update；canonical init.sh 未替换
DOCX 验证：office-docx 保存成功，最终 revision=49、blockCount=642、size=94984；check_document total=0
文档验证：README 已写入完整前后端文件树、uv/npm/Compose 命令与项目信息；Markdown 结构、本地链接、代码围栏、表格、Git 空白与密钥扫描通过
清理：临时 Desktop staging 与随机 `.env` 已删除；独立 `elp_scaffold_verify` 容器保留到交互验证后清理；未触碰既有 redis/mariadb 服务
遗留问题：R-10 默认 Machine bind mount；MinIO 固定 Registry/mc 兼容性；内置 Browser 按钮点击/截图；Worker 应用级心跳在 PR-04/P0-08 实现
提交状态：未创建 Git 提交
```

### 10.5 课程结构冻结修复与 Alembic 0002 证据

```text
任务 ID：PR-03
完成日期：2026-11-27
决策依据：D-026
变更文件：
- preparation/database/schema/02_constraints_indexes.sql
- preparation/database/tests/02_constraints.sql
- preparation/企业员工学习平台_数据库设计20261126.md
- elp-api/app/db/sql_baseline.py
- elp-api/alembic/versions/0002_curriculum_freeze.py
- elp-api/tests/test_baseline_sql.py
- docs/PROGRESS.md

数据库环境命令：
podman network create elp-freeze-net-20261127a
podman run --rm -d --name elp-freeze-db-20261127a --network elp-freeze-net-20261127a -e MARIADB_ALLOW_EMPTY_ROOT_PASSWORD=yes mariadb:13.0.2 --default-time-zone=+00:00 --character-set-server=utf8mb4 --collation-server=utf8mb4_0900_ai_ci
podman cp preparation/database elp-freeze-db-20261127a:/tmp/preparation/database
实测：13.0.2-MariaDB-ubu2604，@@global.time_zone=+00:00，@@global.collation_server=utf8mb4_0900_ai_ci；无端口发布、无持久卷。

全新 canonical 安装：
podman exec -i -w /tmp/preparation elp-freeze-db-20261127a mariadb -uroot --default-character-set=utf8mb4 elp_freeze_fresh < preparation/database/install.sql
结果：DATABASE_INSTALL_COMPLETED

SQL 检查（分别在 elp_freeze_fresh、elp_freeze_upgrade、elp_freeze_alembic 执行）：
podman exec -i elp-freeze-db-20261127a mariadb -uroot --default-character-set=utf8mb4 <db> < preparation/database/tests/01_smoke.sql
podman exec -i elp-freeze-db-20261127a mariadb -uroot --default-character-set=utf8mb4 <db> < preparation/database/tests/02_constraints.sql
podman exec -i elp-freeze-db-20261127a mariadb -uroot --default-character-set=utf8mb4 <db> < preparation/database/tests/03_restore_integrity.sql
结果：三种数据库均输出 SCHEMA_SMOKE_TESTS_PASSED / SCHEMA_CONSTRAINT_TESTS_PASSED / RESTORE_INTEGRITY_TESTS_PASSED；排除 alembic_version 后均为 26 表/250 字段/52 触发器/6 视图。

旧库升级：
先用修复前 canonical SQL 安装 elp_freeze_upgrade，再在一次性 API 容器中执行：
podman exec -w /app -e DATABASE_URL='mariadb+pymysql://root@elp-freeze-db-20261127a:3306/elp_freeze_upgrade?charset=utf8mb4' elp-freeze-api-20261127a alembic stamp 0001_baseline
podman exec -w /app -e DATABASE_URL='mariadb+pymysql://root@elp-freeze-db-20261127a:3306/elp_freeze_upgrade?charset=utf8mb4' elp-freeze-api-20261127a alembic upgrade head
podman exec -w /app -e DATABASE_URL='mariadb+pymysql://root@elp-freeze-db-20261127a:3306/elp_freeze_upgrade?charset=utf8mb4' elp-freeze-api-20261127a alembic current
结果：Running upgrade 0001_baseline -> 0002_curriculum_freeze；current=0002_curriculum_freeze (head)；第二次 upgrade head 无结构变更。
触发器 ACTION_STATEMENT 哈希对比：仅 8 个课程结构冻结触发器变化；升级后受影响定义与全新 install 完全一致。

全新 Alembic：
podman exec -w /app -e DATABASE_URL='mariadb+pymysql://root@elp-freeze-db-20261127a:3306/elp_freeze_alembic?charset=utf8mb4' elp-freeze-api-20261127a alembic upgrade head
结果：空库依次执行 0001_baseline -> 0002_curriculum_freeze；连续第二次成功；全部 52 个触发器去除注释格式差异后与 install.sql 路径一致。

后端检查：
cd elp-api && uv run ruff check .
cd elp-api && uv run mypy app
cd elp-api && uv run pytest
cd elp-api && uv run alembic heads
结果：Ruff 通过；mypy 20 个源文件通过；pytest 16 passed；heads=0002_curriculum_freeze。

清理：
podman stop elp-freeze-api-20261127a elp-freeze-db-20261127a
podman network rm elp-freeze-net-20261127a
结果：仅本次一次性容器/网络被删除；既有 redis 保持运行，既有 mariadb 未被停止或写入；未执行 down -v。
提交状态：未创建 Git 提交。
```

### 10.6 16 周手册定制与跨制品统一证据

```text
任务 ID：GRAD-01, PR-00, PR-03
完成日期：2026-11-27
决策依据：D-027
变更文件：
- preparation/毕设16周完整实施手册.docx
- preparation/企业员工学习平台_完整技术方案20261126.docx
- AGENTS.md、README.md、docs/TASKS.md、docs/PROGRESS.md
- preparation/企业员工学习平台_后端API接口设计.md
- preparation/企业员工学习平台_前端页面规划.md
- preparation/database/schema/02_constraints_indexes.sql、tests/02_constraints.sql
- elp-api/app/db/sql_baseline.py、alembic/versions/0002_curriculum_freeze.py、tests/test_baseline_sql.py

手册验证：office-docx save_document saved=true；revision=19、blockCount=516、size=81675；check_document total=0；回读确认封面、项目基线、16 周表、质量门禁、任务书、测试报告、附录 K 与页眉页脚已落盘。
Word 技术方案验证：revision=70、blockCount=642；check_document total=0；回读确认 V2.3、P0 学习辅助、P1 实时 AI、CSRF 白名单、幂等键边界、当前基线和 P0/P1 周表已落盘。
跨文档验证：API/前端路由表各 26 条且集合一致；前端 32 个编号页面条目阶段统计为 P0=22、P1=6、P0/P1=2、P2=2；EMP-06=P0；旧阶段/版本残留模式扫描为 0。
后端验证：cd elp-api && uv run pytest → 16 passed；uv run ruff check . → All checks passed；uv run mypy app → 20 source files；uv run alembic heads → 0002_curriculum_freeze。
数据库验证：fresh install、旧基线升级、全新 Alembic 三路径 01/02/03 全部 PASSED；26/250/52/6；详见 §10.5。
安全/空白：Markdown 中本地口令明文扫描无命中；git diff --check 通过；手册未记录真实密码、Token 或密钥。
未验证：Word 视觉分页、学校具体日程映射、PR-09 最终确认、开题框架/文献综述、P0/P1 业务实现与浏览器交互。
提交状态：未创建 Git 提交。
```

### 10.7 W1 认证后端与演示脚本验收证据

```text
任务 ID：P0-01（W1/P0-01A）、P0-20（W1/P0-20C）
完成日期：2026-11-27
变更文件：
- elp-api/app/api/v1/{auth.py,router.py}
- elp-api/app/core/security.py
- elp-api/app/main.py
- elp-api/app/models/{__init__.py,role.py,session.py,user.py}
- elp-api/app/schemas/auth.py
- elp-api/app/services/{auth.py,password.py,session.py}
- elp-api/tests/test_auth_backend.py
- preparation/database/demo/{seed_demo.py,verify_demo.py,scenarios.json,README.md,tests/test_demo_scripts.py}
- preparation/scripts/demo/{run_demo.sh,reset_demo.sh}
- .gitignore（精确放行通用演示脚本，继续忽略本地 seed 和产物）

后端验证：
- cd elp-api && uv run pytest → 41 passed；覆盖 CSRF、Argon2id、Session/CSRF 轮换、旧会话失效、强制改密白名单、限流、主应用路由与错误处理器。
- uv run ruff check . → All checks passed。
- uv run mypy app → Success: no issues found in 29 source files。

演示脚本验证：
- uv run pytest ../preparation/database/demo/tests → 21 passed。
- py_compile、sh -n、scenarios.json 解析、uv run --project elp-api ruff check preparation/database/demo preparation/scripts/demo → 全部通过。
- 一次性 mariadb:13.0.2 容器、独立空库 elp_demo_test、canonical 安装完成后：
  - 第一轮 run_demo.sh：status=CREATED，verify status=OK，17 项一致性 checks 全部通过。
  - 第二轮 run_demo.sh：status=ALREADY_PRESENT，verify 再次 OK，未重复插入业务主记录。
  - 数据覆盖：5 个虚构账号/6 个用户角色映射、5 个分类（4 启用/1 停用）、6 门课程（普通 5/敏感 1、五种状态各出现）、7 章节/7 视频、5 学习会话、4 课程学习记录、5 视频进度、10 进度事件、4 评价、2 回复、3 处置记录、10 审核记录、3 操作日志、20 媒体任务。
  - 敏感课程 ai_question_logs=0，AI 生成类媒体任务一致性 0 违规；未关闭 FOREIGN_KEY_CHECKS。

真实 MariaDB 认证验收：
- 使用 mariadb:13.0.2-MariaDB-ubu2604，@@global.time_zone=+00:00，canonical 01_smoke、02_constraints、03_restore_integrity 均 PASSED。
- 登录、两个并发 Session、改密后撤销全部旧 Session、旧 Session 退出返回 401、新 Session 退出返回 200；最终 3 个 Session 全部撤销。
- 五种子账号 admin/lecturer/employee/lecturer2/multi_role 均成功登录；角色并集、mustChangePassword=true、homePath 与固定权限口径一致。
- 响应和演示摘要不含明文密码、密码哈希、Session ID、CSRF Token 或部署密钥。

安全与隔离：
- 数据库/MinIO 正式宿主目录未触碰；共享服务未停止。
- 测试容器无正式数据卷；一次性 elp-w1-db-20261127 保留至 W2 联调期间，验证完成后清理。

遗留项：
- P0-01A 进程内限流和预登录去重依赖单 API Worker；生产多 Worker 前需共享状态和独立认证签名密钥。
- P0-02A/P0-03A W2 实施中；P0-02B/P0-03B 等待 P0-03A 契约稳定。
- P0-20 父任务仍等待全业务链路 P0-10/P0-15/P0-17/P0-19，W1 证据只覆盖 P0-20C 演示基线。
提交状态：未创建 Git 提交。
```

### 10.8 W3 分类与课程管理后端验收证据

```text
任务 ID：P0-04（W3/P0-04A、P0-04B）
完成日期：2026-11-28
变更文件：
- elp-api/app/api/v1/{router.py,categories.py,management_dashboard.py,management_courses.py}
- elp-api/app/models/{__init__.py,course.py}
- elp-api/app/schemas/{category.py,course.py}
- elp-api/app/services/{categories.py,courses.py,course_access.py}
- elp-api/tests/{test_categories*.py,test_courses.py,test_courses_idempotency.py,test_courses_support.py}
- docs/PROGRESS.md

自动化验证：
- cd elp-api && uv run pytest → 205 passed。
- uv run pytest tests/test_courses.py tests/test_courses_idempotency.py → 53 passed。
- uv run ruff check . → All checks passed。
- uv run mypy app → Success: no issues found in 43 source files。
- 课程与幂等测试运行在一次性 MariaDB 13.0.2 隔离库 `elp_w3b_test`，安装 canonical SQL 后由真实 CHECK、触发器、唯一键和视图执行状态机、结构冻结、内容锁、敏感课程阻断及幂等约束；未使用 SQLite 或关闭外键检查的业务路径。
- 应用路由树确认 `/api/v1/management/dashboard`、`/management/courses` 的 GET/POST、`/{courseId}` 的 GET/PATCH、`/{courseId}/preview` 均已注册。

契约覆盖：
- 分类停用后不可作为新选分类，历史关联仍按名称保留；分类不提供删除。
- 讲师强制只管理本人课程；管理员可全量筛选与代建/改派讲师；员工进入管理接口返回 403。
- `DRAFT/REJECTED` 可编辑，`PENDING_REVIEW/PUBLISHED` 内容锁定，`OFFLINE` 仅管理员可编辑。
- 所有课程列表、工作台、详情、预览和管理响应均包含 `sensitivity`；敏感课程学习辅助固定派生 `DISABLED`，且不读取或写入生成内容。
- `version` 冲突返回 `409 VERSION_CONFLICT`，响应 `data` 携带最新版本与状态；只读详情、预览和幂等重放不递增版本。
- 创建 `POST` 缺失 `Idempotency-Key` 返回 400；相同键/相同规范化请求体重放首次结果并保留首次 `201`；相同键/不同请求体返回 `409 IDEMPOTENCY_CONFLICT`；作用域为用户 + 路径 + 键，记录保留至少 24 小时。
- 管理统计只输出 `validVideoCount`、`completedVideoRecordCount`、`learnerCount` 等数量字段；契约测试递归拒绝任何 `progressPercent`、`completionRate` 或百分比字段。
- 预览不创建学习会话、不写课程/视频进度，不计入学习统计。

时序澄清：
- 新建课程初始 `version=0`；创建、重放、详情和预览读取均不会递增版本，因此创建后的首次 `PATCH version=0` 是有效更新并递增至 1。
- 新增回归测试明确覆盖 `create → replay → detail → preview → PATCH version=0 → PATCH version=0`，第一次 PATCH 返回 200，第二次返回 409，数据库版本保持 1，纠正了把首次更新误判为版本冲突的集成脚本预期。

安全与隔离：
- 测试只使用一次性隔离库，未连接正式 `elp` 数据目录，未停止共享 MariaDB/MinIO 服务。
- 测试数据与响应不包含真实密码、密码哈希、Session ID、CSRF Token、MinIO 密钥或 AI API Key。
- SQL 查询字段与筛选条件使用白名单，值使用绑定参数。

遗留项：
- P0-04 父任务的后端验收完成；讲师课程管理前端 P0-05 尚未实施。
- 提交状态：未创建 Git 提交。
```

### 10.9 W2/W3 前端集成与守卫验证证据

```text
任务 ID：P0-02A、P0-03B（前端实现与集成）
完成日期：2026-11-28
变更文件：
- elp-web/src/stores/user.ts
- elp-web/src/router/index.ts
- elp-web/src/router/modules/core.ts
- elp-web/src/composables/usePermission.ts
- elp-web/src/components/common/PermissionGate.vue
- elp-web/src/utils/safeRedirect.ts
- elp-web/tests/unit/{router.spec.ts,permission.spec.ts,auth-components.spec.ts}

夹具修正：
- `returns to the original internal target after login` 的模拟账号仍为 employee，回跳目标由 `/lecturer/dashboard` 改为 `/employee/dashboard`。
- `lands on the original target after a successful password change` 的恢复会话同样为 employee，回跳目标同步改为 `/employee/dashboard`。
- 未放宽权限 Guard；员工访问讲师工作台仍必须进入 `/403`。

自动化验证：
- npm test → 7 个文件、110 项测试全部通过。
- npm run type-check → 通过。
- npm run build → 通过；仅保留 Vite 大 chunk 提示，无构建错误。

内置 Browser 已验证：
- `/login` 页面结构、表单标签、密码显隐按钮和无注册/找回入口。
- 点击登录空表单后出现账号/密码必填错误，未发起登录请求。
- 未登录访问 `/employee/dashboard` 跳转到 `/login?redirect=/employee/dashboard`。
- 未登录访问未注册的 P1 `/quizzes` 跳转到 `/404`，未恢复会话。

待补浏览器证据：
- 五账号真实登录后的首页分流、403/404、受保护路由刷新。
- 强制改密深链、主动改密后 CSRF 轮换、退出后刷新与旧用户数据清理。
- 原因：不得在自动化过程中读取、传递或在 REPL 中暴露真实账号口令；需用户/授权演示账号在浏览器中完成认证态操作。

安全与隔离：
- Session/CSRF 仅保存在前端内存；测试与页面 URL 不包含 Token。
- 未注册 P1 路由；Guard 只做展示层分流，后端仍执行角色、归属和状态授权。
- 未创建 Git 提交。
```

### 10.10 P0-02B 个人中心前端实施证据

```text
任务 ID：P0-02B（W3）
完成日期：2026-11-28
变更文件：
- elp-web/src/pages/ProfileView.vue
- elp-web/src/components/profile/ProfileForm.vue
- elp-web/src/api/profile/{profile.ts,types.ts}
- elp-web/src/api/session/logout.ts
- elp-web/src/router/modules/{profile.ts,core.ts}
- elp-web/tests/unit/{profile.spec.ts,router.spec.ts}

自动化验证：
- npm test → 8 个文件、118 项测试通过；其中 profile 7 项、router 25 项。
- npm run type-check → 通过。
- npm run build → 通过；仅保留 Vite 大 chunk 提示。

功能覆盖：
- `GET /users/me` 展示账号、状态、角色、权限、强制改密标记、会话到期时间、创建时间，并把 CSRF/会话到期时间同步到内存 Store。
- `PATCH /users/me` 只提交 `displayName` 与当前 `version`；成功后更新 Store 显示名称和版本，保留当前 CSRF。
- `409 VERSION_CONFLICT` 不自动重试、不覆盖草稿；重新加载展示服务端最新显示名称，由用户确认后再提交。
- 复用 `ChangePasswordForm` 完成主动改密，成功后应用轮换后的 CSRF 与会话到期时间，当前用户无需重新登录。
- `POST /auth/logout` 成功后清理内存 Session/CSRF、个人资料页面状态、`elp:learning:sessionKey` 与 `elp:progress:pending:*`，保留非平台存储键并回到登录页。
- `/profile` 路由要求 `profile:self`，刷新时先恢复服务端会话；强制改密期间仍可访问。

内置 Browser 验证：
- 未登录访问 `/profile` 跳转到 `/login?redirect=/profile`，未在 URL 中写入 Token。

安全与隔离：
- 未读取或持久化 HttpOnly Cookie；Session/CSRF 不写入 URL、localStorage、sessionStorage 或日志。
- 用户内容全部使用文本插值；未使用 `v-html`。
- profile 测试在 Node 26 测试环境用内存 Storage 替代不可用的原生 localStorage，仅验证业务清理逻辑。

待补浏览器证据：
- 授权账号登录后的资料加载、名称保存、版本冲突重载、主动改密、退出后深链刷新与旧用户数据清理。
- 未在 REPL 中读取或传递真实账号口令，因此不声称认证态浏览器验收通过。

提交状态：未创建 Git 提交。
```

### 10.11 W4 课程管理、学员查询与视频流实施证据

```text
任务 ID：P0-05A、P0-05B、P0-06A、P0-11A、P0-11B、P0-13B
完成日期：2026-11-28

前端验证：
- npm test → 9 个文件、127 项测试通过。
- npm run type-check → 通过。
- npm run build → 通过；仅保留 Vite 大 chunk 提示。
- 覆盖讲师工作台、课程筛选分页、幂等创建、编辑版本冲突、只读状态矩阵、管理员代建讲师 ID、预览目录/非 READY 状态/封面回退/预览流地址和无学习写入。

后端验证：
- uv run pytest → 264 passed。
- uv run ruff check . → All checks passed。
- uv run mypy app → Success: no issues found in 62 source files。
- 课程/幂等 53 项、章节/配额 15 项、课程中心/详情 9 项、学习工作台 6 项、Range/视频流 29 项均通过。
- 数据库测试使用一次性 MariaDB 13.0.2 隔离库 elp_w3b_test 与 canonical SQL；未关闭业务路径外键检查。

契约覆盖：
- 章节/视频 CRUD、排序唯一、子资源 version、父课程 courseVersion、元数据只读、状态锁、学习历史冻结、删除任务/配额/清理日志与派生任务调度。
- 学员课程中心/详情仅返回 PUBLISHED；员工、讲师访客能力一致；敏感课程学习辅助 DISABLED；无完成百分比。
- 学习工作台空态、继续/复习、最近排序、tab/筛选/分页、用户隔离、下架隐藏与 ISO UTC 时间。
- 视频流先鉴权后读取；支持无 Range、单段 Range、suffix、If-Range 不匹配忽略 Range、416 JSON 与零字节鉴权失败；预览不写学习表。
- Nginx dev/tls 静态配置已确认转发 Range/If-Range、proxy_buffering off，且不覆盖上游 Cache-Control。

跨制品同步：
- API §9.7～§9.9 增加章节/视频写操作 {resource, courseVersion} 与删除 {courseVersion} 响应契约。
- 前端路由模块已注册 lecturer dashboard/courses/new/edit/preview；P1 路由仍未注册。

待补联调：
- P0-05A/B 认证态浏览器与真实账号操作。
- P0-05B/P0-13B 真实 MinIO 对象与 Nginx 透传。
- P0-11A/B 等待 P0-09B/P0-14C；P0-13B 等待 P0-08B/P0-09B。
- 未创建 Git 提交。
```

### 10.12 W5 上传、Worker、学员前端与公开评价实施证据

```text
任务 ID：P0-06B、P0-07A、P0-08A、P0-12A、P0-12B、P0-16A
完成日期：2026-11-28

后端验证：
- uv run pytest → 288 passed。
- uv run ruff check . → All checks passed。
- uv run mypy app → Success: no issues found in 74 source files。
- 上传 10 项、队列/清理 8 项、评价 6 项专项测试通过；使用一次性 MariaDB 13.0.2 隔离库与真实 canonical 触发器/唯一键。

上传契约：
- POST 初始化必须 Idempotency-Key；同键同体重放首次 201，同键异体 409，缺失 400。
- 对象键由服务端生成 raw/{讲师UUID}/{视频UUID}/{安全文件名}；拒绝路径穿越。
- presigned POST 使用 MINIO_PUBLIC_ENDPOINT，字段包含 key/Content-Type/policy/x-amz-algorithm/x-amz-credential/x-amz-date/x-amz-signature，policy 限制类型与大小范围。
- 讲师用户行锁串行化配额预占；usedBytes 包含 UPLOADING，FAILED 清理后释放计算占用。
- 确认上传校验真实类型、大小与 MP4 ftyp 头，设置 PROCESSING 并原子创建 VIDEO_METADATA；重复确认不重复入队。

Worker 骨架：
- FOR UPDATE SKIP LOCKED 原子领取、available_at 租约恢复、指数退避、重试上限和终态保护。
- 执行前敏感课程 AI 任务阻断；24 小时 UPLOADING 清理、raw/covers 孤儿与已登记 derived 清理重试、应用心跳和 SIGTERM/SIGINT。
- 处理模块尚未注册时任务明确失败 PROCESSOR_NOT_REGISTERED，不伪装成功。

前端验证：
- npm test → 13 个文件、150 项测试通过。
- npm run type-check、npm run build → 通过；仅保留 Vite 大 chunk 提示。
- FormData 字段原样、文件最后追加、XHR withCredentials=false、真实 progress 事件、413/415/403/网络错误映射。
- 课程中心/详情/目录、学习工作台/我的学习、三种动作、筛选分页、敏感课程无 AI 入口、无完成百分比。

评价契约：
- 公开摘要/分布/列表只聚合 VISIBLE；myReview 仅本人且保留隐藏状态；一人一课一条 409；回复通过单查询关联，无 N+1。

待补联调：
- 独立 MinIO Bucket 真实 POST/CORS/对象确认、认证态浏览器、08B～08E 处理模块和 P0-09B/P0-14C。
- 未创建 Git 提交。
```

### 10.13 W6 媒体处理与评价互动实施证据

```text
任务 ID：P0-08B、P0-08C、P0-08D、P0-07B、P0-16B、P0-16C、P0-17A
完成日期：2026-11-28

后端验证：
- uv run pytest → 316 passed。
- uv run ruff check . → All checks passed。
- uv run mypy app → Success: no issues found in 92 source files。
- 元数据 3 项、封面 8 项、转写 7 项、回复 5 项、处置 5 项专项测试通过。

媒体处理：
- 真实小 MP4 + ffprobe 写入 READY/时长/宽高，数据库冻结元数据；损坏文件置 FAILED，临时目录清理。
- 真实 FFmpeg 提取 JPEG 并写入 covers/{courseId}/{videoId}/{version}.jpg；失败保留旧封面，无旧封面回退 PLACEHOLDER；锁定状态不写 PENDING。
- coverId 绑定课程、对象键、来源视频和版本；动态鉴权、ETag/304、404/410 与私有缓存头通过；管理/学员响应返回签名站内 URL。
- FFmpeg 输出 16kHz 单声道 WAV；ASR 适配器支持配置开关、超时、429/5xx 重试、输入/输出限制；清洗分段写 derived/，失败不改 READY 视频。
- Q-02 服务提供方/额度/数据授权未确认，因此 ASR 仅完成适配器和失败降级，不提交真实密钥。

前端验证：
- npm test → 15 个文件、159 项测试通过。
- npm run type-check、npm run build → 通过；仅保留 Vite 大 chunk 提示。
- 状态轮询退避、READY/FAILED 停止、卸载清理、元数据只读、封面 404/410 回退。
- 评论区评分分布、公开回复、本人评价、提交/重复评价、分页和 XSS 纯文本负向通过。

评价后端：
- 讲师列表只返回本人课程；回复 version 0 新建、独立版本更新/冲突、一条回复、越权 403/404。
- 管理员 HIDE/RESTORE 原因必填、moderation_version、幂等、非法迁移、追加记录和公开聚合实时变化。

待补联调：
- 真实 MinIO/CORS、ASR 服务、Nginx Range/私有缓存透传、认证态浏览器。
- 未创建 Git 提交。
```

### 10.14 W7 学习辅助、学习会话与评价管理实施证据

```text
任务 ID：P0-08E、P0-13A、P0-17B、P0-17C
完成日期：2026-11-28

后端验证：
- uv run pytest → 329 passed。
- uv run ruff check . → All checks passed。
- uv run mypy app → Success: no issues found in 100 source files。
- 学习辅助 6 项、学习会话 7 项专项测试通过。

学习辅助：
- 普通课程生成摘要、预置问答和章节/视频来源，所有内容带“AI 生成内容仅供参考”。
- GET 返回 PENDING/PROCESSING/READY/EMPTY/FAILED/DISABLED 六态；敏感课程直接 DISABLED，不返回内容。
- Worker 执行前再次阻断敏感课程；数据库约束拒绝敏感学习辅助行/AI 任务；不写 ai_question_logs。
- AI provider 支持配置开关、超时、429/5xx 重试、输入输出长度和失败降级；Q-02 未确认，无真实密钥。

学习会话：
- 同用户/课程/sessionKey 有效期内复用并滑动 TTL；服务端时间判定过期。
- 新 sessionKey 在同一事务将旧 ACTIVE 先 EXPIRED 再标记 SUPERSEDED，数据库 ACTIVE 唯一槽位兜底。
- 视频选择优先最近未完成、首次未开始、全部完成；nextSequence=last_sequence+1，跨会话不重置。
- 已完成视频返回 FROM_START/recommendedStartSec=0，同时保留 resumePositionSec；预览不创建会话。

前端验证：
- npm test → 17 个文件、165 项测试通过。
- npm run type-check、npm run build → 通过；仅保留 Vite 大 chunk 提示。
- 讲师回复使用独立 reply.version，409 重载后保留草稿；管理员处置使用 moderationVersion、Idempotency-Key、原因与二次确认。
- 隐藏状态、无物理删除、纯文本 XSS 和讲师/管理员路由权限通过。

待补联调：
- 真实 MinIO/ASR/AI/Nginx、认证态浏览器和 Q-02 服务验收。
- 未创建 Git 提交。
```

### 10.15 W8 就绪校验、进度引擎与学习辅助面板实施证据

```text
任务 ID：P0-09A、P0-14A、P0-14B、P0-15C
完成日期：2026-11-28
变更文件：elp-api/app/schemas/course_readiness.py、elp-api/app/services/course_readiness.py、elp-api/tests/test_course_readiness.py、elp-api/app/models/progress.py、elp-api/app/services/progress_repository.py、elp-api/app/services/progress_events.py、elp-api/app/schemas/progress_policy.py、elp-api/app/services/progress_policy.py、elp-api/tests/test_progress_events.py、elp-api/tests/test_progress_policy.py、elp-web/src/api/learning-assist-types.ts、elp-web/src/api/learningAssist.ts、elp-web/src/components/learning/LearningAssistPanel.vue、elp-web/tests/unit/learning-assist.spec.ts、docs/PROGRESS.md

后端验证：
- uv run pytest → 360 passed。
- uv run ruff check . → All checks passed。
- uv run mypy app → Success: no issues found in 107 source files。
- 就绪校验 17 项、进度事件 7 项、有效观看策略 7 项专项测试通过。

课程就绪：
- 纯函数校验课程字段、启用章节、每章 READY 视频、处理/失败视频、READY 元数据、封面状态与视频归属。
- 返回含 chapterId/videoId/稳定错误码的结构化问题；不写库、不调用 FFmpeg；学习辅助状态不进入阻断条件。

进度事件：
- eventId 全局唯一，首次处理快照存入追加式操作日志；重复事件返回首次 processingResult 与响应。
- sequence 等于 nextSequence 才 APPLIED，较小记 STALE，超前 409 SEQUENCE_CONFLICT 且不落事件。
- 会话行锁、用户/课程/视频一致性、旧会话 409 SESSION_SUPERSEDED；跨会话 nextSequence 连续。
- 同一事务更新 video_progress、course_learning_records、progress_events 与响应快照；完成状态不回退。
- 并发同序号测试得到 APPLIED+STALE；通过结束只读快照避免 MariaDB REPEATABLE READ 等待后 1020。

有效观看：
- 单次增量取申报增量、正向位置差、2.0 倍速上限×服务端经过秒数三者最小值。
- 暂停、负向位置、负增量不计；重复播放新周期继续累计；90% 阈值边界与完成不回退通过。

前端验证：
- npm test → 18 个文件、172 项测试通过。
- npm run type-check、npm run build → 通过；仅保留 Vite 大 chunk 提示。
- 学习辅助面板覆盖六态、摘要、问答、来源、免责声明和 XSS 纯文本负向。

待补联调：
- 09B/14C/15A 组合、真实媒体服务与认证态浏览器。
- 未创建 Git 提交。
```

### 10.16 W9 课程审核状态机与进度 API 实施证据

```text
任务 ID：P0-09B、P0-14C
完成日期：2026-11-28
变更文件：elp-api/app/models/course_audit.py、elp-api/app/schemas/course_audit.py、elp-api/app/services/course_audit.py、elp-api/app/api/v1/course_audits.py、elp-api/app/api/v1/admin_course_status.py、elp-api/tests/test_course_audit.py、elp-api/app/schemas/progress.py、elp-api/app/services/course_progress.py、elp-api/app/api/v1/progress.py、elp-api/tests/test_progress_api.py、elp-api/app/services/progress_events.py、elp-api/app/services/progress_repository.py、elp-api/app/api/v1/router.py、docs/PROGRESS.md

自动化验证：
- uv run pytest -q → 382 passed。
- uv run ruff check . → All checks passed。
- uv run mypy app → Success: no issues found in 115 source files。
- 课程审核 14 项、进度 API/事件/策略 22 项专项测试通过。

课程审核：
- 提交与审核通过均在课程行锁内按当前版本构建就绪快照并调用 P0-09A；空课程、处理中/失败视频、封面未就绪返回 422 与结构化问题。
- DRAFT/REJECTED/OFFLINE 提交、PENDING_REVIEW 通过/驳回、PUBLISHED 下架、OFFLINE 原版本直接重新上架、修改后重审均通过真实 MariaDB 状态机验证。
- 幂等缺失/冲突/重放、版本冲突、驳回原因、越权与额外字段拒绝通过；重放返回首次响应数据。
- 审核/下架/重新上架与管理员 OFFLINE 编辑形成追加记录；直接 UPDATE/DELETE 审核记录被数据库触发器拒绝。
- 下架后学员课程详情/视频流/签名封面分别返回 404 COURSE_NOT_FOUND/NOT_FOUND/COVER_NOT_FOUND，学习记录与视频进度保留。
- 学习辅助 FAILED 不进入发布门槛。

进度 API：
- GET 无记录返回 NOT_STARTED/0/nextSequence=1/progressVersion=0/updatedAt=null；保存返回 APPLIED/STALE 与进度版本。
- 重复事件返回首次快照；STALE 不更新位置或版本；超前序号 409 且不落事件；旧会话 409 SESSION_SUPERSEDED。
- 首事件以会话 started_at 为基准，后续以上一接收时间为基准；暂停/seek/超速/重复周期和 90% 完成边界由策略与 API 测试覆盖。
- 完成时间冻结、有效观看可超过时长、课程汇总同事务更新、最近学习时间单调。
- 客户端 completed/durationSec/syncStatus 等额外字段返回 400；所有响应无进度/完成百分比。
- 跨用户复用 eventId 返回 409，不返回他人快照；课程/视频/用户隔离与未登录 401 通过。

待补：
- W10 管理端与学习页组合、认证态浏览器、真实 MinIO/Nginx/ASR/AI。
- 未创建 Git 提交。
```

### 10.17 W10 管理端、学习页、进度同步与统计实施证据

```text
任务 ID：P0-10A、P0-10B、P0-15A、P0-15B、P0-18A
完成日期：2026-11-28
变更文件：
- elp-web/src/api/admin/{dashboard,course-audits,course-audit,course-status,categories}.ts
- elp-web/src/pages/admin/{DashboardView,CourseAuditListView,CourseAuditView,AllCoursesView,CategoriesView}.vue
- elp-web/src/router/modules/{admin-core,admin-courses,course-learning}.ts、core.ts
- elp-web/tests/unit/{admin-audit-list,admin-course-management,course-learning,progress-sync}.spec.ts、router.spec.ts
- elp-web/src/api/learning/session.ts、src/api/progress.ts、src/api/progress-types.ts
- elp-web/src/components/learning/{VideoPlayer,ChapterDirectory}.vue、src/pages/courses/CourseLearnView.vue
- elp-web/src/composables/useProgressSync.ts、src/services/progressQueue.ts、src/storage/progressQueue.ts
- elp-api/app/schemas/statistics.py、app/services/statistics/{common,dashboards}.py
- elp-api/app/api/v1/{statistics,admin_dashboard}.py、app/api/v1/router.py
- elp-api/tests/{test_statistics_overview,test_courses}.py、preparation/企业员工学习平台_后端API接口设计.md、docs/PROGRESS.md

自动化验证：
- uv run pytest -q → 389 passed。
- uv run ruff check . → All checks passed。
- uv run mypy app → Success: no issues found in 121 source files。
- npm test → 22 个文件、198 项测试通过。
- npm run type-check、npm run build → 通过；仅保留 Vite 大 chunk 提示。

管理端：
- 工作台、审核列表筛选分页、审核深链刷新、员工/讲师 403、审核详情、通过/驳回/下架/重上架、全部课程与分类管理实现。
- 高风险操作二次确认，写请求携带当前 version 和 Idempotency-Key；422 展示结构化章节/视频问题；版本/状态冲突刷新且不自动重试。
- 学习辅助 FAILED 不阻断审核；审核记录只读；分类停用二次确认且无删除入口。
- GET /admin/course-audits 默认待审核，GET /admin/courses/{id}/audit 复用完整预览；列表/详情真实数据库测试通过。

学习页与同步：
- 创建/恢复会话、私有 Range 流、首次/断点播放、完成默认从头与主动续播、章节切换、20 秒定时保存、暂停/拖动/结束/切换前保存实现。
- 学习辅助面板与章节目录并列组合；顶部仅显示已完成视频数/有效视频数。
- 离线事件按用户隔离；网络失败、SEQUENCE_CONFLICT、SESSION_SUPERSEDED、CSRF 失效按规则重放；重复 eventId 不生成新事件。
- 不确定网络结果冻结原事件，确认后以新 eventId 发送后续增量；播放器样本带 videoId，旧视频卸载样本不得写入新视频。
- 退出/切换账号清理旧用户队列和学习 sessionKey；Session/CSRF 不落存储。

统计：
- 讲师强制本人课程，管理员全量，员工 403；默认 Shanghai 近 30 天，最大 366 天。
- 学习人数/次数/完成视频/公开评价与底表对账；隐藏评价不进入公开聚合；截止状态和上海午夜边界通过。
- 无数据日期补零；趋势、概况、工作台、排行/对比使用有界批量查询，N+1 检查通过；无完成百分比。

浏览器验证：
- 内置 Browser 打开 /admin/course-audits，未登录正确回到 /login?redirect=/admin/course-audits；CSRF 接口恢复 200，控制台仅保留预期 /users/me 401。
- 认证态工作台、审核交互、播放器、离线和键盘/读屏矩阵未执行：不得猜测或通过 REPL 注入凭据。

遗留：
- 真实 MinIO POST/CORS/Range、Nginx 透传、ASR/AI 与认证态浏览器仍待后续联调。
- 未创建 Git 提交。
```

### 10.18 W11 课程统计与讲师统计前端实施证据

```text
任务 ID：P0-18B、P0-19A
完成日期：2026-11-28
变更文件：elp-api/app/schemas/course_statistics.py、elp-api/app/services/statistics/courses.py、elp-api/app/api/v1/statistics_courses.py、elp-api/app/api/v1/router.py、elp-api/tests/test_course_statistics.py、elp-web/src/api/statistics/{types,overview}.ts、elp-web/src/components/statistics/{MetricCard,TrendTable,LearningOverview}.vue、elp-web/src/pages/lecturer/StatisticsView.vue、elp-web/src/router/modules/{lecturer-statistics,core}.ts、elp-web/tests/unit/{lecturer-statistics,router}.spec.ts、docs/PROGRESS.md

自动化验证：
- uv run pytest -q → 394 passed。
- uv run ruff check . → All checks passed。
- uv run mypy app → Success: no issues found in 124 source files。
- npm test → 23 个文件、202 项测试通过。
- npm run type-check、npm run build → 通过；仅保留 Vite 大 chunk 提示。

课程统计：
- 课程列表支持关键词、课程/分类/讲师、日期、四种白名单排序和分页；管理员全量、讲师本人。
- 单课程返回基本信息、与 18A 一致指标、Shanghai 分日趋势、截止视频/学员状态分布。
- 学员明细支持关键词、状态和分页，返回学员、状态、完成/有效视频数及开始/最近/完成时间。
- 讲师访问他人课程返回 404 COURSE_NOT_FOUND；无统计权限 403；隐藏评价不进入公开评价聚合。
- 列表/详情/学员明细使用常数批量查询，查询次数测试通过；无完成百分比。

前端：
- 讲师统计支持日期、课程、分类筛选，展示学习人数、学习中/完成人数、完成视频、学习次数、公开评价与平均评分。
- 趋势、课程排行、上一等长区间完成对比和状态分布均提供表格/文字替代，无新增图表依赖。
- LearningOverview/MetricCard/TrendTable 可作为后续学员工作台复用组件；当前未修改 P0-12B。
- 覆盖加载、空数据、网络失败重试、筛选重置、纯文本 XSS 与员工 403。

遗留：
- 认证态浏览器、真实统计演示与跨卡联调仍待补；未创建 Git 提交。
```

### 10.19 W12 管理员统计与真实服务全链路集成证据

```text
任务 ID：P0-19B、P0-20A
完成日期：2026-11-28
变更文件：
- elp-web/src/api/statistics/admin.ts、src/pages/admin/StatisticsView.vue
- elp-web/src/components/statistics/{CourseLearnersDrawer,AdminTrendChart}.vue
- elp-web/src/router/modules/{admin-statistics,core}.ts、tests/unit/{admin-statistics,router}.spec.ts
- elp-api/tests/integration/{conftest,helpers}.py、test_p0_flow.py、test_p0_recovery.py
- elp-api/app/services/video_stream.py、tests/test_video_stream_service.py、docs/PROGRESS.md

自动化验证：
- uv run pytest -q → 394 passed, 2 skipped（集成测试默认跳过）。
- P0_INTEGRATION=1 uv run pytest tests/integration/test_p0_flow.py tests/integration/test_p0_recovery.py -q → 2 passed。
- uv run ruff check .、uv run mypy app → 通过（124 个源文件）。
- npm test → 24 个文件、207 项测试通过；type-check、build 通过。
- Range 服务/API 12 项、管理统计 3 项专项通过。

管理员统计：
- 平台指标、日期/课程/分类/讲师/关键词筛选、课程统计排序分页、趋势文字替代、完成对比和学员明细抽屉实现。
- 抽屉支持关键词/状态/分页，展示完成/有效视频数和时间；员工/讲师访问管理统计进入 403。
- 不新增图表依赖，不输出完成百分比或 P1 单学员跨课程明细入口。

真实环境：
- 独立 mariadb:13.0.2（127.0.0.1:13307，tmpfs）与 MinIO latest（127.0.0.1:19000，tmpfs）；测试 Bucket elp-p0-media 私有。
- 每个集成 session 重建 elp_demo_test_p0、安装 canonical SQL、执行 P0-20C 五账号虚构种子；临时容器已停止并由 --rm 清理。
- 五账号完成强制改密、建课、章节、presigned POST、真实 ffprobe/FFmpeg 元数据与封面、审核发布、Range、会话/进度、评价/回复/隐藏恢复、统计和敏感课程阻断。
- ASR/AI 未配置时学习辅助失败降级，视频 READY、审核、播放和进度不受影响。
- 异常覆盖上传失败新幂等键、配额释放、封面重试/占位、孤儿对象清理、重复/乱序/超前进度、旧会话和完成状态保留。
- 真实联调发现 MinIO 在异步线程可能忽略 Range；有界读取器确保 206 只返回请求字节，完整对象不泄漏。

遗留：
- PutBucketCORS 在当前 MinIO 返回 NotImplemented；真实浏览器 CORS 预检未通过，不得声称上传浏览器联调完成。
- Nginx Range/缓存透传、外部 ASR/AI 服务与认证态五账号浏览器仍待补。
- 未创建 Git 提交。
```

### 10.20 W13～W16 浏览器、回归、部署与候选冻结证据

```text
任务 ID：P0-20B、P0-21A、P0-21B、P0-21C、P0-22A、P0-22B
日期：2026-11-28
状态：自动化验收完成；人工浏览器/读屏/缩放与冻结阻塞

变更文件：
- docs/evidence/p0-e2e/runbook.md
- docs/evidence/p0-regression/{security,media-concurrency,accessibility,browser-compatibility,performance}.md
- docs/evidence/p0-acceptance/{clean-environment,database-baseline,deployment-log,final-report,defect-list,demo-script,freeze-record}.md
- docs/PROGRESS.md

自动化质量：
- uv run pytest -q → 394 passed, 2 skipped。
- P0_INTEGRATION=1 两项真实集成 → 2 passed。
- Ruff/mypy → 通过。
- npm test → 207 passed；type-check/build → 通过。
- 安全/媒体后端子集 194 passed；前端安全/纯文本 153 passed。
- 私钥/AWS Key/OpenAI 风格 Key/Bearer Token 扫描 0 命中；v-html/进度百分比字段 0 命中。

干净部署：
- 独立项目 elp_p0_acceptance，自建命名卷，不绑定正式数据目录。
- 两次启动成功；migrate/minio-init 退出 0；Worker 心跳 RUNNING。
- 26 基础表/250 字段/52 触发器/6 视图；01/02/03 全部 PASSED。
- MinIO 匿名 403、CORS OPTIONS 204；Nginx Range 206 10 字节、If-Range 200 全量、416、封面 200/304。
- 数据库标记、Alembic 版本和已引用视频重启后保留；孤儿 marker 被 Worker 清理。
- 临时容器与三个命名卷已删除；未停止既有 elp-w1-db-20261127。

人工阻塞：
- 五账号认证态浏览器：需要用户亲自登录，运行单已准备。
- Chrome/Edge、1280～1440、200% 缩放、键盘/读屏与性能观察未执行。
- 外部 ASR/AI 未配置，已验证失败降级。

冻结：
- 候选工作树未提交，未打标签或推送；不得声明 P0 全部验收完成。
```

## 11. 证据记录模板

复制以下格式追加到周期记录或任务行，不得只写“已完成”：

```text
任务 ID：
完成日期：
变更文件：
自动化验证：命令 + 结果
人工验证：环境 + 操作 + 结果
契约/安全验证：权限、CSRF、脱敏、异常路径
证据位置：日志、截图、测试输出或提交哈希
遗留问题：无 / 具体说明
```

## 12. 文件变更记录

| 日期 | 变更 |
|---|---|
| 2026-11-27 | 创建项目进度基线，登记 42 个任务、既有资产、风险、待确认事项和决策记录 |
| 2026-11-27 | 同步跨制品一致性修复和 MySQL 8.4 运行时阻塞，更正本机运行目标与任务状态 |
| 2026-11-27 | 完成 MariaDB 13.0.2 兼容验证并切换 Python 3.14/Node.js 26 LTS 基线；PR-03 标记 DONE，更新部署、SQL、文档和证据 |
| 2026-11-27 | 按 D-010/D-011 完成全量评审修复：上传签名/对象键、UTC 时区、封面锁、Nginx 缓存、TRUSTED_HOSTS、用户/版本/配额/元数据契约、P1 边界、404、READY 冻结、路由/包络、roles、依赖清单、备份与文档；重跑数据库测试、Compose/Nginx/脚本/DOCX/Markdown 验证；PR-00/PR-03 DONE，PR-06 因 R-10 BLOCKED；未创建提交 |
| 2026-11-27 | 按 D-012/D-013 完成第二轮检测与修复：权限/重放/REPUBLISH/TTL/进度版本/删除清理/恢复完整性/生产配置/日志脱敏/MinIO 入参/Web 类型检查/健康检查契约；新增恢复完整性负向验证并重跑全部适用检查；证据见 §10.3；未创建提交 |
| 2026-11-27 | 按 D-014/D-015 完成 uv/FastAPI 后端、Vue 3 前端、Alembic SQL 基线、测试与 README 文件树；构建三镜像并验证独立 Compose 链路；PR-04/PR-05/PR-07 DONE，PR-06 REVIEW；证据见 §10.4；未创建提交 |
| 2026-11-27 | 按 D-026 修复课程结构冻结触发器，补齐 NOT_STARTED/单独 video_progress/无学习记录正反向用例，新增 Alembic 0002 并同步数据库 Markdown；MariaDB 13.0.2 三条数据库路径与 26/250/52/6 复验通过，证据见 §10.5；未创建提交 |
| 2026-11-27 | 按 D-027 定制 16 周实施手册 V1.1，统一 P0/P1 范围、16 周排期、技术/数据库/部署/安全/验收口径；同步 AGENTS、TASKS、README、API、前端规划与 Word V2.3；完成 DOCX 结构检查、路由/页面一致性、后端质量与数据库复验，证据见 §10.6；未创建提交 |
| 2026-11-27 | 完成 W1：P0-01 认证后端 DONE、P0-20C 演示脚本验收通过；集成 auth 路由/模型/异常处理器，执行后端 41 项测试、demo 21 项测试、MariaDB 13.0.2 真实认证和五账号联调；启动 W2 P0-02A/P0-03A；证据见 §10.7；未创建提交 |
| 2026-11-28 | 完成 P0-04：P0-04A 分类后端与 P0-04B 课程管理后端验收通过；修复幂等重放状态与类型收敛，注册 dashboard/course 路由和 Course 模型导出，新增版本时序回归测试；后端 205 pytest/Ruff/mypy 通过；证据见 §10.8；未创建提交 |
| 2026-11-28 | 修正 P0-02A 两处回旋测试夹具并完成 P0-03B 权限 Store/路由守卫集成；前端 110 Vitest、type-check、build 通过，内置 Browser 公开路径与未登录深链通过；证据见 §10.9；未创建提交 |
| 2026-11-28 | 完成 P0-02B 个人中心前端：资料读取/显示名称版本锁/冲突重载/主动改密/退出清理与 `/profile` 路由；前端 118 Vitest、type-check、build 通过，未登录深链浏览器通过；证据见 §10.10；未创建提交 |
| 2026-11-28 | 完成 W4 六工作包实施：讲师课程 UI/预览、章节视频后端、学员查询/学习工作台、私有 Range 流；前端 127 项、后端 264 pytest/Ruff/mypy 通过，API 写操作契约同步；证据见 §10.11；未创建提交 |
| 2026-11-28 | 完成 W5 六工作包实施：上传后端/前端、Worker 队列、学员课程/学习前端、公开评价后端；后端 288 pytest/Ruff/mypy、前端 150 Vitest/type-check/build 通过；证据见 §10.12；未创建提交 |
| 2026-11-28 | 完成 W6 七工作包实施：元数据/封面/ASR Worker、媒体状态前端、评价回复/处置、评论区；后端 316 pytest/Ruff/mypy、前端 159 Vitest/type-check/build 通过；证据见 §10.13；未创建提交 |
| 2026-11-28 | 完成 W7 四工作包实施：学习辅助、学习会话、讲师/管理员评价管理前端；后端 329 pytest/Ruff/mypy、前端 165 Vitest/type-check/build 通过；证据见 §10.14；未创建提交 |
| 2026-11-28 | 完成 W8 四工作包实施：课程就绪校验、进度仓储/事件引擎、有效观看策略、学习辅助面板；登记操作日志快照和倍速默认值决策，后端 360 pytest/Ruff/mypy、前端 172 Vitest/type-check/build 通过；证据见 §10.15；未创建提交 |
| 2026-11-28 | 完成 W9 两工作包实施：课程审核/上下架与进度查询/保存 API；修复首事件策略基准和 eventId 范围隔离，后端 384 pytest/Ruff/mypy 通过；证据见 §10.16；未创建提交 |
| 2026-11-28 | 完成 W10 五工作包实施：管理端、学习页/播放器、离线进度同步、统计概况/趋势；后端 389 pytest/Ruff/mypy、前端 198 Vitest/type-check/build 通过；证据见 §10.17；未创建提交 |
| 2026-11-28 | 完成 W11 两工作包实施：课程统计/学员明细与讲师统计前端；后端 394 pytest/Ruff/mypy、前端 202 Vitest/type-check/build 通过；证据见 §10.18；未创建提交 |
| 2026-11-28 | 完成 W12 两工作包实施：管理员统计/学员抽屉与真实服务全链路集成；后端 394+2 集成测试、前端 207 Vitest/type-check/build 通过；证据见 §10.19；未创建提交 |
| 2026-11-28 | W13 准备五账号浏览器运行单，认证态验收受用户登录阻塞；W14 自动化安全/媒体回归通过，人工浏览器/读屏/缩放待补；证据见 §10.20 |
| 2026-11-28 | W15 独立干净部署、数据库、MinIO/CORS、Nginx Range/缓存与持久化通过；W16 候选报告/缺陷/演示/冻结记录已整理，整体验收与冻结仍阻塞；未创建提交 |
| 2026-11-28 | P0 复查修复非零 Range、学习会话续期、课程汇总行锁、刷新强制改密与统一 401 清理；对应专项回归通过。媒体 ASR/配额/敏感竞态修复仍在进行 | Range 返回精确请求字节；ACCEPTED 事件续期；两视频并发完成汇总不丢失；前端会话/客户端相关 146 项通过 | 媒体修复结果待合并后复验 | 完成 P0 媒体修复并跑全量回归 |
| 2026-11-28 | 完成 P1-01/P1-02 实时 AI 前后端、P1-05/P1-06 用户管理前后端、P1-07 学员明细主体；接入共享路由并修正空引用拒绝、AI 请求超时和明细空筛选语义 | AI 后端 12 项、用户管理专项 17 项、学员明细后端 3 项；AI/用户管理/会话/路由前端 77 项、学员明细 3 项通过 | 真实 AI 未配置；认证态浏览器未验证 | 收尾 P1-04 测验前端并执行 P0/P1 全流程终验 |
| 2026-11-28 | 同步 P1 候选路由/入口、AI 引用与测验错误码到 API/前端规划；Word 技术方案升级 V2.4 并回读；全新 MariaDB 13.0.2 空库重新执行 canonical 安装与三项 SQL 检查 | DOCX check_document 0 项、revision 8、blockCount 642；DATABASE_INSTALL_COMPLETED、SCHEMA_SMOKE_TESTS_PASSED、SCHEMA_CONSTRAINT_TESTS_PASSED、RESTORE_INTEGRITY_TESTS_PASSED | 首次冒烟容器连接中断，保留现场重跑后确认短暂环境问题；临时容器已清理 | 将结果纳入最终全流程终验 |
| 2026-11-28 | 完成 P0 媒体 ASR 入队、敏感竞态、派生清理、FAILED 配额修复；追加终态槽位修正、敏感切回重调度、测验行锁顺序与测试夹具修复 | 后端分类 26 项＋其余 420 项通过，2 个真实服务集成用例随后通过；Ruff/mypy 全量通过；canonical 安装/冒烟/约束/恢复与 Alembic 0003 升级通过 | 真实 ASR/AI 未配置；认证态浏览器、Edge、读屏、缩放仍未验收 | 执行 P1 前端收尾与 P0/P1 全流程终验 |
| 2026-11-28 | 完成 P1-04 测验中心/答题/结果/讲师配置/统计与 P1-07 学员明细收尾，注册测验路由并同步错误码 | 前端 32 个文件 304 项测试、type-check、build 通过；后端总计 448 项通过（含 2 项真实 MariaDB/MinIO 集成）；npm audit 0、uv lock/pip check、Ruff/mypy 通过 | 独立 Compose 候选环境正在构建；人工浏览器与无障碍验收待补 | 验证候选容器、迁移幂等、健康/路由并记录最终证据 |
| 2026-11-28 | 独立命名卷 Compose 候选栈构建并启动，修复代理导致的 MinIO/Web 健康检查问题与旧演示 QA 形状；通过 Nginx 实测五账号认证、P1 测验交卷/统计、AI 降级/敏感阻断、学员明细 | web/api/mariadb/minio healthy，worker running；Alembic 0003 幂等，26/250/52/6 与 01/02/03 PASSED；MinIO 匿名 403/CORS 204；测验 10/10 且学员 DTO 安全；AI 200 降级带引用、敏感 403 且日志 0；浏览器首页/登录回跳/404 结构与控制台 0 错误 | 浏览器 Native viewport 未附着，无法点击/截图；五账号认证态、Edge、读屏、200% 缩放和真实 ASR/AI 仍待用户补证 | 保留隔离候选栈供人工验收；不提交、不打标签、不冻结 |
| 2026-11-28 | 接入本地 MLX Whisper ASR：FFmpeg 提取 16kHz 单声道 WAV，ModelScope 缓存 large-v3-turbo，识别文本写入 derived transcript.json；通过本地 provider 直接验证同一流程，临时演示脚本已按要求删除 | 本地 provider 与转写/配置专项 19 项通过；分类 26＋其余 425 项及真实服务集成 2 项回归通过；真实 30 秒演示片段完成模型加载、识别与 UTF-8 文本保存；Ruff/mypy/Compose config 通过；API/Worker 镜像保持 42 个核心包 | 当前 local provider 仅支持 Apple Silicon；Linux/GPU 建议后续 faster-whisper/whisper.cpp；外部 AI 仍未配置 | 保留 slim 候选镜像供后续验收 |
| 2026-11-28 | 按认证/课程/用户、媒体/Worker、学习统计/P1、前端、数据库部署五组完成设计对标 code review，主代理逐项核验后去重 | 确认 9 High、14 Medium、2 Low；高风险包括上传对象可覆盖、重试配额泄漏、元数据死锁、租约 fencing、本地 ASR 超时、过期清理竞态、认证竞态、切视频丢进度、讲师发布入口缺失 | 本轮仅审查未修复；P0/P1 不得据既有自动化通过声明最终验收 | 按 D-044 安排修复并重新执行全量回归 |
| 2026-11-28 | 按 D-045 完成复查修复轮：后端（认证/限流/幂等/AUTH_SECRET/进度首事件/STALE/信号映射/上传终键拷贝/锁序统一/清理竞态/Worker 隔离/ASR 终态/AI 两阶段/统计口径）+ 前端（提交审核入口/CSRF 恢复作用域/403 清理/幂等键重试/加载竞态/网络错误页）+ 部署（install.sql 生成列修复/tls-guard/AUTH_SECRET 透传） | 后端 446 项 + user_management 17 项（隔离库）pytest、Ruff、mypy 全过；前端 type-check（修复后首次真实通过）、309 项 Vitest、build 全过；一次性容器全新安装 INSTALL_COMPLETED + smoke/constraints PASSED，install.sql 重跑幂等且旧库生成列修复实测回写 canonical，Alembic 空库 0001→0003 升级幂等且 26 表/52 触发器/6 视图与 canonical 一致；prod compose 合并渲染 AUTH_SECRET 与 tls-guard 挂载通过（必需生产变量按设计拒绝缺省启动） | 审核性 High“交卷并发同键 409”经复核不成立（`quizzes._replay` 已为 FOR UPDATE 当前读），未改动；D-044 中“认证响应竞态”“切视频丢进度”无原始明细，标待验证；Low 26 项延后 | 未提交 Git，待用户审阅提交；人工浏览器/无障碍验收仍待补 |
| 2026-11-28 | 复查修复已提交（commit 396dee9）；用修复后代码重建 elp-api/elp-worker/elp-web（d045 系列镜像）原位替换候选栈三容器（mariadb/minio 不动，数据卷保留；web 以烘焙 nginx.conf 的 d045-cfg 变体绕开 R-10 bind mount 限制），并完成真实服务上传全链路实测 | API 级 E2E：登录→建课程/章节→初始化上传（presigned 四要素+配额预占 3051B）→MinIO 直传 204→upload-complete 终态键拷贝 raw/…/media.mp4 且 upload 键删除→Worker 数秒处理 READY→封面自动 READY→Range 206/200/416/401 全部正确；**防覆盖攻击实测**：同表单重放与换内容文件重放均 204 但终态键 ETag/Size 不变；删视频→登记→Worker 日清→配额释放闭环通过；服务端 bundle 含“提交审核/network-error/重试仍失败/版本已变化”新功能字符串；替换期间发现并修复 NO_PROXY 过滤遗漏（容器间代理拦截），web 需烘焙配置镜像 | 测试残留已清理：对象全删、测试讲师停用去角色（操作日志 FK 追加保护不可删）、空测试课程过户演示 lecturer 保留；候选栈 web/nginx 配置现为镜像内烘焙，与仓库 nginx.conf 同步需重建 d045-cfg | 人工浏览器/无障碍验收仍待用户补证；镜像如冻结建议改用正式 tag（如 final-20261128-d045） |
| 2026-11-28 | 用户清除原有构建后重测 podman-compose.yml 可行性：全新构建三镜像成功，逐服务拉起七容器（mariadb/minio/minio-init/migrate/api/worker/web 全部 healthy），migrate 在全新 `elp` 空库跑 0001→0003，上传烟雾验证（配额预占→直传→READY→Range 206→删视频→日清配额释放）与防覆盖断言（换内容重放 204 但终态键 3.0KiB 不变）均通过 | 环境级发现三条：①podman machine 服务端向所有容器注入已失效代理（宿主 qoder:57804 已死）导致构建失败，临时解法为本机 127.0.0.1:57804 直连转发中继（/tmp/elp-relay-proxy.py，测试后可 kill）；②R-10 具体化为“单文件 bind mount 一律 statfs ENOENT（目录挂载正常，machine 重启无效）”，yaml 中 my.cnf/init.sh/nginx.conf 三处文件挂载不可用，解法为配置烘焙变体镜像（elp-mariadb-cfg/elp-minio-init/elp-web-cfg:local）经 `*_IMAGE` 环境变量指向，正式 yaml 未改；③podman-compose 1.6.0 全量编排死锁（up 卡在 minio 后零活动）且 `!override` 与列表合并不兼容（emitter 崩溃），逐服务 up 可绕过 | 风险提示：旧 `mariadb` 容器 restart=always 且与 compose 共用 /Users/woo/container/mariadb，机器重启会自动拉起造成双写，建议改 --restart=no 或移除；测试残留已清理（对象全删、测试讲师停用） | 待用户决策：是否将三份配置改为烘焙镜像写入正式 compose（需 AGENTS §9 同步），或维持“正式 yaml + 本机覆盖”文档化方案 |
