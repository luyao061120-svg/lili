import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("MIND_DATA_DIR") or (BASE_DIR / "data"))
DB_PATH = DATA_DIR / "companion.db"

DAY_START = "07:00"
DAY_END = "23:30"
SLEEP_START = "23:30"
SLEEP_END = "07:00"
BUFFER_MIN = 10
DEFAULT_DURATION_MIN = 30

EMOTION_LABELS = {
    "positive": "积极",
    "anxiety": "焦虑",
    "sadness": "低落",
    "anger": "烦躁",
    "fatigue": "疲惫",
    "neutral": "平静",
}

PRIORITY_LABELS = {1: "低", 2: "中", 3: "高"}
STATUS_LABELS = {"pending": "待完成", "done": "已完成", "cancelled": "已取消"}
