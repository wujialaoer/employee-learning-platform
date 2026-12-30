"""S3 兼容对象存储（Silo）客户端缓存工厂，统一复用底层连接池。"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config

from app.core.config import Settings


@lru_cache(maxsize=8)
def _cached_s3_client(
    endpoint_url: str,
    access_key: str,
    secret_key: str,
    region_name: str,
) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region_name,
        config=Config(signature_version="s3v4", max_pool_connections=32),
    )


def get_s3_client(settings: Settings, *, public: bool = False) -> Any:
    endpoint = settings.minio_public_endpoint if public else settings.minio_internal_endpoint
    return _cached_s3_client(
        endpoint,
        settings.minio_access_key,
        settings.minio_secret_key,
        settings.minio_region,
    )


def clear_s3_client_cache() -> None:
    _cached_s3_client.cache_clear()
