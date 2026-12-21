"""Settings from environment variables. The first .env found in this folder or any parent is read once."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env() -> None:
    for folder in (ROOT, *ROOT.parents):
        path = folder / ".env"
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip())
            return


_load_env()


def env(name: str, default: str = "") -> str:
    return os.getenv(name) or default


GROQ_API_KEY = env("GROQ_API_KEY")
GROQ_MODEL = env("GROQ_MODEL", "openai/gpt-oss-120b")
GEMINI_API_KEY = env("GEMINI_API_KEY")
GEMINI_MODEL = env("GEMINI_MODEL", "gemini-3.5-flash")
HINDSIGHT_API_KEY = env("HINDSIGHT_API_KEY")
HINDSIGHT_BASE_URL = env("HINDSIGHT_BASE_URL", "https://api.hindsight.ai")
BANK_ID = env("EMBER_BANK_ID", "EMBER")
GITHUB_TOKEN = env("GITHUB_TOKEN")
YOUTUBE_API_KEY = env("YOUTUBE_API_KEY")
EXA_API_KEY = env("EXA_API_KEY")
REPO = env("EMBER_REPO", "ollama/ollama")
PROJECT = env("EMBER_PROJECT", "Ollama")
# Vercel's disk is read-only except /tmp, which is wiped between instances: fine for the public pages, not for an inbox
DB_PATH = Path(env("EMBER_DB", "/tmp/ember.db" if env("VERCEL") else str(ROOT / "data" / "ember.db")))

# Maintainer pages and write APIs. Unset: only this machine may use them. Set it before deploying.
ADMIN_KEY = env("EMBER_ADMIN_KEY")
# public host names: EMBER_HOSTS, plus the address Render gives the service (it sets this variable itself)
# and the addresses Vercel gives the deployment
HOSTS = [h.strip() for h in ",".join([env("EMBER_HOSTS"), env("RENDER_EXTERNAL_HOSTNAME"), env("VERCEL_URL"),
                                      env("VERCEL_PROJECT_PRODUCTION_URL"), env("VERCEL_BRANCH_URL")]).split(",") if h.strip()]
