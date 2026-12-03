from .. import numfmt
from ..errors import ApiError
from ..query import dsl, runner
from ..store import repo_dataset, repo_metric
from .common import note


def register(router):
    @router.get("/metrics", perm="metric.view")
    def metrics(req):
        rows = repo_metric.list_metrics(
            dataset_id=req.arg_int("dataset_id", 0) or None,
            metric_type=req.arg("type"),
            keyword=req.arg("keyword"),
        )
        return {"rows": rows, "summary": repo_metric.summary()}

    @router.get("/metrics/{id}", perm="metric.view")
    def metric_detail(req):
        row = repo_metric.get_metric(req.param("id"))
        if not row:
            raise ApiError("指标不存在", 404)
        return row

    @router.post("/metrics", perm="metric.manage")
    def create_metric(req):
        row = repo_metric.create_metric(req.json())
        note(req, "新建指标", "指标", row["name"], row["code"])
        return row

    @router.put("/metrics/{id}", perm="metric.manage")
    def update_metric(req):
        row = repo_metric.update_metric(req.param("id"), req.json())
        if not row:
            raise ApiError("指标不存在", 404)
        note(req, "修改指标", "指标", row["name"], row["code"])
        return row

    @router.delete("/metrics/{id}", perm="metric.manage")
    def delete_metric(req):
        row = repo_metric.get_metric(req.param("id"))
        repo_metric.delete_metric(req.param("id"))
        note(req, "删除指标", "指标", row["name"] if row else req.param("id"), "")
        return {"ok": True}

    @router.post("/metrics/validate", perm="metric.manage")
    def validate(req):
        payload = req.json()
        dataset_id = int(payload.get("dataset_id") or 0)
        if not dataset_id:
            raise ApiError("请先选择数据集")
        try:
            result = repo_metric.validate_formula(dataset_id, payload.get("formula") or "")
        except ValueError as exc:
            raise ApiError(str(exc))
        available = repo_metric.available_refs(dataset_id)
        return {"ok": True, "result": result, "available": sorted(available.keys())}

    @router.post("/metrics/{id}/test", perm="metric.view")
    def test_metric(req):
        row = repo_metric.get_metric(req.param("id"))
        if not row:
            raise ApiError("指标不存在", 404)
        payload = req.json()
        dataset = repo_dataset.get_dataset(row["dataset_id"])
        date_fields = [item["field"] for item in dataset.get("fields", []) if item["data_type"] == "date"]
        time_part = None
        if payload.get("start") and payload.get("end"):
            time_part = {
                "field": payload.get("field") or (date_fields[0] if date_fields else ""),
                "start": payload["start"],
                "end": payload["end"],
                "period": payload.get("period") or "day",
            }
        query = dsl.normalize_query(
            {
                "dataset_id": row["dataset_id"],
                "metrics": [row["code"]],
                "dimensions": [payload.get("dimension")] if payload.get("dimension") else [],
                "time": time_part,
                "limit": 50,
            }
        )
        result = runner.execute(query, use_cache=False)
        return {
            "value": result["totals"].get(row["code"], 0),
            "text": numfmt.thousands(result["totals"].get(row["code"], 0), row["decimals"]),
            "rows": result["rows"][:20],
            "sql": result["sql"],
            "cost_ms": result["cost_ms"],
        }

    @router.get("/metrics/options/{dataset_id}", perm="metric.view")
    def options(req):
        dataset_id = req.param("dataset_id")
        return {
            "metrics": repo_metric.dataset_metrics(dataset_id),
            "fields": repo_dataset.fields_of(dataset_id),
            "dimensions": repo_dataset.list_dimensions(dataset_id),
        }
