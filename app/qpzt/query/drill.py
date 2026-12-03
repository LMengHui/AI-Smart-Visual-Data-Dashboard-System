from .. import numfmt
from ..errors import ApiError
from ..store import connection, repo_dataset
from . import compiler


def levels(dataset_id):
    rows = connection.query(
        "SELECT * FROM dimension WHERE dataset_id = ? ORDER BY level_index ASC, id ASC", (dataset_id,)
    )
    if rows:
        return [
            {
                "field": item["field"],
                "name": item["name"],
                "code": item["code"],
                "level": item["level_index"],
            }
            for item in rows
        ]
    fallback = []
    for index, field in enumerate(repo_dataset.fields_of(dataset_id)):
        if field["data_type"] == "date":
            fallback.append({"field": field["field"], "name": field["label"], "code": field["field"], "level": 1})
    for field in repo_dataset.dimension_fields(dataset_id):
        if field["data_type"] == "text" and len(fallback) < 5:
            if any(item["field"] == field["field"] for item in fallback):
                continue
            fallback.append(
                {"field": field["field"], "name": field["label"], "code": field["field"], "level": len(fallback) + 1}
            )
    return fallback


def next_level(dataset_id, current_field):
    ordered = levels(dataset_id)
    for index, item in enumerate(ordered):
        if item["field"] == current_field:
            if index + 1 < len(ordered):
                return ordered[index + 1]
            return None
    if ordered:
        return ordered[0]
    return None


def push(path, field, value, label=None):
    item = {"field": field, "value": value, "label": label or str(value)}
    result = [entry for entry in path if entry.get("field") != field]
    result.append(item)
    return result


def apply_path(query, path):
    merged = dict(query)
    filters = list(merged.get("filters") or [])
    for item in path:
        if not item.get("field"):
            continue
        filters.append({"field": item["field"], "op": "eq", "value": item["value"]})
    merged["filters"] = filters
    return merged


def breadcrumb(path):
    return [{"field": item["field"], "value": item["value"], "label": item["label"]} for item in path]


def detail_rows(dataset_id, path, limit=20, offset=0, order_by=None, desc=True, keyword=None):
    dataset = repo_dataset.get_dataset(dataset_id)
    if not dataset:
        raise ApiError("数据集不存在")
    table = dataset["table_name"]
    fields = repo_dataset.fields_of(dataset_id)
    columns = [item["field"] for item in fields]
    clauses = []
    params = []
    for item in path:
        if item["field"] not in columns:
            raise ApiError("下钻字段 %s 不属于该数据集" % item["field"])
        clauses.append("%s = ?" % compiler.quote(item["field"]))
        params.append(item["value"])
    if keyword:
        text_fields = [item["field"] for item in fields if item["data_type"] == "text"][:4]
        if text_fields:
            parts = ["CAST(%s AS TEXT) LIKE ?" % compiler.quote(name) for name in text_fields]
            clauses.append("(" + " OR ".join(parts) + ")")
            params.extend(["%%%s%%" % keyword] * len(text_fields))
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    total = connection.scalar("SELECT COUNT(1) FROM %s%s" % (table, where), params, default=0)
    sql = "SELECT * FROM %s%s" % (table, where)
    if order_by and order_by in columns:
        sql += " ORDER BY %s %s" % (compiler.quote(order_by), "DESC" if desc else "ASC")
    sql += " LIMIT ? OFFSET ?"
    params.extend([int(limit), int(offset)])
    rows = connection.query(sql, params)
    return {
        "columns": [{"field": item["field"], "label": item["label"], "data_type": item["data_type"]} for item in fields],
        "rows": rows,
        "total": total,
        "limit": limit,
        "offset": offset,
        "path": breadcrumb(path),
    }


def distribution(dataset_id, field, metric_code, limit=12):
    from . import runner

    ordered = levels(dataset_id)
    matched = [item for item in ordered if item["field"] == field]
    if not matched:
        raise ApiError("下钻层级中没有字段 %s" % field)
    dataset = repo_dataset.get_dataset(dataset_id, with_fields=False)
    sql = (
        "SELECT %s AS name, SUM(%s) AS value FROM %s GROUP BY %s ORDER BY value DESC LIMIT ?"
        % (
            compiler.quote(field),
            compiler.quote(_metric_field(dataset_id, metric_code)),
            dataset["table_name"],
            compiler.quote(field),
        )
    )
    rows = connection.query(sql, (int(limit),))
    result = []
    for item in rows:
        result.append({"name": str(item["name"] or "未知"), "value": numfmt.round_half_up(item["value"] or 0, 2)})
    return {"field": field, "rows": result, "next": next_level(dataset_id, field)}


def _metric_field(dataset_id, metric_code):
    from ..store import repo_metric

    metric = repo_metric.get_by_code(metric_code)
    if metric and metric["metric_type"] == "atomic" and metric["field"]:
        return metric["field"]
    for item in repo_dataset.metric_fields(dataset_id):
        return item["field"]
    raise ApiError("数据集没有可聚合的数值字段")
