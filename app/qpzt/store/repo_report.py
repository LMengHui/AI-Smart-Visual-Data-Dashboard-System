from .. import timex
from ..errors import ApiError
from . import connection

PERIOD_TEXT = {"day": "每日", "week": "每周", "month": "每月"}


def list_tasks(status=None, keyword=None):
    sql = (
        "SELECT t.*, d.name AS dashboard_name FROM report_task t "
        "LEFT JOIN dashboard d ON d.id = t.dashboard_id WHERE 1=1"
    )
    params = []
    if status is not None:
        sql += " AND t.status = ?"
        params.append(int(status))
    if keyword:
        sql += " AND (t.name LIKE ? OR d.name LIKE ?)"
        params.extend(["%%%s%%" % keyword, "%%%s%%" % keyword])
    sql += " ORDER BY t.id DESC"
    rows = connection.query(sql, params)
    for row in rows:
        row["period_text"] = _period_text(row)
        row["last_status"] = connection.scalar(
            "SELECT status FROM report_log WHERE task_id=? ORDER BY id DESC LIMIT 1", (row["id"],), default=""
        )
    return rows


def _period_text(row):
    period = row.get("period") or "day"
    run_time = row.get("run_time") or "09:00"
    if period == "day":
        return "每日 %s" % run_time
    if period == "week":
        return "每%s %s" % (timex.WEEKDAYS[int(row.get("weekday") or 1) - 1], run_time)
    return "每月 %d 日 %s" % (int(row.get("monthday") or 1), run_time)


def get_task(task_id):
    row = connection.one("SELECT * FROM report_task WHERE id = ?", (task_id,))
    if row:
        row["period_text"] = _period_text(row)
    return row


def create_task(payload, next_run_at=None):
    dashboard_id = int(payload.get("dashboard_id") or 0)
    if not dashboard_id:
        raise ApiError("请选择看板")
    dashboard = connection.one("SELECT * FROM dashboard WHERE id = ?", (dashboard_id,))
    if not dashboard:
        raise ApiError("看板不存在")
    page_id = payload.get("page_id")
    if page_id:
        page = connection.one("SELECT id FROM dashboard_page WHERE id=? AND dashboard_id=?", (page_id, dashboard_id))
        if not page:
            raise ApiError("页签不属于该看板")
    task_id = connection.insert(
        "INSERT INTO report_task(name, dashboard_id, page_id, period, run_time, weekday, monthday, receivers, formats, status, next_run_at, created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            payload.get("name") or "%s 定时报表" % dashboard["name"],
            dashboard_id,
            page_id,
            payload.get("period") or "day",
            payload.get("run_time") or "09:00",
            int(payload.get("weekday") or 1),
            int(payload.get("monthday") or 1),
            payload.get("receivers") or "",
            payload.get("formats") or "csv,html",
            int(payload.get("status", 1)),
            next_run_at,
            timex.now_str(),
        ),
    )
    return get_task(task_id)


def update_task(task_id, payload):
    current = get_task(task_id)
    if not current:
        return None
    connection.execute(
        "UPDATE report_task SET name=?, period=?, run_time=?, weekday=?, monthday=?, receivers=?, formats=?, status=?, next_run_at=? WHERE id=?",
        (
            payload.get("name", current["name"]),
            payload.get("period", current["period"]),
            payload.get("run_time", current["run_time"]),
            int(payload.get("weekday", current["weekday"])),
            int(payload.get("monthday", current["monthday"])),
            payload.get("receivers", current["receivers"]),
            payload.get("formats", current["formats"]),
            int(payload.get("status", current["status"])),
            payload.get("next_run_at", current["next_run_at"]),
            task_id,
        ),
    )
    return get_task(task_id)


def delete_task(task_id):
    connection.execute("DELETE FROM report_log WHERE task_id=?", (task_id,))
    connection.execute("DELETE FROM report_task WHERE id=?", (task_id,))
    return True


def due_tasks(now_text):
    return connection.query(
        "SELECT * FROM report_task WHERE status = 1 AND next_run_at IS NOT NULL AND next_run_at <= ? ORDER BY next_run_at ASC",
        (now_text,),
    )


def set_next_run(task_id, next_run_at, last_run_at=None):
    connection.execute(
        "UPDATE report_task SET next_run_at=?, last_run_at=COALESCE(?, last_run_at) WHERE id=?",
        (next_run_at, last_run_at, task_id),
    )


def log_run(task_id, task_name, status, started_at, finished_at, cost_ms, file_path, message):
    return connection.insert(
        "INSERT INTO report_log(task_id, task_name, status, started_at, finished_at, cost_ms, file_path, message) VALUES(?,?,?,?,?,?,?,?)",
        (task_id, task_name, status, started_at, finished_at, cost_ms, file_path, message),
    )


def logs(task_id=None, limit=50):
    sql = "SELECT * FROM report_log WHERE 1=1"
    params = []
    if task_id:
        sql += " AND task_id = ?"
        params.append(task_id)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    return connection.query(sql, params)


def stats():
    today_prefix = timex.today().strftime("%Y-%m-%d")
    return {
        "tasks": connection.scalar("SELECT COUNT(1) FROM report_task", default=0),
        "active": connection.scalar("SELECT COUNT(1) FROM report_task WHERE status=1", default=0),
        "today": connection.scalar(
            "SELECT COUNT(1) FROM report_log WHERE started_at LIKE ?", (today_prefix + "%",), default=0
        ),
        "failed": connection.scalar("SELECT COUNT(1) FROM report_log WHERE status='failed'", default=0),
    }
