"""
Cloud Storage - Handles PDF storage for production deployment

Supports:
- AWS S3
- Google Cloud Storage

For local development, files are stored in the data/reports folder.
In production, files are stored in cloud storage for persistence.
"""

import os
import logging
from abc import ABC, abstractmethod
from typing import Optional

logger = logging.getLogger(__name__)

# Environment variables for storage configuration
STORAGE_TYPE = os.getenv("STORAGE_TYPE", "local")  # "local", "s3", "gcs"

# AWS S3 settings
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME", "annual-reports")

# Google Cloud Storage settings
GCS_BUCKET_NAME = os.getenv("GCS_BUCKET_NAME", "annual-reports")
GOOGLE_APPLICATION_CREDENTIALS = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")


class StorageBackend(ABC):
    """Abstract base class for storage backends."""

    @abstractmethod
    def upload(self, file_content: bytes, filename: str) -> str:
        """Upload a file and return its URL/path."""
        pass

    @abstractmethod
    def download(self, filename: str) -> bytes:
        """Download a file and return its content."""
        pass

    @abstractmethod
    def delete(self, filename: str) -> bool:
        """Delete a file."""
        pass

    @abstractmethod
    def exists(self, filename: str) -> bool:
        """Check if a file exists."""
        pass

    @abstractmethod
    def list_files(self) -> list[str]:
        """List all files."""
        pass


class LocalStorage(StorageBackend):
    """Local file system storage (for development)."""

    def __init__(self, base_path: str = None):
        if base_path is None:
            base_path = os.path.join(os.path.dirname(__file__), "..", "data", "reports")
        self.base_path = base_path
        os.makedirs(self.base_path, exist_ok=True)

    def _get_path(self, filename: str) -> str:
        return os.path.join(self.base_path, filename)

    def upload(self, file_content: bytes, filename: str) -> str:
        path = self._get_path(filename)
        with open(path, "wb") as f:
            f.write(file_content)
        return path

    def download(self, filename: str) -> bytes:
        path = self._get_path(filename)
        with open(path, "rb") as f:
            return f.read()

    def delete(self, filename: str) -> bool:
        path = self._get_path(filename)
        if os.path.exists(path):
            os.remove(path)
            return True
        return False

    def exists(self, filename: str) -> bool:
        return os.path.exists(self._get_path(filename))

    def list_files(self) -> list[str]:
        if not os.path.exists(self.base_path):
            return []
        return [f for f in os.listdir(self.base_path) if f.lower().endswith(".pdf")]


class S3Storage(StorageBackend):
    """AWS S3 storage backend."""

    def __init__(self):
        self.bucket_name = S3_BUCKET_NAME
        self._client = None

    @property
    def client(self):
        if self._client is None:
            import boto3
            self._client = boto3.client(
                "s3",
                aws_access_key_id=AWS_ACCESS_KEY_ID,
                aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
                region_name=AWS_REGION
            )
        return self._client

    def upload(self, file_content: bytes, filename: str) -> str:
        self.client.put_object(
            Bucket=self.bucket_name,
            Key=f"reports/{filename}",
            Body=file_content,
            ContentType="application/pdf"
        )
        return f"s3://{self.bucket_name}/reports/{filename}"

    def download(self, filename: str) -> bytes:
        response = self.client.get_object(
            Bucket=self.bucket_name,
            Key=f"reports/{filename}"
        )
        return response["Body"].read()

    def delete(self, filename: str) -> bool:
        try:
            self.client.delete_object(
                Bucket=self.bucket_name,
                Key=f"reports/{filename}"
            )
            return True
        except Exception as e:
            logger.error(f"Failed to delete {filename} from S3: {e}")
            return False

    def exists(self, filename: str) -> bool:
        try:
            self.client.head_object(
                Bucket=self.bucket_name,
                Key=f"reports/{filename}"
            )
            return True
        except:
            return False

    def list_files(self) -> list[str]:
        response = self.client.list_objects_v2(
            Bucket=self.bucket_name,
            Prefix="reports/"
        )
        files = []
        for obj in response.get("Contents", []):
            key = obj["Key"]
            if key.endswith(".pdf"):
                files.append(key.replace("reports/", ""))
        return files


class GCSStorage(StorageBackend):
    """Google Cloud Storage backend."""

    def __init__(self):
        self.bucket_name = GCS_BUCKET_NAME
        self._client = None
        self._bucket = None

    @property
    def bucket(self):
        if self._bucket is None:
            from google.cloud import storage
            self._client = storage.Client()
            self._bucket = self._client.bucket(self.bucket_name)
        return self._bucket

    def upload(self, file_content: bytes, filename: str) -> str:
        blob = self.bucket.blob(f"reports/{filename}")
        blob.upload_from_string(file_content, content_type="application/pdf")
        return f"gs://{self.bucket_name}/reports/{filename}"

    def download(self, filename: str) -> bytes:
        blob = self.bucket.blob(f"reports/{filename}")
        return blob.download_as_bytes()

    def delete(self, filename: str) -> bool:
        try:
            blob = self.bucket.blob(f"reports/{filename}")
            blob.delete()
            return True
        except Exception as e:
            logger.error(f"Failed to delete {filename} from GCS: {e}")
            return False

    def exists(self, filename: str) -> bool:
        blob = self.bucket.blob(f"reports/{filename}")
        return blob.exists()

    def list_files(self) -> list[str]:
        blobs = self.bucket.list_blobs(prefix="reports/")
        files = []
        for blob in blobs:
            if blob.name.endswith(".pdf"):
                files.append(blob.name.replace("reports/", ""))
        return files


def get_storage() -> StorageBackend:
    """
    Get the configured storage backend.

    Returns:
        StorageBackend instance based on STORAGE_TYPE env var
    """
    if STORAGE_TYPE == "s3":
        if not AWS_ACCESS_KEY_ID or not AWS_SECRET_ACCESS_KEY:
            logger.warning("S3 credentials not set, falling back to local storage")
            return LocalStorage()
        return S3Storage()

    elif STORAGE_TYPE == "gcs":
        if not GOOGLE_APPLICATION_CREDENTIALS and not os.getenv("GOOGLE_CLOUD_PROJECT"):
            logger.warning("GCS credentials not set, falling back to local storage")
            return LocalStorage()
        return GCSStorage()

    else:
        return LocalStorage()


# Convenience functions
_storage: Optional[StorageBackend] = None


def upload_file(file_content: bytes, filename: str) -> str:
    """Upload a file to storage."""
    global _storage
    if _storage is None:
        _storage = get_storage()
    return _storage.upload(file_content, filename)


def download_file(filename: str) -> bytes:
    """Download a file from storage."""
    global _storage
    if _storage is None:
        _storage = get_storage()
    return _storage.download(filename)


def delete_file(filename: str) -> bool:
    """Delete a file from storage."""
    global _storage
    if _storage is None:
        _storage = get_storage()
    return _storage.delete(filename)


def file_exists(filename: str) -> bool:
    """Check if a file exists in storage."""
    global _storage
    if _storage is None:
        _storage = get_storage()
    return _storage.exists(filename)


def list_uploaded_files() -> list[str]:
    """List all uploaded files."""
    global _storage
    if _storage is None:
        _storage = get_storage()
    return _storage.list_files()
