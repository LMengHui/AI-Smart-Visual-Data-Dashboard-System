from ..alert import service as alert_service
from ..alert import rule as rule_repo
from ..errors import ApiError
from .common import note


def register(router):
    @router.get("/alerts/rules", perm="alert.view")
    def rules(req):
        return {
            "rows": rule_repo.list_rules(
                keyword=req.arg("keyword"), level=req.arg("level"), status=req.arg("status")
            )
        }

    @router.get("/alerts/rules/{id}", perm="alert.view")
    def rule_detail(req):
        row = rule_repo.get_rule(req.param("id"))
        if not row:
            raise ApiError("规则不存在", 404)
        return row

    @router.post("/alerts/rules", perm="alert.manage")
    def create_rule(req):
        row = rule_repo.create_rule(req.json())
        note(req, "新建告警规则", "告警", row["name"], "")
        return row

    @router.put("/alerts/rules/{id}", perm="alert.manage")
    def update_rule(req):
        row = rule_repo.update_rule(req.param("id"), req.json())
        if not row:
            raise ApiError("规则不存在", 404)
        note(req, "修改告警规则", "告警", row["name"], "")
        return row

    @router.delete("/alerts/rules/{id}", perm="alert.manage")
    def delete_rule(req):
        rule_repo.delete_rule(req.param("id"))
        note(req, "删除告警规则", "告警", req.param("id"), "")
        return {"ok": True}

    @router.post("/alerts/rules/{id}/toggle", perm="alert.manage")
    def toggle(req):
        payload = req.json()
        row = rule_repo.toggle_rule(req.param("id"), int(payload.get("status", 1)))
        return row

    @router.post("/alerts/rules/{id}/dry-run", perm="alert.view")
    def dry_run(req):
        return alert_service.dry_run(req.param("id"))

    @router.post("/alerts/scan", perm="alert.manage")
    def scan(req):
        payload = req.json()
        result = alert_service.scan(
            payload.get("rule_id"),
            force=bool(payload.get("force")),
            ignore_silence=bool(payload.get("ignore_silence")),
        )
        if result.get("fired"):
            note(req, "手工扫描告警", "告警", "", "命中 %d 条" % len(result["fired"]))
        return result

    @router.get("/alerts/records", perm="alert.view")
    def records(req):
        return alert_service.records(
            status=req.arg("status") or None,
            level=req.arg("level") or None,
            keyword=req.arg("keyword") or None,
            limit=req.arg_int("limit", 100),
            offset=req.arg_int("offset", 0),
        )

    @router.post("/alerts/records/{id}/handle", perm="alert.view")
    def handle(req):
        payload = req.json()
        row = alert_service.handle(req.param("id"), payload.get("status") or "ack", req.user["name"])
        note(req, "处理告警", "告警", row["rule_name"], row["handle_text"])
        return row

    @router.get("/alerts/stats", perm="alert.view")
    def stats(req):
        return alert_service.stats()
