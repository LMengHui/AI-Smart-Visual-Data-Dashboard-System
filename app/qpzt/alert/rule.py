import json

from .. import timex
from ..errors import ApiError
from ..store import connection, repo_dataset, repo_metric

CONDITIONS = ("threshold", "mom", "yoy", "volatility", "streak")
OPERATORS = (">", ">=", "<", "<=", "=")
LEVELS = ("info", "warn", "critical")


def normalize_scope(payload, dataset_id):
    payload = payload or {}
    fields = repo_dataset.fields_of(dataset_id)
    date_fields = [item["field"] for item in fields if item["data_type"] == "date"]
    field = payload.get("field") or (date_fields[0] if date_fields else "")
    if not field:
        raise ApiError("数据集缺少日期字段，无法配置告警")
    period = payload.get("period") or "day"
    if period not in ("day", "week", "month"):
        raise ApiError("告警周期只能是日、周、月")
    window = int(payload.get("window") or 14)
    window = max(3, min(window, 180))
    filters = []
    for item in payload.get("filters") or []:
        if item.get("field") and item.get("value") not in (None, ""):
            filters.append({"field": item["field"], "op": item.get("op") or "eq", "value": item["value"]})
    return {"field": field, "period": period, "window": window, "filters": filters}


def normalize(payload):
    metric_id = int(payload.get("metric_id") or 0)
    metric = repo_metric.get_metric(metric_id)
    if not metric:
        raise ApiError("请选择有效的指标")
    condition_type = payload.get("condition_type") or "threshold"
    if condition_type not in CONDITIONS:
        raise ApiError("不支持的告警条件 %s" % condition_type)
    operator = payload.get("operator") or ">"
    if operator not in OPERATORS:
        raise ApiError("比较符只能是 >、>=、<、<=、=")
    level = payload.get("level") or "warn"
    if level not in LEVELS:
        raise ApiError("告警级别不合法")
    try:
        threshold = float(payload.get("threshold") or 0)
    except (TypeError, ValueError):
        raise ApiError("阈值必须是数字")
    scope = normalize_scope(payload.get("scope") or {}, metric["dataset_id"])
    return {
        "name": (payload.get("name") or "").strip() or "%s 异常监控" % metric["name"],
        "metric_id": metric_id,
        "metric_code": metric["code"],
        "scope_json": json.dumps(scope, ensure_ascii=False),
        "condition_type": condition_type,
        "operator": operator,
        "threshold": threshold,
        "level": level,
        "silence_min": max(1, int(payload.get("silence_min") or 60)),
        "window_n": max(2, int(payload.get("window_n") or 3)),
        "receivers": payload.get("receivers") or "",
        "status": int(payload.get("status", 1)),
    }


def list_rules(keyword=None, level=None, status=None):
    sql = (
        "SELECT r.*, m.name AS metric_name, m.unit AS unit, d.name AS dataset_name, d.id AS dataset_id "
        "FROM alert_rule r LEFT JOIN metric m ON m.id = r.metric_id LEFT JOIN dataset d ON d.id = m.dataset_id WHERE 1=1"
    )
    params = []
    if keyword:
        sql += " AND (r.name LIKE ? OR m.name LIKE ?)"
        params.extend(["%%%s%%" % keyword, "%%%s%%" % keyword])
    if level:
        sql += " AND r.level = ?"
        params.append(level)
    if status is not None:
        sql += " AND r.status = ?"
        params.append(int(status))
    sql += " ORDER BY r.id DESC"
    rows = connection.query(sql, params)
    for row in rows:
        row["scope"] = json.loads(row.get("scope_json") or "{}")
        row["level_text"] = {"info": "提示", "warn": "警告", "critical": "严重"}.get(row["level"], row["level"])
        row["open_records"] = connection.scalar(
            "SELECT COUNT(1) FROM alert_record WHERE rule_id=? AND handle_status='open'", (row["id"],), default=0
        )
    return rows


def get_rule(rule_id):
    row = connection.one(
        "SELECT r.*, m.name AS metric_name, d.name AS dataset_name FROM alert_rule r "
        "LEFT JOIN metric m ON m.id = r.metric_id LEFT JOIN dataset d ON d.id = m.dataset_id WHERE r.id = ?",
        (rule_id,),
    )
    if row:
        row["scope"] = json.loads(row.get("scope_json") or "{}")
    return row


def create_rule(payload):
    data = normalize(payload)
    rule_id = connection.insert(
        "INSERT INTO alert_rule(name, metric_id, metric_code, scope_json, condition_type, operator, threshold, level, silence_min, window_n, receivers, status, created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            data["name"],
            data["metric_id"],
            data["metric_code"],
            data["scope_json"],
            data["condition_type"],
            data["operator"],
            data["threshold"],
            data["level"],
            data["silence_min"],
            data["window_n"],
            data["receivers"],
            data["status"],
            timex.now_str(),
        ),
    )
    return get_rule(rule_id)


def update_rule(rule_id, payload):
    current = get_rule(rule_id)
    if not current:
        return None
    merged = dict(current)
    merged.update(payload)
    merged["metric_id"] = payload.get("metric_id", current["metric_id"])
    if "scope" in payload:
        merged["scope"] = payload["scope"]
    data = normalize(merged)
    connection.execute(
        "UPDATE alert_rule SET name=?, metric_id=?, metric_code=?, scope_json=?, condition_type=?, operator=?, threshold=?, level=?, silence_min=?, window_n=?, receivers=?, status=? WHERE id=?",
        (
            data["name"],
            data["metric_id"],
            data["metric_code"],
            data["scope_json"],
            data["condition_type"],
            data["operator"],
            data["threshold"],
            data["level"],
            data["silence_min"],
            data["window_n"],
            data["receivers"],
            data["status"],
            rule_id,
        ),
    )
    return get_rule(rule_id)


def toggle_rule(rule_id, status):
    connection.execute("UPDATE alert_rule SET status=? WHERE id=?", (int(status), rule_id))
    return get_rule(rule_id)


def delete_rule(rule_id):
    connection.execute("DELETE FROM alert_record WHERE rule_id=?", (rule_id,))
    connection.execute("DELETE FROM alert_rule WHERE id=?", (rule_id,))
    return True


def active_rules():
    return [get_rule(row["id"]) for row in connection.query("SELECT id FROM alert_rule WHERE status = 1")]


def last_fired(rule_id):
    return connection.one(
        "SELECT * FROM alert_record WHERE rule_id=? ORDER BY id DESC LIMIT 1", (rule_id,)
    )
