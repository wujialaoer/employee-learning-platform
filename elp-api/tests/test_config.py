import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings


def test_learning_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.learning_session_ttl_seconds == 1800
    assert settings.learning_completion_threshold_ratio == 0.90
    # 未显式配置时按服务方预设解析，默认服务方为 glm。
    assert settings.ai_model == ""
    assert settings.ai_endpoint.provider == "glm"
    assert settings.ai_endpoint.model == "glm-5.3-flash"


def test_ai_model_can_be_overridden_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AI_MODEL", "custom-glm")
    assert Settings(_env_file=None).ai_model == "custom-glm"


def test_deepseek_provider_preset() -> None:
    settings = Settings(_env_file=None, ai_provider="deepseek")

    assert settings.ai_endpoint.provider == "deepseek"
    assert settings.ai_endpoint.base_url == "https://api.deepseek.com"
    assert settings.ai_endpoint.model == "deepseek-flash"


def test_ai_qa_endpoint_follows_provider_by_default() -> None:
    settings = Settings(_env_file=None, ai_provider="deepseek", ai_api_key="assist-key")

    assert settings.ai_qa_endpoint == settings.ai_endpoint


def test_ai_qa_key_overrides_assistance_key_on_same_provider() -> None:
    """只轮换问答密钥时不能继续用生成密钥。"""
    settings = Settings(
        _env_file=None,
        ai_provider="glm",
        ai_api_key="assist-key",
        ai_qa_api_key="qa-key",
    )

    assert settings.ai_qa_endpoint.provider == "glm"
    assert settings.ai_qa_endpoint.model == "glm-5.3-flash"
    assert settings.ai_qa_endpoint.api_key == "qa-key"
    assert settings.ai_endpoint.api_key == "assist-key"


def test_ai_qa_endpoint_can_use_separate_provider_and_key() -> None:
    settings = Settings(
        _env_file=None,
        ai_enabled=True,
        ai_provider="glm",
        ai_qa_provider="deepseek",
        ai_qa_api_key="qa-key",
    )

    assert settings.ai_qa_endpoint.provider == "deepseek"
    assert settings.ai_qa_endpoint.model == "deepseek-flash"
    assert settings.ai_qa_endpoint.api_key == "qa-key"


def test_separate_ai_qa_provider_requires_its_own_key() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ai_enabled=True, ai_provider="glm", ai_qa_provider="deepseek")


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


def _production(**overrides: object) -> Settings:
    """其余生产项全部合规，只让被测的一项不合规，避免用例因别的原因“碰巧”被拒。"""
    values: dict[str, object] = {
        "app_env": "production",
        "session_cookie_secure": True,
        "minio_public_endpoint": "https://media.example.test",
        "cors_allowed_origins": ["https://learn.example.test"],
        "auth_secret": "auth-domain-secret",
        "minio_secret_key": "deployment-secret",
        "trusted_hosts": ["learn.example.test", "127.0.0.1"],
    }
    values.update(overrides)
    settings = Settings(_env_file=None, **values)  # type: ignore[arg-type]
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

    development = Settings(_env_file=None, auth_secret="", minio_secret_key="storage-secret")
    assert development.auth_signing_secret == "storage-secret"

    explicit = _production()
    assert explicit.auth_signing_secret == "auth-domain-secret"


def test_production_requires_real_trusted_hosts_and_debug_off() -> None:
    """只信任开发默认值会让真实域名请求全部被拒；回环地址因容器内健康探针仍可保留。"""
    with pytest.raises(ValidationError):
        _production(trusted_hosts=["localhost", "127.0.0.1"])
    with pytest.raises(ValidationError):
        _production(trusted_hosts=["127.0.0.1"])
    with pytest.raises(ValidationError):
        _production(debug=True)

    assert _production().trusted_hosts == ["learn.example.test", "127.0.0.1"]
    development = Settings(_env_file=None, trusted_hosts=["localhost", "127.0.0.1"])
    assert development.trusted_hosts == ["localhost", "127.0.0.1"]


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
