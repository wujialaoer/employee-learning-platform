from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Compose 在开发期写入 TRUSTED_HOSTS 的默认值；生产若只信任这组值，等于没有配置真实域名。
_DEVELOPMENT_TRUSTED_HOSTS = frozenset({"localhost", "127.0.0.1"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "test", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    tz: str = "Asia/Shanghai"

    # 宿主侧默认连 IPv4 回环：compose 只发布 127.0.0.1:3306，macOS 上 localhost 会先解析到
    # ::1 导致 Connection refused；容器内一律用 DATABASE_URL 覆盖为 mariadb 主机名。
    # 该默认值指向开发库，接口测试必须显式设置 DATABASE_URL 到独立测试库。
    database_url: str = "mariadb+pymysql://elp_app@127.0.0.1:3306/elp?charset=utf8mb4"
    database_pool_size: int = Field(default=10, ge=1)
    database_max_overflow: int = Field(default=20, ge=0)

    session_cookie_secure: bool = False
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    session_ttl_seconds: int = Field(default=7200, ge=1)
    learning_session_ttl_seconds: int = Field(default=1800, ge=1)
    learning_completion_threshold_ratio: float = Field(default=0.90, gt=0, le=1)

    trusted_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1"]
    )
    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:8080"]
    )
    trust_proxy_headers: bool = False
    forwarded_allow_ips: str = ""

    minio_internal_endpoint: str = "http://minio:9000"
    minio_public_endpoint: str = "http://localhost:9000"
    minio_bucket: str = "elp-media"
    minio_access_key: str = ""
    minio_secret_key: str = ""
    minio_region: str = "us-east-1"
    # 认证/CSRF/封面签名独立密钥；未配置时回退 MINIO_SECRET_KEY（D-029 兼容路径）。
    auth_secret: str = ""
    max_video_size_bytes: int = Field(default=2147483648, ge=1)
    max_user_storage_bytes: int = Field(default=10737418240, ge=1)
    presigned_upload_expires_seconds: int = Field(default=900, ge=1)

    healthcheck_path: str = "/api/v1/health"
    dependency_wait_timeout_seconds: int = Field(default=180, ge=1)
    api_workers: int = Field(default=1, ge=1)
    uvicorn_log_level: str = "info"

    worker_poll_interval_seconds: int = Field(default=5, ge=1)
    worker_uploading_retention_hours: int = Field(default=24, ge=1)
    worker_max_retries: int = Field(default=3, ge=1)
    worker_temp_dir: str = "/tmp/elp-worker"
    media_job_lease_seconds: int = Field(default=300, ge=1)

    ai_enabled: bool = False
    ai_base_url: str = ""
    ai_api_key: str = ""
    ai_model: str = "glm-5.3-flash"
    ai_timeout_seconds: int = Field(default=60, ge=1)
    asr_enabled: bool = False
    asr_provider: Literal["remote", "local"] = "remote"
    asr_base_url: str = ""
    asr_api_key: str = ""
    asr_model: str = ""
    asr_timeout_seconds: int = Field(default=300, ge=1)
    asr_local_model: str = "mlx-community/whisper-large-v3-turbo"
    asr_local_model_dir: str = ""
    asr_language: str | None = "zh"

    @field_validator("trusted_hosts", "cors_allowed_origins", mode="before")
    @classmethod
    def split_comma_separated(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @property
    def auth_signing_secret(self) -> str:
        """认证域签名密钥。生产必须显式配置 AUTH_SECRET，回退仅限开发与测试。"""
        return self.auth_secret or self.minio_secret_key

    @field_validator("asr_language", mode="before")
    @classmethod
    def normalize_asr_language(cls, value: object) -> object:
        if isinstance(value, str):
            normalized = value.strip()
            return None if not normalized or normalized.casefold() == "auto" else normalized
        return value

    @field_validator("asr_local_model_dir", mode="before")
    @classmethod
    def normalize_asr_model_dir(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("asr_local_model")
    @classmethod
    def validate_local_model(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("ASR_LOCAL_MODEL must not be blank")
        return normalized

    @model_validator(mode="after")
    def validate_security_boundaries(self) -> Self:
        if "*" in self.trusted_hosts:
            raise ValueError("TRUSTED_HOSTS must not contain *")
        if "*" in self.cors_allowed_origins:
            raise ValueError("CORS_ALLOWED_ORIGINS must not contain *")
        if self.api_workers != 1:
            raise ValueError(
                "API_WORKERS must be 1 until rate limits and CSRF replay state are shared"
            )
        if self.session_cookie_samesite == "none" and not self.session_cookie_secure:
            raise ValueError("SESSION_COOKIE_SAMESITE=none requires SESSION_COOKIE_SECURE=true")
        if self.app_env == "production":
            if self.debug:
                raise ValueError("DEBUG must be false in production")
            if not self.session_cookie_secure:
                raise ValueError("SESSION_COOKIE_SECURE must be true in production")
            # 回退到 MINIO_SECRET_KEY 只服务本地与测试：生产若沿用，会话、CSRF 与封面签名密钥
            # 就与对象存储凭据同源，轮换存储密码还会让全部会话失效。
            if not self.auth_secret:
                raise ValueError(
                    "AUTH_SECRET must be set in production; the MINIO_SECRET_KEY fallback is "
                    "development-only"
                )
            # 容器内健康探针以 Host=127.0.0.1 访问，回环地址必须保留在信任列表里；但只信任
            # 开发默认值意味着真实域名的请求会被 TrustedHostMiddleware 全部拒绝。
            trusted = {host.strip().casefold() for host in self.trusted_hosts if host.strip()}
            if trusted <= _DEVELOPMENT_TRUSTED_HOSTS:
                raise ValueError(
                    "TRUSTED_HOSTS must include the real production hostnames; "
                    "localhost,127.0.0.1 is the development default"
                )
            public_endpoints = [self.minio_public_endpoint, *self.cors_allowed_origins]
            if any(not endpoint.startswith("https://") for endpoint in public_endpoints):
                raise ValueError("Production public endpoints must use HTTPS")
            if self.ai_enabled and self.ai_base_url and not self.ai_base_url.startswith("https://"):
                raise ValueError("AI_BASE_URL must use HTTPS in production")
            if (
                self.asr_enabled
                and self.asr_provider == "remote"
                and self.asr_base_url
                and not self.asr_base_url.startswith("https://")
            ):
                raise ValueError("ASR_BASE_URL must use HTTPS in production")
        if self.trust_proxy_headers and (
            not self.forwarded_allow_ips.strip() or self.forwarded_allow_ips.strip() == "*"
        ):
            raise ValueError(
                "FORWARDED_ALLOW_IPS must be an explicit CIDR when proxy headers are enabled"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
