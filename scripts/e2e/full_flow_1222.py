#!/usr/bin/env python3
"""任务书 1222 核心闭环真实全栈端到端（E2E）验收脚本。

穿透 Nginx 反向代理（默认 http://127.0.0.1:18080）与私有 Silo 对象存储（默认 http://127.0.0.1:19001），
验证数据库、后端 API、异步 FFmpeg Worker、对象存储与 Nginx SPA 代理的完整 1222 业务闭环，
并生成结构化 Markdown/JSON 实测报告。
"""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pymysql

WEB_ORIGIN = os.getenv("E2E_WEB_ORIGIN", "http://127.0.0.1:18080").rstrip("/")
API_BASE = f"{WEB_ORIGIN}/api/v1"
SILO_PUBLIC_ORIGIN = os.getenv("E2E_SILO_ORIGIN", "http://127.0.0.1:19001").rstrip("/")
DB_HOST = os.getenv("E2E_DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("E2E_DB_PORT", "13308"))
DB_USER = os.getenv("E2E_DB_USER", "root")
DB_PASSWORD = os.getenv("E2E_DB_PASSWORD", "")
DB_NAME = os.getenv("E2E_DB_NAME", "elp_e2e_1222")
VIDEO_PATH = Path(os.getenv("E2E_VIDEO_PATH", "/tmp/elp-e2e-1222-clip.mp4"))
DEFAULT_PASSWORD = os.getenv("E2E_INITIAL_PASSWORD", "InitPass2026!")
NEW_PASSWORD = os.getenv("E2E_NEW_PASSWORD", "ChangedPass2026!")
ROOT = Path(__file__).resolve().parents[2]
REPORT_MD = Path(os.getenv("E2E_REPORT_MD", str(ROOT / "docs/evidence/e2e-full-flow-1222.md")))
REPORT_JSON = Path(os.getenv("E2E_REPORT_JSON", str(ROOT / "docs/evidence/e2e-full-flow-1222.json")))

PERCENTAGE_MARKERS = ("percent", "completionrate", "progresspercent")


class E2EFailure(RuntimeError):
    pass


@dataclass
class StepResult:
    code: str
    title: str
    status: str
    duration_ms: int
    details: dict[str, Any] = field(default_factory=dict)


class Actor:
    def __init__(self, username: str) -> None:
        self.username = username
        self.client = httpx.Client(base_url=WEB_ORIGIN, timeout=30.0, follow_redirects=False)
        self.csrf_token: str = ""
        self.user_id: str = ""

    def close(self) -> None:
        self.client.close()

    def fetch_csrf(self) -> str:
        r = self.client.get("/api/v1/auth/csrf")
        expect_status(r, 200, f"{self.username} GET /auth/csrf")
        token = r.json()["data"]["csrfToken"]
        self.csrf_token = token
        return token

    def headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        h = {"X-CSRF-Token": self.csrf_token}
        if extra:
            h.update(extra)
        return h

    def login(self, password: str) -> dict[str, Any]:
        self.fetch_csrf()
        r = self.client.post(
            "/api/v1/auth/login",
            json={"username": self.username, "password": password},
            headers=self.headers(),
        )
        data = ok_data(r, f"{self.username} POST /auth/login")
        self.csrf_token = data["csrfToken"]
        self.user_id = data["user"]["id"]
        return data

    def req(self, method: str, path: str, *, csrf: bool = False, extra_headers: dict[str, str] | None = None, **kwargs: Any) -> httpx.Response:
        headers: dict[str, str] = {}
        if csrf:
            headers["X-CSRF-Token"] = self.csrf_token
        if extra_headers:
            headers.update(extra_headers)
        return self.client.request(method, path, headers=headers or None, **kwargs)


def expect_status(r: httpx.Response, expected: int | tuple[int, ...], label: str) -> httpx.Response:
    allowed = (expected,) if isinstance(expected, int) else expected
    if r.status_code not in allowed:
        snippet = r.text[:400]
        raise E2EFailure(f"{label}: expected HTTP {expected}, got {r.status_code}: {snippet}")
    return r


def ok_data(r: httpx.Response, label: str, expected: int | tuple[int, ...] = (200, 201)) -> Any:
    expect_status(r, expected, label)
    body = r.json()
    if body.get("code") != "OK":
        raise E2EFailure(f"{label}: unexpected code={body.get('code')} message={body.get('message')}")
    return body["data"]


def expect_err(r: httpx.Response, expected_status: int, expected_code: str, label: str) -> dict[str, Any]:
    expect_status(r, expected_status, label)
    body = r.json()
    if body.get("code") != expected_code:
        raise E2EFailure(f"{label}: expected error code {expected_code}, got {body.get('code')}")
    return body


def assert_no_percentage(obj: Any, path: str = "$") -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            low = k.lower()
            if any(m in low for m in PERCENTAGE_MARKERS):
                raise E2EFailure(f"Forbidden percentage field found at {path}.{k}")
            assert_no_percentage(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            assert_no_percentage(item, f"{path}[{idx}]")


def upload_video_via_presigned_post(
    lecturer: Actor,
    course_id: str,
    chapter_id: str,
    title: str,
    video_bytes: bytes,
) -> str:
    init_resp = lecturer.req(
        "POST",
        f"/api/v1/management/courses/{course_id}/videos/uploads",
        csrf=True,
        extra_headers={"Idempotency-Key": str(uuid4())},
        json={
            "chapterId": chapter_id,
            "title": title,
            "fileName": f"{title}.mp4",
            "sizeBytes": len(video_bytes),
            "contentType": "video/mp4",
        },
    )
    init_data = ok_data(init_resp, f"upload-init {title}", expected=201)
    video_id = init_data["videoId"]
    upload_id = init_data["uploadId"]
    upload_url = init_data["uploadUrl"]
    form_fields = init_data["formFields"]
    file_field = init_data.get("fileField", "file")
    if not upload_url.startswith(SILO_PUBLIC_ORIGIN):
        raise E2EFailure(f"presigned URL leaked non-public endpoint: {upload_url}")
    if "minio:9000" in upload_url:
        raise E2EFailure(f"presigned URL exposed internal host: {upload_url}")

    # 直接以 FormData POST 上传至私有 Silo（不携带平台 Cookie）
    with httpx.Client(timeout=60.0) as s3_client:
        post_resp = s3_client.post(
            upload_url,
            data=form_fields,
            files={file_field: (f"{title}.mp4", video_bytes, "video/mp4")},
        )
        if post_resp.status_code not in (200, 201, 204):
            raise E2EFailure(f"Silo presigned POST failed: HTTP {post_resp.status_code} {post_resp.text[:300]}")

        # 验证私有 Bucket 匿名 GET 被拒绝
        object_key = form_fields["key"]
        anon_url = f"{upload_url.rstrip('/')}/{object_key}"
        anon_resp = s3_client.get(anon_url)
        if anon_resp.status_code not in (401, 403):
            raise E2EFailure(f"Private Silo object unexpectedly accessible anonymously: HTTP {anon_resp.status_code}")

    done = ok_data(
        lecturer.req(
            "POST",
            f"/api/v1/management/courses/{course_id}/videos/{video_id}/upload-complete",
            csrf=True,
            json={"uploadId": upload_id},
        ),
        f"upload-complete {title}",
        expected=202,
    )
    if done["status"] != "PROCESSING":
        raise E2EFailure(f"Expected PROCESSING after upload-complete, got {done['status']}")
    return video_id


def wait_course_media_ready(lecturer: Actor, course_id: str, timeout_sec: int = 90) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_sec
    last_detail: dict[str, Any] = {}
    while time.monotonic() < deadline:
        detail = ok_data(
            lecturer.req("GET", f"/api/v1/management/courses/{course_id}"),
            f"poll course {course_id}",
        )
        last_detail = detail
        videos = detail["videos"]
        if videos and all(v["status"] == "READY" for v in videos) and detail["cover"]["status"] == "READY":
            return detail
        if any(v["status"] == "FAILED" for v in videos):
            raise E2EFailure(f"Worker marked video FAILED: {videos}")
        time.sleep(1.5)
    raise E2EFailure(f"Timed out waiting for Worker VIDEO_METADATA & COVER_EXTRACT: {json.dumps(last_detail, ensure_ascii=False)[:600]}")


def complete_video_real_clock(
    employee: Actor,
    course_id: str,
    video_id: str,
    session_id: str,
    duration_sec: int,
    *,
    start_sequence: int = 1,
) -> tuple[dict[str, Any], int]:
    """按真实服务端时钟步进上报视频进度直至达到 90% 完成阈值。"""
    url = f"/api/v1/courses/{course_id}/videos/{video_id}/progress"
    seq = start_sequence
    # 首事件建立服务端时钟锚点
    ok_data(
        employee.req(
            "PUT",
            url,
            csrf=True,
            json={
                "sessionId": session_id,
                "eventId": str(uuid4()),
                "sequence": seq,
                "positionSec": 0,
                "watchedDeltaSec": 0,
                "clientOccurredAt": datetime.now(UTC).isoformat(),
            },
        ),
        f"seed progress {video_id} seq={seq}",
    )
    seq += 1

    # 每次等待 2.5s 上报 2s 观看（满足真实时钟 <= 2x 倍速校验），最多覆盖 duration_sec
    pos = 0
    last_data: dict[str, Any] = {}
    target = max(1, int(duration_sec))
    while pos < target:
        step = min(3, target - pos)
        # 按 1.5x 允许速率：真实等待至少 step / 1.5 + 0.35s
        time.sleep(step / 1.5 + 0.35)
        pos += step
        ev_id = str(uuid4())
        payload = {
            "sessionId": session_id,
            "eventId": ev_id,
            "sequence": seq,
            "positionSec": pos,
            "watchedDeltaSec": step,
            "clientOccurredAt": datetime.now(UTC).isoformat(),
        }
        last_data = ok_data(
            employee.req("PUT", url, csrf=True, json=payload),
            f"progress {video_id} seq={seq} pos={pos}",
        )
        seq += 1
        if last_data["completed"]:
            break
    if not last_data.get("completed"):
        raise E2EFailure(f"Video {video_id} did not reach COMPLETED: {last_data}")
    return last_data, seq


def main() -> int:
    if not VIDEO_PATH.is_file():
        raise SystemExit(f"Missing real MP4 test clip at {VIDEO_PATH}")
    video_bytes = VIDEO_PATH.read_bytes()

    steps: list[StepResult] = []
    actors: list[Actor] = []
    started = datetime.now(UTC)
    ctx: dict[str, Any] = {}

    def run_step(code: str, title: str, fn: Any) -> Any:
        t0 = time.monotonic()
        details = fn()
        ms = int((time.monotonic() - t0) * 1000)
        steps.append(StepResult(code=code, title=title, status="PASS", duration_ms=ms, details=details or {}))
        print(f"[PASS] {code} {title} ({ms} ms)")
        return details

    def make_actor(username: str) -> Actor:
        a = Actor(username)
        actors.append(a)
        return a

    try:
        # 1. 基础设施、Nginx 代理与数据库 1222 基线核验
        def step_01() -> dict[str, Any]:
            with httpx.Client(base_url=WEB_ORIGIN, timeout=15.0) as anon:
                hz = anon.get("/healthz")
                expect_status(hz, 200, "Nginx /healthz")
                api_h = ok_data(anon.get("/api/v1/health"), "Nginx -> API /api/v1/health")
                if api_h["status"] != "UP" or api_h["database"] != "UP" or api_h["objectStorage"] != "UP":
                    raise E2EFailure(f"Unhealthy API response: {api_h}")
                spa = anon.get("/login")
                expect_status(spa, 200, "Nginx SPA /login")
                if "<div id=\"app\">" not in spa.text:
                    raise E2EFailure("Nginx SPA did not serve index.html")
                for removed in ("/api/v1/admin/users", "/api/v1/roles", "/api/v1/management/statistics/trends"):
                    rr = anon.get(removed)
                    if rr.status_code not in (404, 405):
                        raise E2EFailure(f"Scope-out route {removed} unexpectedly returned {rr.status_code}")

            conn = pymysql.connect(host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD, database=DB_NAME, charset="utf8mb4")
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s AND TABLE_TYPE='BASE TABLE' AND TABLE_NAME <> 'alembic_version'", (DB_NAME,))
                    tables = int(cur.fetchone()[0])
                    cur.execute("SELECT COUNT(*) FROM information_schema.VIEWS WHERE TABLE_SCHEMA=%s", (DB_NAME,))
                    views = int(cur.fetchone()[0])
                    cur.execute("SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=%s", (DB_NAME,))
                    triggers = int(cur.fetchone()[0])
                    cur.execute("SELECT version_num FROM alembic_version")
                    alembic_head = str(cur.fetchone()[0])
            finally:
                conn.close()
            if (tables, views, triggers, alembic_head) != (19, 5, 38, "0008_contract_1222_core"):
                raise E2EFailure(f"Unexpected DB baseline: tables={tables}, views={views}, triggers={triggers}, alembic={alembic_head}")
            return {"tables": tables, "views": views, "triggers": triggers, "alembicHead": alembic_head, "health": api_h["status"]}

        run_step("E2E-01", "全栈健康检查、Nginx SPA 代理与数据库 1222 基线核验", step_01)

        # 2. 预置账号登录、首次强制改密拦截与旧会话吊销
        def step_02() -> dict[str, Any]:
            emp_s1 = make_actor("e2e_emp1")
            emp_s2 = make_actor("e2e_emp1")
            d1 = emp_s1.login(DEFAULT_PASSWORD)
            emp_s2.login(DEFAULT_PASSWORD)
            if not d1["user"]["mustChangePassword"]:
                raise E2EFailure("Expected mustChangePassword=True on initial seed account")

            expect_err(emp_s1.req("GET", "/api/v1/courses"), 403, "FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED", "force-pw block /courses")
            expect_err(emp_s1.req("GET", "/api/v1/me/learning/dashboard"), 403, "FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED", "force-pw block /dashboard")
            ok_data(emp_s1.req("GET", "/api/v1/users/me"), "allowlist /users/me")

            ok_data(
                emp_s1.req(
                    "POST",
                    "/api/v1/users/me/password",
                    csrf=True,
                    json={"currentPassword": DEFAULT_PASSWORD, "newPassword": NEW_PASSWORD},
                ),
                "change password",
            )
            expect_err(emp_s2.req("GET", "/api/v1/users/me"), 401, "UNAUTHENTICATED", "old session revoked after password change")

            # 重新登录并解锁所有角色账号
            emp1 = make_actor("e2e_emp1")
            re_d = emp1.login(NEW_PASSWORD)
            if re_d["user"]["mustChangePassword"]:
                raise E2EFailure("mustChangePassword still True after password change")
            ok_data(emp1.req("GET", "/api/v1/courses"), "unlocked /courses")

            for uname in ("e2e_admin", "e2e_lec_a", "e2e_lec_b", "e2e_emp2"):
                a = make_actor(uname)
                info = a.login(DEFAULT_PASSWORD)
                if info["user"]["mustChangePassword"]:
                    ok_data(
                        a.req(
                            "POST",
                            "/api/v1/users/me/password",
                            csrf=True,
                            json={"currentPassword": DEFAULT_PASSWORD, "newPassword": NEW_PASSWORD},
                        ),
                        f"initial password change {uname}",
                    )
                    a = make_actor(uname)
                    a.login(NEW_PASSWORD)
                ctx[uname] = a
            ctx["e2e_emp1"] = emp1
            return {"unlockedAccounts": ["e2e_admin", "e2e_lec_a", "e2e_lec_b", "e2e_emp1", "e2e_emp2"], "oldSessionRevoked": True}

        run_step("E2E-02", "登录认证、首次登录强制改密拦截与旧会话吊销", step_02)

        # 3. 角色权限隔离、CSRF 强制校验、分类管理与空草稿删除
        def step_03() -> dict[str, Any]:
            admin: Actor = ctx["e2e_admin"]
            lec_a: Actor = ctx["e2e_lec_a"]
            lec_b: Actor = ctx["e2e_lec_b"]
            emp1: Actor = ctx["e2e_emp1"]

            expect_err(emp1.req("GET", "/api/v1/admin/dashboard"), 403, "FORBIDDEN", "employee -> admin dashboard")
            expect_err(emp1.req("GET", "/api/v1/management/courses"), 403, "FORBIDDEN", "employee -> management courses")
            expect_err(lec_a.req("GET", "/api/v1/admin/course-audits"), 403, "FORBIDDEN", "lecturer -> admin audits")
            expect_err(admin.req("GET", "/api/v1/me/learning/dashboard"), 403, "FORBIDDEN", "admin -> learner dashboard")
            expect_err(
                admin.req("POST", "/api/v1/admin/categories", csrf=False, json={"name": "无CSRF分类", "sortOrder": 99}),
                403,
                "CSRF_TOKEN_MISSING",
                "missing CSRF rejected",
            )

            cat = ok_data(
                admin.req("POST", "/api/v1/admin/categories", csrf=True, json={"name": "合规与安全专题", "sortOrder": 10}),
                "create category",
            )
            cat_id = cat["id"]
            cat_u1 = ok_data(
                admin.req("PATCH", f"/api/v1/admin/categories/{cat_id}", csrf=True, json={"name": "企业合规与安全", "sortOrder": 5, "version": cat["version"]}),
                "update category",
            )
            cat_u2 = ok_data(
                admin.req("PATCH", f"/api/v1/admin/categories/{cat_id}", csrf=True, json={"enabled": False, "version": cat_u1["version"]}),
                "disable category",
            )
            ok_data(
                admin.req("PATCH", f"/api/v1/admin/categories/{cat_id}", csrf=True, json={"enabled": True, "version": cat_u2["version"]}),
                "re-enable category",
            )
            ctx["category_id"] = cat_id

            # 空草稿物理删除 + 讲师跨人越权 404
            empty_c = ok_data(
                lec_a.req("POST", "/api/v1/management/courses", csrf=True, extra_headers={"Idempotency-Key": str(uuid4())}, json={"title": "待删除空草稿", "categoryId": cat_id, "summary": "空草稿测试"}),
                "create empty draft",
            )
            expect_err(lec_b.req("GET", f"/api/v1/management/courses/{empty_c['id']}"), 404, "COURSE_NOT_FOUND", "lecturer B -> lecturer A draft 404")
            del_res = ok_data(lec_a.req("DELETE", f"/api/v1/management/courses/{empty_c['id']}", csrf=True), "delete empty draft")
            if not del_res.get("deleted"):
                raise E2EFailure("Empty draft delete did not return deleted=True")
            return {"categoryId": cat_id, "emptyDraftDeleted": True}

        run_step("E2E-03", "三角色权限隔离、CSRF 校验、分类启停与空草稿物理删除", step_03)

        # 4. 讲师建课/章节 + Silo Presigned POST 真实上传 + FFmpeg Worker 元数据与封面提取 + 审核流转
        def step_04() -> dict[str, Any]:
            admin: Actor = ctx["e2e_admin"]
            lec_a: Actor = ctx["e2e_lec_a"]
            lec_b: Actor = ctx["e2e_lec_b"]
            cat_id: str = ctx["category_id"]

            # 讲师 A 创建主测试课程（2 章 2 视频）
            course = ok_data(
                lec_a.req(
                    "POST",
                    "/api/v1/management/courses",
                    csrf=True,
                    extra_headers={"Idempotency-Key": str(uuid4())},
                    json={"title": "信息安全与数据合规实务", "categoryId": cat_id, "summary": "覆盖企业日常办公安全、密码管理与数据分级保护核心规范。"},
                ),
                "create course A",
            )
            course_id = course["id"]
            ch1 = ok_data(lec_a.req("POST", f"/api/v1/management/courses/{course_id}/chapters", csrf=True, json={"title": "第一章：账号与密码安全", "sortOrder": 1}), "create ch1")["chapter"]
            ch2 = ok_data(lec_a.req("POST", f"/api/v1/management/courses/{course_id}/chapters", csrf=True, json={"title": "第二章：数据保密与合规边界", "sortOrder": 2}), "create ch2")["chapter"]

            v1 = upload_video_via_presigned_post(lec_a, course_id, ch1["id"], "1-1 强密码与会话保护", video_bytes)
            v2 = upload_video_via_presigned_post(lec_a, course_id, ch2["id"], "2-1 内部文档脱敏实践", video_bytes)

            ready_detail = wait_course_media_ready(lec_a, course_id, timeout_sec=90)
            videos = ready_detail["videos"]
            v1_dur = next(v["durationSec"] for v in videos if v["id"] == v1)
            v2_dur = next(v["durationSec"] for v in videos if v["id"] == v2)
            if v1_dur <= 0 or v2_dur <= 0:
                raise E2EFailure(f"Invalid FFmpeg duration: v1={v1_dur}, v2={v2_dur}")

            # 含章节草稿禁止删除
            expect_err(lec_a.req("DELETE", f"/api/v1/management/courses/{course_id}", csrf=True), 409, "COURSE_NOT_EMPTY", "non-empty draft delete blocked")

            # 提交审核 -> 管理员驳回 -> 讲师修改简介重提 -> 管理员通过
            ver = ready_detail["version"]
            sub1 = ok_data(
                lec_a.req("POST", f"/api/v1/management/courses/{course_id}/submit", csrf=True, extra_headers={"Idempotency-Key": str(uuid4())}, json={"version": ver}),
                "submit course A (1st)",
            )
            if sub1["status"] != "PENDING_REVIEW":
                raise E2EFailure(f"Expected PENDING_REVIEW, got {sub1['status']}")

            # 空原因驳回被拒
            bad_rej = admin.req("POST", f"/api/v1/admin/courses/{course_id}/audit/decision", csrf=True, extra_headers={"Idempotency-Key": str(uuid4())}, json={"action": "REJECT", "reason": "", "version": sub1["version"]})
            if bad_rej.status_code not in (400, 422):
                raise E2EFailure(f"Empty reject reason expected 400/422, got {bad_rej.status_code}")

            rej = ok_data(
                admin.req("POST", f"/api/v1/admin/courses/{course_id}/audit/decision", csrf=True, extra_headers={"Idempotency-Key": str(uuid4())}, json={"action": "REJECT", "reason": "请补充简介中的适用岗位说明", "version": sub1["version"]}),
                "reject course A",
            )
            if rej["status"] != "REJECTED":
                raise E2EFailure(f"Expected REJECTED, got {rej['status']}")

            upd = ok_data(
                lec_a.req(
                    "PATCH",
                    f"/api/v1/management/courses/{course_id}",
                    csrf=True,
                    json={"title": "信息安全与数据合规实务", "categoryId": cat_id, "summary": "面向全员：覆盖日常办公安全、密码管理与内部数据脱敏规范。", "version": rej["version"]},
                ),
                "update rejected course A",
            )
            sub2 = ok_data(
                lec_a.req("POST", f"/api/v1/management/courses/{course_id}/submit", csrf=True, extra_headers={"Idempotency-Key": str(uuid4())}, json={"version": upd["version"]}),
                "resubmit course A",
            )
            app_res = ok_data(
                admin.req("POST", f"/api/v1/admin/courses/{course_id}/audit/decision", csrf=True, extra_headers={"Idempotency-Key": str(uuid4())}, json={"action": "APPROVE", "version": sub2["version"]}),
                "approve course A",
            )
            if app_res["status"] != "PUBLISHED":
                raise E2EFailure(f"Expected PUBLISHED, got {app_res['status']}")

            # 同时准备讲师 A 的未发布草稿（验证未发布播放拦截）与讲师 B 的已发布课程（验证统计隔离）
            draft_c = ok_data(
                lec_a.req("POST", "/api/v1/management/courses", csrf=True, extra_headers={"Idempotency-Key": str(uuid4())}, json={"title": "未发布内部草稿课程", "categoryId": cat_id, "summary": "用于验证员工不可见未发布视频"}),
                "create draft course",
            )
            d_ch = ok_data(lec_a.req("POST", f"/api/v1/management/courses/{draft_c['id']}/chapters", csrf=True, json={"title": "草稿章", "sortOrder": 1}), "create draft ch")["chapter"]
            d_v = upload_video_via_presigned_post(lec_a, draft_c["id"], d_ch["id"], "草稿视频", video_bytes)
            wait_course_media_ready(lec_a, draft_c["id"], timeout_sec=90)

            course_b = ok_data(
                lec_b.req("POST", "/api/v1/management/courses", csrf=True, extra_headers={"Idempotency-Key": str(uuid4())}, json={"title": "工程研发质量保障实战", "categoryId": cat_id, "summary": "讲师 B 主讲：代码评审、自动化测试与线上发布规范。"}),
                "create course B",
            )
            b_ch = ok_data(lec_b.req("POST", f"/api/v1/management/courses/{course_b['id']}/chapters", csrf=True, json={"title": "第一章：自动化回归体系", "sortOrder": 1}), "create ch B")["chapter"]
            b_v = upload_video_via_presigned_post(lec_b, course_b["id"], b_ch["id"], "1-1 接口与界面测试策略", video_bytes)
            b_ready = wait_course_media_ready(lec_b, course_b["id"], timeout_sec=90)
            b_sub = ok_data(lec_b.req("POST", f"/api/v1/management/courses/{course_b['id']}/submit", csrf=True, extra_headers={"Idempotency-Key": str(uuid4())}, json={"version": b_ready["version"]}), "submit course B")
            ok_data(admin.req("POST", f"/api/v1/admin/courses/{course_b['id']}/audit/decision", csrf=True, extra_headers={"Idempotency-Key": str(uuid4())}, json={"action": "APPROVE", "version": b_sub["version"]}), "approve course B")

            ctx.update(
                {
                    "course_a_id": course_id,
                    "v1_id": v1,
                    "v2_id": v2,
                    "v1_dur": v1_dur,
                    "v2_dur": v2_dur,
                    "course_a_ver": app_res["version"],
                    "draft_course_id": draft_c["id"],
                    "draft_video_id": d_v,
                    "course_b_id": course_b["id"],
                    "course_b_vid": b_v,
                }
            )
            return {"courseAId": course_id, "v1DurationSec": v1_dur, "v2DurationSec": v2_dur, "coverStatus": ready_detail["cover"]["status"], "courseBId": course_b["id"]}

        run_step("E2E-04", "Silo Presigned POST 真实直传、Worker FFmpeg 元数据/封面提取与审核驳回重提通过", step_04)

        # 5. 课程浏览、私有视频 Nginx 透传 Range 206、签名封面 200/304 与未授权零字节拦截
        def step_05() -> dict[str, Any]:
            emp1: Actor = ctx["e2e_emp1"]
            admin: Actor = ctx["e2e_admin"]
            cid = ctx["course_a_id"]
            v1 = ctx["v1_id"]

            catalog = ok_data(emp1.req("GET", "/api/v1/courses"), "learner catalog")
            assert_no_percentage(catalog)
            if catalog["total"] < 2:
                raise E2EFailure(f"Expected >=2 published courses in catalog, got {catalog['total']}")

            detail = ok_data(emp1.req("GET", f"/api/v1/courses/{cid}"), "learner course detail")
            assert_no_percentage(detail)
            cover_url = detail["course"]["cover"]["url"]
            if not cover_url or not cover_url.startswith("/api/v1/"):
                raise E2EFailure(f"Unexpected cover URL: {cover_url}")

            c_resp = emp1.req("GET", cover_url)
            expect_status(c_resp, 200, "signed cover GET 200")
            etag = c_resp.headers.get("etag")
            if not etag:
                raise E2EFailure("Cover missing ETag header")
            c304 = emp1.req("GET", cover_url, extra_headers={"If-None-Match": etag})
            expect_status(c304, 304, "signed cover 304")

            # Range 206 流式播放
            s_resp = emp1.req("GET", f"/api/v1/courses/{cid}/videos/{v1}/stream", extra_headers={"Range": "bytes=0-1023"})
            expect_status(s_resp, 206, "authorized video Range 206")
            if len(s_resp.content) != 1024 or s_resp.content != video_bytes[:1024]:
                raise E2EFailure(f"Range bytes mismatch: got {len(s_resp.content)} bytes")

            # 未授权 / 纯管理员 / 未发布草稿 拦截且 0 视频字节
            with httpx.Client(base_url=WEB_ORIGIN, timeout=15.0) as anon:
                r_anon = anon.get(f"/api/v1/courses/{cid}/videos/{v1}/stream", headers={"Range": "bytes=0-1023"})
                expect_err(r_anon, 401, "UNAUTHENTICATED", "anonymous video stream 401")
            expect_err(admin.req("GET", f"/api/v1/courses/{cid}/videos/{v1}/stream"), 403, "FORBIDDEN", "admin video stream 403")
            expect_err(emp1.req("GET", f"/api/v1/courses/{ctx['draft_course_id']}/videos/{ctx['draft_video_id']}/stream"), 404, "COURSE_NOT_FOUND", "draft video stream 404")
            return {"range206Bytes": len(s_resp.content), "coverEtag304": True, "unauthorizedBlocked": True}

        run_step("E2E-05", "私有视频经 Nginx Range 206 流式播放、签名封面 200/304 与未授权拦截", step_05)

        # 6. 真实时钟学习进度、断点续播、幂等与超前序号拦截、两章汇总完成与不回退
        def step_06() -> dict[str, Any]:
            emp1: Actor = ctx["e2e_emp1"]
            emp2: Actor = ctx["e2e_emp2"]
            cid = ctx["course_a_id"]
            v1, v2 = ctx["v1_id"], ctx["v2_id"]

            # 员工 1 会话 1：先写入断点 3 秒，校验幂等、超前序号、新会话断点续播与旧会话 409
            s1 = ok_data(emp1.req("POST", f"/api/v1/courses/{cid}/learning-sessions", csrf=True, json={"sessionKey": str(uuid4()), "videoId": v1}), "create session 1")
            url_v1 = f"/api/v1/courses/{cid}/videos/{v1}/progress"
            ok_data(
                emp1.req("PUT", url_v1, csrf=True, json={"sessionId": s1["sessionId"], "eventId": str(uuid4()), "sequence": 1, "positionSec": 0, "watchedDeltaSec": 0, "clientOccurredAt": datetime.now(UTC).isoformat()}),
                "seed seq 1",
            )
            time.sleep(2.4)
            ev2_id = str(uuid4())
            ev2_body = {"sessionId": s1["sessionId"], "eventId": ev2_id, "sequence": 2, "positionSec": 3, "watchedDeltaSec": 3, "clientOccurredAt": datetime.now(UTC).isoformat()}
            p2 = ok_data(emp1.req("PUT", url_v1, csrf=True, json=ev2_body), "progress seq 2")
            p2_replay = ok_data(emp1.req("PUT", url_v1, csrf=True, json=ev2_body), "idempotent replay seq 2")
            if p2_replay != p2:
                raise E2EFailure("Idempotent eventId replay mismatch")
            expect_err(
                emp1.req("PUT", url_v1, csrf=True, json={**ev2_body, "eventId": str(uuid4()), "sequence": 8, "positionSec": 5}),
                409,
                "SEQUENCE_CONFLICT",
                "ahead sequence 409",
            )

            # 新会话 2 断点续播 = 3s，旧会话 1 报 409 SESSION_SUPERSEDED
            s2 = ok_data(emp1.req("POST", f"/api/v1/courses/{cid}/learning-sessions", csrf=True, json={"sessionKey": str(uuid4()), "videoId": v1}), "create session 2")
            if int(s2["playback"]["recommendedStartSec"]) != 3 or s2["nextSequence"] != 3:
                raise E2EFailure(f"Unexpected resume session: {s2}")
            expect_err(
                emp1.req("PUT", url_v1, csrf=True, json={**ev2_body, "eventId": str(uuid4()), "sequence": 3, "positionSec": 4}),
                409,
                "SESSION_SUPERSEDED",
                "superseded session 409",
            )

            # 用会话 2 完成 v1 剩余时长
            rem = max(1, ctx["v1_dur"] - 3)
            time.sleep(rem / 1.5 + 0.4)
            v1_done = ok_data(
                emp1.req("PUT", url_v1, csrf=True, json={"sessionId": s2["sessionId"], "eventId": str(uuid4()), "sequence": 3, "positionSec": ctx["v1_dur"], "watchedDeltaSec": rem, "clientOccurredAt": datetime.now(UTC).isoformat()}),
                "complete v1",
            )
            if not v1_done["completed"]:
                # 若还差 1 秒补发一个尾事件
                time.sleep(1.5)
                v1_done = ok_data(
                    emp1.req("PUT", url_v1, csrf=True, json={"sessionId": s2["sessionId"], "eventId": str(uuid4()), "sequence": 4, "positionSec": ctx["v1_dur"], "watchedDeltaSec": 2, "clientOccurredAt": datetime.now(UTC).isoformat()}),
                    "complete v1 tail",
                )
            if not v1_done["completed"]:
                raise E2EFailure(f"v1 did not complete: {v1_done}")
            next_seq_v1 = v1_done["nextSequence"]

            # 校验 1/2 中间汇总 + 完成后从头重播不回退
            mid = ok_data(emp1.req("GET", f"/api/v1/courses/{cid}"), "mid course detail")
            if mid["learning"]["status"] != "IN_PROGRESS" or mid["learning"]["completedVideoCount"] != 1:
                raise E2EFailure(f"Unexpected mid rollup: {mid['learning']}")
            time.sleep(1.5)
            replay_after = ok_data(
                emp1.req("PUT", url_v1, csrf=True, json={"sessionId": s2["sessionId"], "eventId": str(uuid4()), "sequence": next_seq_v1, "positionSec": 1, "watchedDeltaSec": 1, "clientOccurredAt": datetime.now(UTC).isoformat()}),
                "replay completed v1",
            )
            if not replay_after["completed"] or replay_after["status"] != "COMPLETED":
                raise E2EFailure("Completed video reverted after replay")

            # 完成 v2 -> 课程汇总 COMPLETED (2/2, REVIEW)
            complete_video_real_clock(emp1, cid, v2, s2["sessionId"], ctx["v2_dur"], start_sequence=1)
            fin = ok_data(emp1.req("GET", f"/api/v1/courses/{cid}"), "final course detail")
            assert_no_percentage(fin)
            if fin["learning"]["status"] != "COMPLETED" or fin["learning"]["completedVideoCount"] != 2 or fin["learning"]["action"] != "REVIEW":
                raise E2EFailure(f"Unexpected final rollup: {fin['learning']}")

            my_done = ok_data(emp1.req("GET", "/api/v1/me/learning/courses?tab=completed"), "my completed courses")
            assert_no_percentage(my_done)
            if my_done["total"] < 1 or my_done["items"][0]["category"]["id"] != ctx["category_id"]:
                raise E2EFailure(f"Unexpected my learning completed: {my_done}")

            # 员工 2 进入课程 A 与课程 B 产生 IN_PROGRESS 记录
            s_e2_a = ok_data(emp2.req("POST", f"/api/v1/courses/{cid}/learning-sessions", csrf=True, json={"sessionKey": str(uuid4()), "videoId": v1}), "emp2 session A")
            ok_data(emp2.req("PUT", url_v1, csrf=True, json={"sessionId": s_e2_a["sessionId"], "eventId": str(uuid4()), "sequence": 1, "positionSec": 2, "watchedDeltaSec": 0, "clientOccurredAt": datetime.now(UTC).isoformat()}), "emp2 progress A")

            s_e2_b = ok_data(emp2.req("POST", f"/api/v1/courses/{ctx['course_b_id']}/learning-sessions", csrf=True, json={"sessionKey": str(uuid4()), "videoId": ctx["course_b_vid"]}), "emp2 session B")
            ok_data(emp2.req("PUT", f"/api/v1/courses/{ctx['course_b_id']}/videos/{ctx['course_b_vid']}/progress", csrf=True, json={"sessionId": s_e2_b["sessionId"], "eventId": str(uuid4()), "sequence": 1, "positionSec": 2, "watchedDeltaSec": 0, "clientOccurredAt": datetime.now(UTC).isoformat()}), "emp2 progress B")

            return {"courseStatus": fin["learning"]["status"], "completedVideos": fin["learning"]["completedVideoCount"], "totalVideos": fin["learning"]["totalVideoCount"], "neverReverted": True}

        run_step("E2E-06", "真实时钟断点续播、幂等/序号冲突、两章完成汇总与不回退校验", step_06)

        # 7. 评分、多条评论、3 层嵌套回复、讲师回复标识与管理员隐藏/恢复联动平均评分
        def step_07() -> dict[str, Any]:
            admin: Actor = ctx["e2e_admin"]
            lec_a: Actor = ctx["e2e_lec_a"]
            lec_b: Actor = ctx["e2e_lec_b"]
            emp1: Actor = ctx["e2e_emp1"]
            emp2: Actor = ctx["e2e_emp2"]
            cid = ctx["course_a_id"]

            ok_data(emp1.req("PUT", f"/api/v1/courses/{cid}/rating", csrf=True, json={"rating": 2}), "emp1 rate 2")
            expect_err(emp1.req("PUT", f"/api/v1/courses/{cid}/rating", csrf=True, json={"rating": 9}), 409, "RATING_ALREADY_EXISTS", "duplicate rating 409")
            ok_data(emp2.req("PUT", f"/api/v1/courses/{cid}/rating", csrf=True, json={"rating": 10}), "emp2 rate 10")

            c1 = ok_data(emp1.req("POST", f"/api/v1/courses/{cid}/comments", csrf=True, json={"content": "第一章案例非常贴近实际工作，建议增加更多演示。"}), "emp1 comment 1", expected=201)
            ok_data(emp1.req("POST", f"/api/v1/courses/{cid}/comments", csrf=True, json={"content": "补充一条：第二章脱敏清单很实用。"}), "emp1 comment 2", expected=201)
            ok_data(emp2.req("POST", f"/api/v1/courses/{cid}/comments", csrf=True, json={"content": "整体清晰明了，10 分好评！"}), "emp2 comment 1", expected=201)

            r1 = ok_data(lec_a.req("POST", f"/api/v1/management/comments/{c1['id']}/replies", csrf=True, json={"content": "感谢建议，下个版本会补充典型违规案例解析。"}), "L1 lecturer reply", expected=201)
            r2 = ok_data(emp1.req("POST", f"/api/v1/management/comments/{r1['id']}/replies", csrf=True, json={"content": "太好了，期待后续更新！"}), "L2 employee reply", expected=201)
            r3 = ok_data(lec_b.req("POST", f"/api/v1/management/comments/{r2['id']}/replies", csrf=True, json={"content": "作为旁听讲师也觉得这个补充方向很赞。"}), "L3 other lecturer reply", expected=201)

            if not r1["isLecturerReply"] or r2["isLecturerReply"] or r3["isLecturerReply"]:
                raise E2EFailure(f"Unexpected isLecturerReply flags: L1={r1['isLecturerReply']}, L2={r2['isLecturerReply']}, L3={r3['isLecturerReply']}")

            # 初始公开摘要：2 人评分，平均 6.0
            sum0 = ok_data(emp2.req("GET", f"/api/v1/courses/{cid}/rating"), "summary before hide")["summary"]
            if sum0["ratingCount"] != 2 or abs(sum0["averageRating"] - 6.0) > 1e-6:
                raise E2EFailure(f"Unexpected initial summary: {sum0}")

            # 管理员隐藏员工 1 根评论 c1 -> 整棵 3 层子树隐藏，且员工 1 评分被排除（平均分变 10.0）
            mod_hide = ok_data(
                admin.req(
                    "POST",
                    f"/api/v1/admin/comments/{c1['id']}/moderation",
                    csrf=True,
                    extra_headers={"Idempotency-Key": str(uuid4())},
                    json={"action": "HIDE", "reason": "全流程测试验证隐藏与平均分重算", "version": 0},
                ),
                "admin HIDE comment",
            )
            sum_hidden = ok_data(emp2.req("GET", f"/api/v1/courses/{cid}/rating"), "summary while hidden")["summary"]
            pub_hidden = ok_data(emp2.req("GET", f"/api/v1/courses/{cid}/comments"), "public comments while hidden")
            if sum_hidden["ratingCount"] != 1 or abs(sum_hidden["averageRating"] - 10.0) > 1e-6:
                raise E2EFailure(f"Rating not excluded on HIDE: {sum_hidden}")
            if any(item["id"] == c1["id"] for item in pub_hidden["items"]):
                raise E2EFailure("Hidden root comment still visible in public list")

            # 管理端列表仍可见该隐藏评论
            adm_list = ok_data(admin.req("GET", f"/api/v1/admin/comments?courseId={cid}&moderationStatus=HIDDEN"), "admin hidden comments list")
            if not any(item["id"] == c1["id"] for item in adm_list["items"]):
                raise E2EFailure("Hidden comment missing from admin moderation list")

            # 管理员恢复 c1 -> 根评论与 3 层回复子树重新公开，平均评分恢复 6.0
            ok_data(
                admin.req(
                    "POST",
                    f"/api/v1/admin/comments/{c1['id']}/moderation",
                    csrf=True,
                    extra_headers={"Idempotency-Key": str(uuid4())},
                    json={"action": "RESTORE", "reason": "核验完毕恢复展示", "version": mod_hide.get("moderationVersion", 1)},
                ),
                "admin RESTORE comment",
            )
            sum_restored = ok_data(emp2.req("GET", f"/api/v1/courses/{cid}/rating"), "summary after restore")["summary"]
            pub_restored = ok_data(emp2.req("GET", f"/api/v1/courses/{cid}/comments"), "public comments after restore")
            if sum_restored["ratingCount"] != 2 or abs(sum_restored["averageRating"] - 6.0) > 1e-6:
                raise E2EFailure(f"Rating not re-included on RESTORE: {sum_restored}")
            restored_c1 = next((item for item in pub_restored["items"] if item["id"] == c1["id"]), None)
            if not restored_c1 or not restored_c1["replies"] or not restored_c1["replies"][0]["replies"] or not restored_c1["replies"][0]["replies"][0]["replies"]:
                raise E2EFailure("3-level reply subtree not restored in public comments")

            return {"initialAvg": 6.0, "hiddenAvg": 10.0, "restoredAvg": 6.0, "replyDepthVerified": 3}

        run_step("E2E-07", "评分、多评论、3 层回复、讲师回复标识及管理员隐藏/恢复评分联动", step_07)

        # 8. 学习统计口径对账（管理员全量 vs 讲师本人、零百分比）+ 下架与重新上架闭环
        def step_08() -> dict[str, Any]:
            admin: Actor = ctx["e2e_admin"]
            lec_a: Actor = ctx["e2e_lec_a"]
            emp1: Actor = ctx["e2e_emp1"]
            cid = ctx["course_a_id"]

            expect_err(emp1.req("GET", "/api/v1/management/statistics/overview?range=all"), 403, "FORBIDDEN", "employee denied statistics")
            adm_ov = ok_data(admin.req("GET", "/api/v1/management/statistics/overview?range=all"), "admin stats overview")
            adm_cs = ok_data(admin.req("GET", "/api/v1/management/statistics/courses?range=all"), "admin stats courses")
            lec_ov = ok_data(lec_a.req("GET", "/api/v1/management/statistics/overview?range=all"), "lecturer A stats overview")
            lec_cs = ok_data(lec_a.req("GET", "/api/v1/management/statistics/courses?range=all"), "lecturer A stats courses")
            for payload in (adm_ov, adm_cs, lec_ov, lec_cs):
                assert_no_percentage(payload)

            adm_course_ids = {item["courseId"] for item in adm_cs["items"]}
            lec_course_ids = {item["courseId"] for item in lec_cs["items"]}
            if not ({cid, ctx["course_b_id"]} <= adm_course_ids):
                raise E2EFailure(f"Admin stats missing courses: {adm_course_ids}")
            if ctx["course_b_id"] in lec_course_ids or cid not in lec_course_ids:
                raise E2EFailure(f"Lecturer A stats isolation failed: {lec_course_ids}")

            # 管理员下架课程 A -> 员工详情与视频流均 404 -> 直接重新上架 -> 员工恢复可访问
            off = ok_data(
                admin.req(
                    "PATCH",
                    f"/api/v1/admin/courses/{cid}/status",
                    csrf=True,
                    extra_headers={"Idempotency-Key": str(uuid4())},
                    json={"action": "OFFLINE", "reason": "全流程下架演练", "version": ctx["course_a_ver"]},
                ),
                "admin OFFLINE course A",
            )
            expect_err(emp1.req("GET", f"/api/v1/courses/{cid}"), 404, "COURSE_NOT_FOUND", "offline course detail 404")
            expect_err(emp1.req("GET", f"/api/v1/courses/{cid}/videos/{ctx['v1_id']}/stream"), 404, "COURSE_NOT_FOUND", "offline course stream 404")

            rep = ok_data(
                admin.req(
                    "PATCH",
                    f"/api/v1/admin/courses/{cid}/status",
                    csrf=True,
                    extra_headers={"Idempotency-Key": str(uuid4())},
                    json={"action": "REPUBLISH", "version": off["version"]},
                ),
                "admin REPUBLISH course A",
            )
            if rep["status"] != "PUBLISHED":
                raise E2EFailure(f"Expected PUBLISHED after REPUBLISH, got {rep['status']}")
            ok_data(emp1.req("GET", f"/api/v1/courses/{cid}"), "republished course detail 200")

            return {
                "adminCourseCount": len(adm_cs["items"]),
                "lecturerACourseCount": len(lec_cs["items"]),
                "adminCompletedLearners": adm_ov["metrics"]["completedLearnerCount"],
                "offlineThenRepublishVerified": True,
            }

        run_step("E2E-08", "学习统计（管理员全量 vs 讲师本人、零百分比）与下架/重新上架闭环", step_08)

    finally:
        for a in actors:
            a.close()

    finished = datetime.now(UTC)
    report_obj = {
        "startedAt": started.isoformat(),
        "finishedAt": finished.isoformat(),
        "webOrigin": WEB_ORIGIN,
        "passed": len(steps),
        "failed": 0,
        "steps": [
            {"code": s.code, "title": s.title, "status": s.status, "durationMs": s.duration_ms, "details": s.details}
            for s in steps
        ],
    }
    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps(report_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# 1222 核心闭环真实全栈端到端（E2E）测试报告",
        "",
        f"- **执行时间（UTC）**：`{started.isoformat()}` ～ `{finished.isoformat()}`",
        f"- **测试入口**：Nginx 反向代理 `{WEB_ORIGIN}` + 私有 Silo `{SILO_PUBLIC_ORIGIN}` + MariaDB 13.0.2 + FFmpeg Worker",
        f"- **总体结论**：**{len(steps)} / {len(steps)} 项全部通过（0 失败）**",
        "",
        "| 编号 | 全流程验收环节 | 结果 | 耗时 (ms) | 关键实测指标 |",
        "|---|---|---|---|---|",
    ]
    for s in steps:
        summary = ", ".join(f"`{k}={v}`" for k, v in s.details.items())
        lines.append(f"| `{s.code}` | {s.title} | **PASS** | {s.duration_ms} | {summary} |")
    lines.append("")
    REPORT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nALL {len(steps)} E2E STEPS PASSED! Report written to {REPORT_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
