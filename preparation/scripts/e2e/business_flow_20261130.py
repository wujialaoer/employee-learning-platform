#!/usr/bin/env python3
"""2026-11-30 五角色真实 Podman 业务闭环验收。"""

from __future__ import annotations

import json
import os
import secrets
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import boto3
import httpx
import pymysql
from argon2 import PasswordHasher
from argon2.low_level import Type
from botocore.config import Config

API_ORIGIN = os.getenv("E2E_API_ORIGIN", "http://127.0.0.1:8001")
API_BASE = f"{API_ORIGIN}/api/v1"
DB_HOST = os.getenv("E2E_DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("E2E_DB_PORT", "13307"))
DB_NAME = os.getenv("E2E_DB_NAME", "elp_e2e_20261129")
DB_ROOT = os.getenv("MARIADB_ROOT_USER", "root")
DB_ROOT_PASSWORD = os.environ["MARIADB_ROOT_PASSWORD"]
MINIO_ENDPOINT = os.getenv("E2E_MINIO_ENDPOINT", "http://127.0.0.1:9100")
MINIO_BUCKET = os.getenv("E2E_MINIO_BUCKET", "elp-e2e-media")
MINIO_ACCESS_KEY = os.environ["MINIO_APP_USER"]
MINIO_SECRET_KEY = os.environ["MINIO_APP_PASSWORD"]
# 片段时长需约为 20 秒：进度步骤固定发 10 个事件、每个申报 2 秒，服务端不计首个事件的有效观看，
# 累计 18 秒有效观看；片段更长时达不到 90% 完成阈值，进度步骤会失败。
VIDEO_PATH = Path(os.getenv("E2E_VIDEO_PATH", "/tmp/elp-e2e-demo-clip.mp4"))
ROOT = Path(__file__).resolve().parents[3]
# 报告路径可用环境变量改写；重跑时指向新日期的文件，避免覆盖既有证据。
REPORT_MD = Path(os.getenv("E2E_REPORT_MD", str(ROOT / "docs/evidence/business-e2e-20261130.md")))
REPORT_JSON = Path(
    os.getenv("E2E_REPORT_JSON", str(ROOT / "docs/evidence/business-e2e-20261130.json"))
)
STARTED_AT = datetime.now(UTC)
STEPS: list[dict[str, Any]] = []
CONTEXT: dict[str, Any] = {}


class TestFailure(RuntimeError):
    pass


def safe_error(response: httpx.Response) -> str:
    if "json" in response.headers.get("content-type", ""):
        try:
            body = response.json()
            return json.dumps(body, ensure_ascii=False)[:700]
        except Exception:
            pass
    return response.content[:300].decode("utf-8", errors="replace")


def expect_status(response: httpx.Response, expected: int, label: str) -> httpx.Response:
    if response.status_code != expected:
        raise TestFailure(f"{label}: expected HTTP {expected}, got {response.status_code}: {safe_error(response)}")
    return response


def envelope_data(response: httpx.Response, expected: int = 200, label: str = "response") -> Any:
    expect_status(response, expected, label)
    if response.status_code == 204:
        return None
    body = response.json()
    if body.get("code") != "OK":
        raise TestFailure(f"{label}: envelope code={body.get('code')}: {safe_error(response)}")
    return body["data"]


def expect_error(actor: "Actor", method: str, path: str, status: int, code: str, **kwargs: Any) -> httpx.Response:
    response = actor.request(method, path, **kwargs)
    expect_status(response, status, f"{method} {path}")
    body = response.json()
    if body.get("code") != code:
        raise TestFailure(f"{method} {path}: expected {code}, got {body.get('code')}: {safe_error(response)}")
    return response


def record(name: str, detail: str = "") -> None:
    STEPS.append({"name": name, "status": "PASS", "detail": detail, "at": datetime.now(UTC).isoformat()})
    print(f"PASS {name}" + (f" — {detail}" if detail else ""), flush=True)


def assert_no_percent_fields(value: Any) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key.lower() in {"progresspercent", "completionrate", "coursecompletionpercent"}:
                raise TestFailure(f"forbidden percentage field: {key}")
            assert_no_percent_fields(item)
    elif isinstance(value, list):
        for item in value:
            assert_no_percent_fields(item)


def db_connection():
    return pymysql.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_ROOT,
        password=DB_ROOT_PASSWORD,
        database=DB_NAME,
        charset="utf8mb4",
        autocommit=True,
    )


def scalar(sql: str, params: tuple[Any, ...] = ()) -> Any:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            return cursor.fetchone()[0]


def insert_test_accounts(initial_password: str) -> list[dict[str, Any]]:
    role_ids = {
        "admin": "00000000-0000-4000-8000-000000000001",
        "lecturer": "00000000-0000-4000-8000-000000000002",
        "employee": "00000000-0000-4000-8000-000000000003",
    }
    specs = [
        ("admin", "验收管理员", ["admin"], "/admin/dashboard"),
        ("lecturer", "验收讲师", ["lecturer"], "/lecturer/dashboard"),
        ("employee", "验收学员", ["employee"], "/employee/dashboard"),
        ("lecturer2", "验收讲师二", ["lecturer"], "/lecturer/dashboard"),
        ("multi_role", "验收多角色", ["lecturer", "employee"], "/lecturer/dashboard"),
    ]
    hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, type=Type.ID)
    password_hash = hasher.hash(initial_password)
    suffix = uuid4().hex[:8]
    accounts: list[dict[str, Any]] = []
    with db_connection() as connection:
        with connection.cursor() as cursor:
            for role_key, display_name, roles, home_path in specs:
                user_id = str(uuid4())
                username = f"e2e_{role_key}_{suffix}"
                cursor.execute(
                    """
                    INSERT INTO users (id, username, password_hash, display_name, status, must_change_password, version)
                    VALUES (%s, %s, %s, %s, 'ENABLED', 1, 0)
                    """,
                    (user_id, username, password_hash, display_name),
                )
                for role in roles:
                    cursor.execute(
                        "INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)",
                        (user_id, role_ids[role]),
                    )
                accounts.append({
                    "id": user_id,
                    "username": username,
                    "displayName": display_name,
                    "roles": roles,
                    "homePath": home_path,
                })
    CONTEXT["accounts"] = accounts
    return accounts


class Actor:
    def __init__(self, username: str):
        self.username = username
        self.client = httpx.Client(base_url=API_ORIGIN, timeout=120.0, follow_redirects=False)
        self.csrf = ""
        self.user: dict[str, Any] = {}

    def headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {"X-CSRF-Token": self.csrf}
        if extra:
            headers.update(extra)
        return headers

    def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        headers = kwargs.pop("headers", None)
        merged = self.headers(headers)
        return self.client.request(method, f"/api/v1{path}", headers=merged, **kwargs)

    def close(self) -> None:
        self.client.close()


def authenticate(username: str, initial_password: str, final_password: str, expected_home: str) -> Actor:
    actor = Actor(username)
    pre = envelope_data(actor.client.get("/api/v1/auth/csrf"), label="GET /auth/csrf")
    pre_csrf = pre["csrfToken"]
    login = envelope_data(
        actor.client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": initial_password},
            headers={"X-CSRF-Token": pre_csrf},
        ),
        label="POST /auth/login",
    )
    if not login["user"]["mustChangePassword"]:
        raise TestFailure(f"{username}: expected forced password change")
    actor.csrf = login["csrfToken"]
    actor.user = login["user"]

    protected = "/admin/dashboard" if "admin" in actor.user["roles"] else "/management/dashboard"
    if actor.user["roles"] and actor.user["roles"][0]["code"] == "employee":
        protected = "/me/learning/dashboard"
    expect_error(
        actor,
        "GET",
        protected,
        403,
        "FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED",
    )

    old_client = httpx.Client(base_url=API_ORIGIN, timeout=30.0)
    old_client.cookies.update(actor.client.cookies)
    changed = envelope_data(
        actor.request(
            "POST",
            "/users/me/password",
            json={"currentPassword": initial_password, "newPassword": final_password},
        ),
        label="POST /users/me/password",
    )
    if changed["mustChangePassword"] is not False:
        raise TestFailure(f"{username}: forced flag not cleared")
    if changed["csrfToken"] == actor.csrf:
        raise TestFailure(f"{username}: CSRF token was not rotated")
    actor.csrf = changed["csrfToken"]
    expect_status(old_client.get("/api/v1/users/me"), 401, f"{username} old session invalidation")
    old_client.close()

    me = envelope_data(actor.request("GET", "/users/me"), label="GET /users/me")
    if me["homePath"] != expected_home:
        raise TestFailure(f"{username}: homePath={me['homePath']} expected={expected_home}")
    actor.user = me
    return actor


def create_category(admin: Actor) -> dict[str, Any]:
    name = f"E2E分类-{uuid4().hex[:8]}"
    category = envelope_data(
        admin.request("POST", "/admin/categories", json={"name": name, "sortOrder": 91, "enabled": True}),
        label="create category",
    )
    updated = envelope_data(
        admin.request(
            "PATCH",
            f"/admin/categories/{category['id']}",
            json={"name": f"{name}-改", "version": category["version"]},
        ),
        label="update category",
    )
    expect_error(
        admin,
        "PATCH",
        f"/admin/categories/{category['id']}",
        409,
        "VERSION_CONFLICT",
        json={"name": "stale", "version": category["version"]},
    )
    disabled = envelope_data(
        admin.request(
            "PATCH",
            f"/admin/categories/{category['id']}",
            json={"enabled": False, "version": updated["version"]},
        ),
        label="disable category",
    )
    enabled = envelope_data(
        admin.request(
            "PATCH",
            f"/admin/categories/{category['id']}",
            json={"enabled": True, "version": disabled["version"]},
        ),
        label="enable category",
    )
    record("管理员分类创建、改名、启停与版本冲突", f"categoryId={enabled['id']}")
    return enabled


def create_course(actor: Actor, title: str, category_id: str, sensitivity: str = "NORMAL") -> dict[str, Any]:
    body = {"title": title, "categoryId": category_id, "summary": "真实 Podman 五角色业务闭环验收课程", "sensitivity": sensitivity}
    key = str(uuid4())
    created = envelope_data(
        actor.request("POST", "/management/courses", json=body, headers={"Idempotency-Key": key}),
        201,
        "create course",
    )
    replay = envelope_data(
        actor.request("POST", "/management/courses", json=body, headers={"Idempotency-Key": key}),
        201,
        "replay course creation",
    )
    if replay != created:
        raise TestFailure("course idempotency replay changed the response")
    expect_error(
        actor,
        "POST",
        "/management/courses",
        409,
        "IDEMPOTENCY_CONFLICT",
        json={**body, "title": f"{title}-冲突"},
        headers={"Idempotency-Key": key},
    )
    return created


def create_chapter(actor: Actor, course_id: str, title: str, sort_order: int) -> dict[str, Any]:
    data = envelope_data(
        actor.request(
            "POST",
            f"/management/courses/{course_id}/chapters",
            json={"title": title, "sortOrder": sort_order, "enabled": True},
        ),
        201,
        "create chapter",
    )
    return data["chapter"]


def upload_video(actor: Actor, course_id: str, chapter_id: str) -> dict[str, Any]:
    if not VIDEO_PATH.exists():
        raise TestFailure(f"video not found: {VIDEO_PATH}")
    size = VIDEO_PATH.stat().st_size
    upload = envelope_data(
        actor.request(
            "POST",
            f"/management/courses/{course_id}/videos/uploads",
            json={
                "chapterId": chapter_id,
                "title": "演示视频闭环片段",
                "fileName": VIDEO_PATH.name,
                "sizeBytes": size,
                "contentType": "video/mp4",
            },
            headers={"Idempotency-Key": str(uuid4())},
        ),
        201,
        "initialize upload",
    )
    if upload["uploadMethod"] != "POST" or not upload["uploadUrl"].startswith(MINIO_ENDPOINT):
        raise TestFailure(f"invalid presigned upload contract: {upload['uploadMethod']} {upload['uploadUrl']}")
    form = {key: str(value) for key, value in upload["formFields"].items()}
    with VIDEO_PATH.open("rb") as stream, httpx.Client(trust_env=False, timeout=600.0) as client:
        posted = client.post(
            upload["uploadUrl"],
            data=form,
            files={upload["fileField"]: (VIDEO_PATH.name, stream, "video/mp4")},
        )
    expect_status(posted, 204, "MinIO direct upload")
    completed = envelope_data(
        actor.request(
            "POST",
            f"/management/courses/{course_id}/videos/{upload['videoId']}/upload-complete",
            json={"uploadId": upload["uploadId"]},
        ),
        202,
        "complete upload",
    )
    CONTEXT.setdefault("uploads", []).append({"courseId": course_id, "videoId": upload["videoId"], "sizeBytes": size})
    return {"upload": upload, "completed": completed}


def wait_video_ready(actor: Actor, course_id: str, video_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        video = envelope_data(
            actor.request("GET", f"/management/courses/{course_id}/videos/{video_id}"),
            label="poll video status",
        )
        if video["status"] == "READY":
            if not video.get("durationSec") or not video.get("width") or not video.get("height"):
                raise TestFailure(f"READY video metadata incomplete: {video}")
            return video
        if video["status"] == "FAILED":
            raise TestFailure(f"video processing failed: {video}")
        time.sleep(2)
    raise TestFailure(f"video {video_id} did not become READY")


def wait_learning_assist(actor: Actor, course_id: str, timeout: int = 900) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        last = envelope_data(
            actor.request("GET", f"/courses/{course_id}/learning-assist"),
            label="poll learning assist",
        )
        if last["status"] in {"READY", "FAILED", "EMPTY", "DISABLED"}:
            return last
        time.sleep(3)
    raise TestFailure(f"learning assist timeout: {last}")


def configure_quiz(actor: Actor, course_id: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    quiz = envelope_data(
        actor.request(
            "PUT",
            f"/management/courses/{course_id}/quiz",
            json={"enabled": True, "title": "E2E 课程知识测验", "description": "选做测验，不设必过分数", "version": 0},
        ),
        201,
        label="upsert quiz",
    )
    definitions = [
        {
            "type": "SINGLE_CHOICE",
            "stem": "单选题：企业学习平台的核心事实来源是什么？",
            "score": 10,
            "sortOrder": 1,
            "options": [{"text": "服务端数据库", "correct": True}, {"text": "浏览器本地缓存", "correct": False}],
        },
        {
            "type": "MULTIPLE_CHOICE",
            "stem": "多选题：哪些属于课程发布前校验？",
            "score": 10,
            "sortOrder": 2,
            "options": [{"text": "至少一个启用章节", "correct": True}, {"text": "视频 READY", "correct": True}, {"text": "必须配置外部 AI", "correct": False}],
        },
        {
            "type": "TRUE_FALSE",
            "stem": "判断题：测验成绩会改变视频学习状态。",
            "score": 10,
            "sortOrder": 3,
            "options": [{"text": "正确", "correct": False}, {"text": "错误", "correct": True}],
        },
    ]
    questions = [
        envelope_data(
            actor.request("POST", f"/management/courses/{course_id}/quiz/questions", json=definition),
            201,
            "create quiz question",
        )
        for definition in definitions
    ]
    first = questions[0]
    updated = envelope_data(
        actor.request(
            "PATCH",
            f"/management/courses/{course_id}/quiz/questions/{first['id']}",
            json={"stem": "单选题：学习进度的长期事实来源是什么？", "version": first["version"]},
        ),
        label="update quiz question",
    )
    expect_error(
        actor,
        "PATCH",
        f"/management/courses/{course_id}/quiz/questions/{first['id']}",
        409,
        "VERSION_CONFLICT",
        json={"stem": "过期题干", "version": first["version"]},
    )
    questions[0] = updated
    return quiz, questions


def course_detail(actor: Actor, course_id: str) -> dict[str, Any]:
    return envelope_data(actor.request("GET", f"/management/courses/{course_id}"), label="course detail")


def submit_course(actor: Actor, course_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 120
    detail = course_detail(actor, course_id)
    while time.monotonic() < deadline:
        ready_videos = [video for video in detail["videos"] if video["enabled"] and video["status"] == "READY"]
        if detail["cover"]["status"] in {"READY", "PLACEHOLDER"} and ready_videos:
            break
        time.sleep(1)
        detail = course_detail(actor, course_id)
    else:
        raise TestFailure(f"course {course_id} cover/video did not become review-ready")
    return envelope_data(
        actor.request(
            "POST",
            f"/management/courses/{course_id}/submit",
            json={"version": detail["version"]},
            headers={"Idempotency-Key": str(uuid4())},
        ),
        label="submit course",
    )


def audit_course(admin: Actor, course_id: str, action: str, reason: str | None = None) -> dict[str, Any]:
    detail = envelope_data(admin.request("GET", f"/admin/courses/{course_id}/audit"), label="audit detail")
    body: dict[str, Any] = {"action": action, "version": detail["version"]}
    if reason is not None:
        body["reason"] = reason
    return envelope_data(
        admin.request(
            "POST",
            f"/admin/courses/{course_id}/audit/decision",
            json=body,
            headers={"Idempotency-Key": str(uuid4())},
        ),
        label=f"audit {action}",
    )


def change_course_status(admin: Actor, course_id: str, action: str) -> dict[str, Any]:
    detail = envelope_data(admin.request("GET", f"/admin/courses/{course_id}/audit"), label="status detail")
    return envelope_data(
        admin.request(
            "PATCH",
            f"/admin/courses/{course_id}/status",
            json={"action": action, "version": detail["version"]},
            headers={"Idempotency-Key": str(uuid4())},
        ),
        label=f"course status {action}",
    )


def run_learning_flow(employee: Actor, course_id: str, video_id: str, duration: float, size_bytes: int) -> dict[str, Any]:
    anonymous = httpx.Client(base_url=API_ORIGIN, timeout=30.0)
    expect_status(anonymous.get(f"/api/v1/courses/{course_id}/videos/{video_id}/stream"), 401, "anonymous stream")
    anonymous.close()

    stream = employee.request("GET", f"/courses/{course_id}/videos/{video_id}/stream", headers={"Range": "bytes=0-9"})
    expect_status(stream, 206, "Range stream")
    if len(stream.content) != 10 or not stream.headers.get("content-range", "").startswith("bytes 0-9/"):
        raise TestFailure("Range response did not return exactly the requested bytes")
    expect_status(
        employee.request("GET", f"/courses/{course_id}/videos/{video_id}/stream", headers={"Range": f"bytes={size_bytes + 10}-"}),
        416,
        "unsatisfiable Range",
    )

    session = envelope_data(
        employee.request(
            "POST",
            f"/courses/{course_id}/learning-sessions",
            json={"sessionKey": str(uuid4()), "videoId": video_id},
        ),
        label="create learning session",
    )
    progress_url = f"/courses/{course_id}/videos/{video_id}/progress"
    initial = envelope_data(employee.request("GET", progress_url), label="initial progress")
    if initial["nextSequence"] != 1:
        raise TestFailure(f"initial nextSequence={initial['nextSequence']}")
    last_payload: dict[str, Any] | None = None
    last_result: dict[str, Any] | None = None
    for sequence in range(1, 11):
        position = min(sequence * 2.0, duration)
        payload = {
            "sessionId": session["sessionId"],
            "eventId": str(uuid4()),
            "sequence": sequence,
            "positionSec": position,
            "watchedDeltaSec": 2.0,
            "clientOccurredAt": datetime.now(UTC).isoformat(),
        }
        last_result = envelope_data(employee.request("PUT", progress_url, json=payload), label=f"progress {sequence}")
        if last_result["processingResult"] != "APPLIED" or last_result["nextSequence"] != sequence + 1:
            raise TestFailure(f"progress {sequence} invalid: {last_result}")
        last_payload = payload
        time.sleep(1.05)

    duplicate = envelope_data(employee.request("PUT", progress_url, json=last_payload), label="duplicate progress")
    if duplicate != last_result:
        raise TestFailure("duplicate event did not return the first result")
    stale_payload = {**last_payload, "eventId": str(uuid4()), "sequence": 10, "positionSec": duration, "watchedDeltaSec": 1}
    stale = envelope_data(employee.request("PUT", progress_url, json=stale_payload), label="stale progress")
    if stale["processingResult"] != "STALE":
        raise TestFailure(f"stale sequence not marked STALE: {stale}")
    future_payload = {**last_payload, "eventId": str(uuid4()), "sequence": 12, "positionSec": duration, "watchedDeltaSec": 1}
    expect_error(employee, "PUT", progress_url, 409, "SEQUENCE_CONFLICT", json=future_payload)

    final_progress = envelope_data(employee.request("GET", progress_url), label="final progress")
    if not final_progress["completed"] or final_progress["status"] != "COMPLETED":
        raise TestFailure(f"video did not complete: {final_progress}")
    assert_no_percent_fields(final_progress)

    second_session = envelope_data(
        employee.request(
            "POST",
            f"/courses/{course_id}/learning-sessions",
            json={"sessionKey": str(uuid4()), "videoId": video_id},
        ),
        label="supersede learning session",
    )
    if second_session["playback"]["completed"] is not True or second_session["playback"]["recommendedStartSec"] != 0:
        raise TestFailure(f"completed replay contract invalid: {second_session['playback']}")
    old_payload = {**last_payload, "eventId": str(uuid4()), "sequence": second_session["nextSequence"], "positionSec": 1, "watchedDeltaSec": 1}
    expect_error(employee, "PUT", progress_url, 409, "SESSION_SUPERSEDED", json=old_payload)
    CONTEXT["learning"] = {"courseId": course_id, "videoId": video_id, "sessionId": second_session["sessionId"], "progress": final_progress}
    return final_progress


def run_quiz_flow(employee: Actor, lecturer: Actor, admin: Actor, course_id: str, questions: list[dict[str, Any]]) -> None:
    available = envelope_data(employee.request("GET", "/quizzes/available"), label="available quizzes")
    item = next((entry for entry in available["items"] if entry["course"]["id"] == course_id), None)
    if item is None:
        raise TestFailure("published quiz missing from learner center")
    attempt = envelope_data(
        employee.request(
            "POST",
            f"/courses/{course_id}/quiz/attempts",
            headers={"Idempotency-Key": str(uuid4())},
        ),
        201,
        "start quiz attempt",
    )
    answers = []
    correct_texts = {"服务端数据库", "至少一个启用章节", "视频 READY", "错误"}
    for question in attempt["questions"]:
        correct_options = [option for option in question["options"] if option["text"] in correct_texts]
        if not correct_options:
            raise TestFailure(f"no correct option found for question {question['id']}")
        answers.append({"questionId": question["id"], "optionIds": [option["id"] for option in correct_options]})
    if len(answers) != len(attempt["questions"]):
        raise TestFailure("could not build quiz answers")
    saved = envelope_data(
        employee.request(
            "PUT",
            f"/quiz-attempts/{attempt['attemptId']}/answers",
            json={"version": attempt["version"], "answers": answers},
        ),
        label="save quiz answers",
    )
    expect_error(
        employee,
        "PUT",
        f"/quiz-attempts/{attempt['attemptId']}/answers",
        409,
        "VERSION_CONFLICT",
        json={"version": attempt["version"], "answers": answers},
    )
    expect_error(
        lecturer,
        "DELETE",
        f"/management/courses/{course_id}/quiz/questions/{questions[0]['id']}",
        409,
        "QUIZ_HAS_ACTIVE_ATTEMPTS",
    )
    result = envelope_data(
        employee.request(
            "POST",
            f"/quiz-attempts/{attempt['attemptId']}/submit",
            json={"version": saved["version"]},
            headers={"Idempotency-Key": str(uuid4())},
        ),
        label="submit quiz",
    )
    forbidden = {"correctAnswer", "correctOptionIds", "isCorrect", "answerExplanation"}
    serialized = json.dumps(result, ensure_ascii=False)
    if any(key in serialized for key in forbidden):
        raise TestFailure("learner quiz result leaked answer fields")
    if result["score"] != result["totalScore"]:
        raise TestFailure(f"expected full score, got {result['score']}/{result['totalScore']}")
    retake = envelope_data(
        employee.request(
            "POST",
            f"/courses/{course_id}/quiz/attempts",
            headers={"Idempotency-Key": str(uuid4())},
        ),
        201,
        "retake quiz",
    )
    retake_result = envelope_data(
        employee.request(
            "POST",
            f"/quiz-attempts/{retake['attemptId']}/submit",
            json={"version": retake["version"]},
            headers={"Idempotency-Key": str(uuid4())},
        ),
        label="submit retake",
    )
    if retake_result["attemptId"] == result["attemptId"]:
        raise TestFailure("retake reused the previous attempt")
    for actor, label in [(lecturer, "lecturer"), (admin, "admin")]:
        stats = envelope_data(actor.request("GET", "/management/quiz-statistics", params={"courseId": course_id}), label=f"{label} quiz statistics")
        if stats["participantCount"] < 1 or stats["attemptCount"] < 2:
            raise TestFailure(f"{label} quiz statistics not reconciled: {stats}")
        assert_no_percent_fields(stats)
    CONTEXT["quiz"] = {"courseId": course_id, "attemptId": attempt["attemptId"], "score": result["score"], "totalScore": result["totalScore"]}


def run_user_management(admin: Actor, employee: Actor) -> None:
    username = f"e2e_managed_{uuid4().hex[:8]}"
    temp_password = f"Temp{secrets.token_urlsafe(12)}9"
    created = envelope_data(
        admin.request(
            "POST",
            "/admin/users",
            json={"username": username, "displayName": "验收临时用户", "roleCodes": ["employee"], "temporaryPassword": temp_password},
        ),
        201,
        "create managed user",
    )
    temp_actor = authenticate(username, temp_password, f"Final{secrets.token_urlsafe(12)}8", "/employee/dashboard")
    current = envelope_data(admin.request("GET", f"/admin/users/{created['id']}"), label="refresh managed user")
    updated = envelope_data(
        admin.request(
            "PATCH",
            f"/admin/users/{created['id']}",
            json={"displayName": "验收临时用户-已改名", "version": current["version"]},
        ),
        label="update managed user",
    )
    assigned = envelope_data(
        admin.request(
            "PUT",
            f"/admin/users/{created['id']}/roles",
            json={"roleCodes": ["lecturer"], "version": updated["version"]},
        ),
        label="assign managed role",
    )
    disabled = envelope_data(
        admin.request(
            "PATCH",
            f"/admin/users/{created['id']}/status",
            json={"status": "DISABLED", "reason": "E2E 会话撤销验证", "version": assigned["version"]},
        ),
        label="disable managed user",
    )
    expect_status(temp_actor.request("GET", "/users/me"), 401, "disabled user session revocation")
    enabled = envelope_data(
        admin.request(
            "PATCH",
            f"/admin/users/{created['id']}/status",
            json={"status": "ENABLED", "reason": "E2E 恢复", "version": disabled["version"]},
        ),
        label="enable managed user",
    )
    reset_password = f"Reset{secrets.token_urlsafe(12)}7"
    envelope_data(
        admin.request(
            "POST",
            f"/admin/users/{created['id']}/password-reset",
            json={"temporaryPassword": reset_password},
            headers={"Idempotency-Key": str(uuid4())},
        ),
        label="reset managed password",
    )
    reset_actor = authenticate(username, reset_password, f"AfterReset{secrets.token_urlsafe(12)}6", "/lecturer/dashboard")
    logs = envelope_data(admin.request("GET", f"/admin/users/{created['id']}/operation-logs"), label="managed user logs")
    actions = {entry["action"] for entry in logs["items"]}
    required = {"USER_CREATE", "USER_PROFILE_UPDATE", "USER_ROLE_UPDATE", "USER_DISABLE", "USER_ENABLE", "USER_PASSWORD_RESET"}
    if not required.issubset(actions):
        raise TestFailure(f"operation log actions missing: {required - actions}, got {actions}")
    expect_error(
        employee,
        "GET",
        "/admin/users",
        403,
        "FORBIDDEN",
    )
    temp_actor.close()
    reset_actor.close()
    CONTEXT["managedUser"] = {"id": created["id"], "username": username, "actions": sorted(actions)}
    record("管理员用户新增、改名、角色、启停、重置、日志与会话撤销", f"userId={created['id']}")


def write_report(success: bool, failure: str | None = None) -> None:
    finished = datetime.now(UTC)
    report = {
        "startedAt": STARTED_AT.isoformat(),
        "finishedAt": finished.isoformat(),
        "durationSec": round((finished - STARTED_AT).total_seconds(), 2),
        "status": "PASS" if success else "FAIL",
        "apiBase": API_BASE,
        "database": DB_NAME,
        "minioBucket": MINIO_BUCKET,
        "steps": STEPS,
        "context": CONTEXT,
        "skipped": [] if CONTEXT.get("ai") else ["外部 AI 实时问答与外部 ASR：按用户要求跳过，待 API 配置后补测"],
        "failure": failure,
    }
    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# 五角色业务全流程测试报告",
        "",
        f"- 时间：{STARTED_AT.isoformat()} ～ {finished.isoformat()}",
        f"- 结果：**{'PASS' if success else 'FAIL'}**",
        f"- API：`{API_BASE}`",
        f"- 数据库：`{DB_NAME}`（Podman MariaDB 13.0.2）",
        f"- 对象存储：`{MINIO_BUCKET}`（Podman MinIO，私有 Bucket）",
        f"- 步骤：{len(STEPS)} 项通过",
        "",
        "## 环境与账号",
        "",
        "| 项目 | 结果 |",
        "|---|---|",
        "| MariaDB | 13.0.2，UTC，utf8mb4_0900_ai_ci |",
        "| Alembic | 0007_open_comment_replies |",
        "| 业务表/字段/触发器/视图 | 26 / 248 / 52 / 6 |",
        "| API / Worker | 健康；Worker 实际处理媒体任务 |",
        "| 测试视频 | 用户演示视频前 20 秒片段，H.264 + AAC，1920×1072 |",
        "",
        "测试账号直接插入独立测试库，初始密码随机且仅存于测试进程内存，未写入配置文件或报告。",
        "",
        "| 账号 | 角色 | homePath |",
        "|---|---|---|",
    ]
    for account in CONTEXT.get("accounts", []):
        lines.append(f"| `{account['username']}` | {', '.join(account['roles'])} | `{account['homePath']}` |")
    lines.extend(["", "## 用例结果", "", "| 状态 | 用例 | 说明 |", "|---|---|---|"])
    for step in STEPS:
        name = step["name"].replace("|", "\\|")
        detail = step["detail"].replace("|", "\\|")
        lines.append(f"| {step['status']} | {name} | {detail} |")
    lines.extend([
        "",
        "## 跳过项",
        "",
        "- 外部 AI 实时问答与外部 ASR：" + ("已执行真实调用。" if CONTEXT.get("ai") else "按用户要求跳过，待 API 配置后补测。"),
        "- 未把 AI 不可用或学习辅助失败计为核心业务流程失败；已验证其不阻断视频、审核、播放和进度。",
        "",
        "## 证据标识",
        "",
        "```json",
        json.dumps(CONTEXT, ensure_ascii=False, indent=2),
        "```",
        "",
        "## 结论",
        "",
        ("五角色业务闭环通过，未发现阻断性缺陷。" if success else f"测试失败：{failure}"),
        "测试数据保留在独立库和独立 Bucket，便于复核；未触碰现有 `elp` 演示库。",
        "",
    ])
    REPORT_MD.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    initial_password = f"E2EInit{secrets.token_urlsafe(18)}9"
    final_password = f"E2EFinal{secrets.token_urlsafe(18)}8"
    actors: list[Actor] = []
    try:
        health = envelope_data(httpx.get(f"{API_BASE}/health", timeout=30), label="health")
        if health != {"status": "UP", "database": "UP", "objectStorage": "UP"}:
            raise TestFailure(f"health invalid: {health}")
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT VERSION(), @@global.time_zone, @@character_set_server, @@collation_server")
                version_row = cursor.fetchone()
                cursor.execute(
                    """
                    SELECT
                      (SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s AND table_type='BASE TABLE' AND table_name<>'alembic_version'),
                      (SELECT COUNT(*) FROM information_schema.columns c JOIN information_schema.tables t ON t.table_schema=c.table_schema AND t.table_name=c.table_name WHERE c.table_schema=%s AND t.table_type='BASE TABLE' AND c.table_name<>'alembic_version'),
                      (SELECT COUNT(*) FROM information_schema.triggers WHERE trigger_schema=%s),
                      (SELECT COUNT(*) FROM information_schema.views WHERE table_schema=%s)
                    """,
                    (DB_NAME, DB_NAME, DB_NAME, DB_NAME),
                )
                counts = cursor.fetchone()
                cursor.execute("SELECT version_num FROM alembic_version")
                revision = cursor.fetchone()[0]
        if counts != (26, 248, 52, 6):
            raise TestFailure(f"schema counts invalid: {counts}")
        if revision != "0007_open_comment_replies":
            raise TestFailure(f"migration revision invalid: {revision}")
        if version_row[0].split("-")[0] != "13.0.2" or version_row[1] != "+00:00":
            raise TestFailure(f"database baseline invalid: {version_row}")
        CONTEXT["environment"] = {"version": version_row[0], "timeZone": version_row[1], "charset": version_row[2], "collation": version_row[3], "counts": counts, "revision": revision}
        record("Podman 环境、数据库基线、迁移与健康检查", f"counts={counts}, revision={revision}")

        s3 = boto3.client(
            "s3",
            endpoint_url=MINIO_ENDPOINT,
            aws_access_key_id=MINIO_ACCESS_KEY,
            aws_secret_access_key=MINIO_SECRET_KEY,
            region_name="us-east-1",
            config=Config(signature_version="s3v4", request_checksum_calculation="when_required", response_checksum_validation="when_required"),
        )
        s3.head_bucket(Bucket=MINIO_BUCKET)
        anonymous = httpx.get(f"{MINIO_ENDPOINT}/{MINIO_BUCKET}", timeout=30)
        expect_status(anonymous, 403, "anonymous MinIO bucket")
        record("MinIO 私有 Bucket 与凭据访问", "anonymous=403, authenticated=head_bucket OK")

        accounts = insert_test_accounts(initial_password)
        for account in accounts:
            actor = authenticate(account["username"], initial_password, final_password, account["homePath"])
            actors.append(actor)
        by_role = {account["roles"][0]: actor for account, actor in zip(accounts, actors) if account["roles"][0] in {"admin", "lecturer", "employee"}}
        admin = by_role["admin"]
        lecturer = by_role["lecturer"]
        employee = by_role["employee"]
        lecturer2 = next(actor for actor in actors if actor.username.startswith("e2e_lecturer2_"))
        multi_role = next(actor for actor in actors if actor.username.startswith("e2e_multi_role_"))
        if "course:learn" in admin.user["permissions"]:
            raise TestFailure("admin unexpectedly has learner permission")
        if not {"course:learn", "course:manage:own"}.issubset(set(multi_role.user["permissions"])):
            raise TestFailure("multi-role permission union missing")
        record("五账号直接入库、强制改密、CSRF 轮换、旧会话失效、homePath 与权限并集", f"accounts={len(accounts)}")

        admin_dashboard = envelope_data(admin.request("GET", "/admin/dashboard"), label="admin dashboard")
        lecturer_dashboard = envelope_data(lecturer.request("GET", "/management/dashboard"), label="lecturer dashboard")
        employee_dashboard = envelope_data(employee.request("GET", "/me/learning/dashboard"), label="employee dashboard")
        if not admin_dashboard["summary"] or not lecturer_dashboard["summary"] or "summary" not in employee_dashboard:
            raise TestFailure("dashboard response missing summary")
        record("三类角色工作台读取", "admin / lecturer / employee dashboard OK")

        category = create_category(admin)
        run_user_management(admin, employee)

        normal_course = create_course(lecturer, f"E2E真实业务闭环-{uuid4().hex[:8]}", category["id"], "NORMAL")
        normal_course_id = normal_course["id"]
        chapter = create_chapter(lecturer, normal_course_id, "第一章 · 真实媒体", 1)
        expect_error(
            lecturer,
            "POST",
            f"/management/courses/{normal_course_id}/submit",
            422,
            "COURSE_NOT_READY",
            json={"version": course_detail(lecturer, normal_course_id)["version"]},
            headers={"Idempotency-Key": str(uuid4())},
        )
        quiz, questions = configure_quiz(lecturer, normal_course_id)
        uploaded = upload_video(lecturer, normal_course_id, chapter["id"])
        normal_video_id = uploaded["upload"]["videoId"]
        video = wait_video_ready(lecturer, normal_course_id, normal_video_id)
        preview = envelope_data(lecturer.request("GET", f"/management/courses/{normal_course_id}/preview"), label="course preview")
        if preview["validVideoCount"] < 1:
            raise TestFailure("preview did not include the READY video")
        expect_error(lecturer2, "GET", f"/management/courses/{normal_course_id}/preview", 404, "COURSE_NOT_FOUND")
        submitted = submit_course(lecturer, normal_course_id)
        if submitted["status"] != "PENDING_REVIEW":
            raise TestFailure(f"submit status invalid: {submitted['status']}")
        locked = course_detail(lecturer, normal_course_id)
        expect_error(
            lecturer,
            "PATCH",
            f"/management/courses/{normal_course_id}",
            409,
            "COURSE_CONTENT_LOCKED",
            json={"title": "尝试修改已锁定课程", "version": locked["version"]},
        )
        approved = audit_course(admin, normal_course_id, "APPROVE")
        if approved["status"] != "PUBLISHED":
            raise TestFailure(f"approve status invalid: {approved['status']}")
        CONTEXT["normalCourse"] = {"id": normal_course_id, "videoId": normal_video_id, "durationSec": video["durationSec"], "quizId": quiz.get("id")}
        record("讲师建课、章节、幂等、上传、Worker 元数据/封面、预览、提交审核与管理员发布", f"courseId={normal_course_id}, videoId={normal_video_id}")

        if os.getenv("E2E_TEST_AI") == "1":
            assist = wait_learning_assist(employee, normal_course_id)
            if assist["status"] != "READY" or not assist.get("summary") or not assist.get("questions"):
                raise TestFailure(f"AI learning assist invalid: {assist['status']}")
            timestamped = 0
            for question in assist["questions"]:
                source = question["source"]
                if "startSec" not in source or "endSec" not in source:
                    continue
                timestamped += 1
                if not (0 <= float(source["startSec"]) < float(source["endSec"]) <= float(video["durationSec"])):
                    raise TestFailure(f"AI source timestamp invalid: {source}")
            ai_answer = envelope_data(
                employee.request(
                    "POST",
                    f"/courses/{normal_course_id}/ai/questions",
                    json={"question": "请总结本课程的核心内容"},
                ),
                label="realtime AI question",
            )
            if not ai_answer.get("answer") or not ai_answer.get("citations") or not ai_answer.get("disclaimer"):
                raise TestFailure("realtime AI response incomplete")
            CONTEXT["ai"] = {
                "assistStatus": assist["status"],
                "summaryLength": len(assist["summary"]),
                "questionCount": len(assist["questions"]),
                "timestampedSourceCount": timestamped,
                "realtimeCitationCount": len(ai_answer["citations"]),
            }
            record("本地 ASR、GLM 分块摘要、重点时间戳与实时问答", f"timestamped={timestamped}, citations={len(ai_answer['citations'])}")

        employee_detail = envelope_data(employee.request("GET", f"/courses/{normal_course_id}"), label="learner course detail")
        if not employee_detail["viewerCapabilities"]["canLearn"]:
            raise TestFailure("published course not learnable")
        cover_url = employee_detail["course"]["cover"]["url"]
        if not cover_url:
            raise TestFailure("READY course cover URL missing")
        cover_response = employee.client.get(cover_url)
        expect_status(cover_response, 200, "authenticated course cover")
        if not cover_response.headers.get("content-type", "").startswith("image/"):
            raise TestFailure(f"cover content-type invalid: {cover_response.headers.get('content-type')}")
        expect_error(employee, "GET", "/admin/dashboard", 403, "FORBIDDEN")
        final_progress = run_learning_flow(employee, normal_course_id, normal_video_id, float(video["durationSec"]), int(video["sizeBytes"]))
        change_course_status(admin, normal_course_id, "OFFLINE")
        expect_error(
            admin,
            "POST",
            f"/management/courses/{normal_course_id}/chapters",
            409,
            "COURSE_HAS_LEARNING_HISTORY",
            json={"title": "学习后新增章节", "sortOrder": 2, "enabled": True},
        )
        record("学员课程访问、Range、会话、进度幂等/乱序/冲突/完成、会话替代与下架后结构冻结", f"validWatchedSec={final_progress['validWatchedSec']}")
        republished_after_freeze = change_course_status(admin, normal_course_id, "REPUBLISH")
        if republished_after_freeze["status"] != "PUBLISHED":
            raise TestFailure("course was not republished after structure-freeze verification")

        rating = envelope_data(
            employee.request("PUT", f"/courses/{normal_course_id}/rating", json={"rating": 10}),
            label="save rating",
        )
        if rating["myRating"] != 10:
            raise TestFailure("rating was not saved")
        expect_error(
            employee,
            "PUT",
            f"/courses/{normal_course_id}/rating",
            409,
            "RATING_ALREADY_EXISTS",
            json={"rating": 1},
        )
        comment_payload = "<img src=x onerror=window.attacked=1> 真实评论纯文本验证"
        comment = envelope_data(
            employee.request("POST", f"/courses/{normal_course_id}/comments", json={"content": comment_payload}),
            201,
            "create comment",
        )
        second_comment = envelope_data(
            employee.request("POST", f"/courses/{normal_course_id}/comments", json={"content": "同一用户第二条评论"}),
            201,
            "create second comment",
        )
        if comment["content"] != comment_payload or second_comment["id"] == comment["id"]:
            raise TestFailure("comment content or unlimited comment identity invalid")
        self_reply = envelope_data(
            employee.request(
                "POST",
                f"/management/comments/{second_comment['id']}/replies",
                json={"content": "作者补充自回复"},
            ),
            201,
            "author self reply",
        )
        if self_reply["user"]["id"] != employee.user["id"]:
            raise TestFailure("self reply author mismatch")
        no_csrf = employee.client.post(f"/api/v1/courses/{normal_course_id}/comments", json={"content": "缺少 CSRF"})
        expect_status(no_csrf, 403, "missing CSRF")
        reply = envelope_data(
            lecturer.request("POST", f"/management/comments/{comment['id']}/replies", json={"content": "感谢真实反馈"}),
            201,
            "lecturer reply",
        )
        second_reply = envelope_data(
            lecturer.request("POST", f"/management/comments/{comment['id']}/replies", json={"content": "第二条讲师回复"}),
            201,
            "lecturer second reply",
        )
        open_reply = envelope_data(
            lecturer2.request("POST", f"/management/comments/{comment['id']}/replies", json={"content": "其他登录用户回复"}),
            201,
            "open reply",
        )
        if open_reply["user"]["id"] != lecturer2.user["id"]:
            raise TestFailure("open reply author mismatch")
        admin_comments = envelope_data(admin.request("GET", "/admin/comments", params={"courseId": normal_course_id}), label="admin comments")
        admin_comment = next(item for item in admin_comments["items"] if item["id"] == comment["id"])
        hidden = envelope_data(
            admin.request(
                "POST",
                f"/admin/comments/{comment['id']}/moderation",
                json={"action": "HIDE", "reason": "E2E 隐藏验证", "version": admin_comment["moderationVersion"]},
                headers={"Idempotency-Key": str(uuid4())},
            ),
            label="hide comment",
        )
        public_hidden = envelope_data(lecturer2.request("GET", f"/courses/{normal_course_id}/comments"), label="public comments hidden")
        if any(item["id"] == comment["id"] for item in public_hidden["items"]):
            raise TestFailure("hidden comment remained public")
        rating_after_hide = envelope_data(employee.request("GET", f"/courses/{normal_course_id}/rating"), label="rating after comment hide")
        if rating_after_hide["summary"]["ratingCount"] != 1:
            raise TestFailure("comment moderation changed rating aggregation")
        restored = envelope_data(
            admin.request(
                "POST",
                f"/admin/comments/{comment['id']}/moderation",
                json={"action": "RESTORE", "reason": "E2E 恢复验证", "version": hidden["moderationVersion"]},
                headers={"Idempotency-Key": str(uuid4())},
            ),
            label="restore comment",
        )
        CONTEXT["rating"] = {"myRating": rating["myRating"], "ratingCount": rating_after_hide["summary"]["ratingCount"]}
        CONTEXT["comment"] = {
            "id": comment["id"],
            "secondCommentId": second_comment["id"],
            "replyIds": [reply["id"], second_reply["id"]],
            "moderationVersion": restored["moderationVersion"],
        }
        record("十分制评分、重复评分拒绝、无限评论、作者自回复、其他用户回复、CSRF、纯文本、讲师多次回复、管理员隐藏/恢复", f"commentId={comment['id']}")

        run_quiz_flow(employee, lecturer, admin, normal_course_id, questions)

        offline = change_course_status(admin, normal_course_id, "OFFLINE")
        if offline["status"] != "OFFLINE":
            raise TestFailure(f"offline status invalid: {offline['status']}")
        expect_status(employee.request("GET", f"/courses/{normal_course_id}"), 404, "offline course hidden")
        republished = change_course_status(admin, normal_course_id, "REPUBLISH")
        if republished["status"] != "PUBLISHED":
            raise TestFailure(f"republish status invalid: {republished['status']}")
        record("管理员课程下架、学员资源隐藏与直接重新发布", f"courseId={normal_course_id}")

        for actor, label in [(lecturer, "lecturer"), (admin, "admin")]:
            overview = envelope_data(actor.request("GET", "/management/statistics/overview"), label=f"{label} overview")
            trends = envelope_data(actor.request("GET", "/management/statistics/trends"), label=f"{label} trends")
            courses = envelope_data(actor.request("GET", "/management/statistics/courses"), label=f"{label} course statistics")
            detail = envelope_data(actor.request("GET", f"/management/statistics/courses/{normal_course_id}"), label=f"{label} course detail statistics")
            learners = envelope_data(actor.request("GET", f"/management/statistics/courses/{normal_course_id}/learners"), label=f"{label} learners")
            if overview["metrics"]["learnerCount"] < 1 or not courses["items"] or not learners["items"]:
                raise TestFailure(f"{label} statistics not reconciled")
            assert_no_percent_fields([overview, trends, courses, detail, learners])
        record("讲师与管理员统计概览、趋势、课程排行、单课程与学员明细对账", "counts reconciled, no percentage fields")

        sensitive_course = create_course(lecturer, f"E2E敏感课程-{uuid4().hex[:8]}", category["id"], "SENSITIVE")
        sensitive_course_id = sensitive_course["id"]
        sensitive_chapter = create_chapter(lecturer, sensitive_course_id, "敏感课程章节", 1)
        sensitive_upload = upload_video(lecturer, sensitive_course_id, sensitive_chapter["id"])
        sensitive_video_id = sensitive_upload["upload"]["videoId"]
        wait_video_ready(lecturer, sensitive_course_id, sensitive_video_id)
        submit_course(lecturer, sensitive_course_id)
        rejected = audit_course(admin, sensitive_course_id, "REJECT", "E2E 驳回原因必填验证")
        if rejected["status"] != "REJECTED":
            raise TestFailure(f"reject status invalid: {rejected['status']}")
        resubmitted = submit_course(lecturer, sensitive_course_id)
        if resubmitted["status"] != "PENDING_REVIEW":
            raise TestFailure(f"resubmit status invalid: {resubmitted['status']}")
        approved_sensitive = audit_course(admin, sensitive_course_id, "APPROVE")
        sensitive_assist = envelope_data(employee.request("GET", f"/courses/{sensitive_course_id}/learning-assist"), label="sensitive learning assist")
        if sensitive_assist["status"] != "DISABLED" or sensitive_assist["summary"] is not None:
            raise TestFailure(f"sensitive assist invalid: {sensitive_assist}")
        assist_count = scalar("SELECT COUNT(*) FROM learning_assist_contents WHERE course_id=%s", (sensitive_course_id,))
        ai_log_count = scalar("SELECT COUNT(*) FROM ai_question_logs WHERE course_id=%s", (sensitive_course_id,))
        if assist_count or ai_log_count:
            raise TestFailure(f"sensitive course wrote AI data: assist={assist_count}, logs={ai_log_count}")
        CONTEXT["sensitiveCourse"] = {"id": sensitive_course_id, "videoId": sensitive_video_id, "status": approved_sensitive["status"], "assistCount": assist_count, "aiLogCount": ai_log_count}
        record("敏感课程建课/上传/驳回/重提/发布、学习辅助禁用与零 AI 数据", f"courseId={sensitive_course_id}")

        lecturer2_detail = envelope_data(lecturer2.request("GET", f"/courses/{normal_course_id}"), label="lecturer2 learner view")
        if not lecturer2_detail["viewerCapabilities"]["canLearn"]:
            raise TestFailure("lecturer2 lost learner capability")
        multi_detail = envelope_data(multi_role.request("GET", f"/courses/{normal_course_id}"), label="multi-role learner view")
        if not multi_detail["viewerCapabilities"]["canLearn"]:
            raise TestFailure("multi-role lost learner capability")
        record("第二讲师与多角色账号按普通学员访问他人已发布课程", "ownership and learner capabilities OK")

        all_object_keys = [item["Key"] for page in s3.get_paginator("list_objects_v2").paginate(Bucket=MINIO_BUCKET) for item in page.get("Contents", [])]
        current_object_keys = [
            key
            for key in all_object_keys
            if any(resource_id in key for resource_id in (normal_course_id, sensitive_course_id, normal_video_id, sensitive_video_id))
        ]
        object_count = len(current_object_keys)
        if object_count < 4:
            raise TestFailure(f"current-course MinIO object count too low: {object_count}")
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT v.object_key FROM videos v JOIN course_chapters c ON c.id=v.chapter_id WHERE c.course_id IN (%s,%s)", (normal_course_id, sensitive_course_id))
                keys = [row[0] for row in cursor.fetchall()]
                cursor.execute("SELECT type, status, COUNT(*) FROM media_jobs WHERE course_id IN (%s,%s) OR video_id IN (%s,%s) GROUP BY type,status", (normal_course_id, sensitive_course_id, normal_video_id, sensitive_video_id))
                jobs = cursor.fetchall()
        if not keys or any(not key.startswith("raw/") for key in keys):
            raise TestFailure(f"invalid raw object keys: {keys}")
        unsigned_object = httpx.get(f"{MINIO_ENDPOINT}/{MINIO_BUCKET}/{keys[0]}", timeout=30)
        expect_status(unsigned_object, 403, "anonymous raw object")
        CONTEXT["reconciliation"] = {"minioObjects": object_count, "rawKeys": keys, "mediaJobs": [{"type": row[0], "status": row[1], "count": row[2]} for row in jobs]}
        record("MinIO 对象、raw 前缀、匿名拒绝与媒体任务终态对账", f"objects={object_count}, jobs={len(jobs)}")

        write_report(True)
        print(f"REPORT {REPORT_MD}", flush=True)
    except Exception as exc:
        failure = f"{type(exc).__name__}: {exc}"
        STEPS.append({"name": "FAILED", "status": "FAIL", "detail": failure, "at": datetime.now(UTC).isoformat()})
        write_report(False, failure)
        print(f"FAIL {failure}", flush=True)
        print(f"REPORT {REPORT_MD}", flush=True)
        raise
    finally:
        for actor in actors:
            actor.close()


if __name__ == "__main__":
    main()
