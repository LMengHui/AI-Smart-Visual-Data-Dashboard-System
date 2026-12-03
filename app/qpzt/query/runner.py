import sqlite3
import time

from .. import cache, numfmt, timex
from ..errors import ApiError
from ..expr import evaluator
from ..store import connection
from . import compiler, series


def _rows_from(raw, plan):
    prepared = []
    for row in raw:
        record = {}
        for dim in plan.dimensions:
            record[dim["field"]] = row.get(dim["alias"])
        for measure in plan.measures:
            record[measure["code"]] = numfmt.round_half_up(numfmt.to_float(row.get(measure["alias"])), 4)
        prepared.append(record)
    return prepared


def _apply_formulas(prepared, plan):
    if not prepared or not plan.formulas:
        return
    for formula in plan.formulas:
        tree = formula["tree"]
        for record in prepared:
            def resolver(name, current=record):
                if name in current:
                    return current[name]
                return None

            value = evaluator.safe_evaluate(tree, resolver, 6)
            record[formula["code"]] = None if value is None else numfmt.round_half_up(value, 4)


def _query_once(query, plan, sql, params):
    try:
        raw = connection.query(sql, params)
    except sqlite3.Error as exc:
        raise ApiError("查询执行失败：%s" % exc, 500)
    rows = _rows_from(raw, plan)
    _apply_formulas(rows, plan)
    return rows


def _shift_window(time_part, period, offset):
    start_date = timex.parse_date(time_part["start"])
    end_date = timex.parse_date(time_part["end"])
    if not start_date or not end_date:
        return None
    if period == "month":
        start = timex.add_months(start_date, -offset)
        end = timex.add_months(end_date, -offset)
    elif period == "week":
        start = timex.add_days(start_date, -7 * offset)
        end = timex.add_days(end_date, -7 * offset)
    else:
        start = timex.add_days(start_date, -offset)
        end = timex.add_days(end_date, -offset)
    return {
        "field": time_part["field"],
        "start": start.strftime("%Y-%m-%d"),
        "end": end.strftime("%Y-%m-%d"),
        "period": period,
    }


def execute(query, user_id=None, use_cache=True):
    started = time.time()
    plan = compiler.build_plan(query)
    sql, params, _ = compiler.build_sql(query["dataset_id"], query, plan)
    cache_key = cache.key_of([sql, params])
    if use_cache:
        cached = cache.get(cache_key)
        if cached is not None:
            snapshot = dict(cached)
            snapshot["cached"] = True
            snapshot["cost_ms"] = int((time.time() - started) * 1000)
            return snapshot
    rows = _query_once(query, plan, sql, params)
    time_part = query.get("time")
    if time_part and len(plan.dimensions) == 1 and plan.dimensions[0]["data_type"] == "date":
        rows = series.fill_periods(
            rows, plan.dimensions[0]["field"], time_part["period"], time_part["start"], time_part["end"]
        )
    if query.get("order") and rows and query.get("dimensions"):
        key = "g_key"
        dim_field = plan.dimensions[0]["field"]
        for item in rows:
            item[key] = str(item.get(dim_field) or "")
        rows = sorted(
            rows,
            key=lambda item: numfmt.to_float(item.get(query["order"]["by"])),
            reverse=bool(query["order"]["desc"]),
        )
    compare_meta = None
    compare = query.get("compare")
    if compare and time_part and plan.dimensions:
        shifted = _shift_window(time_part, time_part["period"], compare.get("offset") or 1)
        if shifted:
            previous_query = dict(query)
            previous_query["time"] = shifted
            previous_query["compare"] = None
            previous_plan = compiler.build_plan(previous_query)
            previous_sql, previous_params, _ = compiler.build_sql(
                previous_query["dataset_id"], previous_query, previous_plan
            )
            previous_rows = _query_once(previous_query, previous_plan, previous_sql, previous_params)
            dim_field = plan.dimensions[0]["field"]
            rows = series.compare_rows(rows, previous_rows, query["metrics"], dim_field)
            compare_meta = {
                "mode": compare["mode"],
                "from": shifted["start"],
                "to": shifted["end"],
                "offset": compare.get("offset") or 1,
            }
    codes = query["metrics"]
    result = series.shape(plan, rows, codes)
    result.update(
        {
            "totals": series.totals(rows, codes),
            "row_count": len(rows),
            "sql": sql,
            "params": params,
            "dataset": plan.dataset_name,
            "compare": compare_meta,
            "cached": False,
            "cost_ms": int((time.time() - started) * 1000),
        }
    )
    if plan.dimensions:
        dim_field = plan.dimensions[0]["field"]
        result["x_field"] = dim_field
        result["series"] = series.series_of(rows, dim_field, codes)
    cache.put(cache_key, {key: value for key, value in result.items() if key != "cost_ms"}, 60)
    _log(user_id, query["dataset_id"], query, result["cost_ms"], len(rows))
    return result


def _log(user_id, dataset_id, query, cost_ms, row_count):
    import json

    try:
        connection.execute(
            "INSERT INTO query_log(user_id, dataset_id, dsl_json, cost_ms, row_count, created_at) VALUES(?,?,?,?,?,?)",
            (user_id, dataset_id, json.dumps(query, ensure_ascii=False)[:2000], cost_ms, row_count, timex.now_str()),
        )
    except sqlite3.Error:
        pass


def aggregate_one(query, user_id=None):
    result = execute(query, user_id)
    if not result["rows"]:
        return {"value": 0.0, "rows": [], "cost_ms": result["cost_ms"]}
    code = query["metrics"][0]
    return {
        "value": numfmt.round_half_up(sum(numfmt.to_float(row.get(code)) for row in result["rows"]), 2),
        "rows": result["rows"],
        "cost_ms": result["cost_ms"],
        "sql": result["sql"],
    }


def kpi_value(dataset_id, metric_code, filters=None, time_part=None):
    from . import dsl

    query = dsl.normalize_query(
        {
            "dataset_id": dataset_id,
            "metrics": [metric_code],
            "dimensions": [],
            "filters": filters or [],
            "time": time_part,
        }
    )
    result = execute(query)
    if not result["rows"]:
        return 0.0
    return numfmt.to_float(result["rows"][0].get(metric_code))


def recent_queries(limit=20):
    return connection.query(
        "SELECT q.*, d.name AS dataset_name FROM query_log q LEFT JOIN dataset d ON d.id = q.dataset_id "
        "ORDER BY q.id DESC LIMIT ?",
        (limit,),
    )


def performance():
    rows = connection.query(
        "SELECT COUNT(1) AS total, AVG(cost_ms) AS avg_ms, MAX(cost_ms) AS max_ms, SUM(row_count) AS rows "
        "FROM query_log WHERE created_at >= ?",
        (timex.add_days(timex.today(), -7).strftime("%Y-%m-%d") + " 00:00:00",),
    )
    item = rows[0] if rows else {}
    return {
        "total": item.get("total") or 0,
        "avg_ms": numfmt.round_half_up(item.get("avg_ms") or 0, 1),
        "max_ms": item.get("max_ms") or 0,
        "rows": item.get("rows") or 0,
        "cache": cache.stats(),
    }
