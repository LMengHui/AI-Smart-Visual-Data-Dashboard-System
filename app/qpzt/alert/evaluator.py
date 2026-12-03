import json

from .. import numfmt, timex
from ..query import dsl, runner
from ..store import repo_dataset, repo_metric


class AlertSkip(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def _compare(left, operator, right):
    if operator == ">":
        return left > right
    if operator == ">=":
        return left >= right
    if operator == "<":
        return left < right
    if operator == "<=":
        return left <= right
    if operator == "=":
        return abs(left - right) < 1e-6
    return False


def _window(scope):
    period = scope.get("period") or "day"
    window = int(scope.get("window") or 14)
    end = timex.today()
    if period == "month":
        start = timex.add_months(end, -window)
    elif period == "week":
        start = timex.add_days(end, -7 * window)
    else:
        start = timex.add_days(end, -window)
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


def build_query(rule):
    metric = repo_metric.get_metric(rule["metric_id"])
    if not metric:
        raise AlertSkip("指标已被删除")
    scope = rule.get("scope") or json.loads(rule.get("scope_json") or "{}")
    dataset_id = metric["dataset_id"]
    fields = repo_dataset.fields_of(dataset_id)
    date_field = scope.get("field") or ""
    if not date_field:
        for item in fields:
            if item["data_type"] == "date":
                date_field = item["field"]
                break
    if not date_field:
        raise AlertSkip("数据集缺少日期字段")
    start, end = _window(scope)
    query = {
        "dataset_id": dataset_id,
        "metrics": [metric["code"]],
        "dimensions": [date_field],
        "filters": scope.get("filters") or [],
        "time": {"field": date_field, "start": start, "end": end, "period": scope.get("period") or "day"},
        "limit": 400,
    }
    return dsl.normalize_query(query), metric, date_field


def sample_series(rule):
    query, metric, date_field = build_query(rule)
    result = runner.execute(query, use_cache=True)
    points = []
    for row in result.get("rows", []):
        value = row.get(metric["code"])
        points.append({"key": str(row.get(date_field) or ""), "value": numfmt.to_float(value)})
    points.sort(key=lambda item: item["key"])
    return points, metric


def evaluate(rule):
    points, metric = sample_series(rule)
    if not points:
        raise AlertSkip("时间范围内没有数据")
    values = [item["value"] for item in points]
    latest = values[-1]
    previous = values[-2] if len(values) >= 2 else 0.0
    condition = rule["condition_type"]
    operator = rule["operator"]
    threshold = float(rule["threshold"] or 0)
    detail = {
        "metric": metric["name"],
        "unit": metric.get("unit") or "",
        "latest_key": points[-1]["key"],
        "latest_value": numfmt.round_half_up(latest, 4),
        "previous_value": numfmt.round_half_up(previous, 4),
        "points": len(points),
    }
    fired = False
    measured = latest
    if condition == "threshold":
        fired = _compare(latest, operator, threshold)
        detail["rule"] = "最近一期 %s %s" % (numfmt.compact(latest), operator)
    elif condition == "mom":
        rate = numfmt.change_rate(latest, previous, 2)
        if rate is None:
            raise AlertSkip("上期数据为零，无法计算环比")
        fired = _compare(abs(rate) if threshold >= 0 else rate, operator, abs(threshold))
        measured = rate
        detail["rule"] = "环比 %s%%" % numfmt.round_half_up(rate, 2)
        detail["previous_key"] = points[-2]["key"]
    elif condition == "yoy":
        span = {"day": 365, "week": 52, "month": 12}.get(rule.get("scope", {}).get("period") or "day", 365)
        if len(values) <= span:
            raise AlertSkip("历史数据不足 %d 期，无法同比" % span)
        base = values[-1 - span]
        rate = numfmt.change_rate(latest, base, 2)
        if rate is None:
            raise AlertSkip("去年同期为零，无法计算同比")
        fired = _compare(abs(rate) if threshold >= 0 else rate, operator, abs(threshold))
        measured = rate
        detail["rule"] = "同比 %s%%" % numfmt.round_half_up(rate, 2)
    elif condition == "volatility":
        if len(values) < 3:
            raise AlertSkip("数据点不足，无法计算波动率")
        rates = []
        for index in range(1, len(values)):
            rate = numfmt.change_rate(values[index], values[index - 1], 2)
            if rate is not None:
                rates.append(abs(rate))
        if not rates:
            raise AlertSkip("相邻期数据为零，无法计算波动率")
        peak = max(rates)
        fired = _compare(peak, operator, abs(threshold))
        measured = peak
        detail["rule"] = "窗口内最大波动 %s%%" % numfmt.round_half_up(peak, 2)
    elif condition == "streak":
        need = int(rule.get("window_n") or 3)
        counter = 0
        for value in reversed(values):
            if _compare(value, operator, threshold):
                counter += 1
            else:
                break
        fired = counter >= need
        measured = values[-1]
        detail["rule"] = "连续 %d 期满足 %s %s" % (counter, operator, numfmt.compact(threshold))
        detail["streak"] = counter
    detail["threshold"] = threshold
    detail["measured"] = numfmt.round_half_up(measured, 4)
    detail["operator"] = operator
    detail["condition"] = condition
    detail["series"] = points[-30:]
    return {
        "fired": fired,
        "value": numfmt.round_half_up(measured, 4),
        "threshold": threshold,
        "detail": detail,
        "metric": metric,
    }


def describe(rule):
    labels = {
        "threshold": "静态阈值",
        "mom": "环比偏离",
        "yoy": "同比偏离",
        "volatility": "波动率",
        "streak": "连续周期不达标",
    }
    return "%s · %s %s %s" % (
        labels.get(rule["condition_type"], rule["condition_type"]),
        rule["operator"],
        numfmt.compact(rule["threshold"]),
        rule.get("metric_name") or "",
    )


def validate_threshold(condition, threshold):
    if condition in ("mom", "yoy", "volatility") and abs(threshold) > 500:
        raise AlertSkip("百分比阈值应在 -500 到 500 之间")
    return True
