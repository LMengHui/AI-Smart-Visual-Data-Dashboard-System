import json

from .. import timex
from ..store import connection
from . import evaluator, notify, rule as rule_repo

HANDLE_STATES = {"open": "未处理", "ack": "已确认", "ignored": "已忽略", "closed": "已关闭"}


def _silenced(rule, now=None):
    now = now or timex.now()
    last = rule_repo.last_fired(rule["id"])
    if not last:
        return False
    fired_at = last.get("fired_at") or ""
    try:
        moment = timex.datetime.strptime(fired_at, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return False
    minutes = (now - moment).total_seconds() / 60.0
    return minutes < int(rule.get("silence_min") or 60)


def scan(rule_id=None, force=False, ignore_silence=False):
    if rule_id:
        target = rule_repo.get_rule(rule_id)
        if not target:
            return {"scanned": 0, "fired": [], "skipped": [{"rule_id": rule_id, "reason": "规则不存在"}]}
        targets = [target]
    else:
        targets = rule_repo.active_rules()
    fired = []
    skipped = []
    for item in targets:
        if not ignore_silence and _silenced(item):
            skipped.append({"rule_id": item["id"], "name": item["name"], "reason": "静默期内"})
            continue
        try:
            outcome = evaluator.evaluate(item)
        except evaluator.AlertSkip as exc:
            skipped.append({"rule_id": item["id"], "name": item["name"], "reason": exc.reason})
            continue
        except Exception as exc:
            skipped.append({"rule_id": item["id"], "name": item["name"], "reason": str(exc)})
            continue
        if not outcome["fired"]:
            skipped.append({"rule_id": item["id"], "name": item["name"], "reason": "未命中阈值"})
            continue
        record = create_record(item, outcome)
        fired.append(record)
    return {"scanned": len(targets), "fired": fired, "skipped": skipped}


def create_record(rule, outcome):
    metric = outcome.get("metric") or {}
    detail = dict(outcome.get("detail") or {})
    detail["condition_text"] = evaluator.describe(rule)
    record_id = connection.insert(
        "INSERT INTO alert_record(rule_id, rule_name, metric_name, trigger_value, threshold, level, fired_at, handle_status, detail_json) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (
            rule["id"],
            rule["name"],
            metric.get("name") or rule.get("metric_name") or "",
            outcome["value"],
            outcome["threshold"],
            rule["level"],
            timex.now_str(),
            "open",
            json.dumps(detail, ensure_ascii=False),
        ),
    )
    record = get_record(record_id)
    try:
        record["notify"] = notify.deliver(record, rule)
    except Exception as exc:
        record["notify"] = {"channels": [], "error": str(exc)}
    return record


def get_record(record_id):
    row = connection.one("SELECT * FROM alert_record WHERE id = ?", (record_id,))
    if not row:
        return None
    row["detail"] = json.loads(row.get("detail_json") or "{}")
    row["handle_text"] = HANDLE_STATES.get(row["handle_status"], row["handle_status"])
    row["level_text"] = {"info": "提示", "warn": "警告", "critical": "严重"}.get(row["level"], row["level"])
    return row


def records(status=None, level=None, keyword=None, limit=100, offset=0):
    sql = "SELECT * FROM alert_record WHERE 1=1"
    params = []
    if status:
        sql += " AND handle_status = ?"
        params.append(status)
    if level:
        sql += " AND level = ?"
        params.append(level)
    if keyword:
        sql += " AND (rule_name LIKE ? OR metric_name LIKE ?)"
        params.extend(["%%%s%%" % keyword, "%%%s%%" % keyword])
    total = connection.scalar("SELECT COUNT(1) FROM (%s)" % sql, params, default=0)
    sql += " ORDER BY id DESC LIMIT ? OFFSET ?"
    params.extend([int(limit), int(offset)])
    rows = connection.query(sql, params)
    for row in rows:
        row["detail"] = json.loads(row.get("detail_json") or "{}")
        row["handle_text"] = HANDLE_STATES.get(row["handle_status"], row["handle_status"])
        row["level_text"] = {"info": "提示", "warn": "警告", "critical": "严重"}.get(row["level"], row["level"])
    return {"rows": rows, "total": total}


def handle(record_id, status, operator=""):
    if status not in HANDLE_STATES:
        raise ValueError("处理状态不合法")
    connection.execute(
        "UPDATE alert_record SET handle_status=?, handle_by=?, handle_at=? WHERE id=?",
        (status, operator, timex.now_str(), record_id),
    )
    record = get_record(record_id)
    notify.notify_resolution(record, HANDLE_STATES.get(status, status), operator)
    return record


def stats():
    open_count = connection.scalar("SELECT COUNT(1) FROM alert_record WHERE handle_status='open'", default=0)
    critical = connection.scalar(
        "SELECT COUNT(1) FROM alert_record WHERE handle_status='open' AND level='critical'", default=0
    )
    today_prefix = timex.today().strftime("%Y-%m-%d")
    today_count = connection.scalar(
        "SELECT COUNT(1) FROM alert_record WHERE fired_at LIKE ?", (today_prefix + "%",), default=0
    )
    return {
        "open": open_count,
        "critical": critical,
        "today": today_count,
        "rules": connection.scalar("SELECT COUNT(1) FROM alert_rule WHERE status=1", default=0),
        "recent": records(limit=5)["rows"],
    }


def dry_run(rule_id):
    target = rule_repo.get_rule(rule_id)
    if not target:
        raise ValueError("规则不存在")
    outcome = evaluator.evaluate(target)
    detail = outcome.get("detail") or {}
    detail["fired"] = outcome["fired"]
    detail["value"] = outcome["value"]
    detail["threshold"] = outcome["threshold"]
    return detail
