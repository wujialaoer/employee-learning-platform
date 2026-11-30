# 五角色业务全流程测试报告

- 时间：2026-11-30T14:02:46.464174+00:00 ～ 2026-11-30T14:03:27.161361+00:00
- 结果：**PASS**
- API：`http://127.0.0.1:8001/api/v1`
- 数据库：`elp_e2e_20261129`（Podman MariaDB 13.0.2）
- 对象存储：`elp-e2e-media`（Podman MinIO，私有 Bucket）
- 步骤：15 项通过

## 环境与账号

| 项目 | 结果 |
|---|---|
| MariaDB | 13.0.2，UTC，utf8mb4_0900_ai_ci |
| Alembic | 0006_rating_ten_and_self_reply |
| 业务表/字段/触发器/视图 | 26 / 248 / 52 / 6 |
| API / Worker | 健康；Worker 实际处理媒体任务 |
| 测试视频 | 用户演示视频前 20 秒片段，H.264 + AAC，1920×1072 |

测试账号直接插入独立测试库，初始密码随机且仅存于测试进程内存，未写入配置文件或报告。

| 账号 | 角色 | homePath |
|---|---|---|
| `e2e_admin_2b1963e6` | admin | `/admin/dashboard` |
| `e2e_lecturer_2b1963e6` | lecturer | `/lecturer/dashboard` |
| `e2e_employee_2b1963e6` | employee | `/employee/dashboard` |
| `e2e_lecturer2_2b1963e6` | lecturer | `/lecturer/dashboard` |
| `e2e_multi_role_2b1963e6` | lecturer, employee | `/lecturer/dashboard` |

## 用例结果

| 状态 | 用例 | 说明 |
|---|---|---|
| PASS | Podman 环境、数据库基线、迁移与健康检查 | counts=(26, 248, 52, 6), revision=0006_rating_ten_and_self_reply |
| PASS | MinIO 私有 Bucket 与凭据访问 | anonymous=403, authenticated=head_bucket OK |
| PASS | 五账号直接入库、强制改密、CSRF 轮换、旧会话失效、homePath 与权限并集 | accounts=5 |
| PASS | 三类角色工作台读取 | admin / lecturer / employee dashboard OK |
| PASS | 管理员分类创建、改名、启停与版本冲突 | categoryId=9c5812e9-d4d0-4b07-b9d6-233d47ee540f |
| PASS | 管理员用户新增、改名、角色、启停、重置、日志与会话撤销 | userId=74a62552-3ae7-4f8a-94a4-b15c8b4d3e07 |
| PASS | 讲师建课、章节、幂等、上传、Worker 元数据/封面、预览、提交审核与管理员发布 | courseId=fb747026-0f4a-4e3a-856c-522ff28f5005, videoId=ad85881c-1b4c-4b1d-9294-e1f266aca93c |
| PASS | 本地 ASR、GLM 分块摘要、重点时间戳与实时问答 | timestamped=1, citations=1 |
| PASS | 学员课程访问、Range、会话、进度幂等/乱序/冲突/完成、会话替代与下架后结构冻结 | validWatchedSec=18.0 |
| PASS | 十分制评分、重复评分拒绝、无限评论、作者自回复、CSRF、纯文本、讲师多次回复、越权、管理员隐藏/恢复 | commentId=dfe7b214-b6e5-43b9-bed8-d5677ebaafa9 |
| PASS | 管理员课程下架、学员资源隐藏与直接重新发布 | courseId=fb747026-0f4a-4e3a-856c-522ff28f5005 |
| PASS | 讲师与管理员统计概览、趋势、课程排行、单课程与学员明细对账 | counts reconciled, no percentage fields |
| PASS | 敏感课程建课/上传/驳回/重提/发布、学习辅助禁用与零 AI 数据 | courseId=84e8a505-9a14-4f35-aece-26d3363074ef |
| PASS | 第二讲师与多角色账号按普通学员访问他人已发布课程 | ownership and learner capabilities OK |
| PASS | MinIO 对象、raw 前缀、匿名拒绝与媒体任务终态对账 | objects=6, jobs=4 |

## 跳过项

- 外部 AI 实时问答与外部 ASR：已执行真实调用。
- 未把 AI 不可用或学习辅助失败计为核心业务流程失败；已验证其不阻断视频、审核、播放和进度。

## 证据标识

```json
{
  "environment": {
    "version": "13.0.2-MariaDB-ubu2604",
    "timeZone": "+00:00",
    "charset": "utf8mb4",
    "collation": "utf8mb4_0900_ai_ci",
    "counts": [
      26,
      248,
      52,
      6
    ],
    "revision": "0006_rating_ten_and_self_reply"
  },
  "accounts": [
    {
      "id": "c10ec5a5-3caf-4e03-b904-139eb9b051ed",
      "username": "e2e_admin_2b1963e6",
      "displayName": "验收管理员",
      "roles": [
        "admin"
      ],
      "homePath": "/admin/dashboard"
    },
    {
      "id": "90fd6871-0f73-4fbb-9603-82c38ec96129",
      "username": "e2e_lecturer_2b1963e6",
      "displayName": "验收讲师",
      "roles": [
        "lecturer"
      ],
      "homePath": "/lecturer/dashboard"
    },
    {
      "id": "63b3a8f0-e623-4bc4-bb4e-38b152834d13",
      "username": "e2e_employee_2b1963e6",
      "displayName": "验收学员",
      "roles": [
        "employee"
      ],
      "homePath": "/employee/dashboard"
    },
    {
      "id": "37c2451a-e512-4565-8048-b300278417be",
      "username": "e2e_lecturer2_2b1963e6",
      "displayName": "验收讲师二",
      "roles": [
        "lecturer"
      ],
      "homePath": "/lecturer/dashboard"
    },
    {
      "id": "0e83dd6a-aa54-4a13-aee2-4773e7539b84",
      "username": "e2e_multi_role_2b1963e6",
      "displayName": "验收多角色",
      "roles": [
        "lecturer",
        "employee"
      ],
      "homePath": "/lecturer/dashboard"
    }
  ],
  "managedUser": {
    "id": "74a62552-3ae7-4f8a-94a4-b15c8b4d3e07",
    "username": "e2e_managed_03155715",
    "actions": [
      "USER_CREATE",
      "USER_DISABLE",
      "USER_ENABLE",
      "USER_PASSWORD_RESET",
      "USER_PROFILE_UPDATE",
      "USER_ROLE_UPDATE"
    ]
  },
  "uploads": [
    {
      "courseId": "fb747026-0f4a-4e3a-856c-522ff28f5005",
      "videoId": "ad85881c-1b4c-4b1d-9294-e1f266aca93c",
      "sizeBytes": 10450619
    },
    {
      "courseId": "84e8a505-9a14-4f35-aece-26d3363074ef",
      "videoId": "8426c99d-24a8-40fa-b853-f7192ee9cfcf",
      "sizeBytes": 10450619
    }
  ],
  "normalCourse": {
    "id": "fb747026-0f4a-4e3a-856c-522ff28f5005",
    "videoId": "ad85881c-1b4c-4b1d-9294-e1f266aca93c",
    "durationSec": 20,
    "quizId": "fee39fdf-c206-4fff-ae92-ea625c88bf48"
  },
  "ai": {
    "assistStatus": "READY",
    "summaryLength": 72,
    "questionCount": 1,
    "timestampedSourceCount": 1,
    "realtimeCitationCount": 1
  },
  "learning": {
    "courseId": "fb747026-0f4a-4e3a-856c-522ff28f5005",
    "videoId": "ad85881c-1b4c-4b1d-9294-e1f266aca93c",
    "sessionId": "044245dd-85c7-4368-bbf4-ece0f8d808d4",
    "progress": {
      "videoId": "ad85881c-1b4c-4b1d-9294-e1f266aca93c",
      "status": "COMPLETED",
      "positionSec": 20.0,
      "durationSec": 20,
      "validWatchedSec": 18.0,
      "completed": true,
      "lastSequence": 10,
      "nextSequence": 11,
      "progressVersion": 10,
      "updatedAt": "2026-11-30T14:03:22.269326Z"
    }
  },
  "rating": {
    "myRating": 10,
    "ratingCount": 1
  },
  "comment": {
    "id": "dfe7b214-b6e5-43b9-bed8-d5677ebaafa9",
    "secondCommentId": "7f9f50c1-730f-4de1-9cf3-9ff9e395ca7d",
    "replyIds": [
      "ce4eeb54-f603-450c-98e8-c1b782c020b7",
      "1aa317b1-15a2-4b47-af21-10e23f9198ea"
    ],
    "moderationVersion": 2
  },
  "quiz": {
    "courseId": "fb747026-0f4a-4e3a-856c-522ff28f5005",
    "attemptId": "2ad27da5-c78b-4fce-9d46-0ff7bfb2169c",
    "score": 30,
    "totalScore": 30
  },
  "sensitiveCourse": {
    "id": "84e8a505-9a14-4f35-aece-26d3363074ef",
    "videoId": "8426c99d-24a8-40fa-b853-f7192ee9cfcf",
    "status": "PUBLISHED",
    "assistCount": 0,
    "aiLogCount": 0
  },
  "reconciliation": {
    "minioObjects": 6,
    "rawKeys": [
      "raw/0e83dd6a-aa54-4a13-aee2-4773e7539b84/8426c99d-24a8-40fa-b853-f7192ee9cfcf/media.mp4",
      "raw/0e83dd6a-aa54-4a13-aee2-4773e7539b84/ad85881c-1b4c-4b1d-9294-e1f266aca93c/media.mp4"
    ],
    "mediaJobs": [
      {
        "type": "VIDEO_METADATA",
        "status": "SUCCEEDED",
        "count": 2
      },
      {
        "type": "COVER_EXTRACT",
        "status": "SUCCEEDED",
        "count": 2
      },
      {
        "type": "ASR",
        "status": "SUCCEEDED",
        "count": 1
      },
      {
        "type": "LEARNING_ASSIST",
        "status": "SUCCEEDED",
        "count": 1
      }
    ]
  }
}
```

## 自动化与跨制品复验

| 检查 | 结果 |
|---|---|
| 后端主集 | 482 passed，2 skipped |
| 分类真实 MariaDB 专项 | 26 passed |
| 用户管理真实 MariaDB 专项 | 17 passed |
| 后端合计 | **525 passed，2 skipped** |
| 前端 Vitest | **33 文件，368 passed** |
| 前端 type-check / production build | 通过 |
| Ruff / mypy | 通过；mypy 140 source files |
| 演示数据脚本测试 | 21 passed |
| OpenAPI 全接口矩阵 | **84 passed，0 skipped，80 个唯一操作** |
| 前端路由矩阵 | 30/30 passed（路由未变化，沿用已验证矩阵） |
| 数据库安装、冒烟、约束与恢复完整性 | 通过；26 / 248 / 52 / 6 |
| Alembic | 全新升级至 `0006_rating_ten_and_self_reply`；旧五分制评分等比例迁移与作者自回复触发器通过 |
| 认证态浏览器闭环 | AI 非遮罩面板、左侧目录切换、评论成功清空、作者自回复、十分制一次性评分与当前课程 AI 请求通过 |
| Word 技术方案 | V2.7，revision 30，版本 `401165dd1e741677261cdf3ce4723b06c455a8eefb7e9add13b8945e76118542`；保存后回读一致，check_document 0 项 |

## 结论

五角色业务闭环通过，未发现阻断性缺陷。
测试数据保留在独立库和独立 Bucket，便于复核；未触碰现有 `elp` 演示库。
