from .. import timex
from . import connection


def write(action, module="", target="", detail="", user=None, ip=""):
    user_id = user["id"] if user else None
    account = user["account"] if user else ""
    return connection.insert(
        "INSERT INTO op_log(user_id, account, action, module, target, detail, ip, created_at) VALUES(?,?,?,?,?,?,?,?)",
        (user_id, account, action, module, target, detail[:500], ip, timex.now_str()),
    )


def listing(module=None, keyword=None, limit=100, offset=0):
    sql = "SELECT * FROM op_log WHERE 1=1"
    params = []
    if module:
        sql += " AND module = ?"
        params.append(module)
    if keyword:
        sql += " AND (action LIKE ? OR target LIKE ? OR account LIKE ?)"
        params.extend(["%%%s%%" % keyword] * 3)
    total = connection.scalar("SELECT COUNT(1) FROM (%s)" % sql, params, default=0)
    sql += " ORDER BY id DESC LIMIT ? OFFSET ?"
    params.extend([int(limit), int(offset)])
    return {"rows": connection.query(sql, params), "total": total}


def modules():
    return [row["module"] for row in connection.query("SELECT DISTINCT module FROM op_log ORDER BY module")]


def daily(limit=7):
    rows = connection.query(
        "SELECT substr(created_at,1,10) AS day, COUNT(1) AS total FROM op_log GROUP BY day ORDER BY day DESC LIMIT ?",
        (limit,),
    )
    return list(reversed(rows))


def stats():
    today_prefix = timex.today().strftime("%Y-%m-%d")
    return {
        "total": connection.scalar("SELECT COUNT(1) FROM op_log", default=0),
        "today": connection.scalar(
            "SELECT COUNT(1) FROM op_log WHERE created_at LIKE ?", (today_prefix + "%",), default=0
        ),
        "accounts": connection.scalar("SELECT COUNT(DISTINCT account) FROM op_log WHERE account <> ''", default=0),
    }
