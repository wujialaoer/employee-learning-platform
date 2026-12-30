import logging
import re
import time
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.v1.auth import handle_auth_error
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.responses import error_response
from app.schemas.common import ErrorItem
from app.services.session import SESSION_COOKIE_NAME, AuthError, get_current_session

logger = logging.getLogger(__name__)
_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def _resolve_request_id(scope: Scope) -> str:
    """优先复用反向代理透传的安全 X-Request-ID，否则生成新的请求追踪 ID。"""
    for raw_name, raw_value in scope.get("headers", ()):
        if raw_name.lower() == b"x-request-id":
            candidate = str(raw_value.decode("latin-1")).strip()
            if _SAFE_REQUEST_ID_RE.fullmatch(candidate):
                return candidate
            break
    return uuid.uuid4().hex


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _resolve_request_id(scope)
        scope.setdefault("state", {})["request_id"] = request_id
        started_at = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            logger.info(
                "http_request",
                extra={
                    "requestId": request_id,
                    "method": scope.get("method", ""),
                    "path": scope.get("path", ""),
                    "statusCode": status_code,
                    "durationMs": round((time.perf_counter() - started_at) * 1000, 2),
                },
            )


def create_app(settings: Settings | None = None) -> FastAPI:
    active_settings = settings or get_settings()
    configure_logging(active_settings.log_level)

    # 交互式文档与 OpenAPI 端点只用于开发/测试；生产不对外暴露接口清单。
    expose_docs = active_settings.app_env != "production"
    application = FastAPI(
        title="企业员工学习平台 API",
        version="0.1.0",
        default_response_class=JSONResponse,
        docs_url="/docs" if expose_docs else None,
        openapi_url="/openapi.json" if expose_docs else None,
        redoc_url=None,
    )
    application.state.settings = active_settings
    application.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "X-CSRF-Token",
            "Idempotency-Key",
            "Range",
            "If-Range",
            "If-None-Match",
        ],
    )
    application.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=active_settings.trusted_hosts,
    )
    application.add_middleware(RequestIdMiddleware)
    application.include_router(api_router, prefix="/api/v1")
    application.add_exception_handler(AuthError, handle_auth_error)

    def _requires_session(dependant: Any) -> bool:
        if dependant.call is get_current_session:
            return True
        return any(_requires_session(sub) for sub in dependant.dependencies)

    def _iter_api_routes(
        routes: Any, prefix: str = ""
    ) -> Any:
        """遍历路由树；本版本 FastAPI 把 include_router 的子路由包成 _IncludedRouter。"""
        for route in routes:
            if isinstance(route, APIRoute):
                yield prefix + route.path_format, route
                continue
            included = getattr(route, "original_router", None)
            context = getattr(route, "include_context", None)
            if included is not None and context is not None:
                yield from _iter_api_routes(included.routes, prefix + (context.prefix or ""))

    def custom_openapi() -> dict[str, Any]:
        """在 OpenAPI 中声明会话 Cookie 安全方案，并只标注真正要求登录的操作。"""
        if application.openapi_schema is not None:
            return application.openapi_schema
        schema = get_openapi(
            title=application.title,
            version=application.version,
            routes=application.routes,
        )
        schemes = schema.setdefault("components", {}).setdefault("securitySchemes", {})
        schemes["SessionCookie"] = {
            "type": "apiKey",
            "in": "cookie",
            "name": SESSION_COOKIE_NAME,
            "description": "服务端会话 Cookie（HttpOnly）；登录成功后由 Set-Cookie 下发。",
        }
        for path, route in _iter_api_routes(application.routes):
            if not _requires_session(route.dependant):
                continue
            path_item = schema.get("paths", {}).get(path)
            if path_item is None:
                continue
            for method in route.methods:
                operation = path_item.get(method.lower())
                if operation is not None:
                    operation["security"] = [{"SessionCookie": []}]
        for path_item in schema.get("paths", {}).values():
            for method, operation in path_item.items():
                if method not in {"get", "post", "put", "patch", "delete"}:
                    continue
                responses = operation.get("responses")
                if isinstance(responses, dict) and "422" in responses:
                    responses.pop("422")
                    responses.setdefault(
                        "400",
                        {
                            "description": "Validation Error (VALIDATION_ERROR)",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/Envelope_NoneType_"}
                                }
                            },
                        },
                    )
        schemas = schema.get("components", {}).get("schemas", {})
        if isinstance(schemas, dict):
            schemas.setdefault(
                "Envelope_NoneType_",
                {
                    "title": "ErrorEnvelope",
                    "type": "object",
                    "properties": {
                        "code": {"type": "string", "example": "VALIDATION_ERROR"},
                        "message": {"type": "string"},
                        "data": {"type": "null"},
                        "requestId": {"type": "string"},
                        "errors": {"type": "array", "items": {"type": "object"}},
                    },
                    "required": ["code", "message", "requestId"],
                },
            )
            schemas.pop("HTTPValidationError", None)
            schemas.pop("ValidationError", None)
        application.openapi_schema = schema
        return schema

    application.openapi = custom_openapi  # type: ignore[method-assign]

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
            request: Request,
            exc: RequestValidationError,
    ) -> JSONResponse:
        errors = [
            ErrorItem(
                field=".".join(str(part) for part in error.get("loc", []) if part != "body")
                      or None,
                message=str(error.get("msg", "Invalid value")),
            )
            for error in exc.errors()
        ]
        payload = error_response(
            "VALIDATION_ERROR",
            "Request validation failed",
            str(request.state.request_id),
            errors,
        )
        return JSONResponse(
            status_code=400,
            content=payload.model_dump(mode="json"),
            headers={"Cache-Control": "no-store"},
        )

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
            request: Request,
            exc: StarletteHTTPException,
    ) -> JSONResponse:
        code_by_status = {
            401: "UNAUTHENTICATED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
        }
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed"
        payload = error_response(
            code_by_status.get(exc.status_code, "HTTP_ERROR"),
            detail,
            str(request.state.request_id),
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=payload.model_dump(mode="json"),
            headers={"Cache-Control": "no-store", **(exc.headers or {})},
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        original = getattr(exc, "orig", None)
        arguments = getattr(original, "args", ())
        error_code = arguments[0] if arguments and isinstance(arguments[0], int) else None
        logger.exception(
            "unhandled_exception",
            extra={"requestId": str(request.state.request_id), "exceptionCode": error_code},
        )
        payload = error_response(
            "INTERNAL_ERROR",
            "Internal server error",
            str(request.state.request_id),
        )
        return JSONResponse(
            status_code=500,
            content=payload.model_dump(mode="json"),
            headers={"Cache-Control": "no-store"},
        )

    return application


app = create_app()
