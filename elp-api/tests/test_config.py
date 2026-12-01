import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings


def test_learning_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.learning_session_ttl_seconds == 1800
    assert settings.learning_completion_threshold_ratio == 0.90
    assert settings.ai_model == "glm-5.3-flash"


def test_ai_model_can_be_overridden_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AI_MODEL", "custom-glm")
    assert Settings(_env_file=None).ai_model == "custom-glm"


def test_comma_separated_security_lists(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRUSTED_HOSTS", "example.test,api.example.test")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://example.test,https://admin.example.test")
    get_settings.cache_clear()

    settings = get_settings()

    assert settings.trusted_hosts == ["example.test", "api.example.test"]
    assert settings.cors_allowed_origins == ["https://example.test", "https://admin.example.test"]
    get_settings.cache_clear()


@pytest.mark.parametrize("ratio", [0, -0.1, 1.1])
def test_invalid_completion_threshold_is_rejected(ratio: float) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, learning_completion_threshold_ratio=ratio)


def test_wildcard_proxy_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, trust_proxy_headers=True, forwarded_allow_ips="*")


def test_multiple_api_workers_are_rejected_until_state_is_shared() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_workers=2)


def test_production_requires_secure_cookie_and_https_endpoints() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="production",
            session_cookie_secure=False,
            minio_public_endpoint="https://media.example.test",
            cors_allowed_origins=["https://learn.example.test"],
        )
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="production",
            session_cookie_secure=True,
            minio_public_endpoint="http://media.example.test",
            cors_allowed_origins=["https://learn.example.test"],
        )

    settings = Settings(
        _env_file=None,
        app_env="production",
        session_cookie_secure=True,
        minio_public_endpoint="https://media.example.test",
        cors_allowed_origins=["https://learn.example.test"],
        minio_secret_key="deployment-secret",
    )
    assert settings.session_cookie_secure is True


def test_production_requires_signing_secret() -> None:
    """生产缺少部署密钥时，会话 CSRF 与幂等指纹会退化为进程随机或公开键。"""
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="production",
            session_cookie_secure=True,
            minio_public_endpoint="https://media.example.test",
            cors_allowed_origins=["https://learn.example.test"],
            auth_secret="",
            minio_secret_key="",
        )

    fallback = Settings(
        _env_file=None,
        app_env="production",
        session_cookie_secure=True,
        minio_public_endpoint="https://media.example.test",
        cors_allowed_origins=["https://learn.example.test"],
        minio_secret_key="deployment-secret",
    )
    assert fallback.auth_signing_secret == "deployment-secret"

    explicit = Settings(
        _env_file=None,
        app_env="production",
        session_cookie_secure=True,
        minio_public_endpoint="https://media.example.test",
        cors_allowed_origins=["https://learn.example.test"],
        auth_secret="auth-domain-secret",
        minio_secret_key="deployment-secret",
    )
    assert explicit.auth_signing_secret == "auth-domain-secret"


def test_samesite_none_requires_secure_cookie() -> None:
    """浏览器会丢弃未标记 Secure 的 SameSite=None Cookie，配置层直接拒绝。"""
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            session_cookie_samesite="none",
            session_cookie_secure=False,
        )

    assert Settings(
        _env_file=None,
        session_cookie_samesite="none",
        session_cookie_secure=True,
    ).session_cookie_samesite == "none"
