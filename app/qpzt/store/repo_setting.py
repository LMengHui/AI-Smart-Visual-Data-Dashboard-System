import json

from .. import config, timex
from . import connection

DEFAULTS = {
    "company_name": "企政通数字科技有限公司",
    "system_title": config.APP_NAME,
    "theme": "dark",
    "default_range": "30",
    "cache_seconds": "60",
    "alert_notify": "1",
    "report_path": "reports",
    "logo_text": "企政通",
}


def all_settings():
    rows = connection.query("SELECT key, value, updated_at FROM sys_setting")
    stored = {row["key"]: row["value"] for row in rows}
    result = {}
    for key, value in DEFAULTS.items():
        result[key] = stored.get(key, value)
    for key, value in stored.items():
        if key not in result:
            result[key] = value
    return result


def get(key, default=None):
    row = connection.one("SELECT value FROM sys_setting WHERE key = ?", (key,))
    if row:
        return row["value"]
    return DEFAULTS.get(key, default)


def get_int(key, default=0):
    try:
        return int(get(key, default))
    except (TypeError, ValueError):
        return default


def put(key, value):
    connection.execute(
        "INSERT INTO sys_setting(key, value, updated_at) VALUES(?,?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
        (key, str(value), timex.now_str()),
    )
    return get(key)


def put_many(payload):
    for key, value in (payload or {}).items():
        put(key, value)
    return all_settings()


def export_json():
    return json.dumps(all_settings(), ensure_ascii=False, indent=2)


def info():
    return {
        "name": config.APP_NAME,
        "version": config.APP_VERSION,
        "code": config.APP_CODE,
        "data_dir": config.DATA_DIR,
        "db_path": config.DB_PATH,
        "web_dir": config.WEB_DIR,
        "report_dir": config.REPORT_DIR,
        "host": config.HOST,
        "port": config.DEFAULT_PORT,
    }
