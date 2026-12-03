import base64
import os

from ..errors import ApiError
from ..report import builder
from ..schedule import cron, runner as scheduler_runner
from ..store import repo_report
from .common import note


def _next_run(payload):
    moment = cron.next_run(payload)
    return moment.strftime("%Y-%m-%d %H:%M:%S")


def register(router):
    @router.get("/reports/tasks", perm="report.view")
    def tasks(req):
        return {"rows": repo_report.list_tasks(status=req.arg("status"), keyword=req.arg("keyword"))}

    @router.get("/reports/tasks/{id}", perm="report.view")
    def task_detail(req):
        row = repo_report.get_task(req.param("id"))
        if not row:
            raise ApiError("任务不存在", 404)
        return row

    @router.post("/reports/tasks", perm="report.manage")
    def create(req):
        payload = req.json()
        payload.update(cron.normalize(payload))
        row = repo_report.create_task(payload, _next_run(payload))
        scheduler_runner.reload()
        note(req, "新建报表任务", "报表", row["name"], row["period_text"])
        return row

    @router.put("/reports/tasks/{id}", perm="report.manage")
    def update(req):
        payload = req.json()
        current = repo_report.get_task(req.param("id"))
        if not current:
            raise ApiError("任务不存在", 404)
        merged = dict(current)
        merged.update(payload)
        merged.update(cron.normalize(merged))
        merged["next_run_at"] = _next_run(merged)
        row = repo_report.update_task(req.param("id"), merged)
        scheduler_runner.reload()
        return row

    @router.delete("/reports/tasks/{id}", perm="report.manage")
    def remove(req):
        repo_report.delete_task(req.param("id"))
        scheduler_runner.reload()
        note(req, "删除报表任务", "报表", req.param("id"), "")
        return {"ok": True}

    @router.post("/reports/tasks/{id}/run", perm="report.manage")
    def run_now(req):
        task = repo_report.get_task(req.param("id"))
        if not task:
            raise ApiError("任务不存在", 404)
        try:
            result = builder.build(task["id"], operator=req.user["name"])
        except Exception as exc:
            raise ApiError("报表生成失败：%s" % exc)
        note(req, "手工生成报表", "报表", task["name"], "用时 %d ms" % result["cost_ms"])
        return {
            "ok": True,
            "cost_ms": result["cost_ms"],
            "sections": result["sections"],
            "files": [os.path.basename(path) for path in result["files"]],
        }

    @router.post("/reports/tasks/{id}/preview", perm="report.view")
    def preview(req):
        return builder.preview(req.param("id"))

    @router.get("/reports/logs", perm="report.view")
    def logs(req):
        return {"rows": repo_report.logs(req.arg_int("task_id", 0) or None, limit=req.arg_int("limit", 50))}

    @router.get("/reports/stats", perm="report.view")
    def stats(req):
        data = repo_report.stats()
        data["scheduler"] = scheduler_runner.instance().status()
        return data

    @router.get("/reports/download", perm="report.view")
    def download(req):
        relative = req.arg("file") or ""
        try:
            target = builder.resolve_file(relative)
        except ValueError as exc:
            raise ApiError(str(exc), 404)
        with open(target, "rb") as handle:
            payload = handle.read()
        return {
            "name": os.path.basename(target),
            "size": len(payload),
            "content_base64": base64.b64encode(payload).decode("ascii"),
        }
