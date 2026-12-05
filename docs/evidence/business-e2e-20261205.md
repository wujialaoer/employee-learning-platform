# 五角色业务全流程测试报告

- 时间：2026-12-05T06:58:35.389798+00:00 ～ 2026-12-05T06:58:57.208052+00:00
- 结果：**PASS**
- API：`http://127.0.0.1:18001/api/v1`
- 数据库：`elp_e2e_20261129`（Podman MariaDB 13.0.2）
- 对象存储：`elp-e2e-media`（Podman MinIO，私有 Bucket）
- 步骤：14 项通过

## 环境与账号

| 项目 | 结果 |
|---|---|
| MariaDB | 13.0.2，UTC，utf8mb4_0900_ai_ci |
| Alembic | 0007_open_comment_replies |
| 业务表/字段/触发器/视图 | 26 / 248 / 52 / 6 |
| API / Worker | 健康；Worker 实际处理媒体任务 |
| 测试视频 | 用户演示视频前 20 秒片段，H.264 + AAC，1920×1072 |

测试账号直接插入独立测试库，初始密码随机且仅存于测试进程内存，未写入配置文件或报告。

| 账号 | 角色 | homePath |
|---|---|---|
| `e2e_admin_cade21a8` | admin | `/admin/dashboard` |
| `e2e_lecturer_cade21a8` | lecturer | `/lecturer/dashboard` |
| `e2e_employee_cade21a8` | employee | `/employee/dashboard` |
| `e2e_lecturer2_cade21a8` | lecturer | `/lecturer/dashboard` |
| `e2e_multi_role_cade21a8` | lecturer, employee | `/lecturer/dashboard` |

## 用例结果

| 状态 | 用例 | 说明 |
|---|---|---|
| PASS | Podman 环境、数据库基线、迁移与健康检查 | counts=(26, 248, 52, 6), revision=0007_open_comment_replies |
| PASS | MinIO 私有 Bucket 与凭据访问 | anonymous=403, authenticated=head_bucket OK |
| PASS | 五账号直接入库、强制改密、CSRF 轮换、旧会话失效、homePath 与权限并集 | accounts=5 |
| PASS | 三类角色工作台读取 | admin / lecturer / employee dashboard OK |
| PASS | 管理员分类创建、改名、启停与版本冲突 | categoryId=c6e5154d-3fe8-4248-b68f-2846e0fc4f6d |
| PASS | 管理员用户新增、改名、角色、启停、重置、日志与会话撤销 | userId=97567f17-b112-4995-ad2e-93e376590db9 |
| PASS | 讲师建课、章节、幂等、上传、Worker 元数据/封面、预览、提交审核与管理员发布 | courseId=97b2aca4-6f4f-4162-a36d-fa38cbe5c0ba, videoId=19fd735c-b8f3-4751-9fc2-4fb3246786d1 |
| PASS | 学员课程访问、Range、会话、进度幂等/乱序/冲突/完成、会话替代与下架后结构冻结 | validWatchedSec=18.0 |
| PASS | 十分制评分、重复评分拒绝、无限评论、作者自回复、其他用户回复、CSRF、纯文本、讲师多次回复、管理员隐藏/恢复 | commentId=d11aa3cb-3f39-4ab7-a294-d9506d0b0af3 |
| PASS | 管理员课程下架、学员资源隐藏与直接重新发布 | courseId=97b2aca4-6f4f-4162-a36d-fa38cbe5c0ba |
| PASS | 讲师与管理员统计概览、趋势、课程排行、单课程与学员明细对账 | counts reconciled, no percentage fields |
| PASS | 敏感课程建课/上传/驳回/重提/发布、学习辅助禁用与零 AI 数据 | courseId=9a620fc0-eecd-40de-b66b-8c267d5f7fbc |
| PASS | 第二讲师与多角色账号按普通学员访问他人已发布课程 | ownership and learner capabilities OK |
| PASS | MinIO 对象、raw 前缀、匿名拒绝与媒体任务终态对账 | objects=4, jobs=4 |

## 跳过项

- 外部 AI 实时问答与外部 ASR：按用户要求跳过，待 API 配置后补测。
- 未把 AI 不可用或学习辅助失败计为核心业务流程失败；已验证其不阻断视频、审核、播放和进度。

## 证据标识

```json
{
  "environment": {
    "version": "13.0.2-MariaDB-ubu2604-log",
    "timeZone": "+00:00",
    "charset": "utf8mb4",
    "collation": "utf8mb4_0900_ai_ci",
    "counts": [
      26,
      248,
      52,
      6
    ],
    "revision": "0007_open_comment_replies"
  },
  "accounts": [
    {
      "id": "7eb0ddfc-d806-4dae-a21a-cebb48eade96",
      "username": "e2e_admin_cade21a8",
      "displayName": "验收管理员",
      "roles": [
        "admin"
      ],
      "homePath": "/admin/dashboard"
    },
    {
      "id": "5aa7641e-556e-47b1-94ae-bf766fa9365f",
      "username": "e2e_lecturer_cade21a8",
      "displayName": "验收讲师",
      "roles": [
        "lecturer"
      ],
      "homePath": "/lecturer/dashboard"
    },
    {
      "id": "9d0416f7-1a81-4f44-8747-16e0a5560922",
      "username": "e2e_employee_cade21a8",
      "displayName": "验收学员",
      "roles": [
        "employee"
      ],
      "homePath": "/employee/dashboard"
    },
    {
      "id": "7e48995d-e33e-4e32-9f2e-3fe81e26754b",
      "username": "e2e_lecturer2_cade21a8",
      "displayName": "验收讲师二",
      "roles": [
        "lecturer"
      ],
      "homePath": "/lecturer/dashboard"
    },
    {
      "id": "568a6614-013c-4dc7-b77d-3b6fca06d2fc",
      "username": "e2e_multi_role_cade21a8",
      "displayName": "验收多角色",
      "roles": [
        "lecturer",
        "employee"
      ],
      "homePath": "/lecturer/dashboard"
    }
  ],
  "managedUser": {
    "id": "97567f17-b112-4995-ad2e-93e376590db9",
    "username": "e2e_managed_1c9694ca",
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
      "courseId": "97b2aca4-6f4f-4162-a36d-fa38cbe5c0ba",
      "videoId": "19fd735c-b8f3-4751-9fc2-4fb3246786d1",
      "sizeBytes": 1103530
    },
    {
      "courseId": "9a620fc0-eecd-40de-b66b-8c267d5f7fbc",
      "videoId": "54ffb270-2c6f-48f5-9c33-8b056d9c2f47",
      "sizeBytes": 1103530
    }
  ],
  "normalCourse": {
    "id": "97b2aca4-6f4f-4162-a36d-fa38cbe5c0ba",
    "videoId": "19fd735c-b8f3-4751-9fc2-4fb3246786d1",
    "durationSec": 20,
    "quizId": "b924f1a4-8d73-4187-8e34-b01db6038e5b"
  },
  "learning": {
    "courseId": "97b2aca4-6f4f-4162-a36d-fa38cbe5c0ba",
    "videoId": "19fd735c-b8f3-4751-9fc2-4fb3246786d1",
    "sessionId": "63935630-1f03-47aa-970e-a38b48116b4f",
    "progress": {
      "videoId": "19fd735c-b8f3-4751-9fc2-4fb3246786d1",
      "status": "COMPLETED",
      "positionSec": 20.0,
      "durationSec": 20,
      "validWatchedSec": 18.0,
      "completed": true,
      "lastSequence": 10,
      "nextSequence": 11,
      "progressVersion": 10,
      "updatedAt": "2026-12-05T06:58:53.386657Z"
    }
  },
  "rating": {
    "myRating": 10,
    "ratingCount": 1
  },
  "comment": {
    "id": "d11aa3cb-3f39-4ab7-a294-d9506d0b0af3",
    "secondCommentId": "8a1d4005-b99d-4ad3-91f6-fc34f3e324b1",
    "replyIds": [
      "ac7ca226-c6c5-4288-bd18-67b1a2cb6978",
      "f03490d2-d2f5-46c7-852b-c139165f3cf1"
    ],
    "moderationVersion": 2
  },
  "quiz": {
    "courseId": "97b2aca4-6f4f-4162-a36d-fa38cbe5c0ba",
    "attemptId": "176d74c8-8770-421d-a794-c5d02560aec0",
    "score": 30,
    "totalScore": 30
  },
  "sensitiveCourse": {
    "id": "9a620fc0-eecd-40de-b66b-8c267d5f7fbc",
    "videoId": "54ffb270-2c6f-48f5-9c33-8b056d9c2f47",
    "status": "PUBLISHED",
    "assistCount": 0,
    "aiLogCount": 0
  },
  "reconciliation": {
    "minioObjects": 4,
    "rawKeys": [
      "raw/568a6614-013c-4dc7-b77d-3b6fca06d2fc/19fd735c-b8f3-4751-9fc2-4fb3246786d1/media.mp4",
      "raw/568a6614-013c-4dc7-b77d-3b6fca06d2fc/54ffb270-2c6f-48f5-9c33-8b056d9c2f47/media.mp4"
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
        "status": "FAILED",
        "count": 1
      },
      {
        "type": "LEARNING_ASSIST",
        "status": "FAILED",
        "count": 1
      }
    ]
  }
}
```

## 结论

五角色业务闭环通过，未发现阻断性缺陷。
测试数据保留在独立库和独立 Bucket，便于复核；未触碰现有 `elp` 演示库。
