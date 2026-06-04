from pathlib import Path

from pydantic_settings import BaseSettings


BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    DATABASE_URL: str = (
        "postgresql+psycopg2://postgres:postgres@localhost:5432/speaking_analytics"
    )
    MINIO_ENDPOINT: str = "minio:9000"
    MINIO_ACCESS_KEY: str = "minio"
    MINIO_SECRET_KEY: str = "minio123"
    MINIO_BUCKET: str = "audio-recordings"
    WHISPER_MODEL: str = "large-v3-turbo"
    LOG_LEVEL: str = "INFO"
    REDIS_URL: str = "redis://localhost:6379/0"
    OLLAMA_HOST: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen2.5:3b"
    ADMIN_EMAILS: str = "admin@example.com,thaianpct@gmail.com"

    class Config:
        env_file = (REPO_DIR / ".env", BACKEND_DIR / ".env", Path.cwd() / ".env")


settings = Settings()
