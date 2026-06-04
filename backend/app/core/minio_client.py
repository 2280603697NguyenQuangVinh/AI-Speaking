import io
from datetime import timedelta
from pathlib import Path
from typing import Tuple
from urllib.parse import urlparse
from uuid import UUID, uuid4

from fastapi import UploadFile
from minio import Minio

from app.core.config import settings


client = Minio(
    settings.MINIO_ENDPOINT,
    access_key=settings.MINIO_ACCESS_KEY,
    secret_key=settings.MINIO_SECRET_KEY,
    secure=False,
)


def ensure_bucket() -> None:
    if not client.bucket_exists(settings.MINIO_BUCKET):
        client.make_bucket(settings.MINIO_BUCKET)


_ALLOWED_AUDIO_TYPES = {
    "audio/wav", "audio/wave", "audio/x-wav",
    "audio/mpeg", "audio/mp3",
    "audio/ogg", "audio/webm",
    "audio/flac", "audio/x-flac",
    "audio/mp4", "audio/aac",
}
_MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB


async def save_audio_object(
    user_id: UUID, file: UploadFile
) -> Tuple[str, str, dict]:
    """
    Lưu audio vào MinIO và trả về:
    - local_path: đường dẫn tạm trên disk (cho ASR/feature)
    - file_url: URL trong bucket
    - meta: metadata cơ bản
    """
    content_type = (file.content_type or "").lower()
    if content_type not in _ALLOWED_AUDIO_TYPES:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=415,
            detail={"error": {"code": "INVALID_FILE_TYPE", "message": f"Unsupported audio type: {content_type}"}},
        )

    ensure_bucket()
    object_id = f"{user_id}/{uuid4()}.wav"

    tmp_dir = Path("/tmp/audio_uploads")
    tmp_dir.mkdir(parents=True, exist_ok=True)
    local_path = tmp_dir / object_id.replace("/", "_")

    content = await file.read()
    if len(content) > _MAX_UPLOAD_BYTES:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=413,
            detail={"error": {"code": "FILE_TOO_LARGE", "message": "Audio file exceeds 50 MB limit"}},
        )
    local_path.write_bytes(content)

    with local_path.open("rb") as fh:
        client.put_object(
            settings.MINIO_BUCKET,
            object_id,
            fh,
            length=len(content),
            content_type=file.content_type or "audio/wav",
        )

    file_url = f"s3://{settings.MINIO_BUCKET}/{object_id}"
    meta = {
        "size_bytes": len(content),
        "sample_rate": None,  # TODO: extract real sample rate
    }
    return str(local_path), file_url, meta


def upload_cleaned_audio(original_file_url: str, cleaned_local_path: str) -> str:
    """
    Upload bản audio đã qua quality-check/preprocessing lên MinIO.
    Key = original key với suffix '_cleaned' trước extension.
    Trả về s3:// URL của bản cleaned.
    """
    parsed = urlparse(original_file_url)
    bucket = parsed.netloc
    original_key = parsed.path.lstrip("/")
    stem, _ = original_key.rsplit(".", 1) if "." in original_key else (original_key, "wav")
    cleaned_key = f"{stem}_cleaned.wav"

    data = Path(cleaned_local_path).read_bytes()
    client.put_object(
        bucket,
        cleaned_key,
        io.BytesIO(data),
        length=len(data),
        content_type="audio/wav",
    )
    return f"s3://{bucket}/{cleaned_key}"


def download_audio_object(file_url: str) -> str:
    """
    Download audio từ MinIO về /tmp/audio_uploads/, trả về local path.
    Dùng cho workers nhận s3:// URL thay vì local path.
    """
    parsed = urlparse(file_url)
    bucket = parsed.netloc
    object_name = parsed.path.lstrip("/")

    tmp_dir = Path("/tmp/audio_uploads")
    tmp_dir.mkdir(parents=True, exist_ok=True)
    local_path = tmp_dir / object_name.replace("/", "_")

    if not local_path.exists():
        response = client.get_object(bucket, object_name)
        try:
            local_path.write_bytes(response.read())
        finally:
            response.close()
            response.release_conn()

    return str(local_path)


def presigned_audio_url(file_url: str, expires_seconds: int = 3600) -> str:
    """Trả URL HTTP tạm để FE phát audio từ MinIO (s3://...)."""
    if not file_url or not file_url.startswith("s3://"):
        return file_url
    parsed = urlparse(file_url)
    bucket = parsed.netloc
    object_name = parsed.path.lstrip("/")
    return client.presigned_get_object(
        bucket,
        object_name,
        expires=timedelta(seconds=expires_seconds),
    )

