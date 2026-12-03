from .. import timex
from . import connection


def list_datasets(group_code=None, keyword=None, status=None):
    sql = (
        "SELECT d.*, s.name AS source_name, s.file_name AS file_name, "
        "(SELECT COUNT(1) FROM dataset_field f WHERE f.dataset_id = d.id) AS field_count, "
        "(SELECT COUNT(1) FROM metric m WHERE m.dataset_id = d.id AND m.status = 1) AS metric_count "
        "FROM dataset d LEFT JOIN datasource s ON s.id = d.datasource_id WHERE 1 = 1"
    )
    params = []
    if group_code:
        sql += " AND d.group_code = ?"
        params.append(group_code)
    if keyword:
        sql += " AND (d.name LIKE ? OR d.code LIKE ?)"
        params.extend(["%%%s%%" % keyword, "%%%s%%" % keyword])
    if status is not None:
        sql += " AND d.status = ?"
        params.append(int(status))
    sql += " ORDER BY d.id DESC"
    return connection.query(sql, params)


def get_dataset(dataset_id, with_fields=True):
    row = connection.one("SELECT * FROM dataset WHERE id = ?", (dataset_id,))
    if not row:
        return None
    if with_fields:
        row["fields"] = fields_of(dataset_id)
    return row


def get_dataset_by_code(code):
    return connection.one("SELECT * FROM dataset WHERE code = ?", (code,))


def fields_of(dataset_id):
    return connection.query(
        "SELECT * FROM dataset_field WHERE dataset_id = ? ORDER BY ordinal ASC",
        (dataset_id,),
    )


def field_names(dataset_id):
    return [row["field"] for row in fields_of(dataset_id)]


def metric_fields(dataset_id):
    return [row for row in fields_of(dataset_id) if row["is_metric"]]


def dimension_fields(dataset_id):
    return [row for row in fields_of(dataset_id) if row["is_dim"]]


def table_of(dataset_id):
    row = connection.one("SELECT table_name FROM dataset WHERE id = ?", (dataset_id,))
    return row["table_name"] if row else None


def preview(dataset_id, limit=20, offset=0, keyword=None):
    table = table_of(dataset_id)
    if not table:
        return {"columns": [], "rows": [], "total": 0}
    columns = fields_of(dataset_id)
    sql = "SELECT * FROM %s" % table
    params = []
    if keyword:
        clauses = ["CAST(%s AS TEXT) LIKE ?" % ('"%s"' % item["field"]) for item in columns[:6]]
        sql += " WHERE " + " OR ".join(clauses)
        params.extend(["%%%s%%" % keyword] * len(clauses))
    total = connection.scalar("SELECT COUNT(1) FROM (%s)" % sql, params, default=0)
    sql += " LIMIT ? OFFSET ?"
    params.extend([int(limit), int(offset)])
    rows = connection.query(sql, params)
    return {
        "columns": [{"field": item["field"], "label": item["label"], "data_type": item["data_type"]} for item in columns],
        "rows": rows,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def create_dataset(code, name, group_code, datasource_id, table_name, row_count, fields, refresh_mode="replace"):
    now = timex.now_str()
    with connection.transaction() as conn:
        cursor = conn.execute(
            "INSERT INTO dataset(code, name, group_code, datasource_id, table_name, refresh_mode, row_count, status, created_at, updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (code, name, group_code, datasource_id, table_name, refresh_mode, row_count, 1, now, now),
        )
        dataset_id = cursor.lastrowid
        for item in fields:
            conn.execute(
                "INSERT INTO dataset_field(dataset_id, field, label, data_type, is_dim, is_metric, ordinal, sample) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (
                    dataset_id,
                    item["field"],
                    item.get("label", item["field"]),
                    item.get("data_type", "text"),
                    int(item.get("is_dim", 0)),
                    int(item.get("is_metric", 0)),
                    int(item.get("ordinal", 0)),
                    item.get("sample", ""),
                ),
            )
    return dataset_id


def update_dataset(dataset_id, payload):
    current = get_dataset(dataset_id, with_fields=False)
    if not current:
        return None
    name = payload.get("name") or current["name"]
    group_code = payload.get("group_code") or current["group_code"]
    refresh_mode = payload.get("refresh_mode") or current["refresh_mode"]
    status = int(payload.get("status", current["status"]))
    connection.execute(
        "UPDATE dataset SET name=?, group_code=?, refresh_mode=?, status=?, updated_at=? WHERE id=?",
        (name, group_code, refresh_mode, status, timex.now_str(), dataset_id),
    )
    return get_dataset(dataset_id)


def update_field(dataset_id, field, payload):
    row = connection.one(
        "SELECT * FROM dataset_field WHERE dataset_id=? AND field=?", (dataset_id, field)
    )
    if not row:
        return None
    label = payload.get("label", row["label"])
    data_type = payload.get("data_type", row["data_type"])
    is_dim = int(payload.get("is_dim", row["is_dim"]))
    is_metric = int(payload.get("is_metric", row["is_metric"]))
    if data_type in ("text", "date"):
        is_metric = 0
    if data_type in ("number", "percent") and not payload.get("is_dim") and not payload.get("is_metric"):
        is_dim = row["is_dim"]
    connection.execute(
        "UPDATE dataset_field SET label=?, data_type=?, is_dim=?, is_metric=? WHERE dataset_id=? AND field=?",
        (label, data_type, is_dim, is_metric, dataset_id, field),
    )
    return connection.one("SELECT * FROM dataset_field WHERE dataset_id=? AND field=?", (dataset_id, field))


def delete_dataset(dataset_id):
    row = get_dataset(dataset_id, with_fields=False)
    if not row:
        return False
    used = connection.scalar("SELECT COUNT(1) FROM metric WHERE dataset_id=?", (dataset_id,), default=0)
    if used:
        raise ValueError("该数据集仍有 %d 个指标在使用，先解除引用" % used)
    with connection.transaction() as conn:
        conn.execute("DELETE FROM dataset_field WHERE dataset_id=?", (dataset_id,))
        conn.execute("DELETE FROM dimension WHERE dataset_id=?", (dataset_id,))
        conn.execute("DELETE FROM dataset WHERE id=?", (dataset_id,))
    connection.drop_table(row["table_name"])
    return True


def list_datasources():
    return connection.query(
        "SELECT s.*, (SELECT COUNT(1) FROM dataset d WHERE d.datasource_id = s.id) AS dataset_count "
        "FROM datasource s ORDER BY s.id DESC"
    )


def delete_datasource(datasource_id):
    used = connection.scalar("SELECT COUNT(1) FROM dataset WHERE datasource_id=?", (datasource_id,), default=0)
    if used:
        raise ValueError("数据源下还有数据集，不能删除")
    connection.execute("DELETE FROM datasource WHERE id=?", (datasource_id,))
    return True


def list_dimensions(dataset_id=None):
    sql = (
        "SELECT dm.*, d.name AS dataset_name FROM dimension dm "
        "LEFT JOIN dataset d ON d.id = dm.dataset_id WHERE 1=1"
    )
    params = []
    if dataset_id:
        sql += " AND dm.dataset_id = ?"
        params.append(dataset_id)
    sql += " ORDER BY dm.dataset_id ASC, dm.level_index ASC"
    return connection.query(sql, params)


def create_dimension(code, name, dataset_id, field, level_index=1, parent_code="", description=""):
    connection.execute(
        "INSERT INTO dimension(code, name, dataset_id, field, level_index, parent_code, description) VALUES(?,?,?,?,?,?,?)",
        (code, name, dataset_id, field, level_index, parent_code, description),
    )
    return connection.one("SELECT * FROM dimension WHERE code=?", (code,))


def update_dimension(dimension_id, payload):
    row = connection.one("SELECT * FROM dimension WHERE id=?", (dimension_id,))
    if not row:
        return None
    connection.execute(
        "UPDATE dimension SET name=?, field=?, level_index=?, parent_code=?, description=? WHERE id=?",
        (
            payload.get("name", row["name"]),
            payload.get("field", row["field"]),
            int(payload.get("level_index", row["level_index"])),
            payload.get("parent_code", row["parent_code"]),
            payload.get("description", row["description"]),
            dimension_id,
        ),
    )
    return connection.one("SELECT * FROM dimension WHERE id=?", (dimension_id,))


def delete_dimension(dimension_id):
    connection.execute("DELETE FROM dimension WHERE id=?", (dimension_id,))
    return True


def counts():
    return {
        "datasets": connection.scalar("SELECT COUNT(1) FROM dataset", default=0),
        "datasources": connection.scalar("SELECT COUNT(1) FROM datasource", default=0),
        "fields": connection.scalar("SELECT COUNT(1) FROM dataset_field", default=0),
        "dimensions": connection.scalar("SELECT COUNT(1) FROM dimension", default=0),
        "rows": connection.scalar("SELECT COALESCE(SUM(row_count),0) FROM dataset", default=0),
    }
