from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Header, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.config import Settings
from app.core.responses import error_response, success_response
from app.schemas.auth import (
    ChangePasswordRequest,
    CsrfData,
    LoginData,
    LoginRequest,
    LogoutData,
    PasswordChangeData,
)
from app.schemas.common import Envelope, ErrorItem
from app.services.auth import AuthService
from app.services.session import (
    PRE_CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    AuthError,
    CurrentSession,
    DatabaseDependency,
    IssuedSession,
    SettingsDependency,
    get_current_session,
)

router = APIRouter(tags=["auth"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _success_json[T](
    data: T,
    request_id: str,
    *,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    response_headers = {"Cache-Control": "no-store"}
    if headers:
        response_headers.update(headers)
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers=response_headers,
    )


async def handle_auth_error(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, AuthError):
        raise exc
    payload = error_response(
        exc.code,
        exc.message,
        _request_id(request),
        [ErrorItem(field=field, message=message) for field, message in exc.errors],
        exc.data,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content=payload.model_dump(mode="json"),
        headers={"Cache-Control": "no-store", **exc.headers},
    )


def _client_ip(request: Request, settings: Settings) -> str:
    # 代理头只有在显式声明可信代理时才采信：否则直连 API 的客户端可每请求伪造
    # X-Real-IP/X-Forwarded-For，让登录的 IP 维度限流形同虚设并便于跨账号喷洒。
    if settings.trust_proxy_headers:
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip.strip()[:128]
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            return forwarded_for.split(",", 1)[0].strip()[:128]
    return request.client.host if request.client else "unknown"


def _set_session_cookie(response: JSONResponse, issued: IssuedSession, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE_NAME,
        issued.token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        path="/",
        max_age=settings.session_ttl_seconds,
        expires=security.as_api_datetime(issued.record.expires_at),
    )


def _clear_session_cookie(response: JSONResponse, settings: Settings) -> None:
    response.delete_cookie(
        SESSION_COOKIE_NAME,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        path="/",
    )


def _clear_pre_csrf_cookie(response: JSONResponse, settings: Settings) -> None:
    response.delete_cookie(
        PRE_CSRF_COOKIE_NAME,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        path="/",
    )


@router.get("/auth/csrf", response_model=Envelope[CsrfData])
def read_pre_csrf(
    request: Request,
    settings: SettingsDependency,
) -> JSONResponse:
    token, expires_at = security.issue_pre_csrf(security.auth_key(settings.auth_signing_secret))
    response = _success_json(
        CsrfData(csrfToken=token, expiresAt=security.as_api_datetime(expires_at)),
        _request_id(request),
    )
    response.set_cookie(
        PRE_CSRF_COOKIE_NAME,
        token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        path="/",
        max_age=security.PRE_CSRF_TTL_SECONDS,
        expires=security.as_api_datetime(expires_at),
    )
    return response


@router.post("/auth/login", response_model=Envelope[LoginData])
def login(
    request: Request,
    payload: LoginRequest,
    db: DatabaseDependency,
    settings: SettingsDependency,
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    pre_csrf_cookie: Annotated[str | None, Cookie(alias=PRE_CSRF_COOKIE_NAME)] = None,
) -> JSONResponse:
    service = AuthService(db, settings)
    issued = service.login(
        payload,
        client_ip=_client_ip(request, settings),
        header_token=x_csrf_token,
        cookie_token=pre_csrf_cookie,
    )
    response = _success_json(service.login_data(issued), _request_id(request))
    _set_session_cookie(response, issued, settings)
    _clear_pre_csrf_cookie(response, settings)
    return response


@router.post("/auth/logout", response_model=Envelope[LogoutData])
def logout(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    settings: SettingsDependency,
) -> JSONResponse:
    AuthService(db, settings).logout(current)
    response = _success_json(LogoutData(), _request_id(request))
    _clear_session_cookie(response, settings)
    return response


@router.post("/users/me/password", response_model=Envelope[PasswordChangeData])
def change_password(
    request: Request,
    payload: ChangePasswordRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    settings: SettingsDependency,
) -> JSONResponse:
    issued = AuthService(db, settings).change_password(
        current,
        payload,
        client_ip=_client_ip(request, settings),
    )
    response = _success_json(
        PasswordChangeData(
            csrfToken=issued.csrf_token,
            sessionExpiresAt=security.as_api_datetime(issued.record.expires_at),
            mustChangePassword=False,
        ),
        _request_id(request),
    )
    _set_session_cookie(response, issued, settings)
    _clear_pre_csrf_cookie(response, settings)
    return response
