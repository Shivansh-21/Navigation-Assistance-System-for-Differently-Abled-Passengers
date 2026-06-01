"""Application configuration defaults."""

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE_DIR / "models"
DATA_DIR = BASE_DIR / "data"
LOG_DB_PATH = DATA_DIR / "navigation_logs.sqlite3"

DEFAULT_MODEL_NAME = "yolov8n.pt"
DEFAULT_CONFIDENCE = 0.35
DEFAULT_IOU = 0.45
DEFAULT_FRAME_WIDTH = 1280
DEFAULT_FRAME_HEIGHT = 720
DEFAULT_GUIDANCE_COOLDOWN_SECONDS = 3.0
DEFAULT_SIGNIFICANT_POSITION_DELTA = 0.12

SUPPORTED_LANGUAGES = {"en", "hi", "both"}
