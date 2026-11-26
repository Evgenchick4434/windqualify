import os
from pathlib import Path

CORE_DIR = Path(__file__).resolve().parent.parent


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env(CORE_DIR / ".env")

OPENWEATHER_API_KEY = os.environ.get("OPENWEATHER_API_KEY", "")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
LLM_MODELS = [m.strip() for m in os.environ.get("LLM_MODELS", "minimax/minimax-m3.1-flash:free").split(",") if m.strip()]

DEFAULT_CITY = "Kaliningrad"
ZELENOGRADSK = (54.9600, 20.4750)

MIN_REFRESH_SECONDS = 60
ADVICE_TTL = 1800
ADVICE_MIN_REFRESH = 300
