from .. import numfmt
from ..errors import ApiError
from ..store import repo_dataset
from . import dsl, runner

MAX_COLUMNS = 14
OTHERS = "其他"


def normalize(payload):
    payload = payload or {}
    dataset_id = int(payload.get("dataset_id") or 0)
    if dataset_id <= 0:
        raise ApiError("透视分析必须指定数据集")
    metrics = []
    for code in payload.get("metrics") or []:
        code = str(code or "").strip()
        if code and code not in metrics:
            metrics.append(code)
    if not metrics:
        raise ApiError("透视分析至少需要一个指标")
    if len(metrics) > 3:
        metrics = metrics[:3]
    row_field = str(payload.get("row_field") or "").strip()
    col_field = str(payload.get("col_field") or "").strip()
    if not row_field or not col_field:
        raise ApiError("透视分析需要同时指定行维度与列维度")
    if row_field == col_field:
        raise ApiError("行维度与列维度不能相同")
    metric = str(payload.get("metric") or metrics[0]).strip()
    if metric not in metrics:
        metric = metrics[0]
    return {
        "dataset_id": dataset_id,
        "metrics": metrics,
        "metric": metric,
        "row_field": row_field,
        "col_field": col_field,
        "filters": payload.get("filters") or [],
        "time": payload.get("time"),
        "row_limit": int(payload.get("row_limit") or 12),
        "col_limit": int(payload.get("col_limit") or 10),
        "share": bool(payload.get("share")),
    }


def _fields_of(dataset_id):
    return {item["field"]: item for item in repo_dataset.fields_of(dataset_id)}


def _label(fields, name):
    item = fields.get(name)
    if not item:
        return name
    return item.get("label") or name


def _query(payload):
    query = {
        "dataset_id": payload["dataset_id"],
        "metrics": payload["metrics"],
        "dimensions": [payload["row_field"], payload["col_field"]],
        "filters": payload.get("filters") or [],
        "time": payload.get("time"),
        "order": None,
        "limit": 5000,
        "compare": None,
    }
    return runner.execute(dsl.normalize_query(query), use_cache=True)


def build(payload):
    config = normalize(payload)
    result = _query(config)
    fields = _fields_of(config["dataset_id"])
    rows = result.get("rows") or []
    metric = config["metric"]
    row_totals = {}
    col_totals = {}
    cells = {}
    for item in rows:
        row_key = str(item.get(config["row_field"]))
        col_key = str(item.get(config["col_field"]))
        value = numfmt.to_float(item.get(metric))
        cells[(row_key, col_key)] = value
        row_totals[row_key] = row_totals.get(row_key, 0.0) + value
        col_totals[col_key] = col_totals.get(col_key, 0.0) + value
    row_keys = [key for key, _ in sorted(row_totals.items(), key=lambda pair: pair[1], reverse=True)]
    col_keys = [key for key, _ in sorted(col_totals.items(), key=lambda pair: pair[1], reverse=True)]
    row_overflow = max(0, len(row_keys) - config["row_limit"])
    col_overflow = max(0, len(col_keys) - config["col_limit"])
    kept_rows = row_keys[: config["row_limit"]]
    kept_cols = col_keys[: config["col_limit"]]
    trimmed_rows = row_keys[config["row_limit"]:]
    trimmed_cols = col_keys[config["col_limit"]:]
    if trimmed_rows:
        kept_rows.append(OTHERS)
    if trimmed_cols:
        kept_cols.append(OTHERS)

    def value_of(row_key, col_key):
        if row_key == OTHERS and col_key == OTHERS:
            return sum(cells.get((row, col), 0.0) for row in trimmed_rows for col in trimmed_cols)
        if row_key == OTHERS:
            return sum(cells.get((row, col_key), 0.0) for row in trimmed_rows)
        if col_key == OTHERS:
            return sum(cells.get((row_key, col), 0.0) for col in trimmed_cols)
        return cells.get((row_key, col_key), 0.0)

    grand = sum(cells.values())
    table_rows = []
    for row_key in kept_rows:
        line = {"key": row_key, "values": []}
        for col_key in kept_cols:
            amount = value_of(row_key, col_key)
            share = amount * 100.0 / grand if grand else 0.0
            line["values"].append({"amount": round(amount, 2), "share": round(share, 2)})
        total = sum(entry["amount"] for entry in line["values"])
        line["total"] = round(total, 2)
        line["share"] = round(total * 100.0 / grand, 2) if grand else 0.0
        table_rows.append(line)
    column_totals = []
    for index, col_key in enumerate(kept_cols):
        amount = sum(entry["values"][index]["amount"] for entry in table_rows)
        column_totals.append({"key": col_key, "total": round(amount, 2)})
    header = [
        {"key": "key", "label": _label(fields, config["row_field"]), "align": "left"},
    ]
    for col_key in kept_cols:
        header.append({"key": "c_" + col_key, "label": col_key, "align": "right", "unit": _unit(fields, metric)})
    header.append({"key": "total", "label": "合计", "align": "right", "unit": _unit(fields, metric)})
    body = []
    for line in table_rows:
        item = {"key": line["key"], "total": line["total"], "_share": line["share"]}
        for index, col_key in enumerate(kept_cols):
            item["c_" + col_key] = line["values"][index]["amount"]
        body.append(item)
    return {
        "dataset": result.get("dataset") or "",
        "metric": metric,
        "metric_label": _label(fields, metric),
        "unit": _unit(fields, metric),
        "row_field": config["row_field"],
        "row_label": _label(fields, config["row_field"]),
        "col_field": config["col_field"],
        "col_label": _label(fields, config["col_field"]),
        "columns": header,
        "rows": body,
        "column_keys": kept_cols,
        "column_totals": column_totals,
        "grand": round(grand, 2),
        "row_overflow": row_overflow,
        "col_overflow": col_overflow,
        "cost_ms": result.get("cost_ms") or 0,
        "row_count": len(rows),
    }


def _unit(fields, name):
    item = fields.get(name)
    if not item:
        return ""
    for key in ("unit", "quantity_unit"):
        value = item.get(key)
        if value:
            return value
    return ""


def matrix(payload):
    data = build(payload)
    data["matrix"] = [
        {
            "key": row["key"],
            "total": row["total"],
            "cells": [row.get("c_" + key) for key in data["column_keys"]],
        }
        for row in data["rows"]
    ]
    data.pop("columns", None)
    data.pop("rows", None)
    return data


def summary(payload):
    data = build(payload)
    body = data["rows"]
    if not body:
        return {"text": "当前口径下没有可透视的数据", "highlights": []}
    top = body[0]
    highlights = []
    highlights.append(
        "%s 中 %s 最高的是 %s，合计 %s%s，占整体的 %.1f%%"
        % (
            data["row_label"],
            data["metric_label"],
            top["key"],
            numfmt.thousands(top["total"], 0),
            data["unit"],
            top["_share"],
        )
    )
    if len(body) > 1:
        second = body[1]
        gap = top["total"] - second["total"]
        highlights.append(
            "第二名 %s 为 %s%s，与首位相差 %s%s" % (second["key"], numfmt.thousands(second["total"], 0), data["unit"], numfmt.thousands(gap, 0), data["unit"])
        )
    column_totals = sorted(data["column_totals"], key=lambda item: item["total"], reverse=True)
    if column_totals:
        best = column_totals[0]
        highlights.append("%s 维度里 %s 贡献最多，合计 %s%s" % (data["col_label"], best["key"], numfmt.thousands(best["total"], 0), data["unit"]))
    if data["row_overflow"] or data["col_overflow"]:
        highlights.append("已折叠 %d 行与 %d 列尾部数据，可缩小时间范围查看完整明细" % (data["row_overflow"], data["col_overflow"]))
    return {"text": "；".join(highlights), "highlights": highlights, "grand": data["grand"]}


def top_cells(payload, limit=8):
    config = normalize(payload)
    result = _query(config)
    metric = config["metric"]
    items = []
    for item in result.get("rows") or []:
        items.append(
            {
                "row": str(item.get(config["row_field"])),
                "column": str(item.get(config["col_field"])),
                "amount": round(numfmt.to_float(item.get(metric)), 2),
            }
        )
    items.sort(key=lambda entry: entry["amount"], reverse=True)
    return {"cells": items[:limit], "total": len(items)}


def export_rows(payload):
    data = build(payload)
    header = [data["row_label"]] + data["column_keys"] + ["合计"]
    rows = []
    for item in data["rows"]:
        line = [item["key"]]
        line.extend([item.get("c_" + key) for key in data["column_keys"]])
        line.append(item["total"])
        rows.append(line)
    return {"header": header, "rows": rows, "title": "%s × %s 透视" % (data["row_label"], data["col_label"])}
