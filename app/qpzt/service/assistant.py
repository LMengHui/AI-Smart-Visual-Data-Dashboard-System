import json
import re

from .. import numfmt, timex
from ..errors import ApiError
from ..query import dsl, runner, series
from ..store import repo_dataset, repo_metric, repo_setting

HISTORY_KEY = "assistant:history"
CONTEXT_KEY = "assistant:context:%s"
MAX_HISTORY = 20

GROUPS = {"media": "媒体投放", "business": "商务合作", "promotion": "推广拉新", "compute": "算力资源"}
GROUP_WORDS = (
    ("media", ("媒体", "投放", "广告", "渠道", "曝光", "点击", "创意", "计划")),
    ("business", ("商务", "合同", "回款", "客户", "行业", "退款", "净收入")),
    ("promotion", ("推广", "拉新", "新增", "活跃", "留存", "获客", "首单", "转化")),
    ("compute", ("算力", "GPU", "CPU", "卡时", "核时", "电力", "资源", "算力成本")),
)

TIME_WORDS = (
    ("today", ("今天", "今日", "当天")),
    ("yesterday", ("昨天", "昨日")),
    ("7d", ("近7天", "近七天", "最近7天", "本周")),
    ("30d", ("近30天", "近一个月", "最近30天", "本月", "这个月")),
    ("90d", ("近90天", "近三个月", "最近三个月", "本季度", "季度")),
    ("month", ("上月", "上个月", "上一月")),
    ("year", ("今年", "本年", "年度")),
)

DIM_WORDS = {
    "channel": ("渠道", "媒体渠道", "投放渠道"),
    "plan": ("计划", "投放计划", "广告计划"),
    "creative": ("创意", "素材", "广告创意"),
    "client": ("客户", "客户名", "甲方"),
    "industry": ("行业",),
    "contract_type": ("合同类型", "合同种类"),
    "region": ("区域", "地区", "省市"),
    "resource": ("资源规格", "规格", "机型"),
    "project": ("项目", "业务项目"),
}

AGG_WORDS = (
    ("avg", ("平均", "均值", "人均", "平均成本")),
    ("max", ("最高", "最大", "峰值")),
    ("min", ("最低", "最小")),
    ("count", ("多少条", "条数", "记录数")),
)

LIMIT_WORDS = (
    ("top3", ("前三", "前3", "top3", "top 3")),
    ("top5", ("前五", "前5", "top5", "top 5")),
    ("top10", ("前十", "前10", "top10", "top 10")),
)


def _clean(text):
    text = str(text or "").strip()
    text = text.replace("，", ",").replace("　", " ")
    text = re.sub(r"\s+", "", text)
    return text


def _find(question, table):
    for key, words in table:
        for word in words:
            if word in question:
                return key
    return ""


def parse_time(question):
    key = _find(question, TIME_WORDS)
    today = timex.today()
    if key == "today":
        day = today.strftime("%Y-%m-%d")
        return {"key": "today", "start": day, "end": day, "label": "今天"}
    if key == "yesterday":
        day = timex.add_days(today, -1).strftime("%Y-%m-%d")
        return {"key": "yesterday", "start": day, "end": day, "label": "昨天"}
    if key == "month":
        first = today.replace(day=1)
        last = timex.add_days(first, -1)
        start = last.replace(day=1)
        return {
            "key": "last_month",
            "start": start.strftime("%Y-%m-%d"),
            "end": last.strftime("%Y-%m-%d"),
            "label": "上月",
        }
    if key == "year":
        start = "%d-01-01" % today.year
        return {"key": "year", "start": start, "end": today.strftime("%Y-%m-%d"), "label": "今年"}
    days = {"7d": 7, "30d": 30, "90d": 90}.get(key, 30)
    start = timex.add_days(today, -days + 1)
    label = {"7d": "近 7 天", "30d": "近 30 天", "90d": "近 90 天"}.get(key, "近 30 天")
    return {"key": key or "30d", "start": start.strftime("%Y-%m-%d"), "end": today.strftime("%Y-%m-%d"), "label": label}


def _datasets():
    return repo_dataset.list_datasets()


def _metrics_of(dataset_id):
    return repo_metric.dataset_metrics(dataset_id)


def pick_dataset(question):
    key = _find(question, GROUP_WORDS)
    datasets = _datasets()
    if key:
        for item in datasets:
            if item.get("group_code") == key:
                return item, key
    for item in datasets:
        if item["name"].replace("日报", "").replace("台账", "") in question:
            return item, item.get("group_code")
    return None, key


def score_metric(question, metric):
    name = (metric.get("name") or "").replace(" ", "")
    code = (metric.get("code") or "").lower()
    score = 0
    if name and name in question:
        score += 60 + len(name)
    pieces = re.split(r"[（(]", name) if name else []
    for piece in pieces:
        if len(piece) >= 2 and piece in question:
            score += 30
    if code and code.replace("_", "") in question.lower():
        score += 40
    alias = {
        "消耗": ("cost", "花费", "投入", "支出"),
        "金额": ("金额", "收入", "营收"),
        "曝光": ("曝光",),
        "点击": ("点击", "点击量"),
        "转化": ("转化", "成交"),
        "用户": ("用户",),
        "成本": ("成本", "费用"),
        "留存": ("留存",),
        "回款": ("回款", "收款"),
    }
    for token, words in alias.items():
        if token in name:
            for word in words:
                if word in question:
                    score += 12
    return score


def pick_metrics(question, dataset_id, limit=2):
    metrics = _metrics_of(dataset_id)
    ranked = []
    for metric in metrics:
        score = score_metric(question, metric)
        if score > 0:
            ranked.append((score, metric))
    ranked.sort(key=lambda item: -item[0])
    if not ranked:
        atoms = [item for item in metrics if item.get("metric_type") == "atomic"]
        return atoms[:1], False
    return [item for _, item in ranked[:limit]], True


def pick_dimension(question, dataset_id):
    fields = [item for item in repo_dataset.fields_of(dataset_id) if item.get("is_dim")]
    names = {item["field"]: item for item in fields}
    for code in ("channel", "plan", "creative", "client", "industry", "contract_type", "region", "resource", "project"):
        words = DIM_WORDS.get(code, ())
        if code in names and any(word in question for word in words):
            return names[code]
    for item in fields:
        label = (item.get("label") or "").replace(" ", "")
        if label and label in question and item.get("data_type") != "date":
            return item
    return None


def pick_agg(question):
    key = _find(question, AGG_WORDS)
    return key or ""


def pick_limit(question):
    key = _find(question, LIMIT_WORDS)
    return {"top3": 3, "top5": 5, "top10": 10}.get(key, 5)


def wants_compare(question):
    return any(word in question for word in ("环比", "同比", "对比", "变化", "增长", "下降", "趋势"))


def compare_mode(question):
    if "同比" in question:
        return "yoy"
    if "环比" in question:
        return "mom"
    return ""


NUM_WORDS = (
    ("gt", ("大于", "高于", "超过", "多于", "不低于")),
    ("lt", ("小于", "低于", "少于", "不足", "不超过")),
)


def parse_filters(question, dataset_id):
    filters = []
    for item in repo_dataset.fields_of(dataset_id):
        if not item.get("is_dim"):
            continue
        label = item.get("label") or item["field"]
        if label and (label + "=") in question:
            value = question.split(label + "=", 1)[1].split(",")[0]
            if value:
                filters.append({"field": item["field"], "op": "eq", "value": value})
    return filters


def parse_threshold(question, metrics):
    for metric in metrics:
        name = metric.get("name") or ""
        if not name:
            continue
        for op, words in NUM_WORDS:
            for word in words:
                token = name + word
                if token not in question:
                    continue
                tail = question.split(token, 1)[1]
                digits = re.match(r"^([0-9]+(?:\.[0-9]+)?)(万)?", tail)
                if not digits:
                    continue
                value = float(digits.group(1))
                if digits.group(2):
                    value *= 10000
                return {"code": metric["code"], "name": name, "op": op, "value": value}
    return None


def parse_rank(question):
    if any(word in question for word in ("排名", "排行", "排序", "最高", "最低", "最多", "最少")):
        return True
    return False


def context_of(user_id):
    if not user_id:
        return {}
    raw = repo_setting.get(CONTEXT_KEY % user_id)
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_context(user_id, plan):
    if not user_id:
        return
    payload = {
        "dataset_id": plan["dataset"]["id"],
        "dataset_name": plan["dataset"]["name"],
        "metrics": [item["code"] for item in plan["metrics"]],
        "metric_names": [item["name"] for item in plan["metrics"]],
        "dimension": (plan.get("dimension") or {}).get("field") or "",
        "time": plan["time"],
        "at": timex.now_str(),
    }
    repo_setting.put(CONTEXT_KEY % user_id, json.dumps(payload, ensure_ascii=False))


def clear_context(user_id):
    if user_id:
        repo_setting.put(CONTEXT_KEY % user_id, "{}")
    return {"ok": True}


def follow_up(question, user_id):
    context = context_of(user_id)
    if not context:
        return question, {}
    text = _clean(question)
    dataset, _ = pick_dataset(text)
    if not dataset and context.get("dataset_id"):
        topic = context.get("dataset_name") or ""
        return "%s%s" % (topic, text), context
    return question, context


def metric_brief(code):
    metric = repo_metric.get_by_code(code)
    if not metric:
        raise ApiError("指标不存在", 404)
    return {
        "code": metric["code"],
        "name": metric["name"],
        "dataset_id": metric.get("dataset_id"),
        "field": metric.get("field"),
        "agg": metric.get("agg"),
        "metric_type": metric.get("metric_type"),
        "formula": metric.get("formula"),
        "unit": metric.get("unit"),
        "decimals": metric.get("decimals"),
        "caliber": metric.get("caliber"),
        "text": "%s（%s，口径：%s）" % (
            metric["name"],
            metric.get("unit") or "无单位",
            metric.get("caliber") or "与源表字段一致",
        ),
    }


def explain_question(question):
    text = _clean(question)
    if not any(word in text for word in ("口径", "含义", "什么意思", "怎么算", "如何计算", "定义")):
        return None
    labels = []
    for metric in repo_metric.list_metrics():
        score = score_metric(text, metric)
        if score > 0:
            labels.append((score, metric))
    labels.sort(key=lambda item: -item[0])
    if not labels:
        return None
    code = labels[0][1]["code"]
    brief = metric_brief(code)
    return {
        "question": text,
        "mode": "explain",
        "dataset": {
            "id": brief["dataset_id"] or 0,
            "name": repo_dataset.get_dataset(brief["dataset_id"], with_fields=False).get("name") if brief["dataset_id"] else "",
            "code": "",
            "group": "",
        },
        "metrics": [{"code": brief["code"], "name": brief["name"], "unit": brief.get("unit") or ""}],
        "dimension": None,
        "time": parse_time(text),
        "answer": "%s；所属数据集字段为 %s，聚合方式 %s" % (brief["text"], brief.get("field") or "派生计算", brief.get("agg") or "公式计算"),
        "brief": brief,
        "chart": {"type": "kpi", "y": [brief["code"]]},
        "query": {},
        "rows": [],
        "totals": {},
        "cost_ms": 0,
        "sql": "",
    }


def suggest_questions(user_id=None):
    items = []
    context = context_of(user_id)
    if context.get("dataset_name"):
        metric_name = (context.get("metric_names") or ["主要指标"])[0]
        items.append({"question": "环比%s的%s" % (context.get("dataset_name"), metric_name), "note": "延续上一次问数"})
        if context.get("dimension"):
            items.append({"question": "近 7 天%s按%s看" % (context.get("dataset_name"), context["dimension"]), "note": "换时间窗"})
    for item in examples():
        if len(items) >= 5:
            break
        items.append(item)
    return items[:5]


def wants_trend(question):
    return any(word in question for word in ("趋势", "走势", "按天", "每天", "逐日"))


def _date_field(dataset_id):
    for item in repo_dataset.fields_of(dataset_id):
        if item.get("data_type") == "date":
            return item["field"]
    return ""


def understand(question, dataset=None, metrics=None, dimension=None):
    text = _clean(question)
    if not text:
        raise ApiError("请输入要查询的问题")
    picked_dataset = dataset
    group_key = ""
    if not picked_dataset:
        picked_dataset, group_key = pick_dataset(text)
    if not picked_dataset:
        raise ApiError("没有匹配到数据域，请在问题里带上媒体投放、商务合作、推广拉新或算力资源")
    picked_metrics = metrics or []
    explicit_metric = False
    if not picked_metrics:
        picked_metrics, explicit_metric = pick_metrics(text, picked_dataset["id"])
    if not picked_metrics:
        raise ApiError("该数据域还没有定义指标，请先在指标中心创建")
    picked_dim = dimension
    if picked_dim is None:
        picked_dim = pick_dimension(text, picked_dataset["id"])
    window = parse_time(text)
    return {
        "question": text,
        "dataset": {
            "id": picked_dataset["id"],
            "name": picked_dataset["name"],
            "code": picked_dataset["code"],
            "group": GROUPS.get(picked_dataset.get("group_code") or group_key, ""),
        },
        "metrics": [{"code": item["code"], "name": item["name"], "unit": item.get("unit") or ""} for item in picked_metrics],
        "dimension": {"field": picked_dim["field"], "label": picked_dim.get("label") or picked_dim["field"]} if picked_dim else None,
        "time": window,
        "compare": wants_compare(text),
        "compare_mode": compare_mode(text),
        "filters": parse_filters(text, picked_dataset["id"]),
        "threshold": parse_threshold(text, picked_metrics),
        "rank": parse_rank(text),
        "trend": wants_trend(text),
        "agg": pick_agg(text),
        "limit": pick_limit(text),
        "explicit_metric": explicit_metric,
    }


def build_plan(plan, dimension=None, limit=None, compare=None):
    dataset_id = int(plan["dataset"]["id"])
    metrics = [item["code"] for item in plan["metrics"]][:3]
    field = _date_field(dataset_id)
    dimensions = []
    target_dim = dimension if dimension is not None else plan.get("dimension")
    if target_dim:
        dimensions.append(target_dim["field"])
    elif plan.get("trend") and field:
        dimensions.append(field)
    elif plan.get("compare_mode") and field:
        dimensions.append(field)
    payload = {
        "dataset_id": dataset_id,
        "metrics": metrics,
        "dimensions": dimensions,
        "limit": int(limit or plan.get("limit") or 50),
    }
    if field and dimensions:
        payload["time"] = {
            "field": field,
            "start": plan["time"]["start"],
            "end": plan["time"]["end"],
            "period": "day",
        }
    if dimensions and dimensions[0] != field:
        payload["order"] = {"by": metrics[0], "desc": True}
    if plan.get("filters"):
        payload["filters"] = plan["filters"]
    if plan.get("compare_mode"):
        payload["compare"] = {"mode": plan["compare_mode"], "offset": 1}
    query = dsl.normalize_query(payload)
    return query


def _num(value):
    return numfmt.thousands(value, 0)


def _money(value, unit):
    if unit in ("元", "元/人"):
        return "¥" + numfmt.thousands(value, 2)
    return numfmt.thousands(value, 0) + (unit or "")


def answer(plan, result):
    metrics = plan["metrics"]
    first = metrics[0]
    code = first["code"]
    unit = first.get("unit") or ""
    total = numfmt.to_float((result.get("totals") or {}).get(code))
    rows = result.get("rows") or []
    if not total and rows:
        total = sum(numfmt.to_float(row.get(code)) for row in rows)
    parts = ["%s，%s 的%s合计 %s" % (plan["time"]["label"], plan["dataset"]["name"], first["name"], _money(total, unit))]
    dim = plan.get("dimension")
    if dim and rows:
        ordered = sorted(rows, key=lambda row: numfmt.to_float(row.get(code)), reverse=True)
        top = ordered[0]
        share = numfmt.safe_div(numfmt.to_float(top.get(code)), total, 0) * 100 if total else 0
        parts.append(
            "%s 中最高的是 %s，合计 %s，占 %.1f%%"
            % (dim["label"], top.get(dim["field"]), _money(numfmt.to_float(top.get(code)), unit), share)
        )
        if len(ordered) > 1:
            second = ordered[1]
            gap = numfmt.to_float(top.get(code)) - numfmt.to_float(second.get(code))
            parts.append("第二名 %s 低出 %s" % (second.get(dim["field"]), _money(gap, unit)))
        if len(metrics) > 1:
            second_metric = metrics[1]
            best = max(rows, key=lambda row: numfmt.to_float(row.get(second_metric["code"])))
            parts.append(
                "%s 最高的是 %s，为 %s"
                % (second_metric["name"], best.get(dim["field"]), _money(numfmt.to_float(best.get(second_metric["code"])), second_metric.get("unit") or ""))
            )
    if plan.get("trend") and len(rows) >= 3:
        values = [numfmt.to_float(row.get(code)) for row in rows]
        active = [value for value in values if value]
        if len(active) >= 3:
            first_value = active[0]
            last_value = active[-1]
            rate = numfmt.change_rate(last_value, first_value) or 0
            peak = max(active)
            low = min(active)
            parts.append(
                "有数据 %d 天，首日 %s 至末日 %s，变化 %+.2f%%，单日最高 %s，单日最低 %s"
                % (len(active), _money(first_value, unit), _money(last_value, unit), rate, _money(peak, unit), _money(low, unit))
            )
    return "，".join(parts)


def suggest_chart(plan):
    if plan.get("trend"):
        return {"type": "line", "x": "date", "y": [item["code"] for item in plan["metrics"]]}
    if plan.get("dimension"):
        return {"type": "bar", "x": plan["dimension"]["field"], "y": [plan["metrics"][0]["code"]]}
    return {"type": "kpi", "y": [plan["metrics"][0]["code"]]}


def ask(question, dataset_id=None, dimension_field=None, user_id=None):
    explain = explain_question(question)
    if explain and not dataset_id:
        remember(explain)
        return explain
    dataset = None
    if dataset_id:
        dataset = repo_dataset.get_dataset(int(dataset_id), with_fields=False)
        if not dataset:
            raise ApiError("数据集不存在")
    text, context = follow_up(question, user_id) if not dataset_id else (question, {})
    plan = understand(text, dataset)
    if context.get("dataset_id") and plan["dataset"]["id"] == int(context["dataset_id"]):
        if not plan.get("dimension") and context.get("dimension"):
            for item in repo_dataset.fields_of(plan["dataset"]["id"]):
                if item["field"] == context["dimension"]:
                    plan["dimension"] = {"field": item["field"], "label": item.get("label") or item["field"]}
        plan["follow_up"] = True
        if context.get("metrics") and not plan.get("explicit_metric"):
            metrics = repo_metric.dataset_metrics(plan["dataset"]["id"])
            picked = [item for code in context["metrics"] for item in metrics if item["code"] == code]
            if picked:
                plan["metrics"] = [
                    {"code": item["code"], "name": item["name"], "unit": item.get("unit") or ""} for item in picked
                ]
    if dataset_id and not plan.get("dimension"):
        picked = pick_dimension(_clean(question), int(dataset_id))
        plan["dimension"] = {"field": picked["field"], "label": picked.get("label") or picked["field"]} if picked else None
    if dimension_field:
        for item in repo_dataset.fields_of(int(plan["dataset"]["id"])):
            if item["field"] == dimension_field:
                plan["dimension"] = {"field": item["field"], "label": item.get("label") or item["field"]}
    query = build_plan(plan)
    result = runner.execute(query, user_id=user_id, use_cache=True)
    threshold = plan.get("threshold")
    if threshold:
        rows = result.get("rows") or []
        code = threshold["code"]
        op = threshold["op"]
        value = threshold["value"]
        keep = []
        for row in rows:
            current = numfmt.to_float(row.get(code))
            if op == "gt" and current > value:
                keep.append(row)
            elif op == "lt" and current < value:
                keep.append(row)
        result["rows"] = keep
        result["totals"] = series.totals(keep, query["metrics"])
        plan["answer"] = answer(plan, result) + "；已按 %s %s %s 过滤，保留 %d 项" % (
            threshold["name"],
            "大于" if op == "gt" else "小于",
            numfmt.thousands(value, 0),
            len(keep),
        )
    else:
        plan["answer"] = answer(plan, result)
    if result.get("compare"):
        plan["answer"] = plan["answer"] + "；" + compare_text(plan, result, result["compare"])
    plan["chart"] = suggest_chart(plan)
    plan["query"] = query
    plan["rows"] = (result.get("rows") or [])[:50]
    plan["totals"] = result.get("totals") or {}
    plan["compare"] = result.get("compare")
    plan["cost_ms"] = result.get("cost_ms")
    plan["sql"] = result.get("sql")
    remember(plan)
    save_context(user_id, plan)
    return plan


def compare_text(plan, result, compare):
    code = plan["metrics"][0]["code"]
    rows = result.get("rows") or []
    current = sum(numfmt.to_float(row.get(code)) for row in rows)
    previous = sum(numfmt.to_float(row.get("%s__prev" % code)) for row in rows)
    rate = numfmt.change_rate(current, previous)
    label = "同比" if compare.get("mode") == "yoy" else "环比"
    span = "%s 至 %s" % (compare.get("from") or "", compare.get("to") or "")
    if rate is None:
        return "%s对照区间（%s）没有数据，暂不计算变化" % (label, span)
    return "%s对照区间（%s）为 %s，变化 %+.2f%%" % (label, span, numfmt.thousands(previous, 2), rate)


def remember(plan):
    rows = history(MAX_HISTORY)
    rows.insert(
        0,
        {
            "question": plan["question"],
            "dataset": plan["dataset"]["name"],
            "answer": plan["answer"],
            "at": timex.now_str(),
        },
    )
    repo_setting.put(HISTORY_KEY, json.dumps(rows[:MAX_HISTORY], ensure_ascii=False))


def history(limit=10):
    raw = repo_setting.get(HISTORY_KEY)
    if not raw:
        return []
    try:
        rows = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(rows, list):
        return []
    return rows[: int(limit)]


def clear_history():
    repo_setting.put(HISTORY_KEY, "[]")
    return {"ok": True}


def examples():
    return [
        {"question": "近 30 天媒体投放消耗按渠道看", "note": "维度对比"},
        {"question": "本月推广新增用户趋势", "note": "按日趋势"},
        {"question": "上月商务合作回款金额按客户排名", "note": "Top 客户"},
        {"question": "近 7 天算力成本按项目", "note": "成本归集"},
        {"question": "今天媒体投放点击量", "note": "单指标查询"},
    ]


def explain(plan):
    lines = [
        "数据域：%s" % plan["dataset"]["name"],
        "指标：%s" % "、".join(item["name"] for item in plan["metrics"]),
        "时间：%s（%s 至 %s）" % (plan["time"]["label"], plan["time"]["start"], plan["time"]["end"]),
    ]
    if plan.get("dimension"):
        lines.append("维度：%s" % plan["dimension"]["label"])
    if plan.get("trend"):
        lines.append("展示方式：按日趋势")
    lines.append("结论：%s" % plan.get("answer") or "")
    return "\n".join(lines)


def export_markdown(plan):
    labels = ["维度" if plan.get("dimension") else "期间"] + [item["name"] for item in plan["metrics"]]
    head = "| %s |" % " | ".join(labels)
    rows = [head, "| %s |" % " | ".join(["---"] * len(labels))]
    field = (plan.get("dimension") or {}).get("field") or "stat_date"
    for row in plan.get("rows") or []:
        cells = [str(row.get(field) or "")]
        for metric in plan["metrics"]:
            cells.append(numfmt.thousands(numfmt.to_float(row.get(metric["code"])), 2))
        rows.append("| %s |" % " | ".join(cells))
    return "\n".join(rows)


def quick_answer(question, user_id=None):
    plan = ask(question, user_id=user_id)
    return {"answer": plan["answer"], "plan": {key: plan[key] for key in ("dataset", "metrics", "dimension", "time", "chart")}}


def batch_ask(questions, user_id=None):
    results = []
    for item in questions or []:
        try:
            plan = ask(item, user_id=user_id)
            results.append({"question": item, "ok": True, "answer": plan["answer"]})
        except Exception as exc:
            results.append({"question": item, "ok": False, "answer": str(exc)})
    return {"rows": results, "count": len(results)}
