"""Neon S3-compatible Object Storage client for recordings and invoice artifacts."""

import os
import re
from uuid import uuid4

try:
    import boto3
    from botocore.config import Config
except ImportError:
    boto3 = None
    Config = None


class NeonStorageService:
    """Path-style SigV4 S3 client backed by Neon Object Storage."""

    def __init__(self) -> None:
        self.bucket = os.getenv("NEON_STORAGE_BUCKET", "assets")
        self.endpoint = os.getenv("AWS_ENDPOINT_URL_S3", "")
        self.access_key = os.getenv("AWS_ACCESS_KEY_ID", "")
        self.secret_key = os.getenv("AWS_SECRET_ACCESS_KEY", "")
        self.region = os.getenv("AWS_REGION", "ap-southeast-1")

    def is_configured(self) -> bool:
        return bool(boto3 and self.endpoint and self.access_key and self.secret_key)

    def _client(self):
        if not self.is_configured():
            raise RuntimeError("Neon Object Storage credentials are not configured")
        return boto3.client(
            "s3",
            endpoint_url=self.endpoint,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region,
            config=Config(s3={"addressing_style": "path"}, signature_version="s3v4"),
        )

    @staticmethod
    def build_key(org_id: str, folder: str, filename: str) -> str:
        safe_org = re.sub(r"[^a-zA-Z0-9_-]", "", org_id)
        safe_folder = re.sub(r"[^a-zA-Z0-9_-]", "", folder) or "recordings"
        safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.basename(filename)).lstrip(".") or "artifact.bin"
        return f"orgs/{safe_org}/{safe_folder}/{uuid4()}-{safe_name[:100]}"

    def upload_bytes(self, object_key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        client = self._client()
        client.put_object(Bucket=self.bucket, Key=object_key, Body=data, ContentType=content_type)
        return object_key

    def presign_get(self, object_key: str, expires_in: int = 3600) -> str:
        client = self._client()
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": object_key},
            ExpiresIn=expires_in,
        )


neon_storage_service = NeonStorageService()
