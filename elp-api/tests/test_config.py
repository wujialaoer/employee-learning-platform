import pytest
from pydantic import ValidationError

from app.core.config import (
    _DEVELOPMENT_DB_PASSWORD,
    _DEVELOPMENT_MINIO_SECRET,
    Settings,
    get_settings,
)


def test_learning_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MINIO_ACCESS_KEY", raising=False)
    monkeypatch.delenv("MINIO_SECRET_KEY", raising=False)
    settings = Settings()

    assert settings.learning_session_ttl_seconds == 1800
    assert settings.learning_completion_threshold_ratio == 0.90
    assert settings.minio_access_key == "elp-app"
    assert settings.minio_secret_key == _DEVELOPMENT_MINIO_SECRET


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
        Settings(learning_completion_threshold_ratio=ratio)


def test_wildcard_proxy_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(trust_proxy_headers=True, forwarded_allow_ips="*")


def test_multiple_api_workers_are_rejected_until_state_is_shared() -> None:
    with pytest.raises(ValidationError):
        Settings(api_workers=2)


def _production(**overrides: object) -> Settings:
    """其余生产项全部合规，只让被测的一项不合规，避免用例因别的原因“碰巧”被拒。"""
    values: dict[str, object] = {
        "app_env": "production",
        "database_url": "mariadb+pymysql://elp_app:prod-db-secret-2026@mariadb:3306/elp?charset=utf8mb4",
        "session_cookie_secure": True,
        "minio_public_endpoint": "https://media.example.test",
        "cors_allowed_origins": ["https://learn.example.test"],
        "auth_secret": "auth-domain-secret",
        "minio_secret_key": "deployment-secret",
        "trusted_hosts": ["learn.example.test", "127.0.0.1"],
    }
    values.update(overrides)
    settings = Settings(**values)  # type: ignore[arg-type]
    return settings


def test_production_requires_secure_cookie_and_https_endpoints() -> None:
    with pytest.raises(ValidationError):
        _production(session_cookie_secure=False)
    with pytest.raises(ValidationError):
        _production(minio_public_endpoint="http://media.example.test")

    settings = _production()
    assert settings.session_cookie_secure is True


def test_production_requires_an_independent_auth_secret() -> None:
    """回退到对象存储密钥只服务开发与测试；生产必须显式配置认证域密钥。"""
    with pytest.raises(ValidationError):
        _production(auth_secret="")

    development = Settings(auth_secret="", minio_secret_key="storage-secret")
    assert development.auth_signing_secret == "storage-secret"

    explicit = _production()
    assert explicit.auth_signing_secret == "auth-domain-secret"


def test_production_rejects_builtin_development_credentials() -> None:
    """生产环境严禁沿用开发/演示内置默认数据库密码或对象存储密钥。"""
    with pytest.raises(ValidationError):
        _production(
            database_url=(
                f"mariadb+pymysql://elp_app:{_DEVELOPMENT_DB_PASSWORD}@mariadb:3306/elp?charset=utf8mb4"
            )
        )
    with pytest.raises(ValidationError):
        _production(minio_secret_key=_DEVELOPMENT_MINIO_SECRET)


def test_production_requires_real_trusted_hosts_and_debug_off() -> None:
    """只信任开发默认值会让真实域名请求全部被拒；回环地址因容器内健康探针仍可保留。"""
    with pytest.raises(ValidationError):
        _production(trusted_hosts=["localhost", "127.0.0.1"])
    with pytest.raises(ValidationError):
        _production(trusted_hosts=["127.0.0.1"])
    with pytest.raises(ValidationError):
        _production(debug=True)

    assert _production().trusted_hosts == ["learn.example.test", "127.0.0.1"]
    development = Settings(trusted_hosts=["localhost", "127.0.0.1"])
    assert development.trusted_hosts == ["localhost", "127.0.0.1"]


def test_samesite_none_requires_secure_cookie() -> None:
    """浏览器会丢弃未标记 Secure 的 SameSite=None Cookie，配置层直接拒绝。"""
    with pytest.raises(ValidationError):
        Settings(
            session_cookie_samesite="none",
            session_cookie_secure=False,
        )

    assert (
        Settings(
            session_cookie_samesite="none",
            session_cookie_secure=True,
        ).session_cookie_samesite
        == "none"
    )
