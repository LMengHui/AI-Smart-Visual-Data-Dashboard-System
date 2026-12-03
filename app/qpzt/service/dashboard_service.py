import time

from .. import numfmt
from ..chart import spec as chart_spec
from ..errors import ApiError
from ..query import dsl, runner
from ..store import repo_dashboard, repo_dataset


def widget_data(widget, use_cache=True):
    widget_type = widget.get("type") or "line"
    if widget_type in ("text", "divider"):
        return dict(chart_spec.build({"rows": []}, widget), widget=widget, rows=0, cost_ms=0)
    query_payload = widget.get("query")
    if not query_payload:
        return {
            "option": {"kind": "empty"},
            "meta": {"kind": "empty", "message": "组件还未绑定数据"},
            "widget": widget,
            "rows": 0,
            "cost_ms": 0,
        }
    query = dsl.normalize_query(query_payload)
    query["limit"] = min(int(query.get("limit") or 500), 2000)
    started = time.time()
    result = runner.execute(query, use_cache=use_cache)
    built = chart_spec.build(result, widget)
    built["widget"] = widget
    built["rows"] = result.get("row_count", 0)
    built["cost_ms"] = result.get("cost_ms", int((time.time() - started) * 1000))
    built["dataset"] = result.get("dataset")
    built["totals"] = result.get("totals", {})
    if built.get("meta", {}).get("kind") == "table":
        built["meta"]["rows"] = built["meta"].get("rows", [])[: int((widget.get("options") or {}).get("rows") or 12)]
    return built


def page_payload(dashboard, page_index=0):
    pages = dashboard.get("pages") or []
    if not pages:
        raise ApiError("看板没有页签")
    index = max(0, min(int(page_index), len(pages) - 1))
    page = pages[index]
    data = page.get("dsl") or {}
    widgets = data.get("widgets") or []
    rendered = []
    errors = []
    for widget in widgets:
        try:
            rendered.append(widget_data(widget))
        except ApiError as exc:
            errors.append({"id": widget.get("id"), "title": widget.get("title"), "message": exc.message})
            rendered.append(
                {
                    "option": {"kind": "empty"},
                    "meta": {"kind": "empty", "message": exc.message},
                    "widget": widget,
                    "rows": 0,
                    "cost_ms": 0,
                }
            )
    return {
        "dashboard": {
            "id": dashboard["id"],
            "name": dashboard["name"],
            "status": dashboard["status"],
            "group_code": dashboard["group_code"],
            "updated_at": dashboard["updated_at"],
            "published_at": dashboard.get("published_at"),
        },
        "page": {"id": page["id"], "name": page["name"], "index": index, "canvas": data.get("canvas") or {}},
        "pages": [{"id": item["id"], "name": item["name"], "index": position} for position, item in enumerate(pages)],
        "widgets": rendered,
        "errors": errors,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def screen_payload(dashboard_id, page_index=0):
    dashboard = repo_dashboard.get_dashboard(dashboard_id)
    if not dashboard:
        raise ApiError("看板不存在")
    return page_payload(dashboard, page_index)


def share_payload(token, page_index=0):
    record = repo_dashboard.find_share(token)
    if not record:
        raise ApiError("分享链接无效", 404)
    return screen_payload(record["dashboard_id"], page_index)


def drill_widget(widget, field, value, page_path=None):
    from ..query import drill

    query_payload = widget.get("query") or {}
    query = dsl.normalize_query(query_payload)
    path = list(page_path or [])
    path = drill.push(path, field, value)
    query = drill.apply_path(query, path)
    dataset_id = query["dataset_id"]
    next_level = drill.next_level(dataset_id, field)
    if next_level and next_level["field"] != field:
        query["dimensions"] = [next_level["field"]]
    elif query["dimensions"]:
        query["dimensions"] = query["dimensions"][:]
    enriched = dict(widget)
    enriched["query"] = query
    payload = widget_data(enriched)
    payload["path"] = drill.breadcrumb(path)
    payload["next"] = next_level
    return payload


def quick_metrics(dataset_id, limit=4):
    from ..store import repo_metric

    metrics = repo_metric.dataset_metrics(dataset_id)[:limit]
    dataset = repo_dataset.get_dataset(dataset_id)
    if not dataset:
        return []
    date_fields = [item["field"] for item in dataset.get("fields", []) if item["data_type"] == "date"]
    time_part = None
    if date_fields:
        from .. import timex

        start, end = timex.default_range(30)
        time_part = {"field": date_fields[0], "start": start, "end": end, "period": "day"}
    cards = []
    for metric in metrics:
        query = {
            "dataset_id": dataset_id,
            "metrics": [metric["code"]],
            "dimensions": [],
            "filters": [],
            "time": time_part,
            "limit": 10,
        }
        try:
            result = runner.execute(dsl.normalize_query(query), use_cache=False)
        except ApiError:
            continue
        value = result.get("totals", {}).get(metric["code"], 0)
        cards.append(
            {
                "code": metric["code"],
                "name": metric["name"],
                "text": numfmt.thousands(value, metric["decimals"]),
                "value": value,
                "unit": metric["unit"] or "",
            }
        )
    return cards
