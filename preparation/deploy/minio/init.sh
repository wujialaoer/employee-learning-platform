#!/bin/sh
set -eu

: "${MINIO_ENDPOINT:?MINIO_ENDPOINT is required}"
: "${MINIO_ROOT_USER:?MINIO_ROOT_USER is required}"
: "${MINIO_ROOT_PASSWORD:?MINIO_ROOT_PASSWORD is required}"
: "${MINIO_APP_USER:?MINIO_APP_USER is required}"
: "${MINIO_APP_PASSWORD:?MINIO_APP_PASSWORD is required}"
: "${MINIO_BUCKET:?MINIO_BUCKET is required}"

case "$MINIO_BUCKET" in
    *[!a-z0-9.-]*|*..*|[!a-z0-9]*|*[!a-z0-9])
        echo "MINIO_BUCKET must be an S3-compatible lowercase name using letters, digits, dots and hyphens" >&2
        exit 1
        ;;
esac
if [ "${#MINIO_BUCKET}" -lt 3 ] || [ "${#MINIO_BUCKET}" -gt 63 ]; then
    echo "MINIO_BUCKET length must be between 3 and 63" >&2
    exit 1
fi
noncurrent_days=${MINIO_LIFECYCLE_NONCURRENT_DAYS:-7}
for days_value in "$noncurrent_days"; do
    case "$days_value" in
        *[!0-9]*)
            echo "MinIO lifecycle day values must be positive integers" >&2
            exit 1
            ;;
    esac
    if [ "$days_value" -lt 1 ]; then
        echo "MinIO lifecycle day values must be positive integers" >&2
        exit 1
    fi
done

alias=elp
bucket="${alias}/${MINIO_BUCKET}"
policy_name=elp-media-app
attempt=0

until mc alias set "$alias" "$MINIO_ENDPOINT" "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null 2>&1 \
    && mc ready "$alias" >/dev/null 2>&1; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 60 ]; then
        echo "MinIO did not become ready" >&2
        exit 1
    fi
    sleep 2
done

mc mb --ignore-existing "$bucket"
mc anonymous set none "$bucket"
mc version enable "$bucket"

if mc admin user info "$alias" "$MINIO_APP_USER" >/dev/null 2>&1; then
    # 复用非空宿主数据目录时，环境变量变化不会自动轮换已有账号；当前 mc
    # 没有 user update 命令，因此先删除再按本地配置重新创建。
    mc admin user remove "$alias" "$MINIO_APP_USER"
fi
mc admin user add "$alias" "$MINIO_APP_USER" "$MINIO_APP_PASSWORD"
mc admin user enable "$alias" "$MINIO_APP_USER"

policy_file=/tmp/elp-minio-policy.json
cat > "$policy_file" <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "s3:GetBucketLocation",
        "s3:ListBucket",
        "s3:ListBucketMultipartUploads"
      ],
      "Resource": "arn:aws:s3:::${MINIO_BUCKET}"
    },
    {
      "Effect": "Allow",
      "Action": [
        "s3:PutObject",
        "s3:GetObject",
        "s3:DeleteObject",
        "s3:AbortMultipartUpload",
        "s3:ListMultipartUploadParts"
      ],
      "Resource": [
        "arn:aws:s3:::${MINIO_BUCKET}/raw/*",
        "arn:aws:s3:::${MINIO_BUCKET}/derived/*",
        "arn:aws:s3:::${MINIO_BUCKET}/covers/*"
      ]
    }
  ]
}
EOF

mc admin policy detach "$alias" "$policy_name" --user "$MINIO_APP_USER" >/dev/null 2>&1 || true
mc admin policy remove "$alias" "$policy_name" >/dev/null 2>&1 || true
mc admin policy create "$alias" "$policy_name" "$policy_file"
mc admin policy attach "$alias" "$policy_name" --user "$MINIO_APP_USER"

mc alias set elp-app "$MINIO_ENDPOINT" "$MINIO_APP_USER" "$MINIO_APP_PASSWORD" >/dev/null
mc ls "elp-app/${MINIO_BUCKET}" >/dev/null

# MinIO 不支持 AbortIncompleteMultipartUpload 生命周期动作；未完成上传由
# Worker 按 24 小时保留策略清理，这里只配置受支持的非当前版本过期规则。
lifecycle_file=/tmp/elp-minio-lifecycle.json
cat > "$lifecycle_file" <<EOF
{
  "Rules": [
    {
      "ID": "expire-noncurrent-versions",
      "Status": "Enabled",
      "NoncurrentVersionExpiration": {
        "NoncurrentDays": ${noncurrent_days}
      }
    }
  ]
}
EOF
mc ilm rule import "$bucket" < "$lifecycle_file"

rm -f "$policy_file" "$lifecycle_file"
echo "MinIO bucket, application user, policy and lifecycle are ready"
