from ..errors import ApiError
from ..query import compiler, drill, dsl, runner
from ..store import repo_dataset


def register(router):
    @router.post("/query/run", perm="query.run")
    def run(req):
        payload = req.json()
        query = dsl.normalize_query(payload.get("query") or payload)
        return runner.execute(query, req.user["id"] if req.user else None)

    @router.post("/query/explain", perm="query.run")
    def explain(req):
        payload = req.json()
        query = dsl.normalize_query(payload.get("query") or payload)
        return compiler.explain(query["dataset_id"], query)

    @router.post("/query/kpi", perm="query.run")
    def kpi(req):
        payload = req.json()
        dataset_id = int(payload.get("dataset_id") or 0)
        code = payload.get("metric")
        if not dataset_id or not code:
            raise ApiError("需要数据集与指标编码")
        value = runner.kpi_value(dataset_id, code, payload.get("filters"), payload.get("time"))
        return {"value": value}

    @router.get("/query/levels/{dataset_id}", perm="query.run")
    def levels(req):
        return {"rows": drill.levels(req.param("dataset_id"))}

    @router.post("/query/drill", perm="query.run")
    def drill_step(req):
        from ..service import dashboard_service

        payload = req.json()
        widget = payload.get("widget") or {}
        field = payload.get("field") or ""
        if not widget or not field:
            raise ApiError("缺少组件或下钻字段")
        return dashboard_service.drill_widget(widget, field, payload.get("value"), payload.get("path") or [])

    @router.post("/query/detail", perm="query.run")
    def detail(req):
        payload = req.json()
        dataset_id = int(payload.get("dataset_id") or 0)
        if not dataset_id:
            raise ApiError("缺少数据集")
        return drill.detail_rows(
            dataset_id,
            payload.get("path") or [],
            limit=min(int(payload.get("limit") or 20), 200),
            offset=max(0, int(payload.get("offset") or 0)),
            order_by=payload.get("order_by"),
            desc=bool(payload.get("desc", True)),
            keyword=payload.get("keyword"),
        )

    @router.post("/query/distribution", perm="query.run")
    def distribution(req):
        payload = req.json()
        dataset_id = int(payload.get("dataset_id") or 0)
        field = payload.get("field") or ""
        metric_code = payload.get("metric") or ""
        if not dataset_id or not field or not metric_code:
            raise ApiError("缺少数据集、层级或指标")
        return drill.distribution(dataset_id, field, metric_code, limit=int(payload.get("limit") or 12))

    @router.get("/query/logs", perm="query.run")
    def logs(req):
        return {"rows": runner.recent_queries(req.arg_int("limit", 20))}

    @router.get("/query/performance", perm="query.run")
    def performance(req):
        return runner.performance()

    @router.post("/query/validate", perm="query.run")
    def validate(req):
        payload = req.json()
        query = dsl.normalize_query(payload.get("query") or payload)
        dataset = repo_dataset.get_dataset(query["dataset_id"], with_fields=False)
        if not dataset:
            raise ApiError("数据集不存在", 404)
        plan = compiler.build_plan(query)
        return {
            "ok": True,
            "dataset": dataset["name"],
            "dimensions": [item["field"] for item in plan.dimensions],
            "measures": plan.measure_codes(),
        }
