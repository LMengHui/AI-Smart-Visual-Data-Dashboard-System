from .. import numfmt
from . import theme

SERIES_SYMBOLS = {"line": "circle", "area": "circle", "bar": "rect", "stack_bar": "rect"}


def _categories(result):
    field = result.get("x_field")
    if not field:
        return []
    return [str(row.get(field) or "") for row in result.get("rows", [])]


def _values(result, code):
    return [numfmt.round_half_up(numfmt.to_float(row.get(code)), 4) for row in result.get("rows", [])]


def axis_chart(result, widget, kind="line"):
    mode = widget.get("options", {}).get("theme") or "dark"
    colors = theme.palette(mode)
    rows = result.get("rows", [])
    categories = _categories(result)
    measures = result.get("measures", [])
    options = widget.get("options") or {}
    stack = kind == "stack_bar" or options.get("stack")
    series = []
    for index, measure in enumerate(measures):
        code = measure["code"]
        item = {
            "name": measure["name"],
            "type": "bar" if kind in ("bar", "stack_bar") else "line",
            "data": _values(result, code),
            "smooth": bool(options.get("smooth", True)),
            "symbol": SERIES_SYMBOLS.get(kind, "circle"),
            "symbolSize": 5 if kind != "bar" else 0,
            "barMaxWidth": 22,
            "itemStyle": {"color": colors[index % len(colors)], "borderRadius": [3, 3, 0, 0]},
            "emphasis": {"focus": "series"},
        }
        if kind == "area":
            item["areaStyle"] = {"opacity": 0.22, "color": colors[index % len(colors)]}
        if stack:
            item["stack"] = "total"
        if len(categories) <= 12 and kind in ("line", "area"):
            item["label"] = {"show": False}
        series.append(item)
    option = {
        "color": colors,
        "title": theme.title_option(widget.get("title", ""), mode),
        "tooltip": theme.tooltip_style(mode),
        "legend": theme.legend_style(mode),
        "grid": theme.grid(legend=len(measures) > 1),
        "xAxis": dict({"type": "category", "data": categories, "boundaryGap": kind in ("bar", "stack_bar")}, **theme.axis_style(mode)),
        "yAxis": dict({"type": "value", "name": _unit_text(measures)}, **theme.axis_style(mode)),
        "series": series,
        "animationDuration": 500,
    }
    if options.get("zoom") and len(categories) > 20:
        option["dataZoom"] = [
            {"type": "inside", "start": 40, "end": 100},
            {"type": "slider", "height": 14, "bottom": 6, "start": 40, "end": 100, "textStyle": {"color": theme.sub_color(mode)}},
        ]
        option["grid"]["bottom"] = 46
    meta = {
        "kind": kind,
        "categories": len(categories),
        "measures": [item["code"] for item in measures],
        "totals": result.get("totals", {}),
        "empty": not rows,
    }
    return {"option": option, "meta": meta}


def pie_chart(result, widget, donut=False):
    mode = widget.get("options", {}).get("theme") or "dark"
    colors = theme.palette(mode)
    rows = result.get("rows", [])
    measures = result.get("measures", [])
    dimensions = result.get("dimensions", [])
    if not rows or not measures or not dimensions:
        return _empty(widget, mode, "饼图需要 1 个维度与 1 个指标")
    field = dimensions[0]["field"]
    code = measures[0]["code"]
    limit = int((widget.get("options") or {}).get("top") or 8)
    ordered = sorted(rows, key=lambda item: numfmt.to_float(item.get(code)), reverse=True)
    if len(ordered) > limit:
        head = ordered[:limit]
        tail = ordered[limit:]
        head.append({"__group": "其他", code: sum(numfmt.to_float(item.get(code)) for item in tail)})
        ordered = head
    data = []
    total = sum(numfmt.to_float(item.get(code)) for item in ordered)
    for item in ordered:
        label = item.get("__group") or item.get(field) or "未知"
        value = numfmt.round_half_up(numfmt.to_float(item.get(code)), 2)
        data.append(
            {
                "name": str(label),
                "value": value,
                "percent": numfmt.percent(value, total, 1) or 0.0,
            }
        )
    option = {
        "color": colors,
        "title": theme.title_option(widget.get("title", ""), mode, "合计 %s%s" % (theme.formatted(total, 2), measures[0].get("unit") or "")),
        "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)", "textStyle": {"fontSize": 12}},
        "legend": dict(theme.legend_style(mode), type="scroll", orient="vertical", right=8, top=32, bottom=8),
        "series": [
            {
                "type": "pie",
                "radius": ["46%", "68%"] if donut else ["0%", "66%"],
                "center": ["38%", "56%"],
                "avoidLabelOverlap": True,
                "itemStyle": {"borderColor": theme.panel_color(mode), "borderWidth": 2},
                "label": {"show": False},
                "labelLine": {"show": False},
                "data": data,
            }
        ],
        "animationDuration": 500,
    }
    if donut:
        option["graphic"] = [
            {
                "type": "text",
                "left": "34%",
                "top": "50%",
                "style": {
                    "text": theme.compact(total),
                    "fill": theme.text_color(mode),
                    "fontSize": 18,
                    "fontWeight": 600,
                    "textAlign": "center",
                },
            }
        ]
    return {"option": option, "meta": {"kind": "donut" if donut else "pie", "total": total, "slices": len(data)}}


def funnel_chart(result, widget):
    mode = widget.get("options", {}).get("theme") or "dark"
    colors = theme.palette(mode)
    rows = result.get("rows", [])
    measures = result.get("measures", [])
    dimensions = result.get("dimensions", [])
    if not rows or not measures or not dimensions:
        return _empty(widget, mode, "漏斗图需要 1 个维度与 1 个指标")
    field = dimensions[0]["field"]
    code = measures[0]["code"]
    ordered = sorted(rows, key=lambda item: numfmt.to_float(item.get(code)), reverse=True)
    data = [
        {
            "name": str(item.get(field) or "步骤"),
            "value": numfmt.round_half_up(numfmt.to_float(item.get(code)), 2),
        }
        for item in ordered
    ]
    option = {
        "color": colors,
        "title": theme.title_option(widget.get("title", ""), mode),
        "tooltip": {"trigger": "item", "formatter": "{b}: {c}"},
        "legend": dict(theme.legend_style(mode), type="scroll"),
        "series": [
            {
                "type": "funnel",
                "left": "12%",
                "right": "12%",
                "top": 48,
                "bottom": 18,
                "minSize": "22%",
                "maxSize": "94%",
                "sort": "descending",
                "gap": 4,
                "label": {"show": True, "position": "inside", "color": "#0b1220", "fontSize": 12},
                "itemStyle": {"borderWidth": 0},
                "data": data,
            }
        ],
        "animationDuration": 500,
    }
    conversion = None
    if len(data) >= 2 and data[0]["value"]:
        conversion = numfmt.percent(data[-1]["value"], data[0]["value"], 2)
    return {"option": option, "meta": {"kind": "funnel", "steps": len(data), "conversion": conversion}}


def radar_chart(result, widget):
    mode = widget.get("options", {}).get("theme") or "dark"
    colors = theme.palette(mode)
    rows = result.get("rows", [])
    measures = result.get("measures", [])
    dimensions = result.get("dimensions", [])
    if not rows or not measures or not dimensions:
        return _empty(widget, mode, "雷达图需要 1 个维度与至少 1 个指标")
    field = dimensions[0]["field"]
    indicator = []
    for row in rows:
        indicator.append({"name": str(row.get(field) or ""), "max": _radar_max(rows, measures)})
    data = []
    for measure in measures:
        code = measure["code"]
        data.append(
            {
                "name": measure["name"],
                "value": [numfmt.round_half_up(numfmt.to_float(row.get(code)), 2) for row in rows],
            }
        )
    option = {
        "color": colors,
        "title": theme.title_option(widget.get("title", ""), mode),
        "tooltip": {"trigger": "item"},
        "legend": theme.legend_style(mode),
        "radar": {
            "indicator": indicator,
            "center": ["50%", "56%"],
            "radius": "62%",
            "axisName": {"color": theme.sub_color(mode), "fontSize": 11},
            "splitLine": {"lineStyle": {"color": theme.split_color(mode)}},
            "splitArea": {"areaStyle": {"color": ["transparent"]}},
            "axisLine": {"lineStyle": {"color": theme.split_color(mode)}},
        },
        "series": [
            {
                "type": "radar",
                "data": data,
                "symbolSize": 4,
                "areaStyle": {"opacity": 0.18},
            }
        ],
    }
    return {"option": option, "meta": {"kind": "radar", "indicators": len(indicator)}}


def _radar_max(rows, measures):
    peak = 0.0
    for measure in measures:
        for row in rows:
            peak = max(peak, numfmt.to_float(row.get(measure["code"])))
    return numfmt.round_half_up(peak * 1.15 or 1, 2)


def kpi_chart(result, widget):
    mode = widget.get("options", {}).get("theme") or "dark"
    measures = result.get("measures", [])
    rows = result.get("rows", [])
    if not measures:
        return _empty(widget, mode, "指标卡需要 1 个指标")
    code = measures[0]["code"]
    total = numfmt.round_half_up(sum(numfmt.to_float(row.get(code)) for row in rows), 2)
    previous = None
    rate = None
    if rows and ("%s__prev" % code) in rows[0]:
        previous = numfmt.round_half_up(sum(numfmt.to_float(row.get("%s__prev" % code)) for row in rows), 2)
        rate = numfmt.change_rate(total, previous, 2)
    spec = {
        "value": total,
        "text": numfmt.thousands(total, measures[0].get("decimals", 2)),
        "unit": measures[0].get("unit") or "",
        "name": measures[0]["name"],
        "previous": previous,
        "rate": rate,
        "points": len(rows),
    }
    return {"option": {"kind": "kpi"}, "meta": spec}


def table_chart(result, widget):
    mode = widget.get("options", {}).get("theme") or "dark"
    dimensions = result.get("dimensions", [])
    measures = result.get("measures", [])
    rows = result.get("rows", [])
    limit = int((widget.get("options") or {}).get("rows") or 12)
    columns = [{"key": item["field"], "label": item["label"], "align": "left"} for item in dimensions]
    for measure in measures:
        columns.append(
            {
                "key": measure["code"],
                "label": measure["name"],
                "align": "right",
                "unit": measure.get("unit") or "",
            }
        )
    body = []
    for row in rows[:limit]:
        record = {}
        for item in dimensions:
            record[item["field"]] = row.get(item["field"])
        for measure in measures:
            record[measure["code"]] = numfmt.thousands(
                numfmt.to_float(row.get(measure["code"])), measure.get("decimals", 2)
            )
        body.append(record)
    return {
        "option": {"kind": "table"},
        "meta": {"kind": "table", "columns": columns, "rows": body, "total": len(rows), "theme": mode},
    }


def text_chart(widget):
    content = (widget.get("options") or {}).get("content") or widget.get("title") or ""
    return {
        "option": {"kind": "text"},
        "meta": {"text": content, "align": (widget.get("options") or {}).get("align") or "left"},
    }


def divider_chart(widget):
    return {
        "option": {"kind": "divider"},
        "meta": {"style": (widget.get("options") or {}).get("style") or "solid"},
    }


def _empty(widget, mode, message):
    return {
        "option": {
            "title": {
                "text": message,
                "left": "center",
                "top": "middle",
                "textStyle": {"color": theme.sub_color(mode), "fontSize": 12, "fontWeight": 400},
            }
        },
        "meta": {"kind": "empty", "message": message},
    }


def _unit_text(measures):
    units = [item.get("unit") for item in measures if item.get("unit")]
    return units[0] if units else ""


def build(result, widget):
    widget_type = widget.get("type") or "line"
    options = widget.get("options") or {}
    if widget_type == "line":
        return axis_chart(result, widget, "line")
    if widget_type == "area":
        return axis_chart(result, widget, "area")
    if widget_type == "bar":
        return axis_chart(result, widget, "bar")
    if widget_type == "stack_bar":
        return axis_chart(result, widget, "stack_bar")
    if widget_type == "pie":
        return pie_chart(result, widget, False)
    if widget_type == "donut":
        return pie_chart(result, widget, True)
    if widget_type == "funnel":
        return funnel_chart(result, widget)
    if widget_type == "radar":
        return radar_chart(result, widget)
    if widget_type == "kpi":
        return kpi_chart(result, widget)
    if widget_type == "table":
        return table_chart(result, widget)
    if widget_type == "text":
        return text_chart(widget)
    if widget_type == "divider":
        return divider_chart(widget)
    return _empty(widget, options.get("theme") or "dark", "组件类型 %s 暂不支持" % widget_type)


def summary_for(result, widget):
    spec = build(result, widget)
    meta = dict(spec.get("meta") or {})
    meta["rows"] = result.get("row_count", 0)
    meta["cost_ms"] = result.get("cost_ms", 0)
    meta["dataset"] = result.get("dataset", "")
    return meta
