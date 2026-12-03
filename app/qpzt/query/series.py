from .. import numfmt, timex


def measure_meta(plan, codes):
    result = []
    index = {item["code"]: item for item in plan.measures}
    for item in plan.formulas:
        index[item["code"]] = item
    for code in codes:
        item = index.get(code)
        if not item:
            continue
        result.append(
            {
                "code": code,
                "name": item["name"],
                "unit": item.get("unit") or "",
                "decimals": int(item.get("decimals") or 2),
                "type": item.get("metric_type") or "atomic",
            }
        )
    return result


def dimension_meta(plan):
    return [
        {"field": item["field"], "label": item["label"], "data_type": item["data_type"]}
        for item in plan.dimensions
    ]


def shape(plan, rows, codes):
    return {
        "dimensions": dimension_meta(plan),
        "measures": measure_meta(plan, codes),
        "rows": rows,
    }


def numeric_columns(rows, codes):
    result = {}
    for code in codes:
        result[code] = [numfmt.to_float(row.get(code)) for row in rows]
    return result


def totals(rows, codes):
    values = {}
    for code in codes:
        values[code] = numfmt.round_half_up(sum(numfmt.to_float(row.get(code)) for row in rows), 2)
    return values


def peak(rows, code):
    if not rows:
        return None
    best = max(rows, key=lambda item: numfmt.to_float(item.get(code)))
    return {"value": numfmt.round_half_up(numfmt.to_float(best.get(code)), 2), "key": best.get("__key")}


def sort_rows(rows, code, desc=True, key_field=None):
    field = key_field or code
    return sorted(rows, key=lambda item: numfmt.to_float(item.get(field)), reverse=desc)


def top_n(rows, code, limit, others="其他"):
    if limit <= 0 or len(rows) <= limit:
        return rows
    ordered = sort_rows(rows, code, True, code)
    head = ordered[:limit]
    tail = ordered[limit:]
    if not tail:
        return head
    merged = dict(tail[0])
    for name in merged.keys():
        if name == code:
            continue
        if isinstance(tail[0].get(name), (int, float)):
            merged[name] = sum(numfmt.to_float(item.get(name)) for item in tail)
        else:
            merged[name] = others
    if "name" in merged:
        merged["name"] = others
    if "__key" in merged:
        merged["__key"] = others
    return head + [merged]


def fill_periods(rows, field, period, start, end, zero_value=0.0):
    if not start or not end:
        return rows
    start_date = timex.parse_date(start)
    end_date = timex.parse_date(end)
    if not start_date or not end_date:
        return rows
    start_key = timex.period_key(start_date, period)
    end_key = timex.period_key(end_date, period)
    keys = timex.key_range(start_key, end_key, period)
    if len(keys) > 400:
        return rows
    existing = {str(row.get(field)): row for row in rows}
    filled = []
    template = dict(rows[0]) if rows else {}
    for key in keys:
        if key in existing:
            filled.append(existing[key])
            continue
        blank = dict(template)
        blank[field] = key
        for name, value in list(blank.items()):
            if name == field:
                continue
            blank[name] = zero_value if isinstance(value, (int, float)) else value
        filled.append(blank)
    return filled


def with_share(rows, code, dimension):
    total = sum(numfmt.to_float(row.get(code)) for row in rows)
    result = []
    for row in rows:
        item = dict(row)
        item["__share"] = numfmt.percent(numfmt.to_float(row.get(code)), total, 2) or 0.0
        item["__label"] = str(row.get(dimension) or "")
        result.append(item)
    return result


def cumulative(rows, code):
    running = 0.0
    result = []
    for row in rows:
        running += numfmt.to_float(row.get(code))
        item = dict(row)
        item[code] = numfmt.round_half_up(running, 2)
        result.append(item)
    return result


def compare_rows(current, previous, codes, key_field):
    index = {str(item.get(key_field)): item for item in previous}
    result = []
    for row in current:
        item = dict(row)
        matched = index.get(str(row.get(key_field)))
        for code in codes:
            old = numfmt.to_float(matched.get(code)) if matched else 0.0
            new = numfmt.to_float(row.get(code))
            item["%s__prev" % code] = numfmt.round_half_up(old, 2)
            item["%s__rate" % code] = numfmt.change_rate(new, old, 2)
        result.append(item)
    return result


def series_of(rows, field, codes):
    result = []
    for row in rows:
        entry = {"key": str(row.get(field) or "")}
        for code in codes:
            entry[code] = numfmt.round_half_up(numfmt.to_float(row.get(code)), 2)
        result.append(entry)
    return result


def summarize(rows, codes, dimension=None):
    values = totals(rows, codes)
    summary = {"totals": values, "count": len(rows)}
    if dimension and rows:
        ranked = sort_rows(rows, codes[0], True, codes[0])
        summary["top"] = {
            "label": str(ranked[0].get(dimension) or ""),
            "value": numfmt.round_half_up(numfmt.to_float(ranked[0].get(codes[0])), 2),
        }
    return summary
