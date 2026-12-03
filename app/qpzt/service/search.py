from .. import timex
from ..store import connection

LIMIT = 6


def _like(keyword):
    return "%%%s%%" % keyword


def _score(title, code, keyword):
    title = title or ""
    code = code or ""
    lower = keyword.lower()
    if title.lower() == lower or code.lower() == lower:
        return 100
    if title.lower().startswith(lower) or code.lower().startswith(lower):
        return 80
    if lower in title.lower() or lower in code.lower():
        return 60
    return 30


def _datasets(keyword):
    rows = connection.query(
        "SELECT id, code, name, group_code, row_count FROM dataset WHERE name LIKE ? OR code LIKE ? ORDER BY id LIMIT ?",
        (_like(keyword), _like(keyword), LIMIT),
    )
    result = []
    for row in rows:
        result.append(
            {
                "group": "数据集",
                "title": row["name"],
                "code": row["code"],
                "desc": "%s 条记录" % (row.get("row_count") or 0),
                "route": "#/datasets",
                "score": _score(row["name"], row["code"], keyword),
            }
        )
    return result


def _metrics(keyword):
    rows = connection.query(
        "SELECT id, code, name, unit, metric_type FROM metric WHERE name LIKE ? OR code LIKE ? ORDER BY id LIMIT ?",
        (_like(keyword), _like(keyword), LIMIT),
    )
    result = []
    for row in rows:
        result.append(
            {
                "group": "指标",
                "title": row["name"],
                "code": row["code"],
                "desc": "%s · 单位 %s" % (row.get("metric_type") or "", row.get("unit") or "-"),
                "route": "#/metrics",
                "score": _score(row["name"], row["code"], keyword),
            }
        )
    return result


def _dashboards(keyword):
    rows = connection.query(
        "SELECT id, code, name, status FROM dashboard WHERE name LIKE ? OR code LIKE ? ORDER BY id LIMIT ?",
        (_like(keyword), _like(keyword), LIMIT),
    )
    result = []
    for row in rows:
        result.append(
            {
                "group": "看板",
                "title": row["name"],
                "code": row["code"],
                "desc": "状态 %s" % (row.get("status") or "draft"),
                "route": "#/designer/%d" % row["id"],
                "score": _score(row["name"], row["code"], keyword),
            }
        )
    return result


def _alerts(keyword):
    rows = connection.query(
        "SELECT id, name, metric_code, level FROM alert_rule WHERE name LIKE ? ORDER BY id LIMIT ?",
        (_like(keyword), LIMIT),
    )
    result = []
    for row in rows:
        result.append(
            {
                "group": "告警规则",
                "title": row["name"],
                "code": row.get("metric_code") or "",
                "desc": "级别 %s" % (row.get("level") or ""),
                "route": "#/alerts",
                "score": _score(row["name"], row.get("metric_code"), keyword),
            }
        )
    return result


def _reports(keyword):
    rows = connection.query(
        "SELECT id, name, dashboard_id, period FROM report_task WHERE name LIKE ? ORDER BY id LIMIT ?",
        (_like(keyword), LIMIT),
    )
    result = []
    for row in rows:
        result.append(
            {
                "group": "报表任务",
                "title": row["name"],
                "code": "task-%d" % row["id"],
                "desc": "周期 %s" % (row.get("period") or ""),
                "route": "#/reports",
                "score": _score(row["name"], "", keyword),
            }
        )
    return result


def _logs(keyword):
    rows = connection.query(
        "SELECT id, account, action, module, target, created_at FROM op_log WHERE action LIKE ? OR target LIKE ? ORDER BY id DESC LIMIT ?",
        (_like(keyword), _like(keyword), LIMIT),
    )
    result = []
    for row in rows:
        result.append(
            {
                "group": "操作日志",
                "title": row.get("action") or "",
                "code": row.get("account") or "",
                "desc": "%s · %s" % (row.get("module") or "", row.get("created_at") or ""),
                "route": "#/audit",
                "score": _score(row.get("action"), row.get("account"), keyword),
            }
        )
    return result


def _fields(keyword):
    rows = connection.query(
        "SELECT f.id, f.field, f.label, f.data_type, d.name AS dataset_name "
        "FROM dataset_field f LEFT JOIN dataset d ON d.id = f.dataset_id "
        "WHERE f.label LIKE ? OR f.field LIKE ? ORDER BY f.dataset_id, f.id LIMIT ?",
        (_like(keyword), _like(keyword), LIMIT),
    )
    result = []
    for row in rows:
        result.append(
            {
                "group": "字段",
                "title": row.get("label") or row.get("field"),
                "code": row.get("field"),
                "desc": "%s · %s" % (row.get("dataset_name") or "", row.get("data_type") or "text"),
                "route": "#/datasets",
                "score": _score(row.get("label"), row.get("field"), keyword),
            }
        )
    return result


def _pages(keyword):
    rows = connection.query(
        "SELECT p.id, p.name, p.dashboard_id, d.name AS dashboard_name, d.code "
        "FROM dashboard_page p LEFT JOIN dashboard d ON d.id = p.dashboard_id "
        "WHERE p.name LIKE ? ORDER BY p.dashboard_id, p.sort_no LIMIT ?",
        (_like(keyword), LIMIT),
    )
    result = []
    for row in rows:
        result.append(
            {
                "group": "看板页签",
                "title": row.get("name") or "未命名页签",
                "code": row.get("code") or "",
                "desc": "所属看板 %s" % (row.get("dashboard_name") or ""),
                "route": "#/designer/" + str(row.get("code") or row.get("dashboard_id")),
                "score": _score(row.get("name"), row.get("code"), keyword),
            }
        )
    return result


GROUPS = (
    ("数据集", _datasets),
    ("指标", _metrics),
    ("字段", _fields),
    ("看板", _dashboards),
    ("看板页签", _pages),
    ("告警规则", _alerts),
    ("报表任务", _reports),
    ("操作日志", _logs),
)


def run(keyword, limit=6):
    keyword = str(keyword or "").strip()
    if not keyword:
        return {"keyword": "", "groups": [], "total": 0, "generated_at": timex.now_str()}
    groups = []
    total = 0
    for name, loader in GROUPS:
        rows = loader(keyword)
        rows.sort(key=lambda item: item["score"], reverse=True)
        rows = rows[: max(1, int(limit))]
        if not rows:
            continue
        total += len(rows)
        groups.append({"name": name, "rows": rows, "count": len(rows)})
    groups.sort(key=lambda item: item["count"], reverse=True)
    return {"keyword": keyword, "groups": groups, "total": total, "generated_at": timex.now_str()}


def hints():
    rows = []
    for table, field, label in (
        ("dataset", "name", "数据集"),
        ("metric", "name", "指标"),
        ("dashboard", "name", "看板"),
        ("alert_rule", "name", "告警规则"),
    ):
        items = connection.query("SELECT %s AS name FROM %s ORDER BY id LIMIT 4" % (field, table))
        for item in items:
            if item.get("name"):
                rows.append({"label": label, "value": item["name"]})
    return rows
