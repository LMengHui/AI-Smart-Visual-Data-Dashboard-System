import os
import sys

APP_NAME = "企政通 AI 智能可视化数据看板系统"
APP_VERSION = "1.0"
APP_CODE = "QPZT-DASH"
HOST = "127.0.0.1"
DEFAULT_PORT = 8765

SESSION_TTL = 12 * 3600
CACHE_TTL = 60
TOKEN_SECRET_FILE = "session.key"


def app_root():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_root():
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        return bundled
    return app_root()


ROOT_DIR = app_root()
WEB_DIR = os.path.join(resource_root(), "web")
DATA_DIR = os.environ.get("QPZT_HOME") or os.path.join(ROOT_DIR, "data")
DB_PATH = os.environ.get("QPZT_DB") or os.path.join(DATA_DIR, "qpzt.db")
REPORT_DIR = os.path.join(DATA_DIR, "reports")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
LOG_DIR = os.path.join(DATA_DIR, "logs")
UPLOAD_DIR = os.path.join(DATA_DIR, "upload")
SECRET_PATH = os.path.join(DATA_DIR, TOKEN_SECRET_FILE)

STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
}

DEFAULT_GROUPS = [
    ("media", "媒体投放"),
    ("business", "商务合作"),
    ("promotion", "推广拉新"),
    ("compute", "算力资源"),
]

ALERT_LEVELS = {"info": "提示", "warn": "警告", "critical": "严重"}

PERIODS = ("day", "week", "month")

AGGS = ("sum", "avg", "count", "count_distinct", "max", "min")


def ensure_dirs():
    for path in (DATA_DIR, REPORT_DIR, BACKUP_DIR, LOG_DIR, UPLOAD_DIR):
        os.makedirs(path, exist_ok=True)


def relativize(path):
    try:
        return os.path.relpath(path, DATA_DIR)
    except ValueError:
        return path
