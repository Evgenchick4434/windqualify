import os
from pathlib import Path

from wqcore.settings import BOT_TOKEN, DEFAULT_CITY

BASE_DIR = Path(__file__).resolve().parent

admin_id = 7080280253

DATA_DIR = Path(os.environ.get("WQ_DATA_DIR", BASE_DIR))
DB_FILE = DATA_DIR / "db.json"
HISTORY_DB = DATA_DIR / "history.db"

HISTORY_INTERVAL = 3600

default_city = DEFAULT_CITY
