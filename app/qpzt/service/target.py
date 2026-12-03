import calendar
import json

from .. import numfmt, timex
from ..errors import ApiError
from ..query import dsl, runner
from ..store import connection, repo_dataset, repo_metric, repo_setting

STORE_PREFIX = "target"
STATUS_TEXT = {"ahead": "领先", "on_track": "正常", "behind": "滞后", "risk": "危险", "unset": "未设定"}
DIRECTIONS = {"up": "越高越好", "down": "越低越好"}


def _key(period, code):
    return "%s:%s:%s" % (STORE_PREFIX, period, code)


def _meta(code):
    item = repo_metric.get_by_code(code)
    if not item:
        return None
    dataset = repo_dataset.get_dataset(item["dataset_id"], with_fields=False)
    return {
        "code": code,
        "name": item.get("name") or code,
        "unit": item.get("unit") or "",
        "decimals": int(item.get("decimals") or 0),
        "dataset_id": int(item["dataset_id"]),
        "dataset_name": (dataset or {}).get("name") or "",
        "metric_type": item.get("metric_type") or "atomic",
    }


def _date_field(dataset_id):
    for item in repo_dataset.fields_of(dataset_id):
        if item.get("data_type") == "date":
            return item["field"]
    return ""


def month_bounds(period):
    text = str(period or "").strip() or timex.today().strftime("%Y-%m")
    parts = text.split("-")
    if len(parts) != 2:
        raise ApiError("期间格式应为 YYYY-MM")
    try:
        year = int(parts[0])
        month = int(parts[1])
    except ValueError:
        raise ApiError("期间格式应为 YYYY-MM")
    if month < 1 or month > 12:
        raise ApiError("月份超出范围")
    last = calendar.monthrange(year, month)[1]
    start = "%04d-%02d-01" % (year, month)
    end = "%04d-%02d-%02d" % (year, month, last)
    return {"period": "%04d-%02d" % (year, month), "start": start, "end": end, "days": last}


def current_period():
    return timex.today().strftime("%Y-%m")


def shift_period(period, step=-1):
    bounds = month_bounds(period)
    year = int(bounds["period"][:4])
    month = int(bounds["period"][5:]) + int(step)
    while month < 1:
        month += 12
        year -= 1
    while month > 12:
        month -= 12
        year += 1
    return "%04d-%02d" % (year, month)


def _decode(raw):
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return data


def list_targets(period=None, keyword=None):
    prefix = "%s:%s:" % (STORE_PREFIX, period or current_period())
    rows = connection.query(
        "SELECT key, value, updated_at FROM sys_setting WHERE key LIKE ? ORDER BY key", (prefix + "%",)
    )
    result = []
    for item in rows:
        code = item["key"].split(":", 2)[-1]
        data = _decode(item["value"])
        if not data:
            continue
        meta = _meta(code) or {"code": code, "name": code, "unit": "", "decimals": 0, "dataset_name": ""}
        entry = dict(meta)
        entry.update(
            {
                "period": data.get("period") or (period or current_period()),
                "target": numfmt.to_float(data.get("target")),
                "owner": data.get("owner") or "",
                "direction": data.get("direction") or "up",
                "direction_text": DIRECTIONS.get(data.get("direction") or "up"),
                "note": data.get("note") or "",
                "updated_at": data.get("updated_at") or "",
            }
        )
        if keyword and keyword not in entry["name"] and keyword not in code:
            continue
        result.append(entry)
    result.sort(key=lambda item: (item.get("dataset_name") or "", -item["target"]))
    return result


def get_target(period, code):
    raw = repo_setting.get(_key(period, code))
    data = _decode(raw)
    if not data:
        return None
    meta = _meta(code) or {"code": code, "name": code}
    entry = dict(meta)
    entry.update(data)
    return entry


def set_target(period, code, value, owner="", direction="up", note=""):
    bounds = month_bounds(period)
    meta = _meta(code)
    if not meta:
        raise ApiError("指标 %s 不存在" % code)
    amount = numfmt.to_float(value)
    if amount < 0:
        raise ApiError("目标值不能为负数")
    if direction not in DIRECTIONS:
        direction = "up"
    payload = {
        "period": bounds["period"],
        "metric_code": code,
        "metric_name": meta["name"],
        "target": round(amount, 4),
        "owner": owner or "",
        "direction": direction,
        "note": note or "",
        "updated_at": timex.now_str(),
    }
    repo_setting.put(_key(bounds["period"], code), json.dumps(payload, ensure_ascii=False))
    return payload


def batch_set(period, items, owner=""):
    saved = []
    for item in items or []:
        code = item.get("metric_code") or item.get("code")
        if not code:
            continue
        saved.append(
            set_target(
                period,
                code,
                item.get("target") or 0,
                item.get("owner") or owner,
                item.get("direction") or "up",
                item.get("note") or "",
            )
        )
    return {"count": len(saved), "rows": saved}


def remove_target(period, code):
    repo_setting.put(_key(period, code), "")
    return {"ok": True, "code": code}


def _daily(code, meta, bounds):
    field = _date_field(meta["dataset_id"])
    if not field:
        return {"rows": [], "total": 0.0, "field": ""}
    query = dsl.normalize_query(
        {
            "dataset_id": meta["dataset_id"],
            "metrics": [code],
            "dimensions": [field],
            "time": {"field": field, "start": bounds["start"], "end": bounds["end"], "period": "day"},
            "limit": 400,
        }
    )
    result = runner.execute(query, use_cache=True)
    rows = result.get("rows") or []
    total = numfmt.to_float((result.get("totals") or {}).get(code))
    if not total:
        total = sum(numfmt.to_float(row.get(code)) for row in rows)
    return {"rows": rows, "total": total, "field": field}


def _forecast(total, elapsed, days):
    if elapsed <= 0:
        return total
    if elapsed >= days:
        return total
    return total * days / float(elapsed)


def _status(rate, pace, forecast, target, direction):
    if not target:
        return "unset"
    if direction == "down":
        ratio = numfmt.safe_div(target, forecast, 0) * 100 if forecast else 0
        if not ratio:
            ratio = numfmt.safe_div(target, rate, 0) * 100
    else:
        ratio = numfmt.safe_div(forecast, target, 0) * 100
        if not ratio:
            ratio = rate
    if ratio >= 105:
        return "ahead"
    if ratio >= 95:
        return "on_track"
    if ratio >= 80:
        return "behind"
    return "risk"


def _suggestion(row):
    if row["status"] == "ahead":
        return "按当前节奏可超额完成，可考虑上调目标或提前释放预算"
    if row["status"] == "on_track":
        return "进度与目标基本同步，保持现有投放与跟进节奏"
    gap = numfmt.thousands(row["gap"], 0)
    if row["status"] == "behind":
        return "缺口 %s，需在剩余 %d 天日均提升 %.0f%%" % (gap, row["days_left"], row["lift"] * 100)
    return "缺口 %s，距离目标差距较大，建议拆分到渠道并逐日跟踪" % gap


def progress(period=None, codes=None):
    bounds = month_bounds(period or current_period())
    targets = list_targets(bounds["period"])
    if codes:
        wanted = set(codes)
        targets = [item for item in targets if item["code"] in wanted]
    today = timex.today().strftime("%Y-%m-%d")
    elapsed = bounds["days"]
    if bounds["start"] <= today <= bounds["end"]:
        elapsed = (timex.parse_date(today) - timex.parse_date(bounds["start"])).days + 1
    elapsed = max(1, min(elapsed, bounds["days"]))
    rows = []
    for item in targets:
        meta = _meta(item["code"])
        if not meta:
            continue
        try:
            data = _daily(item["code"], meta, bounds)
        except Exception as exc:
            rows.append(
                {
                    "code": item["code"],
                    "name": item["name"],
                    "target": item["target"],
                    "actual": 0,
                    "rate": 0,
                    "status": "unset",
                    "status_text": STATUS_TEXT["unset"],
                    "error": str(exc),
                }
            )
            continue
        actual = data["total"]
        target = item["target"]
        rate = numfmt.safe_div(actual, target, 0) * 100 if target else 0
        forecast = _forecast(actual, elapsed, bounds["days"])
        pace = elapsed * 100.0 / bounds["days"]
        gap = max(0.0, target - actual)
        left = max(1, bounds["days"] - elapsed)
        lift = numfmt.safe_div(gap, actual * left / float(elapsed), 0) if actual else 1.0
        status = _status(rate, pace, forecast, target, item["direction"])
        row = {
            "code": item["code"],
            "name": item["name"],
            "unit": meta["unit"],
            "decimals": meta["decimals"],
            "dataset": meta["dataset_name"],
            "owner": item["owner"],
            "direction": item["direction"],
            "target": round(target, 2),
            "actual": round(actual, 2),
            "rate": round(rate, 2),
            "pace": round(pace, 2),
            "forecast": round(forecast, 2),
            "gap": round(gap, 2),
            "days_left": left,
            "lift": round(min(lift, 9.99), 4),
            "status": status,
            "status_text": STATUS_TEXT.get(status, status),
            "daily": [
                {
                    "label": str(row_item.get(data["field"]) or "")[5:],
                    "value": round(numfmt.to_float(row_item.get(item["code"])), 2),
                }
                for row_item in data["rows"]
            ],
        }
        row["suggestion"] = _suggestion(row)
        rows.append(row)
    order = {"risk": 0, "behind": 1, "on_track": 2, "ahead": 3, "unset": 4}
    rows.sort(key=lambda item: (order.get(item["status"], 5), -item["gap"]))
    return {
        "period": bounds["period"],
        "start": bounds["start"],
        "end": bounds["end"],
        "days": bounds["days"],
        "elapsed": elapsed,
        "rows": rows,
        "count": len(rows),
    }


def overview(period=None):
    data = progress(period or current_period())
    rows = data["rows"]
    total = len(rows)
    reached = len([item for item in rows if item["rate"] >= 100])
    risky = len([item for item in rows if item["status"] == "risk"])
    behind = len([item for item in rows if item["status"] == "behind"])
    rates = [item["rate"] for item in rows if item["target"]]
    average = round(sum(rates) / len(rates), 2) if rates else 0
    if risky:
        text = "本期 %d 项目标中有 %d 项存在完成风险，建议今日内拆分到渠道跟进" % (total, risky)
    elif behind:
        text = "本期 %d 项目标整体推进平稳，%d 项进度略慢" % (total, behind)
    elif total:
        text = "本期 %d 项目标全部处于正常或领先区间" % total
    else:
        text = "尚未设置本期目标，可按上月实际值一键生成建议目标"
    return {
        "period": data["period"],
        "rows": rows,
        "count": total,
        "reached": reached,
        "risky": risky,
        "behind": behind,
        "average": average,
        "text": text,
        "elapsed": data["elapsed"],
        "days": data["days"],
    }


def suggest(period=None, ratio=1.08, limit=8):
    period = period or current_period()
    previous = shift_period(period, -1)
    bounds = month_bounds(previous)
    rows = []
    for dataset in repo_dataset.list_datasets():
        for metric in repo_metric.atomic_metrics(dataset["id"])[:3]:
            meta = _meta(metric["code"])
            if not meta:
                continue
            try:
                data = _daily(metric["code"], meta, bounds)
            except Exception:
                continue
            if not data["total"]:
                continue
            pieces = []
            for row in data["rows"]:
                pieces.append(numfmt.to_float(row.get(metric["code"])))
            stable = len(pieces) >= 7
            average = sum(pieces) / len(pieces) if pieces else data["total"]
            peak = max(pieces) if pieces else data["total"]
            value = data["total"] * float(ratio)
            if stable and peak:
                value = max(value, average * bounds["days"] * 0.98)
            rows.append(
                {
                    "metric_code": metric["code"],
                    "metric_name": metric["name"],
                    "dataset": dataset["name"],
                    "unit": meta["unit"],
                    "base_period": previous,
                    "base_value": round(data["total"], 2),
                    "suggest": round(value, 2),
                    "lift": round((float(ratio) - 1) * 100, 2),
                    "reason": "按上月实际 %s 上浮 %.0f%% 测算" % (numfmt.thousands(data["total"], 0), (float(ratio) - 1) * 100),
                }
            )
    rows.sort(key=lambda item: -item["base_value"])
    return {"period": period, "base_period": previous, "rows": rows[: int(limit)], "total": len(rows)}


def adopt(period, payload):
    period = month_bounds(period)["period"]
    items = payload.get("rows") or []
    if not items:
        items = suggest(period)["rows"]
    saved = []
    for item in items:
        code = item.get("metric_code") or item.get("code")
        value = item.get("suggest") or item.get("target")
        if not code or not value:
            continue
        saved.append(set_target(period, code, value, item.get("owner") or "", "up", item.get("reason") or "建议目标"))
    return {"ok": True, "count": len(saved), "period": period, "rows": saved}


def summary_text(period=None):
    data = overview(period)
    parts = ["%s 目标完成情况：%s" % (data["period"], data["text"])]
    top = [item for item in data["rows"] if item["status"] in ("risk", "behind")][:3]
    for item in top:
        parts.append("%s 完成 %.1f%%，缺口 %s" % (item["name"], item["rate"], numfmt.thousands(item["gap"], 0)))
    return "；".join(parts)
