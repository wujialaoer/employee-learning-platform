"""后端应用全局配置（单一权威配置入口）。

配置优先级（高 → 低）：
1. 进程环境变量（容器运行时由 `podman-compose.yml` 或宿主机环境注入）；
2. 本文件 `Settings` 中声明的开发/演示默认值（无需本地 `.env` 文件即可直接启动）。

安全约定（AGENTS.md §6）：
- 本文件中的开发/演示默认口令仅用于本地开发与答辩演示容器开箱运行；
- 当 `APP_ENV=production` 时，启动校验会强制拒绝默认口令、`DEBUG=true`、未独立配置的
  `AUTH_SECRET`、纯开发默认 `TRUSTED_HOSTS` 以及非 HTTPS 公开地址。
"""

from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# 开发/演示默认可信主机列表；生产若只信任这组值，等于未配置真实域名。
_DEVELOPMENT_TRUSTED_HOSTS = frozenset({"localhost", "127.0.0.1"})

# 仅限开发/演示容器开箱使用的公开默认凭据（与 podman-compose.yml 保持一致，生产严禁沿用）。
_DEVELOPMENT_DB_PASSWORD = "elp_dev_db_2026"
_DEVELOPMENT_MINIO_SECRET = "elp_dev_silo_app_2026"


class Settings(BaseSettings):
    # 统一由环境变量 + 代码默认值驱动，不再读取根目录 `.env` 文件。
    model_config = SettingsConfigDict(
        extra="ignore",
        case_sensitive=False,
    )

    # ------------------------------------------------------------------
    # 1. 运行环境与日志
    # ------------------------------------------------------------------
    app_env: Literal["development", "test", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    # 容器日志展示时区；数据库持久化时间一律为 UTC（MariaDB --default-time-zone=+00:00），
    # 统计口径与日期边界按 Asia/Shanghai 在应用层聚合。
    tz: str = "Asia/Shanghai"

    # ------------------------------------------------------------------
    # 2. 数据库连接（MariaDB 13.0.2 + PyMySQL）
    # ------------------------------------------------------------------
    # 宿主侧默认连 127.0.0.1:3306（避免 macOS 上 localhost 优先解析 ::1）；
    # 容器内由 podman-compose.yml 覆盖为 mariadb:3306；
    # 后端自动化测试固定通过 DATABASE_URL 指向独立隔离库（127.0.0.1:13306），不连开发库。
    database_url: str = (
        f"mariadb+pymysql://elp_app:{_DEVELOPMENT_DB_PASSWORD}@127.0.0.1:3306/elp?charset=utf8mb4"
    )
    database_pool_size: int = Field(default=10, ge=1)
    database_max_overflow: int = Field(default=20, ge=0)

    # ------------------------------------------------------------------
    # 3. 服务端 Session 与学习进度规则
    # ------------------------------------------------------------------
    # CSRF 校验不可关闭（AGENTS.md §4.1），故不提供关闭开关。
    session_cookie_secure: bool = False
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    session_ttl_seconds: int = Field(default=7200, ge=1)
    # 学习会话滑动空闲超时（秒）：服务端按 last_activity_at + 该值续期。
    learning_session_ttl_seconds: int = Field(default=1800, ge=1)
    # 视频完成阈值：min(validWatchedSec, durationSec) / durationSec >= ratio，默认 0.90。
    learning_completion_threshold_ratio: float = Field(default=0.90, gt=0, le=1)

    # ------------------------------------------------------------------
    # 4. 主机白名单、CORS 与反向代理信任边界
    # ------------------------------------------------------------------
    trusted_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1"]
    )
    # 浏览器直传 Silo 跨端口，必须显式列出允许的前端来源，禁止使用 *。
    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:8080"]
    )
    trust_proxy_headers: bool = False
    # 启用反向代理头信任时必须填写明确的 CIDR，禁止使用 *。
    forwarded_allow_ips: str = ""

    # ------------------------------------------------------------------
    # 5. 对象存储（Silo / S3 兼容，环境变量沿用 MINIO_*）与上传配额
    # ------------------------------------------------------------------
    # 容器内 API/Worker 访问对象存储的内部地址。
    minio_internal_endpoint: str = "http://minio:9000"
    # 签发浏览器 presigned POST 上传表单使用的公网/宿主机可达地址，绝不能为容器内部地址。
    minio_public_endpoint: str = "http://localhost:9000"
    minio_bucket: str = "elp-media"
    minio_access_key: str = "elp-app"
    minio_secret_key: str = _DEVELOPMENT_MINIO_SECRET
    minio_region: str = "us-east-1"
    # 认证/CSRF/封面签名独立密钥（生产必须显式设置 32 字节以上随机串；
    # 开发与测试环境未配置时回退 minio_secret_key）。
    auth_secret: str = ""
    # 单视频最大 2 GiB；单讲师存储总配额 10 GiB；预签名上传策略有效期 15 分钟。
    max_video_size_bytes: int = Field(default=2147483648, ge=1)
    max_user_storage_bytes: int = Field(default=10737418240, ge=1)
    presigned_upload_expires_seconds: int = Field(default=900, ge=1)

    # ------------------------------------------------------------------
    # 6. 健康检查与 Uvicorn 服务参数
    # ------------------------------------------------------------------
    healthcheck_path: str = "/api/v1/health"
    dependency_wait_timeout_seconds: int = Field(default=180, ge=1)
    # 在速率限制与 CSRF 重放态未外置共享前，强制保持单进程 worker=1。
    api_workers: int = Field(default=1, ge=1)
    uvicorn_log_level: str = "info"

    # ------------------------------------------------------------------
    # 7. 异步媒体 Worker（仅 VIDEO_METADATA 与 COVER_EXTRACT）
    # ------------------------------------------------------------------
    worker_poll_interval_seconds: int = Field(default=5, ge=1)
    # 超过 24 小时仍处于 UPLOADING 的孤儿上传记录与原始对象由 Worker 自动清理。
    worker_uploading_retention_hours: int = Field(default=24, ge=1)
    worker_max_retries: int = Field(default=3, ge=1)
    worker_temp_dir: str = "/tmp/elp-worker"
    media_job_lease_seconds: int = Field(default=300, ge=1)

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
            # 生产禁止沿用内置开发默认密码，强制通过环境变量注入真实凭据。
            if _DEVELOPMENT_DB_PASSWORD in self.database_url:
                raise ValueError(
                    "DATABASE_URL must not use the built-in development password in production"
                )
            if self.minio_secret_key == _DEVELOPMENT_MINIO_SECRET:
                raise ValueError(
                    "MINIO_SECRET_KEY must not use the built-in development secret in production"
                )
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
