"""OpenAPI 会话 Cookie 安全方案声明（接口清单仅在开发/测试环境暴露）。"""

from typing import Any

from fastapi.routing import APIRoute

from app.services.session import get_current_session


def _requires_session(dependant: Any) -> bool:
    if dependant.call is get_current_session:
        return True
    return any(_requires_session(sub) for sub in dependant.dependencies)


def _iter_api_routes(routes: Any, prefix: str = "") -> Any:
    for route in routes:
        if isinstance(route, APIRoute):
            yield prefix + route.path_format, route
            continue
        included = getattr(route, "original_router", None)
        context = getattr(route, "include_context", None)
        if included is not None and context is not None:
            yield from _iter_api_routes(included.routes, prefix + (context.prefix or ""))


def test_session_cookie_security_scheme_declared(client) -> None:
    schema = client.get("/openapi.json").json()
    scheme = schema["components"]["securitySchemes"]["SessionCookie"]
    assert scheme["type"] == "apiKey"
    assert scheme["in"] == "cookie"
    assert scheme["name"] == "elp_session"


def test_protected_operations_require_session_cookie(client) -> None:
    schema = client.get("/openapi.json").json()
    assert schema["paths"]["/api/v1/courses"]["get"]["security"] == [{"SessionCookie": []}]


def test_public_operations_have_no_security(client) -> None:
    schema = client.get("/openapi.json").json()
    assert "security" not in schema["paths"]["/api/v1/auth/csrf"]["get"]
    assert "security" not in schema["paths"]["/api/v1/health"]["get"]


def test_every_session_dependent_operation_declares_security(client) -> None:
    """防止新增受保护操作时漏标安全方案。"""
    schema = client.get("/openapi.json").json()
    missing: list[str] = []
    checked = 0
    for path, route in _iter_api_routes(client.app.routes):
        if not _requires_session(route.dependant):
            continue
        for method in route.methods:
            operation = schema["paths"].get(path, {}).get(method.lower())
            if operation is None:
                continue  # include_in_schema=False 的操作不出现在接口清单中
            checked += 1
            if operation.get("security") != [{"SessionCookie": []}]:
                missing.append(f"{method} {path}")
    assert checked > 0
    assert not missing, missing


def test_openapi_matches_1222_53_core_operations(client) -> None:
    """1222 收缩红线：OpenAPI 必须精确暴露 53 个核心操作，零范围外路径。"""
    schema = client.get("/openapi.json").json()
    ops = [
        (method.upper(), path)
        for path, item in sorted(schema["paths"].items())
        for method in sorted(item.keys())
        if method in {"get", "post", "put", "patch", "delete"}
    ]
    assert len(ops) == 53, f"expected 53 core operations, got {len(ops)}: {ops}"
    forbidden_markers = (
        "/learning-assist",
        "/ai-questions",
        "/quiz",
        "/quizzes",
        "/admin/users",
        "/roles",
        "/trends",
        "/learners",
    )
    for method, path in ops:
        for marker in forbidden_markers:
            assert marker not in path, f"forbidden scope-out route present: {method} {path}"
    assert ("PATCH", "/api/v1/users/me") not in ops
    # AUD-P2-05：POST /management/courses 声明 201，且所有操作不残留 FastAPI 默认 422 校验错误。
    create_responses = schema["paths"]["/api/v1/management/courses"]["post"]["responses"]
    assert "201" in create_responses
    for method, path in ops:
        responses = schema["paths"][path][method.lower()].get("responses", {})
        assert "422" not in responses, f"stale FastAPI 422 schema on {method} {path}"
