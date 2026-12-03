import math

from .. import numfmt
from ..errors import ApiError
from . import dsl, runner


def to_points(rows, field, code):
    points = []
    for row in rows or []:
        key = row.get(field)
        if key is None:
            continue
        points.append({"key": str(key), "value": numfmt.to_float(row.get(code))})
    return points


def moving_average(values, window):
    window = max(1, int(window))
    result = []
    for index in range(len(values)):
        start = max(0, index - window + 1)
        block = values[start : index + 1]
        result.append(round(sum(block) / len(block), 4))
    return result


def linear_fit(values):
    count = len(values)
    if count < 2:
        return {"slope": 0.0, "intercept": values[0] if values else 0.0, "r2": 0.0}
    mean_x = (count - 1) / 2.0
    mean_y = sum(values) / count
    numerator = 0.0
    denominator = 0.0
    for index, value in enumerate(values):
        numerator += (index - mean_x) * (value - mean_y)
        denominator += (index - mean_x) ** 2
    slope = numerator / denominator if denominator else 0.0
    intercept = mean_y - slope * mean_x
    residual = 0.0
    total = 0.0
    for index, value in enumerate(values):
        estimate = intercept + slope * index
        residual += (value - estimate) ** 2
        total += (value - mean_y) ** 2
    r2 = 0.0 if not total else max(0.0, 1 - residual / total)
    return {
        "slope": round(slope, 4),
        "intercept": round(intercept, 4),
        "r2": round(r2, 4),
        "residual_std": round(math.sqrt(residual / count), 4) if count else 0.0,
    }


def statistics(values):
    count = len(values)
    if not count:
        return {"count": 0, "mean": 0.0, "std": 0.0, "cv": 0.0, "min": 0.0, "max": 0.0, "median": 0.0}
    mean = sum(values) / count
    variance = sum((value - mean) ** 2 for value in values) / count
    std = math.sqrt(variance)
    ordered = sorted(values)
    middle = count // 2
    if count % 2:
        median = ordered[middle]
    else:
        median = (ordered[middle - 1] + ordered[middle]) / 2.0
    return {
        "count": count,
        "mean": round(mean, 4),
        "std": round(std, 4),
        "cv": round(std / mean, 4) if mean else 0.0,
        "min": round(min(values), 4),
        "max": round(max(values), 4),
        "median": round(median, 4),
    }


def seasonal_index(values, period=7):
    period = max(2, int(period))
    if len(values) < period * 2:
        return []
    buckets = [[] for _ in range(period)]
    for index, value in enumerate(values):
        buckets[index % period].append(value)
    mean = sum(values) / len(values) if values else 0.0
    result = []
    for index, block in enumerate(buckets):
        if not block or not mean:
            result.append({"index": index, "ratio": 0.0})
            continue
        result.append({"index": index, "ratio": round(sum(block) / len(block) / mean, 4)})
    return result


def forecast_values(values, horizon=7, method="linear"):
    horizon = max(1, min(int(horizon), 60))
    if not values:
        return []
    if method == "mean":
        base = sum(values) / len(values)
        return [round(base, 4) for _ in range(horizon)]
    if method == "moving":
        window = min(len(values), 7)
        base = sum(values[-window:]) / window
        return [round(base, 4) for _ in range(horizon)]
    fit = linear_fit(values)
    start = len(values)
    return [round(fit["intercept"] + fit["slope"] * (start + step), 4) for step in range(horizon)]


def band(values, prediction, method="linear"):
    if not values or not prediction:
        return []
    if method == "linear":
        fit = linear_fit(values)
        spread = fit.get("residual_std") or 0.0
    else:
        spread = statistics(values)["std"]
    result = []
    for step, value in enumerate(prediction):
        widen = spread * math.sqrt(step + 1)
        result.append(
            {
                "value": round(value, 2),
                "low": round(value - widen, 2),
                "high": round(value + widen, 2),
            }
        )
    return result


def detect_changes(values, threshold=2.0):
    if len(values) < 4:
        return []
    differences = []
    for index in range(1, len(values)):
        differences.append(values[index] - values[index - 1])
    stat = statistics(differences)
    if not stat["std"]:
        return []
    result = []
    for index, delta in enumerate(differences):
        score = abs(delta) / stat["std"]
        if score >= threshold:
            result.append(
                {
                    "index": index + 1,
                    "delta": round(delta, 4),
                    "score": round(score, 2),
                    "direction": "up" if delta > 0 else "down",
                }
            )
    return result


def describe(points, prediction, stat, fit):
    if not points:
        return "所选区间没有可分析的数据"
    first = points[0]["value"]
    last = points[-1]["value"]
    rate = numfmt.change_rate(last, first) or 0.0
    trend = "上升" if rate > 0 else "下降" if rate < 0 else "持平"
    parts = [
        "共 %d 个时间点，首期 %s，末期 %s，整体%s %s%%"
        % (len(points), numfmt.thousands(first, 0), numfmt.thousands(last, 0), trend, abs(rate))
    ]
    if fit.get("r2", 0) >= 0.5:
        parts.append("线性拟合度 %.2f，趋势较稳定" % fit["r2"])
    else:
        parts.append("线性拟合度仅 %.2f，序列波动较大" % fit.get("r2", 0))
    if stat["cv"] >= 0.5:
        parts.append("离散系数 %.2f，需要结合业务节点解释波动" % stat["cv"])
    if prediction:
        parts.append("按当前趋势推算下期约 %s" % numfmt.thousands(prediction[0], 0))
    return "，".join(parts)


def analyze(payload):
    payload = payload or {}
    query = dsl.normalize_query(
        {
            "dataset_id": payload.get("dataset_id"),
            "metrics": payload.get("metrics"),
            "dimensions": payload.get("dimensions"),
            "filters": payload.get("filters"),
            "time": payload.get("time"),
            "limit": payload.get("limit") or 400,
        }
    )
    if not query["dimensions"]:
        raise ApiError("预测需要按时间维度聚合")
    result = runner.execute(query, use_cache=True)
    field = query["dimensions"][0]
    code = query["metrics"][0]
    points = to_points(result.get("rows"), field, code)
    if len(points) < 3:
        raise ApiError("数据点不足，至少需要 3 个时间点才能做趋势分析")
    values = [item["value"] for item in points]
    method = str(payload.get("method") or "linear")
    horizon = int(payload.get("horizon") or 7)
    stat = statistics(values)
    fit = linear_fit(values)
    prediction = forecast_values(values, horizon, method)
    interval = band(values, prediction, method)
    trend_points = moving_average(values, int(payload.get("smooth") or 3))
    changes = detect_changes(values, float(payload.get("threshold") or 2.0))
    forecast_rows = []
    for index, item in enumerate(interval):
        forecast_rows.append(
            {
                "key": "T+%d" % (index + 1),
                "value": item["value"],
                "low": item["low"],
                "high": item["high"],
            }
        )
    return {
        "dataset": result.get("dataset") or "",
        "field": field,
        "metric": code,
        "metric_name": (result.get("measures") or [{}])[0].get("name") or code,
        "unit": (result.get("measures") or [{}])[0].get("unit") or "",
        "points": points,
        "smooth": [round(value, 2) for value in trend_points],
        "summary": stat,
        "fit": fit,
        "seasonal": seasonal_index(values, int(payload.get("season") or 7)),
        "prediction": forecast_rows,
        "changes": changes,
        "text": describe(points, [item["value"] for item in forecast_rows], stat, fit),
        "cost_ms": result.get("cost_ms") or 0,
    }


def quick_trend(dataset_id, code, field, days=30):
    start = _day_offset(days - 1)
    query = dsl.normalize_query(
        {
            "dataset_id": dataset_id,
            "metrics": [code],
            "dimensions": [field],
            "time": {"field": field, "start": start, "end": _day_offset(0), "period": "day"},
        }
    )
    result = runner.execute(query, use_cache=True)
    points = to_points(result.get("rows"), field, code)
    values = [item["value"] for item in points]
    fit = linear_fit(values)
    return {
        "points": points,
        "fit": fit,
        "summary": statistics(values),
        "direction": "up" if fit["slope"] > 0 else "down" if fit["slope"] < 0 else "flat",
    }


def _day_offset(days):
    from .. import timex

    return timex.add_days(timex.today(), -int(days))


def accuracy(payload):
    payload = payload or {}
    query = dsl.normalize_query(
        {
            "dataset_id": payload.get("dataset_id"),
            "metrics": payload.get("metrics"),
            "dimensions": payload.get("dimensions"),
            "filters": payload.get("filters"),
            "time": payload.get("time"),
            "limit": payload.get("limit") or 400,
        }
    )
    result = runner.execute(query, use_cache=True)
    field = query["dimensions"][0]
    code = query["metrics"][0]
    points = to_points(result.get("rows"), field, code)
    values = [item["value"] for item in points]
    window = int(payload.get("window") or 7)
    if len(values) <= window + 2:
        raise ApiError("样本不足，无法回测")
    errors = []
    hits = 0
    for index in range(window, len(values)):
        history = values[:index]
        predicted = forecast_values(history, 1, "linear")[0]
        actual = values[index]
        deviation = abs(predicted - actual)
        errors.append(deviation)
        if actual and deviation / max(abs(actual), 1e-6) <= 0.1:
            hits += 1
    mean_error = sum(errors) / len(errors) if errors else 0.0
    return {
        "samples": len(errors),
        "mae": round(mean_error, 2),
        "hit_rate": round(hits * 100.0 / len(errors), 2) if errors else 0.0,
        "window": window,
    }
