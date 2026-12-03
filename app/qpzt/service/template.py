import json

from .. import numfmt, timex
from ..errors import ApiError
from ..query import dsl
from ..store import repo_dashboard, repo_dataset, repo_metric, repo_setting

STORE_PREFIX = "dashboard_template"
GROUPS = {"media": "媒体投放", "business": "商务合作", "promotion": "推广拉新", "compute": "算力资源"}

TEMPLATES = [
    {
        "code": "tpl_media_overview",
        "name": "媒体投放效果分析",
        "group": "media",
        "description": "从曝光、点击到成交的完整链路看板，覆盖渠道结构与计划效率对比",
        "pages": [
            {
                "name": "投放总览",
                "widgets": [
                    {"type": "kpi", "title": "投放消耗", "dataset": "ds_media", "metrics": ["media_cost"], "x": 0, "y": 0, "w": 3, "h": 5, "options": {"compare": "mom"}},
                    {"type": "kpi", "title": "成交金额", "dataset": "ds_media", "metrics": ["media_revenue"], "x": 3, "y": 0, "w": 3, "h": 5, "options": {"compare": "mom"}},
                    {"type": "kpi", "title": "投入产出比", "dataset": "ds_media", "metrics": ["media_roi"], "x": 6, "y": 0, "w": 3, "h": 5, "options": {"decimals": 2}},
                    {"type": "kpi", "title": "点击率", "dataset": "ds_media", "metrics": ["media_ctr"], "x": 9, "y": 0, "w": 3, "h": 5, "options": {"decimals": 2}},
                    {"type": "line", "title": "消耗与成交趋势", "dataset": "ds_media", "metrics": ["media_cost", "media_revenue"], "dimensions": ["stat_date"], "x": 0, "y": 5, "w": 8, "h": 8},
                    {"type": "pie", "title": "渠道消耗结构", "dataset": "ds_media", "metrics": ["media_cost"], "dimensions": ["channel"], "x": 8, "y": 5, "w": 4, "h": 8},
                ],
            },
            {
                "name": "渠道对比",
                "widgets": [
                    {"type": "bar", "title": "各渠道消耗", "dataset": "ds_media", "metrics": ["media_cost"], "dimensions": ["channel"], "x": 0, "y": 0, "w": 6, "h": 7},
                    {"type": "table", "title": "渠道效率明细", "dataset": "ds_media", "metrics": ["media_cost", "media_click", "media_convert", "media_roi"], "dimensions": ["channel"], "x": 6, "y": 0, "w": 6, "h": 7},
                ],
            },
        ],
    },
    {
        "code": "tpl_business_receipt",
        "name": "商务回款跟踪",
        "group": "business",
        "description": "合同、回款、退款与净收入联动看板，按客户与行业观察回款质量",
        "pages": [
            {
                "name": "回款总览",
                "widgets": [
                    {"type": "kpi", "title": "合同金额", "dataset": "ds_business", "metrics": ["biz_order"], "x": 0, "y": 0, "w": 3, "h": 5},
                    {"type": "kpi", "title": "回款金额", "dataset": "ds_business", "metrics": ["biz_received"], "x": 3, "y": 0, "w": 3, "h": 5},
                    {"type": "kpi", "title": "回款率", "dataset": "ds_business", "metrics": ["biz_rate"], "x": 6, "y": 0, "w": 3, "h": 5, "options": {"decimals": 2}},
                    {"type": "kpi", "title": "净收入", "dataset": "ds_business", "metrics": ["biz_net"], "x": 9, "y": 0, "w": 3, "h": 5},
                    {"type": "line", "title": "回款与退款趋势", "dataset": "ds_business", "metrics": ["biz_received", "biz_refund"], "dimensions": ["stat_date"], "x": 0, "y": 5, "w": 7, "h": 8},
                    {"type": "bar", "title": "行业合同金额", "dataset": "ds_business", "metrics": ["biz_order"], "dimensions": ["industry"], "x": 7, "y": 5, "w": 5, "h": 8},
                ],
            },
            {
                "name": "客户明细",
                "widgets": [
                    {"type": "table", "title": "客户回款台账", "dataset": "ds_business", "metrics": ["biz_order", "biz_received", "biz_refund", "biz_net"], "dimensions": ["client"], "x": 0, "y": 0, "w": 12, "h": 9},
                ],
            },
        ],
    },
    {
        "code": "tpl_promotion_funnel",
        "name": "推广拉新漏斗",
        "group": "promotion",
        "description": "新增、活跃、首单与留存的漏斗视图，按渠道与区域拆解获客成本",
        "pages": [
            {
                "name": "拉新总览",
                "widgets": [
                    {"type": "kpi", "title": "新增用户", "dataset": "ds_promotion", "metrics": ["promo_new"], "x": 0, "y": 0, "w": 3, "h": 5},
                    {"type": "kpi", "title": "活跃用户", "dataset": "ds_promotion", "metrics": ["promo_active"], "x": 3, "y": 0, "w": 3, "h": 5},
                    {"type": "kpi", "title": "获客成本", "dataset": "ds_promotion", "metrics": ["promo_cac"], "x": 6, "y": 0, "w": 3, "h": 5, "options": {"decimals": 2}},
                    {"type": "kpi", "title": "次日留存率", "dataset": "ds_promotion", "metrics": ["promo_keep"], "x": 9, "y": 0, "w": 3, "h": 5, "options": {"decimals": 2}},
                    {"type": "funnel", "title": "拉新转化漏斗", "dataset": "ds_promotion", "metrics": ["promo_new", "promo_active", "promo_orders"], "dimensions": ["channel"], "x": 0, "y": 5, "w": 6, "h": 9},
                    {"type": "line", "title": "新增与费用趋势", "dataset": "ds_promotion", "metrics": ["promo_new", "promo_cost"], "dimensions": ["stat_date"], "x": 6, "y": 5, "w": 6, "h": 9},
                ],
            },
            {
                "name": "区域分布",
                "widgets": [
                    {"type": "pie", "title": "区域新增占比", "dataset": "ds_promotion", "metrics": ["promo_new"], "dimensions": ["region"], "x": 0, "y": 0, "w": 5, "h": 8},
                    {"type": "table", "title": "渠道拉新效率", "dataset": "ds_promotion", "metrics": ["promo_new", "promo_cost", "promo_cac", "promo_conv"], "dimensions": ["channel"], "x": 5, "y": 0, "w": 7, "h": 8},
                ],
            },
        ],
    },
    {
        "code": "tpl_compute_cost",
        "name": "算力成本监控",
        "group": "compute",
        "description": "GPU 与 CPU 资源用量、电力与单位成本监控，按项目观察资源消耗",
        "pages": [
            {
                "name": "成本总览",
                "widgets": [
                    {"type": "kpi", "title": "算力成本", "dataset": "ds_compute", "metrics": ["cmp_cost"], "x": 0, "y": 0, "w": 3, "h": 5, "options": {"compare": "mom"}},
                    {"type": "kpi", "title": "GPU 卡时", "dataset": "ds_compute", "metrics": ["cmp_gpu"], "x": 3, "y": 0, "w": 3, "h": 5},
                    {"type": "kpi", "title": "CPU 核时", "dataset": "ds_compute", "metrics": ["cmp_cpu"], "x": 6, "y": 0, "w": 3, "h": 5},
                    {"type": "kpi", "title": "单卡时成本", "dataset": "ds_compute", "metrics": ["cmp_unit"], "x": 9, "y": 0, "w": 3, "h": 5, "options": {"decimals": 2}},
                    {"type": "line", "title": "算力成本趋势", "dataset": "ds_compute", "metrics": ["cmp_cost", "cmp_energy"], "dimensions": ["stat_date"], "x": 0, "y": 5, "w": 8, "h": 8},
                    {"type": "donut", "title": "资源规格占比", "dataset": "ds_compute", "metrics": ["cmp_cost"], "dimensions": ["resource"], "x": 8, "y": 5, "w": 4, "h": 8},
                ],
            },
            {
                "name": "项目用量",
                "widgets": [
                    {"type": "stack_bar", "title": "项目资源消耗", "dataset": "ds_compute", "metrics": ["cmp_gpu", "cmp_cpu"], "dimensions": ["project"], "x": 0, "y": 0, "w": 12, "h": 8},
                ],
            },
        ],
    },
]


def _date_field(dataset_id):
    for item in repo_dataset.fields_of(dataset_id):
        if item.get("data_type") == "date":
            return item["field"]
    return ""


def _dataset_of(code):
    row = repo_dataset.get_dataset_by_code(code)
    return row


def _metric_codes():
    return {item["code"]: item for item in repo_metric.list_metrics()}


def catalog():
    known = _metric_codes()
    result = []
    for item in TEMPLATES + custom_list():
        widgets = 0
        missing = set()
        for page in item.get("pages") or []:
            for widget in page.get("widgets") or []:
                widgets += 1
                for code in widget.get("metrics") or []:
                    if code not in known:
                        missing.add(code)
        result.append(
            {
                "code": item["code"],
                "name": item["name"],
                "group": item.get("group") or "media",
                "group_name": GROUPS.get(item.get("group") or "media", "媒体投放"),
                "description": item.get("description") or "",
                "pages": len(item.get("pages") or []),
                "widgets": widgets,
                "custom": bool(item.get("custom")),
                "ready": not missing,
                "missing": sorted(missing),
            }
        )
    return result


def get(code):
    for item in TEMPLATES + custom_list():
        if item["code"] == code:
            return item
    raise ApiError("模板不存在")


def _window(days):
    end = timex.today()
    start = timex.add_days(end, -int(days) + 1)
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


def _query(widget, days):
    dataset = _dataset_of(widget["dataset"]) if widget.get("dataset") else None
    dataset_id = int(widget.get("dataset_id") or 0) or (dataset or {}).get("id")
    if not dataset_id:
        return None
    metrics = [code for code in widget.get("metrics") or [] if code]
    dimensions = list(widget.get("dimensions") or [])
    payload = {"dataset_id": dataset_id, "metrics": metrics, "dimensions": dimensions, "limit": 300}
    field = _date_field(dataset_id)
    if field and dimensions:
        start, end = _window(days)
        payload["time"] = {"field": field, "start": start, "end": end, "period": "day"}
    try:
        return dsl.normalize_query(payload)
    except Exception:
        return None


def build_page(page, days=30):
    widgets = []
    for index, spec in enumerate(page.get("widgets") or []):
        widget = {
            "type": spec.get("type") or "line",
            "title": spec.get("title") or "未命名组件",
            "x": spec.get("x") or 0,
            "y": spec.get("y") or 0,
            "w": spec.get("w") or 6,
            "h": spec.get("h") or 8,
            "options": spec.get("options") or {},
            "z": index,
        }
        query = _query(spec, days)
        if query:
            widget["query"] = query
        widgets.append(widget)
    return dsl.normalize_page({"canvas": {"width": 1920, "height": 1080, "theme": "light"}, "widgets": widgets})


def preview(code, days=30):
    item = get(code)
    pages = []
    for page in item.get("pages") or []:
        normalized = build_page(page, days)
        pages.append(
            {
                "name": page.get("name") or "页面",
                "widgets": [
                    {
                        "type": widget["type"],
                        "title": widget["title"],
                        "metrics": (widget.get("query") or {}).get("metrics") or [],
                        "dimensions": (widget.get("query") or {}).get("dimensions") or [],
                    }
                    for widget in normalized["widgets"]
                ],
            }
        )
    return {"code": code, "name": item["name"], "pages": pages, "days": days}


def apply(code, name=None, group=None, user_id=0, days=30):
    item = get(code)
    dashboard_name = name or "%s（模板）" % item["name"]
    payload = {
        "name": dashboard_name,
        "group_code": group or item.get("group") or "media",
        "description": item.get("description") or "",
    }
    row = repo_dashboard.create_dashboard(payload, user_id)
    pages = repo_dashboard.get_dashboard(row["id"], with_pages=True).get("pages") or []
    created = []
    total = 0
    for index, page in enumerate(item.get("pages") or []):
        normalized = build_page(page, days)
        total += len(normalized["widgets"])
        if index < len(pages):
            page_id = pages[index]["id"]
            normalized["name"] = page.get("name") or pages[index]["name"]
            repo_dashboard.save_page(row["id"], page_id, normalized)
        else:
            added = repo_dashboard.add_page(row["id"], page.get("name") or "新页面")
            page_id = added["id"]
            normalized["name"] = page.get("name") or added["name"]
            repo_dashboard.save_page(row["id"], page_id, normalized)
        created.append({"page_id": page_id, "name": normalized["name"], "widgets": len(normalized["widgets"])})
    return {
        "ok": True,
        "dashboard": {"id": row["id"], "name": row["name"], "code": row["code"]},
        "pages": created,
        "widgets": total,
        "template": item["code"],
    }


def save_custom(payload, user_id=0):
    dashboard_id = int(payload.get("dashboard_id") or 0)
    if not dashboard_id:
        raise ApiError("请选择要保存为模板的看板")
    dashboard = repo_dashboard.get_dashboard(dashboard_id, with_pages=True)
    if not dashboard:
        raise ApiError("看板不存在")
    pages = []
    for page in dashboard.get("pages") or []:
        widgets = []
        for widget in (page.get("dsl") or {}).get("widgets") or []:
            query = widget.get("query") or {}
            widgets.append(
                {
                    "type": widget.get("type"),
                    "title": widget.get("title"),
                    "dataset": "",
                    "dataset_id": query.get("dataset_id"),
                    "metrics": query.get("metrics") or [],
                    "dimensions": query.get("dimensions") or [],
                    "x": widget.get("x"),
                    "y": widget.get("y"),
                    "w": widget.get("w"),
                    "h": widget.get("h"),
                    "options": widget.get("options") or {},
                }
            )
        pages.append({"name": page.get("name"), "widgets": widgets})
    code = (payload.get("code") or "").strip() or "tpl_custom_%s" % timex.today().strftime("%Y%m%d%H%M%S")
    item = {
        "code": code,
        "name": (payload.get("name") or dashboard["name"]).strip(),
        "group": dashboard.get("group_code") or "media",
        "description": payload.get("description") or "由看板 %s 保存的模板" % dashboard["name"],
        "custom": True,
        "owner": user_id,
        "created_at": timex.now_str(),
        "pages": pages,
    }
    repo_setting.put("%s:%s" % (STORE_PREFIX, code), json.dumps(item, ensure_ascii=False))
    return {"ok": True, "template": code, "pages": len(pages)}


def custom_list():
    rows = repo_setting.all_settings()
    result = []
    for key, value in rows.items():
        if not str(key).startswith(STORE_PREFIX + ":"):
            continue
        try:
            item = json.loads(value)
        except (TypeError, ValueError):
            continue
        if isinstance(item, dict) and item.get("code"):
            item["custom"] = True
            result.append(item)
    result.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    return result


def delete_custom(code):
    if not str(code).startswith("tpl_custom_"):
        raise ApiError("内置模板不允许删除")
    repo_setting.put("%s:%s" % (STORE_PREFIX, code), "")
    return {"ok": True, "code": code}


def stats():
    items = catalog()
    ready = len([item for item in items if item["ready"]])
    return {
        "total": len(items),
        "ready": ready,
        "custom": len([item for item in items if item["custom"]]),
        "widgets": sum(item["widgets"] for item in items),
        "groups": [
            {"code": key, "name": value, "count": len([item for item in items if item["group"] == key])}
            for key, value in GROUPS.items()
        ],
    }


def describe(code):
    item = get(code)
    lines = ["%s（%s）" % (item["name"], GROUPS.get(item.get("group") or "media", ""))]
    lines.append(item.get("description") or "")
    for page in item.get("pages") or []:
        lines.append("· %s：%d 个组件" % (page.get("name") or "页面", len(page.get("widgets") or [])))
    return "\n".join(lines)


def quick_apply_group(group, user_id=0):
    for item in TEMPLATES:
        if item["group"] == group:
            return apply(item["code"], None, group, user_id)
    raise ApiError("该业务域暂无模板")
