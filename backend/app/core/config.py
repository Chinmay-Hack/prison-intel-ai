"""Application settings. Every value can be overridden in backend/.env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    environment: str = "development"

    # SQLite keeps the app usable if Docker is unavailable; .env points this at PostgreSQL.
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'storage' / 'dev.db').as_posix()}"

    # Browser origins allowed to call the API with cookies (comma separated).
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Officer sessions
    session_cookie_name: str = "pia_session"
    session_hours: int = 8
    session_idle_minutes: int = 60
    cookie_secure: bool = False  # must be true wherever the app is served over HTTPS
    max_failed_logins: int = 5
    lockout_minutes: int = 5

    # Encrypts stored audio and conversation text. `python -m app.setup_env` creates it.
    data_encryption_key: str = ""

    # Storage
    audio_dir: Path = BACKEND_DIR / "storage" / "audio"
    max_upload_mb: int = 100
    max_audio_minutes: int = 60
    demo_audio_dir: Path = BACKEND_DIR.parent / "demo_audio"

    # Simulated live monitoring. The whole conversation is read again as it grows, so long
    # recordings would cost much more than they show.
    max_live_minutes: int = 15
    max_live_sessions: int = 3
    # A new call is refused while a running one is this far behind, so delays cannot pile up.
    max_live_delay_seconds: int = 60

    # Calls between two phones. The phones open a page of a second, small server that speaks HTTPS
    # and has nothing but that page. The officers' app itself stays on this computer. 0 = off.
    phone_port: int = 8443
    phone_host: str = ""  # the address phones should use. Empty: found automatically
    tls_dir: Path = BACKEND_DIR / "storage" / "tls"
    phone_join_minutes: int = 10  # how long a phone can join after Start call

    # Speech recognition. large-v3 needs an NVIDIA GPU with about 5 GB free. On a laptop
    # without one, set WHISPER_MODEL=small and expect more mistakes.
    whisper_model: str = "large-v3"
    # A folder in storage/models with a model for Kannada only. Empty: large-v3 hears everything.
    kannada_speech_model: str = ""
    whisper_device: Literal["auto", "cuda", "cpu"] = "auto"
    # int8_float16 needs about half the GPU memory of float16 with the same model.
    whisper_precision: Literal["int8_float16", "float16"] = "int8_float16"
    models_dir: Path = BACKEND_DIR / "storage" / "models"
    # Tells the two voices of a mixed recording apart, only within that call. Needs the two small
    # models of `python -m app.download_model --speakers`.
    speaker_separation: bool = True
    # Off in tests, which process recordings directly.
    run_worker: bool = True

    # Reporting days are cut at midnight in this timezone.
    timezone: str = "Asia/Kolkata"

    # Contextual analysis. "ollama" runs on this computer and is the only one the system needs.
    # "rules" switches AI off, for development. "claude" is a paid cloud service that sends
    # transcripts away; it is used only when somebody writes it here, never as a replacement.
    ai_provider: Literal["ollama", "claude", "rules"] = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:4b"
    ollama_timeout_seconds: int = 120
    ollama_context_tokens: int = 8192
    ollama_part_tokens: int = 4000  # longer conversations are read in parts of this size
    ollama_keep_alive: str = "30m"
    ollama_gpu_layers: int | None = None  # empty: Ollama decides how much fits on the GPU

    anthropic_api_key: str = ""
    claude_model: str = "claude-opus-5-6"

    # Password given to every fictional demo account by `python -m app.seed`.
    demo_user_password: str = ""

    @field_validator("ollama_base_url")
    @classmethod
    def stay_on_this_computer(cls, value: str) -> str:
        if urlsplit(value).hostname not in ("localhost", "127.0.0.1", "::1"):
            raise ValueError("OLLAMA_BASE_URL must be this computer: conversations stay local.")
        return value.rstrip("/")

    @field_validator("ollama_model")
    @classmethod
    def no_cloud_model(cls, value: str) -> str:
        if value.endswith(("-cloud", ":cloud")):
            raise ValueError("Ollama cloud models send conversations away. Choose a local model.")
        return value

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
