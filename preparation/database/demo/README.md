# P0-20C 演示脚本与脱敏种子

本目录提供五账号、多课程状态、学习/评论/审核和统计对账的虚构基线。脚本只读取环境变量，不加载 `preparation/.env`，不包含真实口令、密码哈希、Session、CSRF、MinIO 或 AI 密钥。

## 文件

| 文件 | 用途 |
|---|---|
| `seed_demo.py` | 在 canonical schema 上幂等创建虚构种子 |
| `verify_demo.py` | 只读检查账号、课程、敏感策略、历史数据和统计一致性，输出 JSON |
| `scenarios.json` | 五账号核心流程、状态走查和异常恢复检查点 |
| `tests/test_demo_scripts.py` | 无数据库的静态、场景和 Shell 负向测试 |
| `../../scripts/demo/run_demo.sh` | 校验环境变量后依次执行 seed 和 verify |
| `../../scripts/demo/reset_demo.sh` | 显式确认后重建指定的独立空测试库 |

## 环境变量

| 变量 | 必填 | 说明 |
|---|---|---|
| `ELP_DEMO_DB_HOST` | 是 | MariaDB 主机，只从环境读取 |
| `ELP_DEMO_DB_PORT` | 是 | MariaDB 端口 |
| `ELP_DEMO_DB_USER` | 是 | 独立测试库账号 |
| `ELP_DEMO_DB_PASSWORD` | 是 | 数据库口令；隔离容器允许空口令，但变量必须存在 |
| `ELP_DEMO_DB_NAME` | 是 | 必须以 `elp_demo_test` 或 `elp_test` 开头 |
| `ELP_DEMO_INITIAL_PASSWORD` | seed/run 必填 | 仅用于首次创建五账号，运行时生成 Argon2id 哈希 |

示例只使用占位值，不要写入真实凭据：

```sh
export ELP_DEMO_DB_HOST='<独立测试库主机>'
export ELP_DEMO_DB_PORT='<独立测试库端口>'
export ELP_DEMO_DB_USER='<独立测试库账号>'
export ELP_DEMO_DB_PASSWORD='<本地数据库口令>'
export ELP_DEMO_DB_NAME='elp_demo_test_p0_20c'
read -rsp '演示账号初始口令: ' ELP_DEMO_INITIAL_PASSWORD
echo
export ELP_DEMO_INITIAL_PASSWORD
```

`seed_demo.py`、`verify_demo.py` 和两个 Shell 入口都会拒绝不满足命名前缀的数据库。不要指向开发库、共享演示库、生产库或 `/Users/woo/container/mariadb` 对应的实例。

## 独立库执行

目标必须是已安装 canonical schema 的 MariaDB **13.0.2** 独立空库，服务器时区为 `+00:00`，数据库字符集为 `utf8mb4`、排序规则为 `utf8mb4_0900_ai_ci`。

1. 创建独立数据库并执行 canonical 安装脚本。以下命令在 `preparation/` 目录执行，数据库账号和口令由本地终端安全输入：

   ```sh
   mariadb --default-character-set=utf8mb4 -u '<独立测试库账号>' -p \
     -e "CREATE DATABASE elp_demo_test_p0_20c CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
   mariadb --default-character-set=utf8mb4 -u '<独立测试库账号>' -p \
     elp_demo_test_p0_20c < database/install.sql
   ```

2. 在仓库根目录执行：

   ```sh
   preparation/scripts/demo/run_demo.sh
   ```

   也可以直接使用后端锁文件提供的依赖：

   ```sh
   uv run --project elp-api python preparation/database/demo/seed_demo.py
   uv run --project elp-api python preparation/database/demo/verify_demo.py
   ```

3. 再次执行 `run_demo.sh`。第二次应为 `ALREADY_PRESENT`，不得重复插入业务主记录，也不得修改已有账号口令、进度、审核、评论处置或操作日志。

## 种子覆盖

- 账号：`admin`、`lecturer`、`employee`、`lecturer2`、`multi_role`；全部首次创建时 `must_change_password=1`。`multi_role` 同时拥有讲师和员工角色。
- 分类：四个启用分类和一个停用的虚构归档分类；已有分类不覆盖管理员修改。
- 课程：普通/敏感课程，覆盖 `DRAFT/PENDING_REVIEW/PUBLISHED/REJECTED/OFFLINE`。
- 媒体：七个虚构视频对象键，包含 `READY` 与 `PROCESSING`；覆盖元数据、封面、ASR、摘要、预置问答和学习 Assist 任务状态。
- 学习：五个学习会话、四条课程学习记录、五条视频进度、十条进度事件；包含跨会话序号、`STALE`、重复观看超过时长和完成状态。
- 互动：四条独立评分、四条根评论、两条讲师回复、三条隐藏/恢复处置记录；隐藏评论不进入公开列表，不影响评分。
- 审计：十条课程审核记录、三条操作日志；敏感课程没有学习辅助内容、AI 日志或 AI 类媒体任务。

基线数量可由 `verify_demo.py` 的 `counts`、`consistency` 和 `reconciliation` 字段核对。核验器不输出完成百分比。

## 幂等与安全设计

- 所有主键使用固定 UUID；插入前检查存在性，不使用 `INSERT IGNORE` 隐藏约束错误。
- seed 在单个事务中执行。任一约束、触发器或固定 ID 冲突都会回滚本次全部写入。
- 已存在账号只补齐缺失角色，不更新口令、显示名、状态或强制改密标记。
- 已存在固定 ID 课程整体跳过，不接管、不修复、不改状态，也不尝试对已有学习记录的课程变更章节/视频。
- 进度事件、审核、评论处置和操作日志只新增，不更新、不删除；重复执行不会重新写入这些历史。
- 不关闭 `FOREIGN_KEY_CHECKS`，不绕过 canonical CHECK、FK 或触发器。
- `raw/`、`derived/`、`covers/` 路径只是虚构元数据；脚本不上传媒体，也不访问 MinIO。
- 敏感课程不调用外部 AI，不生成内容，不写 AI 日志或 ASR/摘要/预置问答/Learning Assist 任务。
- verify 使用 `START TRANSACTION READ ONLY`，结束后回滚，不执行业务数据写操作。
- 错误只输出固定脱敏错误码，不输出数据库异常文本、SQL、口令、哈希或令牌。

## 清理

非破坏性的异常恢复应重新执行 `run_demo.sh`，以保留长期进度和追加式历史。

`reset_demo.sh` 会删除并重建指定独立测试库，必须同时满足：

```sh
preparation/scripts/demo/reset_demo.sh --confirm "$ELP_DEMO_DB_NAME"
```

该操作只接受 `elp_demo_test*` 或 `elp_test*` 名称，并要求确认参数与环境变量完全相同。它会清空该独立库中的全部数据，包括演示进度和审计，只应用于可丢弃的一次性测试库；不得用于共享演示库、生产库或需要保留证据的数据库。脚本不执行 `podman-compose down -v`，不停止共享服务，也不操作宿主 MariaDB/MinIO 数据目录。重置后需重新执行 canonical `install.sql`，再运行 `run_demo.sh`。

## 静态与适用测试

在仓库根目录执行：

```sh
python3 -m py_compile \
  preparation/database/demo/seed_demo.py \
  preparation/database/demo/verify_demo.py
sh -n \
  preparation/scripts/demo/run_demo.sh \
  preparation/scripts/demo/reset_demo.sh
uv run --project elp-api pytest preparation/database/demo/tests
uv run --project elp-api ruff check \
  preparation/database/demo/seed_demo.py \
  preparation/database/demo/verify_demo.py \
  preparation/database/demo/tests
```

数据库验收必须另建一次性 MariaDB 13.0.2 容器，安装 canonical schema 后连续执行两次 seed/verify；不得在真实恢复库或共享开发/演示/生产库执行约束测试。
