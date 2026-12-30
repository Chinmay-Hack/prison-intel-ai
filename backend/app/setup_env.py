"""Create backend/.env with freshly generated local secrets.

Usage: python -m app.setup_env
Never overwrites an existing .env. It only adds a missing encryption key to it.
"""

import secrets

from app.core.config import BACKEND_DIR
from app.core.crypto import new_key

TEMPLATE = """\
# Local development settings. Git ignores this file: never commit or share it.
ENVIRONMENT=development

# --- PostgreSQL (docker compose reads these three) ---
POSTGRES_USER=prison_intel
POSTGRES_PASSWORD={db_password}
POSTGRES_DB=prison_intel

DATABASE_URL=postgresql+psycopg://prison_intel:{db_password}@127.0.0.1:5433/prison_intel
# If Docker is unavailable, comment out the line above. The app then uses a local SQLite file.

# --- Browser access ---
ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
# Set to true wherever the app is served over HTTPS.
COOKIE_SECURE=false

# --- Encryption of stored audio and transcripts ---
# Keep a copy somewhere safe. Without this key the stored conversations are lost for good.
DATA_ENCRYPTION_KEY={encryption_key}

# --- Demo accounts (admin, superintendent, officer, officer2, officer3, analyst) ---
DEMO_USER_PASSWORD={demo_password}

# --- Local AI (Ollama on this computer) ---
# ollama = local model. rules = AI off. claude = cloud: transcripts leave this computer.
AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3:4b

# large-v3 needs an NVIDIA GPU. Use small on other laptops.
WHISPER_MODEL=large-v3
"""


def main() -> None:
    target = BACKEND_DIR / ".env"
    if target.exists():
        text = target.read_text(encoding="utf-8")
        if any(line.startswith("DATA_ENCRYPTION_KEY=") and line.partition("=")[2].strip()
               for line in text.splitlines()):
            print(f"{target} already exists. Nothing changed.")
            return
        with target.open("a", encoding="utf-8") as file:
            file.write(
                ("" if text.endswith("\n") else "\n")
                + "\n# --- Encryption of stored audio and transcripts ---\n"
                "# Keep a copy somewhere safe. Without this key the stored conversations are lost.\n"
                f"DATA_ENCRYPTION_KEY={new_key()}\n"
            )
        print(f"Added DATA_ENCRYPTION_KEY to {target}. Everything else in it is unchanged.")
        return
    target.write_text(
        TEMPLATE.format(
            db_password=secrets.token_urlsafe(24),
            demo_password=f"demo-{secrets.token_hex(4)}", encryption_key=new_key(),
        ),
        encoding="utf-8",
    )
    print(f"Created {target}. The demo sign-in password is DEMO_USER_PASSWORD in that file.")


if __name__ == "__main__":
    main()
