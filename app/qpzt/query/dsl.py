import re
import uuid

from ..errors import ValidationFailed

CHART_TYPES = (
    "line",
    "area",
    "bar",
    "stack_bar",
    "pie",
    "donut",
    "funnel",
    "radar",
    "kpi",
    "table",
    "text",
    "divider",
)

FILTER_OPS = ("eq", "ne", "in", "not_in", "gt", "gte", "lt", "lte", "like", "between")

PERIODS = ("day", "week", "month")

IDENTITY = re.compile(r"^[a-zA-Z_\u4e00-\u9fa5][0-9a-zA-Z_\u4e00-\u9fa5]{0,47}$")

GRID_COLS = 12
MAX_HEIGHT = 60
MAX_WIDGETS = 40


def new_id(prefix="w"):
    return "%s%s" % (prefix, uuid.uuid4().hex[:10])


def _require(condition, message, fields=None):
    if not condition:
        raise ValidationFailed(message, fields or [])


def normalize_time(payload):
    if not payload:
        return None
    field = payload.get("field") or ""
    start = payload.get("start") or ""
    end = payload.get("end") or ""
    period = payload.get("period") or "day"
    _require(field and IDENTITY.match(field), "时间字段不合法", ["time.field"])
    _require(start and end, "时间范围必须完整", ["time.start", "time.end"])
    _require(period in PERIODS, "时间粒度只能是日、周、月", ["time.period"])
    return {"field": field, "start": start, "end": end, "period": period}


def normalize_filters(payload):
    result = []
    for item in payload or []:
        field = (item.get("field") or "").strip()
        operator = item.get("op") or "eq"
        value = item.get("value")
        if not field:
            continue
        _require(IDENTITY.match(field), "筛选字段不合法", ["filters"])
        _require(operator in FILTER_OPS, "筛选操作符不支持：%s" % operator, ["filters"])
        if operator in ("in", "not_in"):
            if isinstance(value, str):
                value = [part for part in value.split(",") if part != ""]
            value = list(value or [])
            if not value:
                continue
        elif operator == "between":
            if not isinstance(value, (list, tuple)) or len(value) != 2:
                continue
            value = [value[0], value[1]]
        else:
            if value is None or value == "":
                continue
        result.append({"field": field, "op": operator, "value": value})
    return result


def normalize_query(payload):
    payload = payload or {}
    dataset_id = int(payload.get("dataset_id") or 0)
    _require(dataset_id > 0, "查询必须指定数据集", ["dataset_id"])
    metrics = []
    for code in payload.get("metrics") or []:
        code = str(code or "").strip()
        if code and code not in metrics:
            _require(IDENTITY.match(code), "指标编码不合法：%s" % code, ["metrics"])
            metrics.append(code)
    dimensions = []
    for name in payload.get("dimensions") or []:
        name = str(name or "").strip()
        if name and name not in dimensions:
            _require(IDENTITY.match(name), "维度字段不合法：%s" % name, ["dimensions"])
            dimensions.append(name)
    limit = payload.get("limit")
    try:
        limit = int(limit) if limit is not None else 500
    except (TypeError, ValueError):
        limit = 500
    limit = max(1, min(limit, 5000))
    order = payload.get("order") or {}
    normalized_order = None
    if order.get("by"):
        normalized_order = {"by": order["by"], "desc": bool(order.get("desc", True))}
    compare = payload.get("compare") or {}
    normalized_compare = None
    if compare.get("mode") in ("mom", "yoy"):
        normalized_compare = {"mode": compare["mode"], "offset": int(compare.get("offset", 1))}
    return {
        "dataset_id": dataset_id,
        "metrics": metrics,
        "dimensions": dimensions,
        "filters": normalize_filters(payload.get("filters")),
        "time": normalize_time(payload.get("time")),
        "order": normalized_order,
        "limit": limit,
        "compare": normalized_compare,
    }


def normalize_widget(payload, index=0):
    payload = payload or {}
    widget_type = payload.get("type") or "line"
    _require(widget_type in CHART_TYPES, "不支持的组件类型：%s" % widget_type, ["type"])
    width = int(payload.get("w") or 6)
    height = int(payload.get("h") or 8)
    x = int(payload.get("x") or 0)
    y = int(payload.get("y") or 0)
    width = max(2, min(GRID_COLS, width))
    height = max(3, min(MAX_HEIGHT, height))
    x = max(0, min(GRID_COLS - width, x))
    y = max(0, y)
    widget = {
        "id": payload.get("id") or new_id(),
        "type": widget_type,
        "title": payload.get("title") or "未命名组件",
        "x": x,
        "y": y,
        "w": width,
        "h": height,
        "query": normalize_query(payload.get("query")) if payload.get("query") else None,
        "options": payload.get("options") or {},
        "z": int(payload.get("z", index)),
    }
    return widget


def normalize_page(payload):
    payload = payload or {}
    canvas = payload.get("canvas") or {}
    widgets = []
    used = set()
    for index, item in enumerate(payload.get("widgets") or []):
        widget = normalize_widget(item, index)
        if widget["id"] in used:
            widget["id"] = new_id()
        used.add(widget["id"])
        widgets.append(widget)
    _require(len(widgets) <= MAX_WIDGETS, "单个页面最多 %d 个组件" % MAX_WIDGETS, ["widgets"])
    return {
        "canvas": {
            "width": int(canvas.get("width") or 1920),
            "height": int(canvas.get("height") or 1080),
            "cols": GRID_COLS,
            "row_height": int(canvas.get("row_height") or 24),
            "background": canvas.get("background") or "#0f1c2e",
            "theme": canvas.get("theme") or "dark",
        },
        "widgets": widgets,
        "filters": payload.get("filters") or [],
        "refresh_seconds": int(payload.get("refresh_seconds") or 0),
    }


def empty_page(name="第 1 页"):
    return normalize_page(
        {
            "canvas": {"width": 1920, "height": 1080},
            "widgets": [],
        }
    ) | {"name": name}


def collide(target, others):
    left = target["x"]
    right = target["x"] + target["w"]
    top = target["y"]
    bottom = target["y"] + target["h"]
    for item in others:
        if item.get("id") == target.get("id"):
            continue
        if right <= item["x"] or left >= item["x"] + item["w"]:
            continue
        if bottom <= item["y"] or top >= item["y"] + item["h"]:
            continue
        return item
    return None


def push_down(widgets, target):
    ordered = sorted(widgets, key=lambda item: (item["y"], item["x"]))
    moving = False
    for item in ordered:
        if item["id"] == target["id"]:
            moving = True
            continue
        if not moving:
            continue
        overlap_x = item["x"] < target["x"] + target["w"] and item["x"] + item["w"] > target["x"]
        if overlap_x and item["y"] < target["y"] + target["h"]:
            item["y"] = target["y"] + target["h"]
    return ordered


def widget_by_id(page, widget_id):
    for item in page.get("widgets", []):
        if item["id"] == widget_id:
            return item
    return None
