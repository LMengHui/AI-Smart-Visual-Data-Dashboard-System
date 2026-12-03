import json

from .. import timex
from ..errors import ApiError
from ..query import compiler, dsl
from ..service import dashboard_service
from ..store import connection, repo_dashboard, repo_snapshot
from .common import note


def _page_json(dashboard_id, page_id):
    row = connection.one(
        "SELECT * FROM dashboard_page WHERE id=? AND dashboard_id=?", (page_id, dashboard_id)
    )
    if not row:
        raise ApiError("页签不存在", 404)
    return row, json.loads(row["dsl_json"] or "{}")


def register(router):
    @router.get("/dashboards", perm="dashboard.view")
    def dashboards(req):
        rows = repo_dashboard.list_dashboards(
            group_code=req.arg("group"), keyword=req.arg("keyword"), status=req.arg("status")
        )
        return {"rows": rows, "counts": repo_dashboard.counts()}

    @router.post("/dashboards", perm="dashboard.edit")
    def create(req):
        payload = req.json()
        row = repo_dashboard.create_dashboard(payload, req.user["id"])
        note(req, "新建看板", "看板", row["name"], row["code"])
        return row

    @router.get("/dashboards/{id}", perm="dashboard.view")
    def detail(req):
        row = repo_dashboard.get_dashboard(req.param("id"))
        if not row:
            raise ApiError("看板不存在", 404)
        return row

    @router.put("/dashboards/{id}", perm="dashboard.edit")
    def update(req):
        payload = req.json()
        current = repo_dashboard.get_dashboard(req.param("id"), with_pages=False)
        if not current:
            raise ApiError("看板不存在", 404)
        connection.execute(
            "UPDATE dashboard SET name=?, group_code=?, description=?, updated_at=? WHERE id=?",
            (
                payload.get("name", current["name"]),
                payload.get("group_code", current["group_code"]),
                payload.get("description", current["description"]),
                timex.now_str(),
                current["id"],
            ),
        )
        return repo_dashboard.get_dashboard(current["id"])

    @router.delete("/dashboards/{id}", perm="dashboard.edit")
    def remove(req):
        repo_dashboard.delete_dashboard(req.param("id"))
        note(req, "删除看板", "看板", req.param("id"), "")
        return {"ok": True}

    @router.post("/dashboards/{id}/duplicate", perm="dashboard.edit")
    def duplicate(req):
        row = repo_dashboard.duplicate(req.param("id"), req.user["id"])
        note(req, "复制看板", "看板", row["name"], "")
        return row

    @router.post("/dashboards/{id}/pages", perm="dashboard.edit")
    def add_page(req):
        payload = req.json()
        row = repo_dashboard.add_page(req.param("id"), payload.get("name") or "")
        row["dsl"] = json.loads(row["dsl_json"])
        return row

    @router.put("/dashboards/{id}/pages/{page_id}", perm="dashboard.edit")
    def save_page(req):
        payload = req.json()
        page_payload = payload.get("page") or payload
        row = repo_dashboard.save_page(req.param("id"), req.param("page_id"), page_payload)
        return {"ok": True, "page": {"id": row["id"], "name": row["name"], "updated_at": row["updated_at"]}}

    @router.delete("/dashboards/{id}/pages/{page_id}", perm="dashboard.edit")
    def delete_page(req):
        repo_dashboard.delete_page(req.param("id"), req.param("page_id"))
        return {"ok": True}

    @router.post("/dashboards/{id}/pages/{page_id}/widgets", perm="dashboard.edit")
    def add_widget(req):
        payload = req.json()
        page, data = _page_json(req.param("id"), req.param("page_id"))
        dataset_id = int(payload.get("dataset_id") or 0)
        if dataset_id:
            widget = compiler.suggest_widget(dataset_id, len(data.get("widgets") or []))
        else:
            widget = dsl.normalize_widget(payload.get("widget") or {}, len(data.get("widgets") or []))
        widget["title"] = payload.get("title") or widget["title"]
        data.setdefault("widgets", []).append(widget)
        repo_dashboard.save_page(req.param("id"), req.param("page_id"), data)
        return {"widget": widget, "count": len(data["widgets"])}

    @router.put("/dashboards/{id}/pages/{page_id}/widgets/{widget_id}", perm="dashboard.edit")
    def update_widget(req):
        payload = req.json()
        page, data = _page_json(req.param("id"), req.param("page_id"))
        widgets = data.get("widgets") or []
        index = next((pos for pos, item in enumerate(widgets) if item["id"] == req.param("widget_id")), None)
        if index is None:
            raise ApiError("组件不存在", 404)
        merged = dict(widgets[index])
        merged.update(payload)
        merged["id"] = widgets[index]["id"]
        normalized = dsl.normalize_widget(merged, index)
        widgets[index] = normalized
        data["widgets"] = widgets
        repo_dashboard.save_page(req.param("id"), req.param("page_id"), data)
        return {"widget": normalized}

    @router.delete("/dashboards/{id}/pages/{page_id}/widgets/{widget_id}", perm="dashboard.edit")
    def delete_widget(req):
        page, data = _page_json(req.param("id"), req.param("page_id"))
        widgets = [item for item in data.get("widgets") or [] if item["id"] != req.param("widget_id")]
        data["widgets"] = widgets
        repo_dashboard.save_page(req.param("id"), req.param("page_id"), data)
        return {"ok": True, "count": len(widgets)}

    @router.post("/dashboards/{id}/publish", perm="dashboard.publish")
    def publish(req):
        payload = req.json()
        result = repo_dashboard.publish(req.param("id"), payload.get("note") or "")
        snapshot = repo_snapshot.save(int(req.param("id")), None, "发布版本 %s" % result["version"])
        result["snapshot"] = snapshot["file"]
        result["widgets"] = snapshot["widgets"]
        note(req, "发布看板", "看板", req.param("id"), "版本 %d" % result["version"])
        return result

    @router.get("/dashboards/{id}/versions", perm="dashboard.view")
    def versions(req):
        return {"rows": repo_dashboard.versions(req.param("id"))}

    @router.post("/dashboards/{id}/rollback", perm="dashboard.edit")
    def rollback(req):
        payload = req.json()
        row = repo_dashboard.rollback(req.param("id"), payload.get("version_id"))
        note(req, "回滚看板", "看板", row["name"], "版本 %s" % payload.get("version_id"))
        return {"ok": True, "id": row["id"]}

    @router.post("/dashboards/{id}/share", perm="dashboard.view")
    def share(req):
        return repo_dashboard.share_link(req.param("id"))

    @router.get("/dashboards/{id}/screen", perm="dashboard.view")
    def screen(req):
        return dashboard_service.screen_payload(req.param("id"), req.arg_int("page", 0))

    @router.post("/widgets/data", perm="query.run")
    def widget_data(req):
        payload = req.json()
        widget = dsl.normalize_widget(payload.get("widget") or payload, 0)
        if payload.get("dataset_id") and not widget.get("query"):
            widget["query"] = compiler.default_query(int(payload["dataset_id"]))
        result = dashboard_service.widget_data(widget, use_cache=bool(payload.get("cache", True)))
        result.pop("widget", None)
        return result

    @router.get("/share/{token}", anonymous=True)
    def share_view(req):
        return dashboard_service.share_payload(req.param("token"), req.arg_int("page", 0))

    @router.get("/datasets/{id}/best-widget", perm="dashboard.edit")
    def best_widget(req):
        widget = compiler.suggest_widget(req.param("id"), req.arg_int("index", 0))
        return widget
