import os
from functools import lru_cache
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent
load_dotenv(ROOT_DIR / ".env")
load_dotenv(BACKEND_DIR / ".env", override=True)


class Settings:
    """Application configuration loaded dynamically from environment variables."""

    APP_NAME: str = "Enterprise Agentic AI Operating System (Agentic OS)"
    APP_VERSION: str = "2.0.0"
    API_V1_PREFIX: str = "/api/v1"

    @property
    def IS_VERCEL(self) -> bool:
        return bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))

    @property
    def DATABASE_URL(self) -> str:
        load_dotenv(ROOT_DIR / ".env", override=False)
        load_dotenv(BACKEND_DIR / ".env", override=False)
        default_sqlite = (
            "sqlite:////tmp/agentic_os.db"
            if self.IS_VERCEL
            else f"sqlite:///{BACKEND_DIR / 'agentic_os.db'}"
        )
        raw = os.getenv("DATABASE_URL", default_sqlite).strip() or default_sqlite
        if raw.startswith("postgres://"):
            raw = raw.replace("postgres://", "postgresql+psycopg2://", 1)
        elif raw.startswith("postgresql://") and "+psycopg" not in raw:
            raw = raw.replace("postgresql://", "postgresql+psycopg2://", 1)
        return raw

    @property
    def MONGODB_URI(self) -> str:
        load_dotenv(ROOT_DIR / ".env", override=False)
        load_dotenv(BACKEND_DIR / ".env", override=False)
        return os.getenv("MONGODB_URI", "").strip()

    @property
    def MONGODB_DB_NAME(self) -> str:
        load_dotenv(ROOT_DIR / ".env", override=False)
        load_dotenv(BACKEND_DIR / ".env", override=False)
        return os.getenv("MONGODB_DB_NAME", "enterprise_agentic_os").strip() or "enterprise_agentic_os"

    def is_mongodb_configured(self) -> bool:
        uri = self.MONGODB_URI
        return bool(uri and uri.startswith("mongodb"))

    @property
    def REDIS_URL(self) -> str:
        return os.getenv("REDIS_URL", "redis://localhost:6379/0").strip()

    @property
    def CELERY_BROKER_URL(self) -> str:
        return os.getenv("CELERY_BROKER_URL", self.REDIS_URL).strip()

    @property
    def CELERY_RESULT_BACKEND(self) -> str:
        return os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/1").strip()

    @property
    def JWT_SECRET_KEY(self) -> str:
        return os.getenv("JWT_SECRET_KEY", "agentic-os-dev-secret-key-change-in-prod-64chars").strip()

    @property
    def JWT_ALGORITHM(self) -> str:
        return os.getenv("JWT_ALGORITHM", "HS256").strip()

    @property
    def JWT_EXPIRE_MINUTES(self) -> int:
        return int(os.getenv("JWT_EXPIRE_MINUTES", "720"))

    @property
    def RATE_LIMIT_PER_MINUTE(self) -> int:
        return int(os.getenv("RATE_LIMIT_PER_MINUTE", "600"))

    @property
    def LLM_PROVIDER(self) -> str:
        return os.getenv("LLM_PROVIDER", "openrouter").strip().lower() or "openrouter"

    @property
    def OPENROUTER_API_KEY(self) -> str:
        load_dotenv(ROOT_DIR / ".env", override=False)
        load_dotenv(BACKEND_DIR / ".env", override=False)
        return os.getenv("OPENROUTER_API_KEY", "").strip()

    @property
    def OPENROUTER_MODEL(self) -> str:
        load_dotenv(ROOT_DIR / ".env", override=False)
        load_dotenv(BACKEND_DIR / ".env", override=False)
        return os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini").strip() or "openai/gpt-4o-mini"

    @property
    def OPENROUTER_BASE_URL(self) -> str:
        return "https://openrouter.ai/api/v1"

    @property
    def OPENAI_API_KEY(self) -> str:
        return os.getenv("OPENAI_API_KEY", "").strip()

    @property
    def OPENAI_MODEL(self) -> str:
        return os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"

    @property
    def LLM_ALLOW_DEV_ADAPTER_FALLBACK(self) -> bool:
        return os.getenv("LLM_ALLOW_DEV_ADAPTER_FALLBACK", "true").strip().lower() in {
            "1",
            "true",
            "yes",
        }

    @property
    def CORS_ORIGINS(self) -> list[str]:
        load_dotenv(ROOT_DIR / ".env", override=False)
        load_dotenv(BACKEND_DIR / ".env", override=False)
        raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
        return [origin.strip() for origin in raw.split(",") if origin.strip()]

    @property
    def ARTIFACT_DIR(self) -> Path:
        path = Path("/tmp/agentic_os_docs") if self.IS_VERCEL else (BACKEND_DIR / "generated_docs")
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def OBJECT_STORAGE_DIR(self) -> Path:
        raw = os.getenv("OBJECT_STORAGE_DIR", "").strip()
        base_default = Path("/tmp/agentic_os_storage") if self.IS_VERCEL else (BACKEND_DIR / "object_storage")
        path = Path(raw) if raw else base_default
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def QDRANT_URL(self) -> str:
        return os.getenv("QDRANT_URL", "").strip()

    @property
    def QDRANT_API_KEY(self) -> str:
        return os.getenv("QDRANT_API_KEY", "").strip()

    @property
    def OTEL_SERVICE_NAME(self) -> str:
        return os.getenv("OTEL_SERVICE_NAME", "enterprise-agentic-os").strip()

    @property
    def ENVIRONMENT(self) -> str:
        return os.getenv("ENVIRONMENT", "development").strip()

    @property
    def SMTP_HOST(self) -> str:
        return os.getenv("SMTP_HOST", "").strip()

    @property
    def SMTP_PORT(self) -> int:
        return int(os.getenv("SMTP_PORT", "587"))

    @property
    def SMTP_USER(self) -> str:
        return os.getenv("SMTP_USER", "").strip()

    @property
    def SMTP_PASSWORD(self) -> str:
        return os.getenv("SMTP_PASSWORD", "").strip()

    @property
    def SMTP_FROM_EMAIL(self) -> str:
        return os.getenv("SMTP_FROM_EMAIL", "").strip()

    @property
    def WEBHOOK_URL(self) -> str:
        return os.getenv("WEBHOOK_URL", "").strip()

    def is_openrouter_configured(self) -> bool:
        key = self.OPENROUTER_API_KEY
        if not key:
            return False
        placeholders = {"your_openrouter_api_key", "sk-or-v1-your-key", "changeme", "none"}
        return key.lower() not in placeholders

    def is_openai_configured(self) -> bool:
        key = self.OPENAI_API_KEY
        if not key:
            return False
        return key.lower() not in {"changeme", "none", "your_openai_api_key"}


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

