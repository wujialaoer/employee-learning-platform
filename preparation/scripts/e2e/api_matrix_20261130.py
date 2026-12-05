#!/usr/bin/env python3
"""真实 Podman 全接口可达矩阵：覆盖 OpenAPI 全部业务操作。"""

from __future__ import annotations

import importlib.util
import json
import os
import secrets
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[3]
SPEC_PATH = ROOT / "preparation/scripts/e2e/business_flow_20261130.py"
spec = importlib.util.spec_from_file_location("business_flow", SPEC_PATH)
if spec is None or spec.loader is None:
    raise RuntimeError("cannot load business flow helpers")
flow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(flow)

# 报告路径可用环境变量改写；重跑时指向新日期的文件，避免覆盖既有证据。
REPORT_MD = Path(os.getenv("E2E_REPORT_MD", str(ROOT / "docs/evidence/api-matrix-20261130.md")))
REPORT_JSON = Path(os.getenv("E2E_REPORT_JSON", str(ROOT / "docs/evidence/api-matrix-20261130.json")))
CASES: list[dict[str, Any]] = []
CONTEXT: dict[str, Any] = {}


def add_case(
    name: str,
    route: str,
    method: str,
    actor: Any,
    path: str,
    *,
    expected: int = 200,
    json_body: Any = None,
    headers: dict[str, str] | None = None,
    raw: bool = False,
    status: str = "PASS",
    detail: str = "",
    prevalidated: bool = False,
) -> None:
    CASES.append({
        "name": name,
        "route": route,
        "method": method,
        "actor": actor,
        "path": path,
        "expected": expected,
        "json": json_body,
        "headers": headers,
        "raw": raw,
        "status": status,
        "detail": detail or ("前置流程已验证" if prevalidated else ""),
        "prevalidated": prevalidated,
    })


def run_case(case: dict[str, Any]) -> None:
    if case["status"] == "SKIPPED" or case.get("prevalidated"):
        return
    response = case["actor"].request(
        case["method"],
        case["path"],
        json=case["json"],
        headers=case["headers"],
    )
    if response.status_code != case["expected"]:
        raise RuntimeError(
            f"{case['method']} {case['path']} expected {case['expected']}, "
            f"got {response.status_code}: {flow.safe_error(response)}"
        )
    if not case["raw"] and response.status_code != 204:
        body = response.json()
        if body.get("code") != "OK":
            raise RuntimeError(f"{case['method']} {case['path']} bad envelope: {body}")
    case["detail"] = f"HTTP {response.status_code}"


def write_report(success: bool, failure: str | None = None) -> None:
    payload = {
        "startedAt": CONTEXT.get("startedAt"),
        "finishedAt": datetime.now(UTC).isoformat(),
        "status": "PASS" if success else "FAIL",
        "total": len(CASES),
        "uniqueOperations": len({(case["route"], case["method"]) for case in CASES}),
        "passed": sum(case["status"] == "PASS" for case in CASES),
        "skipped": sum(case["status"] == "SKIPPED" for case in CASES),
        "cases": [{key: value for key, value in case.items() if key != "actor"} for case in CASES],
        "failure": failure,
    }
    REPORT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    ai_skipped = any(
        case["route"] == "/api/v1/courses/{courseId}/ai/questions" and case["status"] == "SKIPPED"
        for case in CASES
    )
    lines = [
        "# 全接口可达矩阵测试报告",
        "",
        f"- 结果：**{'PASS' if success else 'FAIL'}**",
        f"- 操作总数：{len(CASES)}",
        f"- 通过：{payload['passed']}",
        f"- 跳过：{payload['skipped']}",
        "",
        "## 用例明细",
        "",
        "| 状态 | 方法 | 路由 | 用例 | 结果 |",
        "|---|---|---|---|---|",
    ]
    for case in CASES:
        lines.append(
            f"| {case['status']} | {case['method']} | `{case['route']}` | "
            f"{case['name']} | {case['detail']} |"
        )
    lines.extend(["", "## 说明", "", "- 外部 AI 实时问答：" + ("已执行真实 GLM 调用。" if not ai_skipped else "按用户要求跳过，待 API 配置后补测。"), "- 其余操作均在真实 Podman API、MariaDB、MinIO 与 Worker 环境执行。", ""])
    REPORT_MD.write_text("\n".join(lines), encoding="utf-8")


def wait_cover_settled(course_id: str, timeout: int = 180) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with flow.db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT COUNT(*) FROM media_jobs WHERE course_id = %s"
                    " AND type = 'COVER_EXTRACT' AND status IN ('PENDING','RUNNING','RETRY_WAIT')",
                    (course_id,),
                )
                if cursor.fetchone()[0] == 0:
                    return
        time.sleep(1)
    raise RuntimeError(f"cover refresh timeout: {course_id}")


def main() -> None:
    CONTEXT["startedAt"] = datetime.now(UTC).isoformat()
    actors: list[Any] = []
    try:
        openapi = httpx.get(f"{flow.API_ORIGIN}/openapi.json", timeout=30).json()
        operations = {
            (path, method.upper())
            for path, item in openapi["paths"].items()
            for method in item
            if method.lower() in {"get", "post", "put", "patch", "delete"}
        }

        initial = f"MatrixInit{secrets.token_urlsafe(16)}9"
        final = f"MatrixFinal{secrets.token_urlsafe(16)}8"
        accounts = flow.insert_test_accounts(initial)
        for account in accounts:
            actors.append(flow.authenticate(account["username"], initial, final, account["homePath"]))
        by_role = {account["roles"][0]: actor for account, actor in zip(accounts, actors)}
        admin = by_role["admin"]
        lecturer = by_role["lecturer"]
        employee = by_role["employee"]
        lecturer2 = next(actor for actor in actors if actor.username.startswith("e2e_lecturer2_"))
        multi = next(actor for actor in actors if actor.username.startswith("e2e_multi_role_"))

        add_case("公开 CSRF", "/api/v1/auth/csrf", "GET", employee, "/auth/csrf", raw=True)
        add_case("登录", "/api/v1/auth/login", "POST", employee, "/auth/login", detail="五账号登录与强制改密已完成", prevalidated=True)
        add_case("修改密码", "/api/v1/users/me/password", "POST", employee, "/users/me/password", detail="五账号强制改密已完成", prevalidated=True)
        add_case("当前用户", "/api/v1/users/me", "GET", employee, "/users/me")
        add_case("更新显示名称", "/api/v1/users/me", "PATCH", employee, "/users/me", json_body={"displayName": "矩阵学员", "version": employee.user["version"]})
        add_case("健康检查", "/api/v1/health", "GET", employee, "/health", raw=True)

        category = flow.create_category(admin)
        add_case("学员分类", "/api/v1/categories", "GET", employee, "/categories")
        add_case("管理分类列表", "/api/v1/admin/categories", "GET", admin, "/admin/categories")
        add_case("创建分类", "/api/v1/admin/categories", "POST", admin, "/admin/categories", json_body={"name": f"矩阵分类-{uuid4().hex[:6]}", "sortOrder": 99, "enabled": True})
        add_case("更新分类", "/api/v1/admin/categories/{categoryId}", "PATCH", admin, f"/admin/categories/{category['id']}", json_body={"sortOrder": 100, "version": category["version"]})

        course = flow.create_course(lecturer, f"矩阵课程-{uuid4().hex[:8]}", category["id"])
        course_id = course["id"]
        course_updated = flow.envelope_data(lecturer.request("PATCH", f"/management/courses/{course_id}", json={"summary": "矩阵课程简介已更新", "version": course["version"]}))
        add_case("创建课程", "/api/v1/management/courses", "POST", lecturer, "/management/courses", detail="幂等创建已完成", prevalidated=True)
        add_case("课程列表", "/api/v1/management/courses", "GET", lecturer, "/management/courses")
        add_case("课程详情", "/api/v1/management/courses/{courseId}", "GET", lecturer, f"/management/courses/{course_id}")
        add_case("更新课程", "/api/v1/management/courses/{courseId}", "PATCH", lecturer, f"/management/courses/{course_id}", json_body={"summary": "矩阵课程简介已更新", "version": course["version"]}, prevalidated=True)
        add_case("课程预览", "/api/v1/management/courses/{courseId}/preview", "GET", lecturer, f"/management/courses/{course_id}/preview")
        add_case("讲师工作台", "/api/v1/management/dashboard", "GET", lecturer, "/management/dashboard")
        add_case("管理员工作台", "/api/v1/admin/dashboard", "GET", admin, "/admin/dashboard")

        chapter = flow.create_chapter(lecturer, course_id, "矩阵第一章", 1)
        chapter_updated = flow.envelope_data(lecturer.request("PATCH", f"/management/courses/{course_id}/chapters/{chapter['id']}", json={"title": "矩阵第一章已改名", "version": chapter["version"]}))
        add_case("创建章节", "/api/v1/management/courses/{courseId}/chapters", "POST", lecturer, f"/management/courses/{course_id}/chapters", json_body={"title": "矩阵第一章", "sortOrder": 1, "enabled": True}, prevalidated=True)
        add_case("更新章节", "/api/v1/management/courses/{courseId}/chapters/{chapterId}", "PATCH", lecturer, f"/management/courses/{course_id}/chapters/{chapter['id']}", json_body={"title": "矩阵第一章已改名", "version": chapter["version"]}, prevalidated=True)
        upload = flow.upload_video(lecturer, course_id, chapter["id"])
        video_id = upload["upload"]["videoId"]
        add_case("初始化上传", "/api/v1/management/courses/{courseId}/videos/uploads", "POST", lecturer, f"/management/courses/{course_id}/videos/uploads", detail="presigned POST 已完成", prevalidated=True)
        add_case("完成上传", "/api/v1/management/courses/{courseId}/videos/{videoId}/upload-complete", "POST", lecturer, f"/management/courses/{course_id}/videos/{video_id}/upload-complete", json_body={"uploadId": upload["upload"]["uploadId"]}, prevalidated=True)
        video = flow.wait_video_ready(lecturer, course_id, video_id)
        video_updated = flow.envelope_data(lecturer.request("PATCH", f"/management/courses/{course_id}/videos/{video_id}", json={"title": "矩阵视频已改名", "version": video["version"]}))
        add_case("视频详情", "/api/v1/management/courses/{courseId}/videos/{videoId}", "GET", lecturer, f"/management/courses/{course_id}/videos/{video_id}")
        add_case("更新视频", "/api/v1/management/courses/{courseId}/videos/{videoId}", "PATCH", lecturer, f"/management/courses/{course_id}/videos/{video_id}", json_body={"title": "矩阵视频已改名", "version": video["version"]}, prevalidated=True)
        add_case("预览视频流", "/api/v1/management/courses/{courseId}/videos/{videoId}/preview-stream", "GET", lecturer, f"/management/courses/{course_id}/videos/{video_id}/preview-stream", headers={"Range": "bytes=0-9"}, expected=206, raw=True)
        add_case("刷新封面", "/api/v1/management/courses/{courseId}/cover/refresh", "POST", lecturer, f"/management/courses/{course_id}/cover/refresh", expected=202, headers={"Idempotency-Key": str(uuid4())})

        quiz, questions = flow.configure_quiz(lecturer, course_id)
        extra_question = flow.envelope_data(lecturer.request("POST", f"/management/courses/{course_id}/quiz/questions", json={"type": "SINGLE_CHOICE", "stem": "矩阵待删除题目", "score": 5, "sortOrder": 4, "options": [{"text": "A", "correct": True}, {"text": "B", "correct": False}]}), 201)
        question_updated = flow.envelope_data(lecturer.request("PATCH", f"/management/courses/{course_id}/quiz/questions/{questions[0]['id']}", json={"stem": "矩阵题目已更新", "version": questions[0]["version"]}))
        flow.envelope_data(lecturer.request("DELETE", f"/management/courses/{course_id}/quiz/questions/{extra_question['id']}"), 204)
        add_case("测验配置读取", "/api/v1/management/courses/{courseId}/quiz", "GET", lecturer, f"/management/courses/{course_id}/quiz")
        add_case("测验配置写入", "/api/v1/management/courses/{courseId}/quiz", "PUT", lecturer, f"/management/courses/{course_id}/quiz", json_body={"enabled": True, "title": "矩阵测验", "description": "矩阵测验说明", "version": quiz["version"]}, prevalidated=True)
        add_case("创建题目", "/api/v1/management/courses/{courseId}/quiz/questions", "POST", lecturer, f"/management/courses/{course_id}/quiz/questions", json_body={"type": "SINGLE_CHOICE", "stem": "矩阵题目", "score": 5, "sortOrder": 4, "options": [{"text": "A", "correct": True}, {"text": "B", "correct": False}]}, prevalidated=True)
        add_case("更新题目", "/api/v1/management/courses/{courseId}/quiz/questions/{questionId}", "PATCH", lecturer, f"/management/courses/{course_id}/quiz/questions/{questions[0]['id']}", json_body={"stem": "矩阵题目已更新", "version": questions[0]["version"]}, prevalidated=True)
        add_case("删除题目", "/api/v1/management/courses/{courseId}/quiz/questions/{questionId}", "DELETE", lecturer, f"/management/courses/{course_id}/quiz/questions/{extra_question['id']}", expected=204, prevalidated=True)

        submitted = flow.submit_course(lecturer, course_id)
        add_case("提交审核", "/api/v1/management/courses/{courseId}/submit", "POST", lecturer, f"/management/courses/{course_id}/submit", json_body={"version": submitted["version"]}, detail="课程已提交", prevalidated=True)
        add_case("审核列表", "/api/v1/admin/course-audits", "GET", admin, "/admin/course-audits")
        add_case("审核详情", "/api/v1/admin/courses/{courseId}/audit", "GET", admin, f"/admin/courses/{course_id}/audit")
        approved = flow.audit_course(admin, course_id, "APPROVE")
        flow.change_course_status(admin, course_id, "OFFLINE")
        flow.change_course_status(admin, course_id, "REPUBLISH")
        wait_cover_settled(course_id)
        add_case("审核决策", "/api/v1/admin/courses/{courseId}/audit/decision", "POST", admin, f"/admin/courses/{course_id}/audit/decision", json_body={"action": "APPROVE", "version": approved["version"]}, detail="课程已发布", prevalidated=True)
        add_case("课程状态", "/api/v1/admin/courses/{courseId}/status", "PATCH", admin, f"/admin/courses/{course_id}/status", json_body={"action": "OFFLINE", "version": approved["version"]}, detail="下架与重新发布已完成", prevalidated=True)
        add_case("直接重新发布", "/api/v1/admin/courses/{courseId}/status", "PATCH", admin, f"/admin/courses/{course_id}/status", json_body={"action": "REPUBLISH", "version": approved["version"]}, detail="下架与重新发布已完成", prevalidated=True)

        add_case("学员课程中心", "/api/v1/courses", "GET", employee, "/courses")
        detail = flow.envelope_data(employee.request("GET", f"/courses/{course_id}"))
        add_case("学员课程详情", "/api/v1/courses/{courseId}", "GET", employee, f"/courses/{course_id}")
        add_case("动态封面", "/api/v1/files/course-covers/{coverId}", "GET", employee, detail["course"]["cover"]["url"].removeprefix("/api/v1"), raw=True)
        add_case("占位封面", "/api/v1/files/course-covers/placeholder", "GET", employee, "/files/course-covers/placeholder", raw=True)
        add_case("学习辅助", "/api/v1/courses/{courseId}/learning-assist", "GET", employee, f"/courses/{course_id}/learning-assist")
        add_case("学员工作台", "/api/v1/me/learning/dashboard", "GET", employee, "/me/learning/dashboard")
        add_case("我的学习", "/api/v1/me/learning/courses", "GET", employee, "/me/learning/courses")
        add_case("创建学习会话", "/api/v1/courses/{courseId}/learning-sessions", "POST", employee, f"/courses/{course_id}/learning-sessions", json_body={"sessionKey": str(uuid4()), "videoId": video_id}, prevalidated=True)
        session = flow.envelope_data(employee.request("POST", f"/courses/{course_id}/learning-sessions", json={"sessionKey": str(uuid4()), "videoId": video_id}))
        progress_path = f"/courses/{course_id}/videos/{video_id}/progress"
        add_case("读取进度", "/api/v1/courses/{courseId}/videos/{videoId}/progress", "GET", employee, progress_path)
        add_case("保存进度", "/api/v1/courses/{courseId}/videos/{videoId}/progress", "PUT", employee, progress_path, json_body={"sessionId": session["sessionId"], "eventId": str(uuid4()), "sequence": session["nextSequence"], "positionSec": 1, "watchedDeltaSec": 0, "clientOccurredAt": datetime.now(UTC).isoformat()})
        add_case("视频流", "/api/v1/courses/{courseId}/videos/{videoId}/stream", "GET", employee, f"/courses/{course_id}/videos/{video_id}/stream", headers={"Range": "bytes=0-9"}, expected=206, raw=True)

        flow.envelope_data(employee.request("PUT", f"/courses/{course_id}/rating", json={"rating": 10}))
        add_case("保存评分", "/api/v1/courses/{courseId}/rating", "PUT", employee, f"/courses/{course_id}/rating", json_body={"rating": 10}, prevalidated=True)
        flow.expect_error(employee, "PUT", f"/courses/{course_id}/rating", 409, "RATING_ALREADY_EXISTS", json={"rating": 1})
        add_case("重复评分拒绝", "/api/v1/courses/{courseId}/rating", "PUT", employee, f"/courses/{course_id}/rating", json_body={"rating": 1}, expected=409, prevalidated=True)
        add_case("读取评分", "/api/v1/courses/{courseId}/rating", "GET", employee, f"/courses/{course_id}/rating")
        comment = flow.envelope_data(employee.request("POST", f"/courses/{course_id}/comments", json={"content": "矩阵评论"}), 201)
        add_case("发布评论", "/api/v1/courses/{courseId}/comments", "POST", employee, f"/courses/{course_id}/comments", json_body={"content": "矩阵评论"}, prevalidated=True)
        flow.envelope_data(employee.request("POST", f"/management/comments/{comment['id']}/replies", json={"content": "矩阵作者自回复"}), 201)
        add_case("作者自回复", "/api/v1/management/comments/{commentId}/replies", "POST", employee, f"/management/comments/{comment['id']}/replies", json_body={"content": "矩阵作者自回复"}, prevalidated=True)
        add_case("公开评论", "/api/v1/courses/{courseId}/comments", "GET", employee, f"/courses/{course_id}/comments")
        add_case("讲师评论列表", "/api/v1/management/comments", "GET", lecturer, "/management/comments")
        reply = flow.envelope_data(lecturer.request("POST", f"/management/comments/{comment['id']}/replies", json={"content": "矩阵回复"}), 201)
        add_case("讲师回复", "/api/v1/management/comments/{commentId}/replies", "POST", lecturer, f"/management/comments/{comment['id']}/replies", json_body={"content": "矩阵回复"}, prevalidated=True)
        add_case("管理员评论列表", "/api/v1/admin/comments", "GET", admin, "/admin/comments")
        admin_comment = next(item for item in flow.envelope_data(admin.request("GET", "/admin/comments", params={"courseId": course_id}))["items"] if item["id"] == comment["id"])
        moderated = flow.envelope_data(admin.request("POST", f"/admin/comments/{comment['id']}/moderation", json={"action": "HIDE", "reason": "矩阵隐藏", "version": admin_comment["moderationVersion"]}, headers={"Idempotency-Key": str(uuid4())}))
        add_case("评论处置", "/api/v1/admin/comments/{commentId}/moderation", "POST", admin, f"/admin/comments/{comment['id']}/moderation", json_body={"action": "RESTORE", "reason": "矩阵恢复", "version": moderated["moderationVersion"]}, headers={"Idempotency-Key": str(uuid4())})

        add_case("测验中心", "/api/v1/quizzes/available", "GET", employee, "/quizzes/available")
        add_case("测验说明", "/api/v1/courses/{courseId}/quiz", "GET", employee, f"/courses/{course_id}/quiz")
        attempt = flow.envelope_data(employee.request("POST", f"/courses/{course_id}/quiz/attempts", headers={"Idempotency-Key": str(uuid4())}), 201)
        add_case("开始测验", "/api/v1/courses/{courseId}/quiz/attempts", "POST", employee, f"/courses/{course_id}/quiz/attempts", headers={"Idempotency-Key": str(uuid4())}, prevalidated=True)
        answers = [{"questionId": question["id"], "optionIds": [next(option["id"] for option in question["options"] if option["text"] in {"服务端数据库", "至少一个启用章节", "视频 READY", "错误"})]} for question in attempt["questions"]]
        saved = flow.envelope_data(employee.request("PUT", f"/quiz-attempts/{attempt['attemptId']}/answers", json={"version": attempt["version"], "answers": answers}))
        add_case("保存答案", "/api/v1/quiz-attempts/{attemptId}/answers", "PUT", employee, f"/quiz-attempts/{attempt['attemptId']}/answers", json_body={"version": attempt["version"], "answers": answers}, prevalidated=True)
        result = flow.envelope_data(employee.request("POST", f"/quiz-attempts/{attempt['attemptId']}/submit", json={"version": saved["version"]}, headers={"Idempotency-Key": str(uuid4())}))
        add_case("提交测验", "/api/v1/quiz-attempts/{attemptId}/submit", "POST", employee, f"/quiz-attempts/{attempt['attemptId']}/submit", json_body={"version": saved["version"]}, headers={"Idempotency-Key": str(uuid4())}, prevalidated=True)
        add_case("测验结果", "/api/v1/quiz-attempts/{attemptId}", "GET", employee, f"/quiz-attempts/{attempt['attemptId']}")
        add_case("测验统计", "/api/v1/management/quiz-statistics", "GET", lecturer, "/management/quiz-statistics")

        add_case("角色列表", "/api/v1/roles", "GET", admin, "/roles")
        managed_username = f"matrix_user_{uuid4().hex[:8]}"
        managed_password = f"Managed{secrets.token_urlsafe(12)}9"
        managed = flow.envelope_data(admin.request("POST", "/admin/users", json={"username": managed_username, "displayName": "矩阵用户", "roleCodes": ["employee"], "temporaryPassword": managed_password}), 201)
        add_case("创建用户", "/api/v1/admin/users", "POST", admin, "/admin/users", json_body={"username": managed_username, "displayName": "矩阵用户", "roleCodes": ["employee"], "temporaryPassword": managed_password}, prevalidated=True)
        add_case("用户列表", "/api/v1/admin/users", "GET", admin, "/admin/users")
        add_case("用户详情", "/api/v1/admin/users/{userId}", "GET", admin, f"/admin/users/{managed['id']}")
        managed_updated = flow.envelope_data(admin.request("PATCH", f"/admin/users/{managed['id']}", json={"displayName": "矩阵用户已改名", "version": managed["version"]}))
        add_case("更新用户", "/api/v1/admin/users/{userId}", "PATCH", admin, f"/admin/users/{managed['id']}", json_body={"displayName": "矩阵用户已改名", "version": managed["version"]}, prevalidated=True)
        managed_roles = flow.envelope_data(admin.request("PUT", f"/admin/users/{managed['id']}/roles", json={"roleCodes": ["lecturer"], "version": managed_updated["version"]}))
        add_case("分配角色", "/api/v1/admin/users/{userId}/roles", "PUT", admin, f"/admin/users/{managed['id']}/roles", json_body={"roleCodes": ["lecturer"], "version": managed_updated["version"]}, prevalidated=True)
        managed_disabled = flow.envelope_data(admin.request("PATCH", f"/admin/users/{managed['id']}/status", json={"status": "DISABLED", "reason": "矩阵停用", "version": managed_roles["version"]}))
        add_case("停用用户", "/api/v1/admin/users/{userId}/status", "PATCH", admin, f"/admin/users/{managed['id']}/status", json_body={"status": "DISABLED", "reason": "矩阵停用", "version": managed_roles["version"]}, prevalidated=True)
        flow.envelope_data(admin.request("PATCH", f"/admin/users/{managed['id']}/status", json={"status": "ENABLED", "reason": "矩阵启用", "version": managed_disabled["version"]}))
        add_case("启用用户", "/api/v1/admin/users/{userId}/status", "PATCH", admin, f"/admin/users/{managed['id']}/status", json_body={"status": "ENABLED", "reason": "矩阵启用", "version": managed_disabled["version"]}, prevalidated=True)
        add_case("重置密码", "/api/v1/admin/users/{userId}/password-reset", "POST", admin, f"/admin/users/{managed['id']}/password-reset", json_body={"temporaryPassword": f"Reset{secrets.token_urlsafe(12)}8"}, headers={"Idempotency-Key": str(uuid4())})
        add_case("操作日志", "/api/v1/admin/users/{userId}/operation-logs", "GET", admin, f"/admin/users/{managed['id']}/operation-logs")

        add_case("统计概览", "/api/v1/management/statistics/overview", "GET", admin, "/management/statistics/overview")
        add_case("统计趋势", "/api/v1/management/statistics/trends", "GET", admin, "/management/statistics/trends")
        add_case("课程统计", "/api/v1/management/statistics/courses", "GET", admin, "/management/statistics/courses")
        add_case("单课程统计", "/api/v1/management/statistics/courses/{courseId}", "GET", admin, f"/management/statistics/courses/{course_id}")
        add_case("课程学员", "/api/v1/management/statistics/courses/{courseId}/learners", "GET", admin, f"/management/statistics/courses/{course_id}/learners")
        add_case("学员跨课程", "/api/v1/management/statistics/learners/{userId}", "GET", lecturer, f"/management/statistics/learners/{employee.user['id']}")

        disposable = flow.create_course(lecturer, f"矩阵删除课程-{uuid4().hex[:8]}", category["id"])
        disposable_chapter = flow.create_chapter(lecturer, disposable["id"], "待删除章节", 1)
        disposable_upload = flow.upload_video(lecturer, disposable["id"], disposable_chapter["id"])
        disposable_video = flow.wait_video_ready(lecturer, disposable["id"], disposable_upload["upload"]["videoId"])
        add_case("删除视频", "/api/v1/management/courses/{courseId}/videos/{videoId}", "DELETE", lecturer, f"/management/courses/{disposable['id']}/videos/{disposable_video['id']}")
        add_case("删除章节", "/api/v1/management/courses/{courseId}/chapters/{chapterId}", "DELETE", lecturer, f"/management/courses/{disposable['id']}/chapters/{disposable_chapter['id']}", expected=200)

        empty_draft = flow.create_course(lecturer, f"矩阵空草稿-{uuid4().hex[:8]}", category["id"])
        flow.envelope_data(lecturer.request("DELETE", f"/management/courses/{empty_draft['id']}"))
        add_case("删除空草稿", "/api/v1/management/courses/{courseId}", "DELETE", lecturer, f"/management/courses/{empty_draft['id']}", prevalidated=True)

        if os.getenv("E2E_TEST_AI") == "1":
            flow.wait_learning_assist(employee, course_id)
            add_case(
                "实时 AI 问答",
                "/api/v1/courses/{courseId}/ai/questions",
                "POST",
                employee,
                f"/courses/{course_id}/ai/questions",
                json_body={"question": "请总结本课程的核心内容"},
            )
        else:
            add_case("实时 AI 问答", "/api/v1/courses/{courseId}/ai/questions", "POST", employee, f"/courses/{course_id}/ai/questions", status="SKIPPED", detail="用户要求外部 AI 配置后再测")
        add_case("退出登录", "/api/v1/auth/logout", "POST", multi, "/auth/logout")

        for case in CASES:
            run_case(case)

        covered = {(case["route"], case["method"]) for case in CASES}
        missing = sorted(operations - covered)
        if missing:
            raise RuntimeError(f"OpenAPI operations not covered: {missing}")

        write_report(True)
        print(f"API_MATRIX_PASS total={len(CASES)} skipped={sum(c['status'] == 'SKIPPED' for c in CASES)}")
    except Exception as exc:
        failure = f"{type(exc).__name__}: {exc}"
        write_report(False, failure)
        print(f"API_MATRIX_FAIL {failure}")
        raise
    finally:
        for actor in actors:
            actor.close()


if __name__ == "__main__":
    main()
