from ..expr import parser
from ..errors import ApiError
from ..store import repo_dataset, repo_metric
from . import dsl

OP_SQL = {
    "eq": "=",
    "ne": "<>",
    "gt": ">",
    "gte": ">=",
    "lt": "<",
    "lte": "<=",
}

AGG_SQL = {
    "sum": "SUM(%s)",
    "avg": "AVG(%s)",
    "count": "COUNT(%s)",
    "count_distinct": "COUNT(DISTINCT %s)",
    "max": "MAX(%s)",
    "min": "MIN(%s)",
}


def quote(name):
    return '"%s"' % str(name).replace('"', '""')


def measure_alias(name):
    return "m_%s" % name


def dim_alias(index):
    return "g_%d" % index


class QueryPlan:
    def __init__(self):
        self.dimensions = []
        self.measures = []
        self.formulas = []
        self.refs = {}
        self.dataset_name = ""
        self.table = ""

    def measure_codes(self):
        return [item["code"] for item in self.measures]

    def dimension_fields(self):
        return [item["field"] for item in self.dimensions]


def _field_types(dataset_id):
    return {item["field"]: item["data_type"] for item in repo_dataset.fields_of(dataset_id)}


def _resolve_metric(dataset_id, code, plan, visited):
    if code in visited:
        raise ApiError("指标 %s 存在循环引用" % code)
    metric = repo_metric.get_by_code(code)
    if not metric or metric["dataset_id"] != dataset_id:
        raise ApiError("指标 %s 不存在或不属于当前数据集" % code)
    if metric["metric_type"] == "atomic":
        if not metric["field"]:
            raise ApiError("指标 %s 缺少绑定字段" % code)
        template = AGG_SQL.get(metric["agg"] or "sum")
        if not template:
            raise ApiError("指标 %s 的聚合方式 %s 不受支持" % (code, metric["agg"]))
        plan.measures.append(
            {
                "code": code,
                "name": metric["name"],
                "alias": measure_alias(code),
                "expr": template % quote(metric["field"]),
                "unit": metric["unit"],
                "decimals": metric["decimals"],
                "metric_type": "atomic",
            }
        )
        plan.refs[code] = measure_alias(code)
        return
    source = metric["formula"] or ""
    if not source:
        raise ApiError("派生指标 %s 缺少公式" % code)
    tree = parser.parse(source)
    names = parser.references(tree)
    for name in names:
        if name in plan.refs:
            continue
        sibling = repo_metric.get_by_code(name)
        if sibling and sibling["dataset_id"] == dataset_id:
            _resolve_metric(dataset_id, name, plan, visited | {code})
        else:
            plan.refs[name] = measure_alias(name)
    plan.formulas.append(
        {
            "code": code,
            "name": metric["name"],
            "alias": measure_alias(code),
            "tree": tree,
            "unit": metric["unit"],
            "decimals": metric["decimals"],
            "metric_type": metric["metric_type"],
        }
    )
    plan.refs[code] = measure_alias(code)


def build_plan(query):
    dataset = repo_dataset.get_dataset(query["dataset_id"], with_fields=False)
    if not dataset:
        raise ApiError("数据集不存在")
    plan = QueryPlan()
    plan.table = dataset["table_name"]
    plan.dataset_name = dataset["name"]
    field_types = _field_types(query["dataset_id"])
    for index, field in enumerate(query["dimensions"]):
        if field not in field_types:
            raise ApiError("维度字段 %s 不属于数据集 %s" % (field, dataset["name"]))
        plan.dimensions.append(
            {
                "field": field,
                "alias": dim_alias(index),
                "index": index,
                "label": _label_of(query["dataset_id"], field),
                "data_type": field_types[field],
            }
        )
    if not query["metrics"]:
        raise ApiError("查询至少需要一个指标")
    for code in query["metrics"]:
        _resolve_metric(query["dataset_id"], code, plan, set())
    missing = []
    known = {item["alias"] for item in plan.measures} | {item["alias"] for item in plan.formulas}
    for name in list(plan.refs.keys()):
        if name in field_types:
            if measure_alias(name) not in known:
                plan.measures.append(
                    {
                        "code": name,
                        "name": _label_of(query["dataset_id"], name),
                        "alias": measure_alias(name),
                        "expr": AGG_SQL["sum"] % quote(name),
                        "unit": "",
                        "decimals": 2,
                        "metric_type": "field",
                    }
                )
                known.add(measure_alias(name))
        elif measure_alias(name) not in known:
            missing.append(name)
    if missing:
        raise ApiError("查询引用了未知字段：%s" % "、".join(missing))
    seen = set()
    deduped = []
    for item in plan.measures:
        if item["alias"] in seen:
            continue
        seen.add(item["alias"])
        deduped.append(item)
    plan.measures = deduped
    return plan


def _label_of(dataset_id, field):
    for item in repo_dataset.fields_of(dataset_id):
        if item["field"] == field:
            return item["label"] or field
    return field


def build_where(dataset_id, query, field_types):
    clauses = []
    params = []
    time_part = query.get("time")
    if time_part:
        field = time_part["field"]
        if field not in field_types:
            raise ApiError("时间字段 %s 不属于该数据集" % field)
        clauses.append("%s BETWEEN ? AND ?" % quote(field))
        params.extend([time_part["start"], time_part["end"]])
    for item in query.get("filters") or []:
        field = item["field"]
        if field not in field_types:
            raise ApiError("筛选字段 %s 不属于该数据集" % field)
        operator = item["op"]
        value = item["value"]
        column = quote(field)
        if operator == "in":
            marks = ",".join(["?"] * len(value))
            clauses.append("%s IN (%s)" % (column, marks))
            params.extend(value)
        elif operator == "not_in":
            marks = ",".join(["?"] * len(value))
            clauses.append("%s NOT IN (%s)" % (column, marks))
            params.extend(value)
        elif operator == "like":
            clauses.append("%s LIKE ?" % column)
            params.append("%%%s%%" % value)
        elif operator == "between":
            clauses.append("%s BETWEEN ? AND ?" % column)
            params.extend([value[0], value[1]])
        else:
            clauses.append("%s %s ?" % (column, OP_SQL[operator]))
            params.append(value)
    return clauses, params


def build_sql(dataset_id, query, plan):
    field_types = _field_types(dataset_id)
    clauses, params = build_where(dataset_id, query, field_types)
    select_parts = []
    for dim in plan.dimensions:
        select_parts.append("%s AS %s" % (quote(dim["field"]), quote(dim["alias"])))
    for measure in plan.measures:
        select_parts.append("%s AS %s" % (measure["expr"], quote(measure["alias"])))
    if not select_parts:
        raise ApiError("查询没有可选择的列")
    sql = "SELECT %s FROM %s" % (", ".join(select_parts), plan.table)
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    if plan.dimensions:
        sql += " GROUP BY " + ", ".join(quote(item["field"]) for item in plan.dimensions)
    alias_map = {dim["field"]: dim["alias"] for dim in plan.dimensions}
    for measure in plan.measures:
        alias_map[measure["code"]] = measure["alias"]
        alias_map[measure["alias"]] = measure["alias"]
    order = query.get("order")
    if order and plan.dimensions:
        key = alias_map.get(order["by"])
        if key:
            sql += " ORDER BY %s %s" % (quote(key), "DESC" if order["desc"] else "ASC")
    elif plan.dimensions:
        sql += " ORDER BY %s ASC" % quote(plan.dimensions[0]["alias"])
    sql += " LIMIT ?"
    params.append(int(query.get("limit") or 500))
    return sql, params, alias_map


def explain(dataset_id, query):
    plan = build_plan(query)
    sql, params, _ = build_sql(dataset_id, query, plan)
    return {
        "sql": sql,
        "params": params,
        "dimensions": [item["field"] for item in plan.dimensions],
        "measures": plan.measure_codes(),
        "formulas": [item["code"] for item in plan.formulas],
    }


def describe_dataset(dataset_id):
    dataset = repo_dataset.get_dataset(dataset_id)
    if not dataset:
        raise ApiError("数据集不存在")
    return {
        "id": dataset["id"],
        "name": dataset["name"],
        "table": dataset["table_name"],
        "row_count": dataset["row_count"],
        "fields": [
            {
                "field": item["field"],
                "label": item["label"],
                "data_type": item["data_type"],
                "is_dim": item["is_dim"],
                "is_metric": item["is_metric"],
            }
            for item in dataset.get("fields", [])
        ],
        "metrics": [
            {"code": item["code"], "name": item["name"], "metric_type": item["metric_type"]}
            for item in repo_metric.dataset_metrics(dataset_id)
        ],
    }


def default_query(dataset_id):
    dataset = repo_dataset.get_dataset(dataset_id)
    if not dataset:
        raise ApiError("数据集不存在")
    dims = [item["field"] for item in repo_dataset.dimension_fields(dataset_id)]
    metrics = [item["code"] for item in repo_metric.dataset_metrics(dataset_id)]
    date_fields = [item["field"] for item in dataset.get("fields", []) if item["data_type"] == "date"]
    time_part = None
    if date_fields:
        time_part = {"field": date_fields[0], "start": "2000-01-01", "end": "2099-12-31", "period": "day"}
    return {
        "dataset_id": dataset_id,
        "metrics": metrics[:3],
        "dimensions": [dims[0]] if dims else [],
        "filters": [],
        "time": time_part,
        "limit": 200,
    }


def chart_type_for(metrics, dimensions):
    if len(metrics) == 1 and not dimensions:
        return "kpi"
    if len(dimensions) >= 2:
        return "table"
    if len(metrics) == 1:
        return "line" if dimensions else "bar"
    return "stack_bar"


def suggest_widget(dataset_id, index=0):
    query = default_query(dataset_id)
    widget_type = chart_type_for(query["metrics"], query["dimensions"])
    return dsl.normalize_widget(
        {
            "type": widget_type,
            "title": repo_dataset.get_dataset(dataset_id, with_fields=False)["name"],
            "x": (index % 2) * 6,
            "y": (index // 2) * 8,
            "w": 6,
            "h": 8,
            "query": query,
        },
        index,
    )
