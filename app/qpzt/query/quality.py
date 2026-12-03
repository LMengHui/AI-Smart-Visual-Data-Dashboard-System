import json

from .. import numfmt, timex
from ..errors import ApiError
from ..store import connection, repo_dataset, repo_setting

STORE_PREFIX = "quality"


def _quote(name):
    return '"%s"' % str(name).replace('"', '""')


def _table(dataset_id):
    table = repo_dataset.table_of(dataset_id)
    if not table:
        raise ApiError("数据集不存在或尚未完成落库")
    return table


def _total(table):
    value = connection.scalar("SELECT COUNT(1) FROM %s" % table, default=0)
    return int(value or 0)


def _filled(table, field):
    sql = "SELECT COUNT(%s) FROM %s" % (_quote(field), table)
    return int(connection.scalar(sql, default=0) or 0)


def _blank(table, field):
    column = _quote(field)
    sql = "SELECT COUNT(1) FROM %s WHERE %s IS NULL OR TRIM(CAST(%s AS TEXT)) = ''" % (table, column, column)
    return int(connection.scalar(sql, default=0) or 0)


def _distinct(table, field):
    sql = "SELECT COUNT(DISTINCT %s) FROM %s" % (_quote(field), table)
    return int(connection.scalar(sql, default=0) or 0)


def _number(value):
    if value is None:
        return 0.0
    return numfmt.to_float(value)


def base_stats(table, field):
    return {
        "rows": _total(table),
        "filled": _filled(table, field),
        "blank": _blank(table, field),
        "distinct": _distinct(table, field),
    }


def numeric_stats(table, field):
    column = _quote(field)
    row = connection.one(
        "SELECT MIN(%s) AS low, MAX(%s) AS high, AVG(%s) AS mean, SUM(%s) AS total, SUM(%s * %s) AS square FROM %s"
        % (column, column, column, column, column, column, table)
    )
    row = row or {}
    count = _filled(table, field)
    low = _number(row.get("low"))
    high = _number(row.get("high"))
    mean = _number(row.get("mean"))
    total = _number(row.get("total"))
    square = _number(row.get("square"))
    variance = 0.0
    if count > 1 and square:
        variance = max(0.0, square / count - mean * mean)
    deviation = variance ** 0.5
    negatives = 0
    if low < 0:
        sql = "SELECT COUNT(1) FROM %s WHERE %s < 0" % (table, column)
        negatives = int(connection.scalar(sql, default=0) or 0)
    zeros = 0
    sql = "SELECT COUNT(1) FROM %s WHERE %s = 0" % (table, column)
    zeros = int(connection.scalar(sql, default=0) or 0)
    return {
        "count": count,
        "min": round(low, 4),
        "max": round(high, 4),
        "mean": round(mean, 4),
        "total": round(total, 4),
        "std": round(deviation, 4),
        "negatives": negatives,
        "zeros": zeros,
        "spread": round(high - low, 4),
    }


def top_values(table, field, limit=6):
    column = _quote(field)
    sql = (
        "SELECT COALESCE(CAST(%s AS TEXT), '（空）') AS label, COUNT(1) AS amount FROM %s "
        "GROUP BY %s ORDER BY amount DESC LIMIT ?" % (column, table, column)
    )
    rows = connection.query(sql, (int(limit),))
    total = _total(table) or 1
    result = []
    for row in rows:
        amount = int(row.get("amount") or 0)
        result.append(
            {
                "label": row.get("label") or "",
                "count": amount,
                "share": round(amount * 100.0 / total, 2),
            }
        )
    return result


def date_span(table, field):
    column = _quote(field)
    row = connection.one(
        "SELECT MIN(%s) AS first_day, MAX(%s) AS last_day FROM %s" % (column, column, table)
    )
    row = row or {}
    first_day = str(row.get("first_day") or "")
    last_day = str(row.get("last_day") or "")
    days = 0
    if first_day and last_day:
        try:
            start = timex.parse_date(first_day)
            end = timex.parse_date(last_day)
            days = (end - start).days + 1
        except Exception:
            days = 0
    return {"first": first_day, "last": last_day, "days": days}


def profile_field(dataset_id, field):
    table = _table(dataset_id)
    fields = repo_dataset.fields_of(dataset_id)
    target = None
    for item in fields:
        if item["field"] == field:
            target = item
            break
    if not target:
        raise ApiError("字段 %s 不属于该数据集" % field)
    profile = {
        "field": field,
        "label": target.get("label") or field,
        "data_type": target.get("data_type") or "text",
        "is_dim": bool(target.get("is_dim")),
        "is_metric": bool(target.get("is_metric")),
    }
    profile.update(base_stats(table, field))
    rows = profile["rows"] or 1
    profile["blank_rate"] = round(profile["blank"] * 100.0 / rows, 2)
    profile["unique_rate"] = round(profile["distinct"] * 100.0 / rows, 2)
    data_type = profile["data_type"]
    if data_type in ("int", "float"):
        profile["numeric"] = numeric_stats(table, field)
    if data_type == "date":
        profile["span"] = date_span(table, field)
    if profile["distinct"] <= 60:
        profile["top"] = top_values(table, field)
    return profile


def _field_issues(profile):
    issues = []
    label = profile["label"]
    if profile["blank_rate"] >= 30:
        issues.append(
            {
                "level": "critical",
                "field": profile["field"],
                "title": "%s 空值率过高" % label,
                "detail": "空值 %d 条，占 %.1f%%，聚合结果可能偏低" % (profile["blank"], profile["blank_rate"]),
                "suggest": "回查来源表格，补齐缺失列或改用其他字段替代",
            }
        )
    elif profile["blank_rate"] >= 5:
        issues.append(
            {
                "level": "warn",
                "field": profile["field"],
                "title": "%s 存在少量空值" % label,
                "detail": "空值 %d 条，占 %.1f%%" % (profile["blank"], profile["blank_rate"]),
                "suggest": "确认空值是业务真实缺失还是导入截断",
            }
        )
    if profile["is_dim"] and profile["distinct"] <= 1 and profile["rows"] > 20:
        issues.append(
            {
                "level": "warn",
                "field": profile["field"],
                "title": "%s 取值单一" % label,
                "detail": "全部记录仅 %d 种取值，作为分组维度没有区分度" % profile["distinct"],
                "suggest": "改用其他维度，或在导入时保留更细的分组字段",
            }
        )
    if profile["is_dim"] and profile["distinct"] > 200:
        issues.append(
            {
                "level": "info",
                "field": profile["field"],
                "title": "%s 基数偏高" % label,
                "detail": "共 %d 种取值，直接分组会生成大量碎片" % profile["distinct"],
                "suggest": "先按上级维度汇总，再用下钻查看明细",
            }
        )
    numeric = profile.get("numeric")
    if numeric and profile["is_metric"]:
        if numeric["negatives"]:
            issues.append(
                {
                    "level": "warn",
                    "field": profile["field"],
                    "title": "%s 出现负值" % label,
                    "detail": "负值 %d 条，最小值 %s" % (numeric["negatives"], numfmt.thousands(numeric["min"])),
                    "suggest": "核对冲账、退款等业务场景，必要时在指标里加过滤条件",
                }
            )
        if numeric["count"] and numeric["zeros"] * 100.0 / max(numeric["count"], 1) > 40:
            issues.append(
                {
                    "level": "info",
                    "field": profile["field"],
                    "title": "%s 零值偏多" % label,
                    "detail": "零值 %d 条，占比超过四成" % numeric["zeros"],
                    "suggest": "确认零值是否为无业务发生，图表可考虑过滤零值",
                }
            )
        if numeric["mean"] and numeric["std"] > abs(numeric["mean"]) * 3:
            issues.append(
                {
                    "level": "warn",
                    "field": profile["field"],
                    "title": "%s 波动过大" % label,
                    "detail": "标准差 %s 超过均值的 3 倍" % numfmt.thousands(numeric["std"]),
                    "suggest": "检查是否存在极端值，必要时改用中位数或分档展示",
                }
            )
    span = profile.get("span")
    if span and span["days"] and span["days"] > 730:
        issues.append(
            {
                "level": "info",
                "field": profile["field"],
                "title": "%s 跨度过长" % label,
                "detail": "覆盖 %d 天，最早 %s，最晚 %s" % (span["days"], span["first"], span["last"]),
                "suggest": "看板默认近 30 天，历史数据建议单独做趋势复盘",
            }
        )
    return issues


def _score(issues):
    score = 100
    for item in issues:
        if item["level"] == "critical":
            score -= 18
        elif item["level"] == "warn":
            score -= 8
        else:
            score -= 3
    return max(0, min(100, score))


def _grade(score):
    if score >= 90:
        return "优秀"
    if score >= 75:
        return "良好"
    if score >= 60:
        return "一般"
    return "需整改"


def audit_dataset(dataset_id):
    dataset = repo_dataset.get_dataset(dataset_id, with_fields=False)
    if not dataset:
        raise ApiError("数据集不存在")
    table = _table(dataset_id)
    fields = repo_dataset.fields_of(dataset_id)
    profiles = []
    issues = []
    for item in fields:
        profile = profile_field(dataset_id, item["field"])
        profiles.append(profile)
        issues.extend(_field_issues(profile))
    score = _score(issues)
    critical = len([item for item in issues if item["level"] == "critical"])
    warn = len([item for item in issues if item["level"] == "warn"])
    report = {
        "dataset": {"id": dataset_id, "name": dataset["name"], "code": dataset["code"], "table": table},
        "rows": profiles[0]["rows"] if profiles else 0,
        "fields": len(fields),
        "score": score,
        "grade": _grade(score),
        "critical": critical,
        "warn": warn,
        "issues": issues,
        "profiles": profiles,
        "generated_at": timex.now_str(),
    }
    return report


def summary_of(report):
    parts = [
        "%s 共 %d 条记录、%d 个字段，质量评分 %d 分（%s）"
        % (report["dataset"]["name"], report["rows"], report["fields"], report["score"], report["grade"])
    ]
    if report["critical"]:
        parts.append("其中 %d 项严重问题需要优先处理" % report["critical"])
    elif report["warn"]:
        parts.append("存在 %d 项需要关注的提示" % report["warn"])
    else:
        parts.append("未发现明显问题，可直接用于看板取数")
    return "，".join(parts)


def save_report(report):
    key = "%s:%d" % (STORE_PREFIX, report["dataset"]["id"])
    payload = {
        "score": report["score"],
        "grade": report["grade"],
        "critical": report["critical"],
        "warn": report["warn"],
        "rows": report["rows"],
        "fields": report["fields"],
        "issues": report["issues"][:20],
        "generated_at": report["generated_at"],
    }
    repo_setting.put(key, json.dumps(payload, ensure_ascii=False))
    return payload


def last_report(dataset_id):
    raw = repo_setting.get("%s:%d" % (STORE_PREFIX, dataset_id))
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return None


def overview():
    rows = []
    for dataset in repo_dataset.list_datasets():
        cached = last_report(dataset["id"])
        if cached:
            rows.append(
                {
                    "id": dataset["id"],
                    "name": dataset["name"],
                    "group": dataset.get("group_name") or dataset.get("group_code") or "",
                    "score": cached["score"],
                    "grade": cached["grade"],
                    "critical": cached["critical"],
                    "warn": cached["warn"],
                    "generated_at": cached["generated_at"],
                }
            )
        else:
            rows.append(
                {
                    "id": dataset["id"],
                    "name": dataset["name"],
                    "group": dataset.get("group_name") or dataset.get("group_code") or "",
                    "score": None,
                    "grade": "未体检",
                    "critical": 0,
                    "warn": 0,
                    "generated_at": "",
                }
            )
    scored = [item for item in rows if item["score"] is not None]
    average = round(sum(item["score"] for item in scored) * 1.0 / len(scored), 1) if scored else 0
    return {"rows": rows, "average": average, "checked": len(scored), "total": len(rows)}


def field_issues(dataset_id, field=None):
    report = audit_dataset(dataset_id)
    issues = report["issues"]
    if field:
        issues = [item for item in issues if item["field"] == field]
    return {"issues": issues, "score": report["score"], "grade": report["grade"]}


def rank_problems(payload):
    dataset_ids = payload.get("dataset_ids") or []
    collected = []
    if not dataset_ids:
        for dataset in repo_dataset.list_datasets():
            dataset_ids.append(dataset["id"])
    for dataset_id in dataset_ids:
        report = audit_dataset(int(dataset_id))
        for item in report["issues"]:
            item = dict(item)
            item["dataset"] = report["dataset"]["name"]
            item["score"] = report["score"]
            collected.append(item)
    weight = {"critical": 0, "warn": 1, "info": 2}
    collected.sort(key=lambda item: weight.get(item["level"], 3))
    return {"rows": collected[:60], "total": len(collected)}
