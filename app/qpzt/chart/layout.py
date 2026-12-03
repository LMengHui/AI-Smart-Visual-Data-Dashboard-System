from ..query import dsl

COLS = dsl.GRID_COLS


def _clean(widget, index=0):
    width = int(widget.get("w") or 6)
    height = int(widget.get("h") or 8)
    width = max(2, min(COLS, width))
    height = max(3, min(dsl.MAX_HEIGHT, height))
    x = int(widget.get("x") or 0)
    y = int(widget.get("y") or 0)
    x = max(0, min(COLS - width, x))
    y = max(0, y)
    return {
        "id": widget.get("id") or "w%d" % index,
        "x": x,
        "y": y,
        "w": width,
        "h": height,
    }


def overlaps(first, second):
    if first["x"] + first["w"] <= second["x"] or second["x"] + second["w"] <= first["x"]:
        return False
    if first["y"] + first["h"] <= second["y"] or second["y"] + second["h"] <= first["y"]:
        return False
    return True


def collided(box, others):
    return [item for item in others if item["id"] != box["id"] and overlaps(box, item)]


def repair(widgets):
    layout = [_clean(widget, index) for index, widget in enumerate(widgets)]
    layout.sort(key=lambda item: (item["y"], item["x"]))
    placed = []
    for box in layout:
        guard = 0
        while collided(box, placed) and guard < 200:
            blockers = collided(box, placed)
            box["y"] = max(item["y"] + item["h"] for item in blockers)
            guard += 1
        placed.append(box)
    return placed


def compact(widgets):
    placed = repair(widgets)
    placed.sort(key=lambda item: (item["y"], item["x"]))
    settled = []
    for box in placed:
        guard = 0
        while box["y"] > 0 and guard < 200:
            probe = dict(box)
            probe["y"] = box["y"] - 1
            if collided(probe, settled):
                break
            box["y"] -= 1
            guard += 1
        settled.append(box)
    return settled


def find_slot(widgets, width, height, start=0):
    width = max(2, min(COLS, int(width or 6)))
    height = max(3, int(height or 8))
    layout = repair(widgets)
    candidate = {"id": "__probe__", "x": 0, "y": max(0, int(start or 0)), "w": width, "h": height}
    guard = 0
    while guard < 300:
        hit = None
        for box in layout:
            if overlaps(candidate, box):
                hit = box
                break
        if not hit:
            return {"x": candidate["x"], "y": candidate["y"]}
        candidate["y"] = hit["y"] + hit["h"]
        guard += 1
    return {"x": 0, "y": max([item["y"] + item["h"] for item in layout] or [0])}


def arrange(widgets, order=None):
    order = order or ["kpi", "line", "area", "bar", "pie", "donut", "funnel", "radar", "table", "text"]
    buckets = {}
    for widget in widgets:
        buckets.setdefault(widget.get("type") or "line", []).append(widget)
    sequence = []
    for kind in order:
        sequence.extend(buckets.pop(kind, []))
    for kind in list(buckets.keys()):
        sequence.extend(buckets.pop(kind))
    rows = []
    cursor = 0
    while cursor < len(sequence):
        kind = sequence[cursor].get("type") or "line"
        if kind == "kpi":
            block = [item for item in sequence[cursor : cursor + 4] if (item.get("type") or "") == "kpi"]
            width = max(2, COLS // max(len(block), 1))
            for index, widget in enumerate(block):
                widget["x"] = index * width
                widget["w"] = width
                widget["h"] = max(3, int(widget.get("h") or 3))
                rows.append(widget)
            cursor += len(block)
            continue
        widget = sequence[cursor]
        widget["x"] = 0
        widget["w"] = COLS if kind in ("line", "area", "bar", "stack_bar") else max(4, COLS // 2)
        rows.append(widget)
        cursor += 1
    return compact(rows)


def validate(widgets):
    layout = [_clean(widget, index) for index, widget in enumerate(widgets)]
    errors = []
    for index, box in enumerate(layout):
        for other in layout[index + 1 :]:
            if overlaps(box, other):
                errors.append(
                    {
                        "widget": box["id"],
                        "other": other["id"],
                        "message": "%s 与 %s 在画布上重叠" % (box["id"], other["id"]),
                    }
                )
        if box["x"] + box["w"] > COLS:
            errors.append({"widget": box["id"], "message": "%s 超出右侧边界" % box["id"]})
        if box["y"] + box["h"] > dsl.MAX_HEIGHT:
            errors.append({"widget": box["id"], "message": "%s 超出画布高度" % box["id"]})
    return {"ok": not errors, "errors": errors, "count": len(widgets)}


def metrics(widgets):
    layout = [_clean(widget, index) for index, widget in enumerate(widgets)]
    if not layout:
        return {"count": 0, "height": 0, "fill": 0.0, "rows": 0}
    bottom = max(item["y"] + item["h"] for item in layout)
    area = sum(item["w"] * item["h"] for item in layout)
    capacity = COLS * max(bottom, 1)
    kinds = {}
    for item in layout:
        kinds[item["id"]] = item
    return {
        "count": len(layout),
        "height": bottom,
        "fill": round(area * 100.0 / capacity, 2) if capacity else 0.0,
        "rows": bottom,
    }


def apply(widgets, mode="repair"):
    if mode == "arrange":
        return arrange(widgets)
    if mode == "compact":
        return compact(widgets)
    return repair(widgets)


def merge_into(page, mode="repair"):
    widgets = page.get("widgets") or []
    fixed = apply(widgets, mode)
    index = {item["id"]: item for item in fixed}
    result = []
    for widget in widgets:
        box = index.get(widget.get("id"))
        if not box:
            result.append(widget)
            continue
        item = dict(widget)
        item["x"] = box["x"]
        item["y"] = box["y"]
        item["w"] = box["w"]
        item["h"] = box["h"]
        result.append(item)
    page["widgets"] = result
    return page
