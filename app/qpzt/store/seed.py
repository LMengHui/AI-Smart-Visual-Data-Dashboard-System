import random
from datetime import date

from .. import timex
from ..query import dsl
from ..store import connection, repo_dashboard, repo_metric, repo_setting, repo_user

SEED_RANDOM = 20260101
DAYS = 180
CHANNELS = ["信息流", "搜索推广", "社交裂变", "内容种草"]
PLANS = ["品牌曝光", "新品拉新", "大促冲量"]
CREATIVES = ["竖版短视频", "横版图文", "直播切片"]
CLIENTS = ["恒盛信安", "云启科技", "海川物流", "明远零售", "北岸医疗"]
INDUSTRIES = ["制造业", "互联网", "物流运输", "零售连锁", "医疗健康"]
RESOURCES = ["A100-80G", "V100-32G", "CPU-通用型"]
PROJECTS = ["推荐模型训练", "视频渲染", "数据标注平台"]
REGIONS = ["华东", "华南", "华北"]


def _dates(days=DAYS):
    end = timex.today()
    start = timex.add_days(end, -days + 1)
    result = []
    current = start
    while current <= end:
        result.append(current)
        current = timex.add_days(current, 1)
    return result


def _table(datasource_id):
    return "ds_%d" % datasource_id


def _create_datasource(conn, name, file_name, remark):
    cursor = conn.execute(
        "INSERT INTO datasource(name, kind, origin, file_name, row_count, status, remark, created_at) VALUES(?,?,?,?,?,?,?,?)",
        (name, "seed", "内置示例数据", file_name, 0, 1, remark, timex.now_str()),
    )
    return cursor.lastrowid


def _create_table(conn, table, columns):
    parts = []
    for field, data_type in columns:
        parts.append('"%s" %s' % (field, "REAL" if data_type == "number" else "TEXT"))
    conn.execute("CREATE TABLE IF NOT EXISTS %s (%s)" % (table, ", ".join(parts)))


def _insert(conn, table, columns, rows):
    names = [item[0] for item in columns]
    marks = ",".join(["?"] * len(names))
    statement = "INSERT INTO %s (%s) VALUES (%s)" % (
        table,
        ", ".join('"%s"' % name for name in names),
        marks,
    )
    conn.executemany(statement, rows)
    return len(rows)


def _register_dataset(conn, code, name, group, datasource_id, table, row_count, fields):
    now = timex.now_str()
    cursor = conn.execute(
        "INSERT INTO dataset(code, name, group_code, datasource_id, table_name, refresh_mode, row_count, status, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (code, name, group, datasource_id, table, "replace", row_count, 1, now, now),
    )
    dataset_id = cursor.lastrowid
    for index, item in enumerate(fields):
        conn.execute(
            "INSERT INTO dataset_field(dataset_id, field, label, data_type, is_dim, is_metric, ordinal, sample) VALUES(?,?,?,?,?,?,?,?)",
            (
                dataset_id,
                item[0],
                item[1],
                item[2],
                int(item[3]),
                int(item[4]),
                index,
                item[5] if len(item) > 5 else "",
            ),
        )
    return dataset_id


def _dimension(code, name, dataset_id, field, level, description=""):
    connection.execute(
        "INSERT INTO dimension(code, name, dataset_id, field, level_index, parent_code, description) VALUES(?,?,?,?,?,?,?)",
        (code, name, dataset_id, field, level, "", description),
    )


def _atomic(code, name, dataset_id, field, agg, unit="", decimals=2, caliber=""):
    connection.execute(
        "INSERT INTO metric(code, name, metric_type, dataset_id, field, agg, formula, unit, decimals, caliber, status, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (code, name, "atomic", dataset_id, field, agg, "", unit, decimals, caliber, 1, timex.now_str()),
    )


def _derived(code, name, dataset_id, formula, unit="", decimals=2, caliber=""):
    connection.execute(
        "INSERT INTO metric(code, name, metric_type, dataset_id, field, agg, formula, unit, decimals, caliber, status, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (code, name, "derived", dataset_id, "", "", formula, unit, decimals, caliber, 1, timex.now_str()),
    )


def seed_media(rand):
    dates = _dates()
    columns = [
        ("stat_date", "text"),
        ("channel", "text"),
        ("plan", "text"),
        ("creative", "text"),
        ("impression", "number"),
        ("click", "number"),
        ("cost", "number"),
        ("convert", "number"),
        ("revenue", "number"),
    ]
    rows = []
    for index, day in enumerate(dates):
        growth = 1.0 + index * 0.0016
        weekend = 0.82 if day.isoweekday() >= 6 else 1.0
        for channel in CHANNELS:
            base = {"信息流": 52000, "搜索推广": 31000, "社交裂变": 24000, "内容种草": 38000}[channel]
            for plan in PLANS:
                factor = {"品牌曝光": 1.0, "新品拉新": 0.74, "大促冲量": 1.26}[plan]
                impression = int(base * factor * growth * weekend * rand.uniform(0.86, 1.18))
                ctr = {"信息流": 0.031, "搜索推广": 0.052, "社交裂变": 0.024, "内容种草": 0.041}[channel]
                click = max(1, int(impression * ctr * rand.uniform(0.85, 1.2)))
                cpc = {"信息流": 0.72, "搜索推广": 1.35, "社交裂变": 0.54, "内容种草": 0.88}[channel]
                cost = round(click * cpc * rand.uniform(0.9, 1.12), 2)
                cvr = {"信息流": 0.041, "搜索推广": 0.062, "社交裂变": 0.028, "内容种草": 0.036}[channel]
                convert = max(1, int(click * cvr * rand.uniform(0.8, 1.25)))
                revenue = round(cost * rand.uniform(1.6, 3.4), 2)
                creative = CREATIVES[(index + len(channel)) % len(CREATIVES)]
                rows.append((day.strftime("%Y-%m-%d"), channel, plan, creative, impression, click, cost, convert, revenue))
    fields = [
        ("stat_date", "统计日期", "date", 1, 0, dates[-1].strftime("%Y-%m-%d")),
        ("channel", "投放渠道", "text", 1, 0, "信息流"),
        ("plan", "投放计划", "text", 1, 0, "品牌曝光"),
        ("creative", "素材类型", "text", 1, 0, "竖版短视频"),
        ("impression", "曝光量", "number", 0, 1, "52000"),
        ("click", "点击量", "number", 0, 1, "1600"),
        ("cost", "投放消耗", "number", 0, 1, "1150.00"),
        ("convert", "转化数", "number", 0, 1, "68"),
        ("revenue", "成交金额", "number", 0, 1, "2600.00"),
    ]
    with connection.transaction() as conn:
        datasource_id = _create_datasource(conn, "媒体投放日报（示例）", "媒体投放日报.csv", "渠道、计划、素材三维度投放数据")
        table = _table(datasource_id)
        _create_table(conn, table, columns)
        count = _insert(conn, table, columns, rows)
        conn.execute("UPDATE datasource SET row_count=? WHERE id=?", (count, datasource_id))
        dataset_id = _register_dataset(conn, "ds_media", "媒体投放日报", "media", datasource_id, table, count, fields)
    _dimension("dim_media_date", "统计日期", dataset_id, "stat_date", 1, "按日汇总")
    _dimension("dim_media_channel", "投放渠道", dataset_id, "channel", 2, "媒体渠道层级")
    _dimension("dim_media_plan", "投放计划", dataset_id, "plan", 3, "计划层级")
    _dimension("dim_media_creative", "素材类型", dataset_id, "creative", 4, "素材层级")
    _atomic("media_impression", "曝光量", dataset_id, "impression", "sum", "次", 0, "创意展现次数合计")
    _atomic("media_click", "点击量", dataset_id, "click", "sum", "次", 0, "有效点击合计")
    _atomic("media_cost", "投放消耗", dataset_id, "cost", "sum", "元", 2, "媒体账户实际扣费")
    _atomic("media_convert", "转化数", dataset_id, "convert", "sum", "个", 0, "落地页转化计数")
    _atomic("media_revenue", "成交金额", dataset_id, "revenue", "sum", "元", 2, "归因成交金额")
    _derived("media_ctr", "点击率", dataset_id, "media_click / media_impression * 100", "%", 2, "点击量除以曝光量")
    _derived("media_cpc", "平均点击成本", dataset_id, "media_cost / media_click", "元", 2, "消耗除以点击量")
    _derived("media_roi", "投入产出比", dataset_id, "media_revenue / media_cost", "", 2, "成交金额除以消耗")
    _derived("media_cvr", "转化率", dataset_id, "media_convert / media_click * 100", "%", 2, "转化数除以点击量")
    return dataset_id


def seed_business(rand):
    dates = _dates()
    columns = [
        ("stat_date", "text"),
        ("client", "text"),
        ("industry", "text"),
        ("contract_type", "text"),
        ("order_amount", "number"),
        ("received_amount", "number"),
        ("refund_amount", "number"),
        ("service_cost", "number"),
    ]
    rows = []
    for index, day in enumerate(dates):
        if day.isoweekday() == 7:
            continue
        for position, client in enumerate(CLIENTS):
            if (index + position) % 3 == 0:
                continue
            order = round(rand.uniform(180000, 460000) * (1 + index * 0.0012), 2)
            received = round(order * rand.uniform(0.52, 0.94), 2)
            refund = round(order * rand.uniform(0, 0.035), 2)
            cost = round(order * rand.uniform(0.32, 0.58), 2)
            rows.append(
                (
                    day.strftime("%Y-%m-%d"),
                    client,
                    INDUSTRIES[position],
                    ["年度框架", "单项目", "按量结算"][position % 3],
                    order,
                    received,
                    refund,
                    cost,
                )
            )
    fields = [
        ("stat_date", "统计日期", "date", 1, 0, dates[-1].strftime("%Y-%m-%d")),
        ("client", "客户名称", "text", 1, 0, CLIENTS[0]),
        ("industry", "所属行业", "text", 1, 0, INDUSTRIES[0]),
        ("contract_type", "合同类型", "text", 1, 0, "年度框架"),
        ("order_amount", "合同金额", "number", 0, 1, "320000.00"),
        ("received_amount", "回款金额", "number", 0, 1, "210000.00"),
        ("refund_amount", "退款金额", "number", 0, 1, "3200.00"),
        ("service_cost", "服务成本", "number", 0, 1, "150000.00"),
    ]
    with connection.transaction() as conn:
        datasource_id = _create_datasource(conn, "商务合作台账（示例）", "商务合作台账.csv", "客户、行业、合同类型维度")
        table = _table(datasource_id)
        _create_table(conn, table, columns)
        count = _insert(conn, table, columns, rows)
        conn.execute("UPDATE datasource SET row_count=? WHERE id=?", (count, datasource_id))
        dataset_id = _register_dataset(conn, "ds_business", "商务合作台账", "business", datasource_id, table, count, fields)
    _dimension("dim_biz_date", "统计日期", dataset_id, "stat_date", 1, "按日汇总")
    _dimension("dim_biz_client", "客户名称", dataset_id, "client", 2, "客户层级")
    _dimension("dim_biz_industry", "所属行业", dataset_id, "industry", 3, "行业层级")
    _atomic("biz_order", "合同金额", dataset_id, "order_amount", "sum", "元", 2, "签订合同总金额")
    _atomic("biz_received", "回款金额", dataset_id, "received_amount", "sum", "元", 2, "实际到账金额")
    _atomic("biz_refund", "退款金额", dataset_id, "refund_amount", "sum", "元", 2, "客户退款金额")
    _atomic("biz_cost", "服务成本", dataset_id, "service_cost", "sum", "元", 2, "交付人力与外采成本")
    _derived("biz_rate", "回款率", dataset_id, "biz_received / biz_order * 100", "%", 2, "回款金额除以合同金额")
    _derived("biz_net", "净收入", dataset_id, "biz_received - biz_refund - biz_cost", "元", 2, "回款减退款再减成本")
    return dataset_id


def seed_promotion(rand):
    dates = _dates()
    columns = [
        ("stat_date", "text"),
        ("channel", "text"),
        ("region", "text"),
        ("new_user", "number"),
        ("active_user", "number"),
        ("cost", "number"),
        ("retention", "number"),
        ("orders", "number"),
    ]
    rows = []
    for index, day in enumerate(dates):
        wave = 1.0 + (index % 30) * 0.006
        for channel in ["应用商店", "私域社群", "短视频引流", "地推活动"]:
            for region in REGIONS:
                base = {"应用商店": 620, "私域社群": 340, "短视频引流": 880, "地推活动": 210}[channel]
                new_user = int(base * wave * rand.uniform(0.72, 1.35))
                active_user = int(new_user * rand.uniform(2.2, 4.6))
                cost = round(new_user * rand.uniform(4.2, 11.8), 2)
                retention = int(active_user * rand.uniform(0.18, 0.42))
                orders = int(new_user * rand.uniform(0.06, 0.19))
                rows.append(
                    (day.strftime("%Y-%m-%d"), channel, region, new_user, active_user, cost, retention, orders)
                )
    fields = [
        ("stat_date", "统计日期", "date", 1, 0, dates[-1].strftime("%Y-%m-%d")),
        ("channel", "获客渠道", "text", 1, 0, "应用商店"),
        ("region", "投放区域", "text", 1, 0, "华东"),
        ("new_user", "新增用户", "number", 0, 1, "620"),
        ("active_user", "活跃用户", "number", 0, 1, "1800"),
        ("cost", "推广费用", "number", 0, 1, "4200.00"),
        ("retention", "次留人数", "number", 0, 1, "420"),
        ("orders", "首单数", "number", 0, 1, "58"),
    ]
    with connection.transaction() as conn:
        datasource_id = _create_datasource(conn, "推广拉新日报（示例）", "推广拉新日报.csv", "渠道与区域维度拉新数据")
        table = _table(datasource_id)
        _create_table(conn, table, columns)
        count = _insert(conn, table, columns, rows)
        conn.execute("UPDATE datasource SET row_count=? WHERE id=?", (count, datasource_id))
        dataset_id = _register_dataset(conn, "ds_promotion", "推广拉新日报", "promotion", datasource_id, table, count, fields)
    _dimension("dim_promo_date", "统计日期", dataset_id, "stat_date", 1, "按日汇总")
    _dimension("dim_promo_channel", "获客渠道", dataset_id, "channel", 2, "渠道层级")
    _dimension("dim_promo_region", "投放区域", dataset_id, "region", 3, "区域层级")
    _atomic("promo_new", "新增用户", dataset_id, "new_user", "sum", "人", 0, "注册新增用户数")
    _atomic("promo_active", "活跃用户", dataset_id, "active_user", "sum", "人", 0, "日活跃用户数")
    _atomic("promo_cost", "推广费用", dataset_id, "cost", "sum", "元", 2, "渠道实际支出")
    _atomic("promo_retention", "次留人数", dataset_id, "retention", "sum", "人", 0, "次日留存用户数")
    _atomic("promo_orders", "首单数", dataset_id, "orders", "sum", "单", 0, "新用户首单数量")
    _derived("promo_cac", "获客成本", dataset_id, "promo_cost / promo_new", "元", 2, "推广费用除以新增用户")
    _derived("promo_keep", "次日留存率", dataset_id, "promo_retention / promo_active", "%", 2, "次留人数除以活跃用户")
    _derived("promo_conv", "首单转化率", dataset_id, "promo_orders / promo_new", "%", 2, "首单数除以新增用户")
    return dataset_id


def seed_compute(rand):
    dates = _dates()
    columns = [
        ("stat_date", "text"),
        ("resource", "text"),
        ("project", "text"),
        ("gpu_hours", "number"),
        ("cpu_hours", "number"),
        ("unit_price", "number"),
        ("energy_cost", "number"),
        ("utilization", "number"),
    ]
    rows = []
    for index, day in enumerate(dates):
        for resource in RESOURCES:
            for project in PROJECTS:
                gpu = int({"A100-80G": 420, "V100-32G": 680, "CPU-通用型": 0}[resource] * rand.uniform(0.62, 1.32))
                cpu = int({"A100-80G": 900, "V100-32G": 1200, "CPU-通用型": 5400}[resource] * rand.uniform(0.6, 1.4))
                price = {"A100-80G": 28.6, "V100-32G": 15.4, "CPU-通用型": 1.35}[resource]
                energy = round((gpu * 0.42 + cpu * 0.06) * rand.uniform(0.85, 1.15), 2)
                utilization = round(rand.uniform(0.46, 0.96), 4)
                rows.append(
                    (day.strftime("%Y-%m-%d"), resource, project, gpu, cpu, price, energy, utilization)
                )
    fields = [
        ("stat_date", "统计日期", "date", 1, 0, dates[-1].strftime("%Y-%m-%d")),
        ("resource", "算力规格", "text", 1, 0, "A100-80G"),
        ("project", "所属项目", "text", 1, 0, "推荐模型训练"),
        ("gpu_hours", "GPU 卡时", "number", 0, 1, "420"),
        ("cpu_hours", "CPU 核时", "number", 0, 1, "900"),
        ("unit_price", "单价", "number", 0, 1, "28.60"),
        ("energy_cost", "电力成本", "number", 0, 1, "210.40"),
        ("utilization", "利用率", "number", 0, 1, "0.82"),
    ]
    with connection.transaction() as conn:
        datasource_id = _create_datasource(conn, "算力资源日报（示例）", "算力资源日报.csv", "算力规格与项目维度资源消耗")
        table = _table(datasource_id)
        _create_table(conn, table, columns)
        count = _insert(conn, table, columns, rows)
        conn.execute("UPDATE datasource SET row_count=? WHERE id=?", (count, datasource_id))
        dataset_id = _register_dataset(conn, "ds_compute", "算力资源日报", "compute", datasource_id, table, count, fields)
    _dimension("dim_cmp_date", "统计日期", dataset_id, "stat_date", 1, "按日汇总")
    _dimension("dim_cmp_resource", "算力规格", dataset_id, "resource", 2, "资源规格层级")
    _dimension("dim_cmp_project", "所属项目", dataset_id, "project", 3, "项目层级")
    _atomic("cmp_gpu", "GPU 卡时", dataset_id, "gpu_hours", "sum", "卡时", 0, "GPU 使用卡时合计")
    _atomic("cmp_cpu", "CPU 核时", dataset_id, "cpu_hours", "sum", "核时", 0, "CPU 使用核时合计")
    _atomic("cmp_energy", "电力成本", dataset_id, "energy_cost", "sum", "元", 2, "机房电力分摊成本")
    _derived(
        "cmp_cost",
        "算力成本",
        dataset_id,
        "cmp_gpu * 28.6 + cmp_cpu * 1.35 + cmp_energy",
        "元",
        2,
        "按卡时与核时单价折算加电力成本",
    )
    _derived("cmp_unit", "单卡时成本", dataset_id, "cmp_cost / cmp_gpu", "元", 2, "算力成本除以卡时")
    return dataset_id


def _widget(kind, title, x, y, w, h, dataset_id, metrics, dims, date_field, filters=None, options=None, days=90):
    end = timex.today()
    start = timex.add_days(end, -days + 1)
    query = {
        "dataset_id": dataset_id,
        "metrics": metrics,
        "dimensions": dims,
        "filters": filters or [],
        "time": {
            "field": date_field,
            "start": start.strftime("%Y-%m-%d"),
            "end": end.strftime("%Y-%m-%d"),
            "period": "day",
        },
        "limit": 400,
    }
    return dsl.normalize_widget(
        {
            "type": kind,
            "title": title,
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "query": query,
            "options": options or {},
        }
    )


def seed_dashboards(media_id, business_id, promo_id, compute_id):
    media_page = {
        "name": "投放总览",
        "canvas": {"width": 1920, "height": 1080, "theme": "dark", "background": "#0b1626"},
        "widgets": [
            _widget("kpi", "投放消耗", 0, 0, 3, 5, media_id, ["media_cost"], [], "stat_date"),
            _widget("kpi", "点击率", 3, 0, 3, 5, media_id, ["media_ctr"], [], "stat_date"),
            _widget("kpi", "投入产出比", 6, 0, 3, 5, media_id, ["media_roi"], [], "stat_date"),
            _widget("kpi", "转化数", 9, 0, 3, 5, media_id, ["media_convert"], [], "stat_date"),
            _widget("line", "消耗与成交趋势", 0, 5, 8, 9, media_id, ["media_cost", "media_revenue"], ["stat_date"], "stat_date"),
            _widget("pie", "渠道消耗占比", 8, 5, 4, 9, media_id, ["media_cost"], ["channel"], "stat_date"),
            _widget("funnel", "投放转化漏斗", 0, 14, 6, 9, media_id, ["media_impression", "media_click", "media_convert"], ["channel"], "stat_date"),
            _widget("bar", "计划消耗对比", 6, 14, 6, 9, media_id, ["media_cost"], ["plan"], "stat_date"),
            _widget("table", "渠道明细", 0, 23, 12, 9, media_id, ["media_cost", "media_click", "media_ctr", "media_roi"], ["channel"], "stat_date"),
        ],
    }
    business_page = {
        "name": "商务经营",
        "canvas": {"width": 1920, "height": 1080, "theme": "dark", "background": "#0b1626"},
        "widgets": [
            _widget("kpi", "合同金额", 0, 0, 4, 5, business_id, ["biz_order"], [], "stat_date"),
            _widget("kpi", "回款金额", 4, 0, 4, 5, business_id, ["biz_received"], [], "stat_date"),
            _widget("kpi", "回款率", 8, 0, 4, 5, business_id, ["biz_rate"], [], "stat_date"),
            _widget("area", "回款趋势", 0, 5, 8, 9, business_id, ["biz_received"], ["stat_date"], "stat_date"),
            _widget("donut", "行业合同占比", 8, 5, 4, 9, business_id, ["biz_order"], ["industry"], "stat_date"),
            _widget("bar", "客户净收入", 0, 14, 12, 9, business_id, ["biz_net"], ["client"], "stat_date"),
        ],
    }
    promo_page = {
        "name": "拉新分析",
        "canvas": {"width": 1920, "height": 1080, "theme": "dark", "background": "#0b1626"},
        "widgets": [
            _widget("kpi", "新增用户", 0, 0, 3, 5, promo_id, ["promo_new"], [], "stat_date"),
            _widget("kpi", "获客成本", 3, 0, 3, 5, promo_id, ["promo_cac"], [], "stat_date"),
            _widget("kpi", "次日留存率", 6, 0, 3, 5, promo_id, ["promo_keep"], [], "stat_date"),
            _widget("kpi", "首单转化率", 9, 0, 3, 5, promo_id, ["promo_conv"], [], "stat_date"),
            _widget("line", "新增与成本趋势", 0, 5, 12, 9, promo_id, ["promo_new", "promo_cac"], ["stat_date"], "stat_date"),
            _widget("bar", "渠道新增对比", 0, 14, 6, 9, promo_id, ["promo_new"], ["channel"], "stat_date"),
            _widget("radar", "渠道能力雷达", 6, 14, 6, 9, promo_id, ["promo_cac", "promo_keep", "promo_conv"], ["channel"], "stat_date"),
        ],
    }
    compute_page = {
        "name": "算力成本",
        "canvas": {"width": 1920, "height": 1080, "theme": "dark", "background": "#0b1626"},
        "widgets": [
            _widget("kpi", "算力成本", 0, 0, 4, 5, compute_id, ["cmp_cost"], [], "stat_date"),
            _widget("kpi", "GPU 卡时", 4, 0, 4, 5, compute_id, ["cmp_gpu"], [], "stat_date"),
            _widget("kpi", "单卡时成本", 8, 0, 4, 5, compute_id, ["cmp_unit"], [], "stat_date"),
            _widget("line", "算力成本趋势", 0, 5, 8, 9, compute_id, ["cmp_cost"], ["stat_date"], "stat_date"),
            _widget("pie", "资源规格成本占比", 8, 5, 4, 9, compute_id, ["cmp_cost"], ["resource"], "stat_date"),
            _widget("stack_bar", "项目资源消耗", 0, 14, 12, 9, compute_id, ["cmp_gpu", "cmp_cpu"], ["project"], "stat_date"),
        ],
    }
    mapping = [
        ("db_media_screen", "媒体投放运营大屏", "media", media_page),
        ("db_business_screen", "商务经营看板", "business", business_page),
        ("db_promo_screen", "推广拉新看板", "promotion", promo_page),
        ("db_compute_screen", "算力成本看板", "compute", compute_page),
    ]
    for code, name, group, page in mapping:
        dashboard = repo_dashboard.create_dashboard(
            {"name": name, "code": code, "group_code": group, "description": "内置示例看板，可直接发布为大屏"}, 1
        )
        dashboard = repo_dashboard.get_dashboard(dashboard["id"])
        page_id = dashboard["pages"][0]["id"]
        repo_dashboard.save_page(dashboard["id"], page_id, page)
        repo_dashboard.publish(dashboard["id"], "初始化发布")
    return len(mapping)


def seed_alerts(media_id, compute_id):
    media_cost = repo_metric.get_by_code("media_cost")
    cmp_cost = repo_metric.get_by_code("cmp_cost")
    ctr = repo_metric.get_by_code("media_ctr")
    rules = [
        ("投放消耗日环比异常", media_cost["id"], "mom", ">", 25.0, "warn", 120, 3, "运营组"),
        ("点击率低于警戒线", ctr["id"], "threshold", "<", 2.5, "critical", 240, 2, "投放组"),
        ("算力成本连续走高", cmp_cost["id"], "streak", ">", 120000, "info", 180, 3, "运维组"),
    ]
    for name, metric_id, condition, operator, threshold, level, silence, window, receivers in rules:
        metric = repo_metric.get_metric(metric_id)
        connection.execute(
            "INSERT INTO alert_rule(name, metric_id, metric_code, scope_json, condition_type, operator, threshold, level, silence_min, window_n, receivers, status, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                name,
                metric_id,
                metric["code"],
                '{"period": "day", "window": 30}',
                condition,
                operator,
                threshold,
                level,
                silence,
                window,
                receivers,
                1,
                timex.now_str(),
            ),
        )
    return len(rules)


def seed_reports():
    tasks = [
        ("媒体投放日报推送", 1, "day", "09:00", 1, 1, "运营组、投放组"),
        ("商务经营周报", 2, "week", "10:30", 1, 1, "商务总监"),
    ]
    cursor_ids = [row["id"] for row in connection.query("SELECT id FROM dashboard ORDER BY id ASC")]
    for name, dashboard_position, period, run_time, weekday, monthday, receivers in tasks:
        if dashboard_position <= len(cursor_ids):
            dashboard_id = cursor_ids[dashboard_position - 1]
        else:
            continue
        connection.execute(
            "INSERT INTO report_task(name, dashboard_id, page_id, period, run_time, weekday, monthday, receivers, formats, status, next_run_at, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                name,
                dashboard_id,
                None,
                period,
                run_time,
                weekday,
                monthday,
                receivers,
                "csv,html",
                1,
                timex.now_str(),
                timex.now_str(),
            ),
        )
    return len(tasks)


def seed_users():
    samples = [
        ("designer", "王佳驿", "designer", "运营中心"),
        ("analyst", "陈思远", "analyst", "数据组"),
        ("viewer", "李静", "viewer", "管理层"),
    ]
    created = 0
    for account, name, role, dept in samples:
        if repo_user.get_by_account(account):
            continue
        repo_user.create_user(
            {"account": account, "name": name, "password": "qpzt123", "role_code": role, "dept": dept}
        )
        created += 1
    return created


def ensure_seed():
    if connection.scalar("SELECT COUNT(1) FROM dataset", default=0):
        return {"seeded": False, "reason": "已有数据集，跳过初始化"}
    rand = random.Random(SEED_RANDOM)
    media_id = seed_media(rand)
    business_id = seed_business(rand)
    promo_id = seed_promotion(rand)
    compute_id = seed_compute(rand)
    dashboards = seed_dashboards(media_id, business_id, promo_id, compute_id)
    alerts = seed_alerts(media_id, compute_id)
    reports = seed_reports()
    users = seed_users()
    repo_setting.put("seed_at", timex.now_str())
    return {
        "seeded": True,
        "datasets": 4,
        "dashboards": dashboards,
        "alerts": alerts,
        "reports": reports,
        "users": users,
    }
