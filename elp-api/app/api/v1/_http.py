"""API v1 路由层共享 HTTP 响应与请求追踪辅助函数。"""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response

NO_STORE: dict[str, str] = {"Cache-Control": "no-store"}
PRIVATE_NO_CACHE: dict[str, str] = {"Cache-Control": "private, no-cache"}


def request_id_of(request: Request) -> str:
    """获取当前请求的追踪 ID；缺失时兜底生成安全随机令牌。"""
    return str(getattr(request.state, "request_id", "") or security.random_token())


def success_json[T](
    data: T,
    request_id: str,
    status_code: int = 200,
    *,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """统一构造标准成功信封 JSONResponse，默认附加 ``Cache-Control: no-store``。"""
    response_headers = dict(NO_STORE) if headers is None else dict(headers)
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        status_code=status_code,
        headers=response_headers,
    )
