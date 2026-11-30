#!/usr/bin/env python3
"""GLM 学习辅助真实链路验收：本地 ASR、时间戳、分块摘要与重点来源。"""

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

REPORT_MD = ROOT / "docs/evidence/glm-flow-20261130.md"
REPORT_JSON = ROOT / "docs/evidence/glm-flow-20261130.json"
VIDEOS = [
    ROOT / "演示01.mp4",
    ROOT / "演示02.mp4",
    ROOT / "演示03.mp4",
    ROOT / "演示04.mp4",
    ROOT / "演示05.mp4",
    ROOT / "演示06.mp4",
    ROOT / "演示07.mp4",
    ROOT / "演示08.mp4",
]
STEPS: list[dict[str, Any]] = []
CONTEXT: dict[str, Any] = {}
STARTED_AT = datetime.now(UTC)


def record(name: str, detail: str = "") -> None:
    STEPS.append({"name": name, "status": "PASS", "detail": detail, "at": datetime.now(UTC).isoformat()})
    print(f"PASS {name}" + (f" — {detail}" if detail else ""), flush=True)


def wait_assistance(actor: flow.Actor, course_id: str, timeout: int = 1800) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        try:
            last = flow.envelope_data(
                actor.request("GET", f"/courses/{course_id}/learning-assist"),
                label="poll learning assist",
            )
        except httpx.HTTPError:
            time.sleep(3)
            continue
        if last["status"] in {"READY", "FAILED", "EMPTY", "DISABLED"}:
            return last
        time.sleep(3)
    raise flow.TestFailure(f"learning assist timeout: {last}")


def write_report(success: bool, failure: str | None = None) -> None:
    finished = datetime.now(UTC)
    payload = {
        "startedAt": STARTED_AT.isoformat(),
        "finishedAt": finished.isoformat(),
        "durationSec": round((finished - STARTED_AT).total_seconds(), 2),
        "status": "PASS" if success else "FAIL",
        "steps": STEPS,
        "context": CONTEXT,
        "failure": failure,
    }
    REPORT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# GLM 学习辅助真实链路测试报告",
        "",
        f"- 时间：{STARTED_AT.isoformat()} ～ {finished.isoformat()}",
        f"- 结果：**{'PASS' if success else 'FAIL'}**",
        f"- 视频数量：{len(VIDEOS)}",
        "",
        "## 用例结果",
        "",
        "| 状态 | 用例 | 说明 |",
        "|---|---|---|",
    ]
    for step in STEPS:
        lines.append(f"| {step['status']} | {step['name']} | {step['detail'].replace('|', chr(92) + '|')} |")
    lines.extend(["", "## 结论", "", "本地转写、GLM 分块摘要、重点时间戳与来源校验通过。" if success else f"测试失败：{failure}", ""])
    REPORT_MD.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    actors: list[flow.Actor] = []
    try:
        for video in VIDEOS:
            if not video.exists():
                raise flow.TestFailure(f"video missing: {video}")
        initial_password = f"GlmInit{secrets.token_urlsafe(18)}9"
        final_password = f"GlmFinal{secrets.token_urlsafe(18)}8"
        accounts = flow.insert_test_accounts(initial_password)
        for account in accounts:
            actors.append(flow.authenticate(account["username"], initial_password, final_password, account["homePath"]))
        by_role = {account["roles"][0]: actor for account, actor in zip(accounts, actors) if account["roles"][0] in {"admin", "lecturer", "employee"}}
        admin = by_role["admin"]
        lecturer = by_role["lecturer"]
        employee = by_role["employee"]
        record("五账号直接入库与认证", f"accounts={len(accounts)}")

        category = flow.create_category(admin)
        course = flow.create_course(lecturer, f"GLM全视频验收-{uuid4().hex[:8]}", category["id"])
        course_id = course["id"]
        video_ids: list[str] = []
        durations: dict[str, float] = {}
        for index, video in enumerate(VIDEOS, start=1):
            chapter = flow.create_chapter(lecturer, course_id, f"第 {index} 章 {video.stem}", index)
            flow.VIDEO_PATH = video
            uploaded = flow.upload_video(lecturer, course_id, chapter["id"])
            video_id = uploaded["upload"]["videoId"]
            ready = flow.wait_video_ready(lecturer, course_id, video_id)
            video_ids.append(video_id)
            durations[video_id] = float(ready["durationSec"])
            record("视频上传与元数据就绪", f"{video.name} duration={ready['durationSec']}s")
        CONTEXT["courseId"] = course_id
        CONTEXT["videos"] = [{"id": video_id, "durationSec": durations[video_id]} for video_id in video_ids]

        flow.submit_course(lecturer, course_id)
        flow.audit_course(admin, course_id, "APPROVE")
        record("课程提交审核并发布", f"courseId={course_id}")

        assist = wait_assistance(employee, course_id)
        if assist["status"] != "READY":
            raise flow.TestFailure(f"learning assist not READY: {assist['status']}")
        if not assist.get("summary") or not assist.get("questions"):
            raise flow.TestFailure("learning assist content incomplete")
        timestamped = 0
        for question in assist["questions"]:
            source = question["source"]
            if "startSec" not in source or "endSec" not in source:
                continue
            timestamped += 1
            start = float(source["startSec"])
            end = float(source["endSec"])
            video_id = source["videoId"]
            if video_id not in durations or not (0 <= start < end <= durations[video_id] + 1):
                raise flow.TestFailure(f"invalid source timestamp: {source}")
        if timestamped == 0:
            raise flow.TestFailure("no timestamped important sources returned")
        record("GLM 摘要与重点时间戳", f"questions={len(assist['questions'])}, timestamped={timestamped}")
        CONTEXT["learningAssist"] = {
            "summaryLength": len(assist["summary"]),
            "questionCount": len(assist["questions"]),
            "timestampedSourceCount": timestamped,
        }

        sensitive = flow.create_course(lecturer, f"GLM敏感阻断-{uuid4().hex[:8]}", category["id"], "SENSITIVE")
        chapter = flow.create_chapter(lecturer, sensitive["id"], "敏感章节", 1)
        flow.VIDEO_PATH = VIDEOS[1]
        uploaded = flow.upload_video(lecturer, sensitive["id"], chapter["id"])
        flow.wait_video_ready(lecturer, sensitive["id"], uploaded["upload"]["videoId"])
        flow.submit_course(lecturer, sensitive["id"])
        flow.audit_course(admin, sensitive["id"], "APPROVE")
        disabled = flow.envelope_data(employee.request("GET", f"/courses/{sensitive['id']}/learning-assist"), label="sensitive assist")
        if disabled["status"] != "DISABLED":
            raise flow.TestFailure(f"sensitive assist status invalid: {disabled['status']}")
        ai_logs = flow.scalar("SELECT COUNT(*) FROM ai_question_logs WHERE course_id=%s", (sensitive["id"],))
        if ai_logs != 0:
            raise flow.TestFailure("sensitive course wrote AI logs")
        record("敏感课程 AI 阻断", f"courseId={sensitive['id']}, aiLogs={ai_logs}")
    except Exception as exc:
        write_report(False, f"{type(exc).__name__}: {exc}")
        raise
    else:
        write_report(True)
    finally:
        for actor in actors:
            actor.close()


if __name__ == "__main__":
    main()
