import os
import logging
import boto3
from botocore.config import Config
from ..config import settings

logger = logging.getLogger(__name__)


class StorageService:
    def __init__(self):
        self.endpoint = settings.STORAGE_ENDPOINT
        self.access_key = settings.STORAGE_ACCESS_KEY
        self.secret_key = settings.STORAGE_SECRET_KEY
        self.bucket = settings.STORAGE_BUCKET
        self.region = settings.STORAGE_REGION

        self.s3 = boto3.client(
            "s3",
            endpoint_url=self.endpoint,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region,
            config=Config(
                s3={"addressing_style": "path"},
                signature_version="s3v4",
            ),
        )

        self._ensure_bucket_exists()
        logger.info(f"S3 client initialized: endpoint={self.endpoint} bucket={self.bucket}")

    def _ensure_bucket_exists(self):
        try:
            self.s3.head_bucket(Bucket=self.bucket)
        except Exception:
            try:
                self.s3.create_bucket(Bucket=self.bucket)
                logger.info(f"Created bucket: {self.bucket}")
            except Exception as e:
                logger.warning(f"Could not create bucket {self.bucket}: {e}")

    def upload_file(self, local_path: str, remote_key: str) -> str:
        logger.info(f"Uploading {local_path} to s3://{self.bucket}/{remote_key}")

        content_type = self._guess_content_type(remote_key)

        self.s3.upload_file(
            Filename=local_path,
            Bucket=self.bucket,
            Key=remote_key,
            ExtraArgs={"ContentType": content_type} if content_type else {},
        )

        url = f"{self.endpoint}/{self.bucket}/{remote_key}"
        logger.info(f"Uploaded: {url}")
        return url

    def download_file(self, remote_key: str, local_path: str) -> str:
        logger.info(f"Downloading s3://{self.bucket}/{remote_key} to {local_path}")
        os.makedirs(os.path.dirname(local_path), exist_ok=True)

        self.s3.download_file(
            Bucket=self.bucket,
            Key=remote_key,
            Filename=local_path,
        )

        logger.info(f"Downloaded: {local_path}")
        return local_path

    def delete_file(self, remote_key: str) -> bool:
        try:
            logger.info(f"Deleting s3://{self.bucket}/{remote_key}")
            self.s3.delete_object(Bucket=self.bucket, Key=remote_key)
            return True
        except Exception as e:
            logger.error(f"Failed to delete {remote_key}: {e}")
            return False

    def get_presigned_url(self, remote_key: str, expires: int = 3600) -> str:
        url = self.s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": remote_key},
            ExpiresIn=expires,
        )
        return url

    def list_files(self, prefix: str) -> list[str]:
        response = self.s3.list_objects_v2(Bucket=self.bucket, Prefix=prefix)
        return [obj["Key"] for obj in response.get("Contents", [])]

    def _guess_content_type(self, key: str) -> str | None:
        ext_map = {
            ".mp4": "video/mp4",
            ".mkv": "video/x-matroska",
            ".avi": "video/x-msvideo",
            ".webm": "video/webm",
            ".m3u8": "application/x-mpegURL",
            ".ts": "video/mp2t",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
            ".srt": "application/x-subrip",
            ".vtt": "text/vtt",
            ".ass": "text/x-ssa",
        }
        _, ext = os.path.splitext(key)
        return ext_map.get(ext.lower())


storage_service = StorageService()
