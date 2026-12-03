from .. import timex
from ..expr import evaluator, parser
from . import connection, repo_dataset


def list_metrics(dataset_id=None, metric_type=None, keyword=None):
    sql = (
        "SELECT m.*, d.name AS dataset_name FROM metric m "
        "LEFT JOIN dataset d ON d.id = m.dataset_id WHERE 1=1"
    )
    params = []
    if dataset_id:
        sql += " AND m.dataset_id = ?"
        params.append(int(dataset_id))
    if metric_type:
        sql += " AND m.metric_type = ?"
        params.append(metric_type)
    if keyword:
        sql += " AND (m.name LIKE ? OR m.code LIKE ?)"
        params.extend(["%%%s%%" % keyword, "%%%s%%" % keyword])
    sql += " ORDER BY m.dataset_id ASC, m.id ASC"
    return connection.query(sql, params)


def get_metric(metric_id):
    return connection.one(
        "SELECT m.*, d.name AS dataset_name FROM metric m LEFT JOIN dataset d ON d.id = m.dataset_id WHERE m.id = ?",
        (metric_id,),
    )


def get_by_code(code):
    return connection.one("SELECT * FROM metric WHERE code = ?", (code,))


def dataset_metrics(dataset_id):
    return connection.query(
        "SELECT * FROM metric WHERE dataset_id = ? AND status = 1 ORDER BY id ASC", (dataset_id,)
    )


def atomic_metrics(dataset_id):
    return connection.query(
        "SELECT * FROM metric WHERE dataset_id = ? AND metric_type = 'atomic' AND status = 1",
        (dataset_id,),
    )


def available_refs(dataset_id):
    refs = {}
    for field in repo_dataset.fields_of(dataset_id):
        refs[field["field"]] = field["data_type"]
    for metric in connection.query("SELECT code, metric_type FROM metric WHERE dataset_id = ?", (dataset_id,)):
        refs[metric["code"]] = metric["metric_type"]
    return refs


def validate_formula(dataset_id, formula):
    refs = available_refs(dataset_id)
    try:
        return evaluator.validate(formula, refs)
    except parser.ParseError as exc:
        raise ValueError("公式语法有误：%s" % exc)


def create_metric(payload):
    name = (payload.get("name") or "").strip()
    code = (payload.get("code") or "").strip()
    dataset_id = int(payload.get("dataset_id") or 0)
    metric_type = payload.get("metric_type") or "atomic"
    if not name or not code:
        raise ValueError("指标名称与编码不能为空")
    if not dataset_id:
        raise ValueError("必须选择所属数据集")
    if get_by_code(code):
        raise ValueError("指标编码 %s 已存在" % code)
    if metric_type == "atomic":
        field = payload.get("field") or ""
        if not field:
            raise ValueError("原子指标必须绑定字段")
        names = repo_dataset.field_names(dataset_id)
        if field not in names:
            raise ValueError("字段 %s 不属于该数据集" % field)
        formula = ""
        agg = payload.get("agg") or "sum"
    else:
        formula = payload.get("formula") or ""
        check = validate_formula(dataset_id, formula)
        field = ""
        agg = ""
        formula = check["normalized"]
    connection.execute(
        "INSERT INTO metric(code, name, metric_type, dataset_id, field, agg, formula, unit, decimals, caliber, status, created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            code,
            name,
            metric_type,
            dataset_id,
            field,
            agg,
            formula,
            payload.get("unit", ""),
            int(payload.get("decimals", 2)),
            payload.get("caliber", ""),
            1,
            timex.now_str(),
        ),
    )
    return get_by_code(code)


def update_metric(metric_id, payload):
    row = get_metric(metric_id)
    if not row:
        return None
    metric_type = payload.get("metric_type", row["metric_type"])
    formula = row["formula"]
    field = payload.get("field", row["field"])
    agg = payload.get("agg", row["agg"])
    if metric_type == "atomic":
        names = repo_dataset.field_names(row["dataset_id"])
        if field and field not in names:
            raise ValueError("字段 %s 不属于该数据集" % field)
        formula = ""
        agg = agg or "sum"
    else:
        source = payload.get("formula", row["formula"])
        if not source:
            raise ValueError("派生指标必须填写公式")
        check = validate_formula(row["dataset_id"], source)
        formula = check["normalized"]
        field = ""
        agg = ""
    connection.execute(
        "UPDATE metric SET name=?, metric_type=?, field=?, agg=?, formula=?, unit=?, decimals=?, caliber=?, status=? WHERE id=?",
        (
            payload.get("name", row["name"]),
            metric_type,
            field,
            agg,
            formula,
            payload.get("unit", row["unit"]),
            int(payload.get("decimals", row["decimals"])),
            payload.get("caliber", row["caliber"]),
            int(payload.get("status", row["status"])),
            metric_id,
        ),
    )
    return get_metric(metric_id)


def delete_metric(metric_id):
    used = connection.scalar(
        "SELECT COUNT(1) FROM alert_rule WHERE metric_id = ?", (metric_id,), default=0
    )
    if used:
        raise ValueError("该指标被 %d 条告警规则引用" % used)
    connection.execute("DELETE FROM metric WHERE id=?", (metric_id,))
    return True


def resolve_metric(dataset_id, code):
    row = get_by_code(code)
    if row and row["dataset_id"] == dataset_id:
        return row
    return None


def dependency_order(dataset_id):
    metrics = dataset_metrics(dataset_id)
    atomic = [item for item in metrics if item["metric_type"] == "atomic"]
    derived = [item for item in metrics if item["metric_type"] != "atomic"]
    ordered = list(atomic)
    pending = list(derived)
    codes = {item["code"] for item in atomic}
    guard = 0
    while pending and guard < 20:
        remaining = []
        for item in pending:
            refs = [name for name in parser.references(parser.parse(item["formula"] or "0"))]
            derived_refs = [name for name in refs if name not in codes and any(name == other["code"] for other in pending)]
            if not derived_refs:
                ordered.append(item)
                codes.add(item["code"])
            else:
                remaining.append(item)
        if len(remaining) == len(pending):
            ordered.extend(remaining)
            break
        pending = remaining
        guard += 1
    return ordered


def metric_map(dataset_id):
    return {item["code"]: item for item in dataset_metrics(dataset_id)}


def summary():
    rows = connection.query("SELECT metric_type, COUNT(1) AS total FROM metric GROUP BY metric_type")
    result = {"atomic": 0, "derived": 0}
    for row in rows:
        result[row["metric_type"]] = row["total"]
    result["total"] = sum(result.values())
    return result
