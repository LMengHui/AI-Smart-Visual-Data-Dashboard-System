from .. import numfmt, timex
from ..alert import service as alert_service
from ..query import dsl, quality, runner
from ..store import repo_dataset, repo_metric
from .. import cache

MAX_ITEMS = 6


def _date_field(dataset_id):
    for item in repo_dataset.fields_of(dataset_id):
        if item.get("data_type") == "date":
            return item["field"]
    return ""


def _metric_of(dataset_id):
    metrics = repo_metric.atomic_metrics(dataset_id)
    if not metrics:
        return []
    return [item["code"] for item in metrics]


def _window(days, offset=0):
    end = timex.add_days(timex.today(), -int(offset))
    start = timex.add_days(end, -int(days) + 1)
    return {"start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d")}


def _series(dataset_id, code, field, days, offset=0):
    window = _window(days, offset)
    query = dsl.normalize_query(
        {
            "dataset_id": dataset_id,
            "metrics": [code],
            "dimensions": [field],
            "time": {"field": field, "start": window["start"], "end": window["end"], "period": "day"},
            "limit": 400,
        }
    )
    return runner.execute(query, use_cache=True)


def _value_of(result, code):
    return numfmt.to_float((result.get("totals") or {}).get(code))


def _spread(rows, code):
    values = [numfmt.to_float(row.get(code)) for row in rows or []]
    if not values:
        return {"mean": 0.0, "std": 0.0, "best": None, "worst": None}
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    best = max(rows, key=lambda item: numfmt.to_float(item.get(code)))
    worst = min(rows, key=lambda item: numfmt.to_float(item.get(code)))
    return {
        "mean": round(mean, 4),
        "std": round(variance ** 0.5, 4),
        "best": round(numfmt.to_float(best.get(code)), 2),
        "worst": round(numfmt.to_float(worst.get(code)), 2),
    }


def _dimension_share(dataset_id, code, field, dim_field, days):
    window = _window(days, 0)
    query = dsl.normalize_query(
        {
            "dataset_id": dataset_id,
            "metrics": [code],
            "dimensions": [dim_field],
            "time": {"field": field, "start": window["start"], "end": window["end"], "period": "day"},
            "limit": 60,
        }
    )
    result = runner.execute(query, use_cache=True)
    rows = result.get("rows") or []
    total = sum(numfmt.to_float(row.get(code)) for row in rows)
    if not total:
        return None
    best = max(rows, key=lambda item: numfmt.to_float(item.get(code)))
    share = numfmt.to_float(best.get(code)) * 100.0 / total
    return {"key": str(best.get(dim_field)), "share": round(share, 2), "total": round(total, 2)}


def _level(rate, threshold=10.0):
    if abs(rate) >= threshold * 2:
        return "critical"
    if abs(rate) >= threshold:
        return "warn"
    return "info"


def metric_insight(dataset_id, code, days=30):
    dataset = repo_dataset.get_dataset(dataset_id, with_fields=False)
    if not dataset:
        return []
    field = _date_field(dataset_id)
    if not field:
        return []
    current = _series(dataset_id, code, field, days, 0)
    previous = _series(dataset_id, code, field, days, days)
    now_value = _value_of(current, code)
    before_value = _value_of(previous, code)
    rate = numfmt.change_rate(now_value, before_value) or 0.0
    items = []
    direction = "增长" if rate > 0 else "下滑" if rate < 0 else "持平"
    items.append(
        {
            "kind": "change",
            "level": _level(rate),
            "dataset": dataset["name"],
            "metric": code,
            "title": "%s 近 %d 天%s %s%%" % (_metric_name(dataset_id, code), days, direction, abs(rate)),
            "text": "本期 %s，上期 %s"
            % (numfmt.thousands(now_value, 0), numfmt.thousands(before_value, 0)),
            "value": round(rate, 2),
        }
    )
    rows = current.get("rows") or []
    spread = _spread(rows, code)
    if spread["mean"]:
        volatility = spread["std"] / spread["mean"]
        if volatility >= 0.35:
            items.append(
                {
                    "kind": "volatility",
                    "level": "warn",
                    "dataset": dataset["name"],
                    "metric": code,
                    "title": "%s 波动偏大" % _metric_name(dataset_id, code),
                    "text": "日均 %s，最高 %s，最低 %s，离散系数 %.2f"
                    % (
                        numfmt.thousands(spread["mean"], 0),
                        numfmt.thousands(spread["best"], 0),
                        numfmt.thousands(spread["worst"], 0),
                        volatility,
                    ),
                    "value": round(volatility, 2),
                }
            )
    dims = [item["field"] for item in repo_dataset.dimension_fields(dataset_id)]
    dims = [item for item in dims if item != field][:2]
    for dim_field in dims:
        share = _dimension_share(dataset_id, code, field, dim_field, days)
        if not share:
            continue
        if share["share"] >= 40:
            items.append(
                {
                    "kind": "structure",
                    "level": "warn" if share["share"] >= 55 else "info",
                    "dataset": dataset["name"],
                    "metric": code,
                    "title": "%s 集中度偏高" % _label(dataset_id, dim_field),
                    "text": "%s 贡献 %.1f%%，合计 %s，需关注单点依赖"
                    % (share["key"], share["share"], numfmt.thousands(share["total"], 0)),
                    "value": share["share"],
                }
            )
    return items


def _metric_name(dataset_id, code):
    item = repo_metric.get_by_code(code)
    if item:
        return item["name"]
    return code


def _label(dataset_id, field):
    for item in repo_dataset.fields_of(dataset_id):
        if item["field"] == field:
            return item["label"] or field
    return field


def dataset_insights(dataset_id, days=30):
    dataset = repo_dataset.get_dataset(dataset_id, with_fields=False)
    if not dataset:
        return {"items": [], "text": "数据集不存在"}
    codes = _metric_of(dataset_id)[:3]
    items = []
    for code in codes:
        items.extend(metric_insight(dataset_id, code, days))
    weight = {"critical": 0, "warn": 1, "info": 2}
    items.sort(key=lambda item: weight.get(item["level"], 3))
    items = items[:MAX_ITEMS]
    return {
        "dataset": {"id": dataset_id, "name": dataset["name"]},
        "days": days,
        "items": items,
        "text": render(items),
    }


def render(items):
    if not items:
        return "经营指标在所选区间内保持平稳，暂无需要特别关注的信号"
    sentences = []
    for item in items[:4]:
        sentences.append(item["title"] + "，" + item["text"])
    return "；".join(sentences)


def overview(days=30):
    cached = cache.get(cache.key_of(["insight", "overview", days]))
    if cached:
        return cached
    datasets = repo_dataset.list_datasets()
    items = []
    for dataset in datasets:
        codes = _metric_of(dataset["id"])[:2]
        for code in codes:
            items.extend(metric_insight(dataset["id"], code, days))
    weight = {"critical": 0, "warn": 1, "info": 2}
    items.sort(key=lambda item: weight.get(item["level"], 3))
    alerts = alert_service.stats()
    quality_rows = quality.overview()
    items = items[:MAX_ITEMS]
    summary = {
        "items": items,
        "text": render(items),
        "alerts": {"open": alerts.get("open") or 0, "today": alerts.get("today") or 0},
        "quality": {"average": quality_rows["average"], "checked": quality_rows["checked"]},
        "days": days,
        "generated_at": timex.now_str(),
    }
    cache.put(cache.key_of(["insight", "overview", days]), summary, 60)
    return summary
