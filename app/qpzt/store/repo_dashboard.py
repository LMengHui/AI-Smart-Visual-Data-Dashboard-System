import json
import secrets
import time

from .. import timex
from ..errors import ApiError
from ..query import dsl
from . import connection


def list_dashboards(group_code=None, keyword=None, status=None):
    sql = (
        "SELECT d.*, u.name AS owner_name, "
        "(SELECT COUNT(1) FROM dashboard_page p WHERE p.dashboard_id = d.id) AS page_count, "
        "(SELECT COUNT(1) FROM dashboard_version v WHERE v.dashboard_id = d.id) AS version_count "
        "FROM dashboard d LEFT JOIN sys_user u ON u.id = d.owner_id WHERE 1=1"
    )
    params = []
    if group_code:
        sql += " AND d.group_code = ?"
        params.append(group_code)
    if keyword:
        sql += " AND (d.name LIKE ? OR d.code LIKE ?)"
        params.extend(["%%%s%%" % keyword, "%%%s%%" % keyword])
    if status:
        sql += " AND d.status = ?"
        params.append(status)
    sql += " ORDER BY d.id DESC"
    return connection.query(sql, params)


def resolve_dashboard(dashboard_id):
    text = str(dashboard_id if dashboard_id is not None else "").strip()
    if not text:
        return None
    row = None
    if text.isdigit():
        row = connection.one("SELECT * FROM dashboard WHERE id = ?", (int(text),))
    if not row:
        row = connection.one("SELECT * FROM dashboard WHERE code = ?", (text,))
    return row


def resolve_id(dashboard_id):
    row = resolve_dashboard(dashboard_id)
    return row["id"] if row else dashboard_id


def get_dashboard(dashboard_id, with_pages=True):
    row = resolve_dashboard(dashboard_id)
    if not row:
        return None
    dashboard_id = row["id"]
    if with_pages:
        pages = connection.query(
            "SELECT * FROM dashboard_page WHERE dashboard_id = ? ORDER BY sort_no ASC", (dashboard_id,)
        )
        for page in pages:
            page["dsl"] = json.loads(page.get("dsl_json") or "{}")
        row["pages"] = pages
    return row


def get_by_code(code):
    return connection.one("SELECT * FROM dashboard WHERE code = ?", (code,))


def create_dashboard(payload, owner_id):
    name = (payload.get("name") or "").strip()
    if not name:
        raise ApiError("看板名称不能为空")
    code = (payload.get("code") or "").strip() or "db_%s" % time.strftime("%Y%m%d%H%M%S")
    if get_by_code(code):
        raise ApiError("看板编码已存在")
    now = timex.now_str()
    page_payload = payload.get("page") or {}
    normalized = dsl.normalize_page(page_payload)
    with connection.transaction() as conn:
        cursor = conn.execute(
            "INSERT INTO dashboard(code, name, group_code, status, owner_id, description, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?)",
            (code, name, payload.get("group_code") or "media", "draft", owner_id, payload.get("description") or "", now, now),
        )
        dashboard_id = cursor.lastrowid
        conn.execute(
            "INSERT INTO dashboard_page(dashboard_id, name, sort_no, dsl_json, canvas_w, canvas_h, updated_at) VALUES(?,?,?,?,?,?,?)",
            (
                dashboard_id,
                page_payload.get("name") or "第 1 页",
                1,
                json.dumps(normalized, ensure_ascii=False),
                normalized["canvas"]["width"],
                normalized["canvas"]["height"],
                now,
            ),
        )
    return get_dashboard(dashboard_id)


def save_page(dashboard_id, page_id, page_payload):
    dashboard_id = resolve_id(dashboard_id)
    target = connection.one("SELECT * FROM dashboard_page WHERE id = ? AND dashboard_id = ?", (page_id, dashboard_id))
    if not target:
        raise ApiError("页签不存在")
    normalized = dsl.normalize_page(page_payload)
    connection.execute(
        "UPDATE dashboard_page SET name=?, dsl_json=?, canvas_w=?, canvas_h=?, updated_at=? WHERE id=?",
        (
            page_payload.get("name") or target["name"],
            json.dumps(normalized, ensure_ascii=False),
            normalized["canvas"]["width"],
            normalized["canvas"]["height"],
            timex.now_str(),
            page_id,
        ),
    )
    connection.execute("UPDATE dashboard SET updated_at=? WHERE id=?", (timex.now_str(), dashboard_id))
    return connection.one("SELECT * FROM dashboard_page WHERE id = ?", (page_id,))


def add_page(dashboard_id, name=""):
    dashboard_id = resolve_id(dashboard_id)
    count = connection.scalar("SELECT COUNT(1) FROM dashboard_page WHERE dashboard_id=?", (dashboard_id,), default=0)
    normalized = dsl.normalize_page({"canvas": {"width": 1920, "height": 1080}})
    page_id = connection.insert(
        "INSERT INTO dashboard_page(dashboard_id, name, sort_no, dsl_json, canvas_w, canvas_h, updated_at) VALUES(?,?,?,?,?,?,?)",
        (
            dashboard_id,
            name or "第 %d 页" % (count + 1),
            count + 1,
            json.dumps(normalized, ensure_ascii=False),
            1920,
            1080,
            timex.now_str(),
        ),
    )
    return connection.one("SELECT * FROM dashboard_page WHERE id = ?", (page_id,))


def delete_page(dashboard_id, page_id):
    dashboard_id = resolve_id(dashboard_id)
    count = connection.scalar("SELECT COUNT(1) FROM dashboard_page WHERE dashboard_id=?", (dashboard_id,), default=0)
    if count <= 1:
        raise ApiError("看板至少保留一个页签")
    connection.execute("DELETE FROM dashboard_page WHERE id=? AND dashboard_id=?", (page_id, dashboard_id))
    return True


def reorder_pages(dashboard_id, ordered_ids):
    for index, page_id in enumerate(ordered_ids):
        connection.execute(
            "UPDATE dashboard_page SET sort_no=? WHERE id=? AND dashboard_id=?",
            (index + 1, page_id, dashboard_id),
        )
    return True


def publish(dashboard_id, note=""):
    dashboard = get_dashboard(dashboard_id)
    if not dashboard:
        raise ApiError("看板不存在")
    dashboard_id = dashboard["id"]
    latest = connection.scalar(
        "SELECT COALESCE(MAX(version_no),0) FROM dashboard_version WHERE dashboard_id=?", (dashboard_id,), default=0
    )
    snapshot = {
        "dashboard": {"name": dashboard["name"], "group_code": dashboard["group_code"]},
        "pages": [
            {"name": page["name"], "sort_no": page["sort_no"], "dsl": page["dsl"]}
            for page in dashboard.get("pages", [])
        ],
    }
    now = timex.now_str()
    with connection.transaction() as conn:
        conn.execute(
            "INSERT INTO dashboard_version(dashboard_id, version_no, dsl_json, note, created_at) VALUES(?,?,?,?,?)",
            (dashboard_id, latest + 1, json.dumps(snapshot, ensure_ascii=False), note or "手动发布", now),
        )
        conn.execute(
            "UPDATE dashboard SET status='published', published_at=?, updated_at=? WHERE id=?",
            (now, now, dashboard_id),
        )
    return {"version": latest + 1, "published_at": now}


def versions(dashboard_id):
    dashboard_id = resolve_id(dashboard_id)
    rows = connection.query(
        "SELECT id, dashboard_id, version_no, note, created_at FROM dashboard_version WHERE dashboard_id=? ORDER BY version_no DESC",
        (dashboard_id,),
    )
    return rows


def rollback(dashboard_id, version_id=None):
    dashboard_id = resolve_id(dashboard_id)
    if version_id:
        row = connection.one(
            "SELECT * FROM dashboard_version WHERE id=? AND dashboard_id=?", (version_id, dashboard_id)
        )
    else:
        row = connection.one(
            "SELECT * FROM dashboard_version WHERE dashboard_id=? ORDER BY version_no DESC LIMIT 1", (dashboard_id,)
        )
    if not row:
        raise ApiError("没有可回滚的版本")
    snapshot = json.loads(row["dsl_json"])
    with connection.transaction() as conn:
        conn.execute("DELETE FROM dashboard_page WHERE dashboard_id=?", (dashboard_id,))
        for index, page in enumerate(snapshot.get("pages") or []):
            normalized = dsl.normalize_page(page.get("dsl") or {})
            conn.execute(
                "INSERT INTO dashboard_page(dashboard_id, name, sort_no, dsl_json, canvas_w, canvas_h, updated_at) VALUES(?,?,?,?,?,?,?)",
                (
                    dashboard_id,
                    page.get("name") or "第 %d 页" % (index + 1),
                    page.get("sort_no") or index + 1,
                    json.dumps(normalized, ensure_ascii=False),
                    normalized["canvas"]["width"],
                    normalized["canvas"]["height"],
                    timex.now_str(),
                ),
            )
        conn.execute("UPDATE dashboard SET updated_at=? WHERE id=?", (timex.now_str(), dashboard_id))
    return get_dashboard(dashboard_id)


def share_link(dashboard_id):
    dashboard_id = resolve_id(dashboard_id)
    existing = connection.one(
        "SELECT * FROM dashboard_share WHERE dashboard_id=? ORDER BY id DESC LIMIT 1", (dashboard_id,)
    )
    if existing:
        return {"token": existing["token"], "readonly": bool(existing["readonly"])}
    token = secrets.token_urlsafe(12)
    connection.execute(
        "INSERT INTO dashboard_share(dashboard_id, token, readonly, expire_at, created_at) VALUES(?,?,?,?,?)",
        (dashboard_id, token, 1, None, timex.now_str()),
    )
    return {"token": token, "readonly": True}


def find_share(token):
    return connection.one("SELECT * FROM dashboard_share WHERE token = ?", (token,))


def delete_dashboard(dashboard_id):
    dashboard_id = resolve_id(dashboard_id)
    with connection.transaction() as conn:
        conn.execute("DELETE FROM dashboard_page WHERE dashboard_id=?", (dashboard_id,))
        conn.execute("DELETE FROM dashboard_version WHERE dashboard_id=?", (dashboard_id,))
        conn.execute("DELETE FROM dashboard_share WHERE dashboard_id=?", (dashboard_id,))
        conn.execute("DELETE FROM dashboard WHERE id=?", (dashboard_id,))
    return True


def duplicate(dashboard_id, owner_id):
    source = get_dashboard(dashboard_id)
    if not source:
        raise ApiError("看板不存在")
    payload = {
        "name": "%s 副本" % source["name"],
        "group_code": source["group_code"],
        "description": source.get("description") or "",
    }
    copy = create_dashboard(payload, owner_id)
    with connection.transaction() as conn:
        conn.execute("DELETE FROM dashboard_page WHERE dashboard_id=?", (copy["id"],))
        for page in source.get("pages", []):
            conn.execute(
                "INSERT INTO dashboard_page(dashboard_id, name, sort_no, dsl_json, canvas_w, canvas_h, updated_at) VALUES(?,?,?,?,?,?,?)",
                (
                    copy["id"],
                    page["name"],
                    page["sort_no"],
                    json.dumps(page["dsl"], ensure_ascii=False),
                    page["canvas_w"],
                    page["canvas_h"],
                    timex.now_str(),
                ),
            )
    return get_dashboard(copy["id"])


def counts():
    return {
        "total": connection.scalar("SELECT COUNT(1) FROM dashboard", default=0),
        "published": connection.scalar("SELECT COUNT(1) FROM dashboard WHERE status='published'", default=0),
        "draft": connection.scalar("SELECT COUNT(1) FROM dashboard WHERE status='draft'", default=0),
        "widgets": connection.scalar(
            "SELECT COALESCE(SUM(json_array_length(dsl_json,'$.widgets')),0) FROM dashboard_page", default=0
        ),
    }
