"""Application configuration loaded from environment variables."""
import os
from pathlib import Path

from dotenv import load_dotenv

# Backend directory
BASE_DIR = Path(__file__).resolve().parents[2]

# Explicitly load backend/.env
ENV_FILE = BASE_DIR / ".env"
load_dotenv(dotenv_path=ENV_FILE, override=False)

print(f"Loading environment from: {ENV_FILE}")
print(f"Environment file exists: {ENV_FILE.is_file()}")

class Settings:
    APP_NAME: str = "TaskFlow AI"
    VERSION: str = "1.0.0"
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"

    # Database (SQLite local, PostgreSQL-compatible ORM for deployment)
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'taskflow.db'}")

    # Security
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-change-me")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))

    # LLM provider: "mock" (default, no external API), "ollama", "openai", or "gemini"
    # For Ollama: set LLM_PROVIDER=ollama, LLM_MODEL=llama3.2:3b (or any pulled model)
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "mock")
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "llama3.2:3b")
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    MAX_PDF_UPLOAD_BYTES: int = int(os.getenv("MAX_PDF_UPLOAD_BYTES", str(20 * 1024 * 1024)))

    CORS_ORIGINS: list = [o.strip() for o in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://localhost:3000,http://localhost:8080,http://127.0.0.1:5173"
    ).split(",") if o.strip()]

    # Reminders
    REMINDER_POLL_SECONDS: int = int(os.getenv("REMINDER_POLL_SECONDS", "60"))

    # ------------------------------------------------------------------
    # Gmail SMTP — real email delivery
    # Set EMAIL_ENABLED=true and fill SMTP_* to enable.
    # When EMAIL_ENABLED=false the approval service returns a clear error
    # instead of a silent fake-success, so the frontend always reflects
    # the real outcome.
    # ------------------------------------------------------------------
    EMAIL_ENABLED: bool = os.getenv("EMAIL_ENABLED", "false").lower() == "true"
    SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.gmail.com")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER: str = os.getenv("SMTP_USER", "")
    SMTP_PASS: str = os.getenv("SMTP_PASS", "")
    SMTP_FROM: str = os.getenv("SMTP_FROM", "")


settings = Settings()
