from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.storage import get_s3_client
from app.db.session import engine


def check_database() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return False
    return True


def check_object_storage() -> bool:
    settings = get_settings()
    if not settings.minio_access_key or not settings.minio_secret_key:
        return False
    try:
        client = get_s3_client(settings, public=False)
        client.head_bucket(Bucket=settings.minio_bucket)
    except (BotoCoreError, ClientError, ValueError):
        return False
    return True
