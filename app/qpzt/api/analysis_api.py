from ..alert import notify
from ..chart import layout
from ..data import clean, validator
from ..query import forecast, pivot, quality
from ..report import builder as report_builder
from ..report import push as report_push
from ..service import assistant, dictionary, digest, export_center, insight, search, target, template
from ..store import connection, repo_dataset, repo_dashboard, repo_report, repo_snapshot
from .common import note


def register(router):
    def quality_report(req):
        dataset_id = int(req.param("id"))
        report = quality.audit_dataset(dataset_id)
        quality.save_report(report)
        report["summary"] = quality.summary_of(report)
        note(req, "质量体检", "数据", report["dataset"]["name"], "评分 %d" % report["score"])
        return report

    def quality_overview(req):
        data = quality.overview()
        data["issues"] = quality.rank_problems({"dataset_ids": []})["rows"][:12]
        return data

    def quality_issues(req):
        return quality.field_issues(int(req.param("id")), req.arg("field") or None)

    def pivot_view(req):
        payload = req.json()
        data = pivot.build(payload)
        data["summary"] = pivot.summary(payload)["text"]
        return data

    def pivot_cells(req):
        return pivot.top_cells(req.json())

    def forecast_view(req):
        return forecast.analyze(req.json())

    def forecast_accuracy(req):
        return forecast.accuracy(req.json())

    def insight_overview(req):
        return insight.overview(req.arg_int("days", 30))

    def insight_dataset(req):
        return insight.dataset_insights(int(req.param("id")), req.arg_int("days", 30))

    def global_search(req):
        keyword = req.arg("q") or req.arg("keyword") or ""
        return search.run(keyword, req.arg_int("limit", 6))

    def search_hints(req):
        return {"items": search.hints()}

    def notify_stats(req):
        return {"stats": notify.stats(), "recent": notify.recent(12)}

    def notify_test(req):
        channel = req.json().get("channel") or "file"
        return notify.test_channel(channel)

    def notify_settings(req):
        payload = req.json()
        return notify.save_channels(payload.get("channels") or [], payload.get("webhook") or "")

    def push_history(req):
        task_id = req.arg_int("task_id", 0)
        return {"rows": report_push.history(task_id or None, req.arg_int("limit", 20)), "stats": report_push.stats()}

    def push_now(req):
        task_id = int(req.param("task_id"))
        task = repo_report.get_task(task_id)
        if not task:
            return {"ok": False, "message": "报表任务不存在"}
        preview = report_builder.preview(task_id)
        entry = report_push.deliver(task, preview, "manual")
        note(req, "报表推送", "报表", task["name"], entry.get("status") or "")
        return {"ok": True, "entry": entry}

    def push_retry(req):
        return report_push.retry(int(req.param("task_id")))

    def push_stats(req):
        return {"stats": report_push.stats(), "outbox": report_push.outbox(10)}

    def snapshots(req):
        dashboard_id = int(req.param("id"))
        if req.method == "POST":
            payload = req.json()
            entry = repo_snapshot.save(dashboard_id, payload.get("page_id"), payload.get("note") or "")
            note(req, "创建快照", "看板", str(dashboard_id), entry["file"])
            return {"snapshot": entry, "rows": repo_snapshot.listing(dashboard_id)}
        return {"rows": repo_snapshot.listing(dashboard_id), "stats": repo_snapshot.stats()}

    def snapshot_diff(req):
        dashboard_id = int(req.param("id"))
        left = req.arg("left") or ""
        right = req.arg("right") or ""
        return repo_snapshot.diff(dashboard_id, left, right)

    def snapshot_restore(req):
        dashboard_id = int(req.param("id"))
        payload = req.json()
        result = repo_snapshot.restore(dashboard_id, payload.get("file") or "", payload.get("page_id"))
        note(req, "恢复快照", "看板", str(dashboard_id), payload.get("file") or "")
        return result

    def dataset_dictionary(req):
        return dictionary.build(int(req.param("id")))

    def dictionary_export(req):
        return dictionary.export(int(req.param("id")))

    def dictionary_all(req):
        return {"markdown": dictionary.all_markdown(), "vocabulary": dictionary.vocabulary()}

    def dataset_validate(req):
        dataset_id = int(req.param("id"))
        fields = repo_dataset.fields_of(dataset_id)
        payload = repo_dataset.preview(dataset_id, limit=200)
        report = validator.validate(fields, payload.get("rows") or [], {"header": [item["field"] for item in fields]})
        report["tips"] = validator.suggest(report)
        report["roles"] = validator.ensure_metric_fields(fields)
        return report

    def layout_check(req):
        dashboard_id = int(req.param("id"))
        page_id = req.arg_int("page_id", 0)
        page = None
        for item in repo_dashboard.get_dashboard(dashboard_id, with_pages=True).get("pages") or []:
            if not page_id or int(item["id"]) == page_id:
                page = item
                break
        if not page:
            return {"ok": False, "errors": [{"message": "未找到页签"}]}
        widgets = (page.get("dsl") or {}).get("widgets") or []
        report = layout.validate(widgets)
        report["metrics"] = layout.metrics(widgets)
        return report

    def layout_repair(req):
        payload = req.json()
        widgets = payload.get("widgets") or []
        mode = payload.get("mode") or "repair"
        fixed = layout.apply(widgets, mode)
        index = {item["id"]: item for item in fixed}
        result = []
        for widget in widgets:
            item = dict(widget)
            box = index.get(widget.get("id"))
            if box:
                item.update({"x": box["x"], "y": box["y"], "w": box["w"], "h": box["h"]})
            result.append(item)
        return {"widgets": result, "metrics": layout.metrics(result), "mode": mode}

    def query_audit(req):
        rows = connection.query(
            "SELECT module, COUNT(1) AS amount FROM op_log GROUP BY module ORDER BY amount DESC LIMIT 12"
        )
        return {"rows": rows}

    def target_rows(req):
        period = req.arg("period") or target.current_period()
        return {"period": period, "rows": target.list_targets(period, req.arg("keyword"))}

    def target_save(req):
        payload = req.json()
        period = payload.get("period") or target.current_period()
        row = target.set_target(
            period,
            payload.get("metric_code") or payload.get("code") or "",
            payload.get("target") or 0,
            payload.get("owner") or "",
            payload.get("direction") or "up",
            payload.get("note") or "",
        )
        note(req, "设置目标", "目标", row["metric_name"], numfmt_text(row["target"]))
        return row

    def target_batch(req):
        payload = req.json()
        period = payload.get("period") or target.current_period()
        result = target.batch_set(period, payload.get("rows") or [], payload.get("owner") or "")
        note(req, "批量设置目标", "目标", period, "%d 项" % result["count"])
        return result

    def target_remove(req):
        target.remove_target(req.param("period"), req.param("code"))
        return {"ok": True}

    def target_progress(req):
        data = target.progress(req.arg("period") or target.current_period())
        data["text"] = target.overview(req.arg("period") or target.current_period())["text"]
        return data

    def target_suggest(req):
        return target.suggest(req.arg("period") or target.current_period(), req.arg("ratio") or 1.08)

    def target_adopt(req):
        payload = req.json()
        result = target.adopt(payload.get("period") or target.current_period(), payload)
        note(req, "采纳建议目标", "目标", result["period"], "%d 项" % result["count"])
        return result

    def template_rows(req):
        return {"rows": template.catalog(), "stats": template.stats()}

    def template_detail(req):
        return template.preview(req.param("code"), req.arg_int("days", 30))

    def template_apply(req):
        payload = req.json()
        result = template.apply(
            req.param("code"),
            payload.get("name") or None,
            payload.get("group") or None,
            req.user["id"],
            payload.get("days") or 30,
        )
        note(req, "套用模板", "看板", result["dashboard"]["name"], "%d 个组件" % result["widgets"])
        return result

    def template_save(req):
        payload = req.json()
        result = template.save_custom(payload, req.user["id"])
        note(req, "保存为模板", "看板", payload.get("name") or "", result["template"])
        return result

    def template_delete(req):
        return template.delete_custom(req.param("code"))

    def clean_plan(req):
        return clean.plan(int(req.param("id")))

    def clean_apply(req):
        payload = req.json()
        result = clean.apply(int(req.param("id")), payload.get("rules"))
        note(req, "数据清洗", "数据", str(req.param("id")), "%d 条记录" % result["total"])
        return result

    def clean_backups(req):
        return clean.backups(int(req.param("id")))

    def clean_rollback(req):
        payload = req.json()
        result = clean.rollback(int(req.param("id")), payload.get("backup") or "")
        note(req, "回滚清洗", "数据", str(req.param("id")), payload.get("backup") or "")
        return result

    def digest_build(req):
        data = digest.build(req.arg("day") or None)
        note(req, "生成经营日报", "报表", data["bounds"]["day"], "已落盘")
        return {
            "day": data["bounds"]["day"],
            "text": data["text"],
            "markdown": data["markdown"],
            "files": data.get("files") or {},
            "generated_at": data["generated_at"],
        }

    def digest_latest(req):
        return digest.latest()

    def digest_recent(req):
        return digest.recent(req.arg_int("limit", 20))

    def numfmt_text(value):
        return "%.0f" % float(value or 0)

    def ask_question(req):
        payload = req.json()
        question = payload.get("question") or payload.get("q") or ""
        dataset_id = payload.get("dataset_id")
        dimension = payload.get("dimension") or payload.get("dimension_field")
        plan = assistant.ask(
            question,
            dataset_id=int(dataset_id) if dataset_id else None,
            dimension_field=dimension or None,
            user_id=(req.user or {}).get("id"),
        )
        note(req, "智能问数", "查询", plan["dataset"]["name"], question[:40])
        plan["explain"] = assistant.explain(plan)
        plan["markdown"] = assistant.export_markdown(plan)
        return plan

    def ask_examples(req):
        return {"examples": assistant.suggest_questions((req.user or {}).get("id"))}

    def ask_suggest(req):
        return {"rows": assistant.suggest_questions((req.user or {}).get("id")), "context": assistant.context_of((req.user or {}).get("id"))}

    def metric_brief(req):
        return assistant.metric_brief(req.param("code"))

    def ask_history(req):
        return {"rows": assistant.history(req.arg_int("limit", 10))}

    def ask_clear(req):
        return assistant.clear_history()

    def ask_plan(req):
        return {"plan": assistant.understand(req.json().get("question") or "")}

    def ask_batch(req):
        items = req.json().get("questions") or []
        if not isinstance(items, list):
            items = [str(items)]
        return assistant.batch_ask(items[:10], user_id=(req.user or {}).get("id"))

    def export_build(req):
        payload = req.json()
        if payload.get("code") and not payload.get("dataset_id"):
            meta = export_center.quick_export(
                payload["code"],
                payload.get("metrics") or [],
                payload.get("dimension") or "",
                payload.get("format") or "csv",
                payload.get("days") or 30,
                (req.user or {}).get("id"),
            )
        else:
            meta = export_center.build(payload, user_id=(req.user or {}).get("id"))
        note(req, "导出数据", "数据", meta["name"], "%d 行" % meta["rows"])
        return meta

    def export_list(req):
        return {
            "rows": export_center.listing(req.arg_int("limit", 30)),
            "history": export_center.history(req.arg_int("limit", 30)),
            "stats": export_center.stats(),
        }

    def export_download(req):
        return export_center.read(req.arg("name") or "")

    def export_preview(req):
        return export_center.preview(req.arg("name") or "", req.arg_int("limit", 20))

    def export_delete(req):
        result = export_center.remove(req.param("name"))
        note(req, "删除导出文件", "数据", req.param("name"), "")
        return result

    def export_cleanup(req):
        return export_center.cleanup(req.arg_int("days", 7))

    def export_stats(req):
        return {"stats": export_center.stats(), "formats": list(export_center.FORMATS)}

    def export_templates(req):
        return {"rows": export_center.templates()}

    def export_template_run(req):
        meta = export_center.run_template(req.param("code"), req.json(), (req.user or {}).get("id"))
        note(req, "按模板导出", "数据", meta["name"], "%d 行" % meta["rows"])
        return meta

    routes = [
        ("GET", "/datasets/{id}/quality", quality_report, "dataset.view"),
        ("GET", "/datasets/{id}/quality/issues", quality_issues, "dataset.view"),
        ("GET", "/datasets/{id}/validate", dataset_validate, "dataset.view"),
        ("GET", "/datasets/{id}/dictionary", dataset_dictionary, "dataset.view"),
        ("POST", "/datasets/{id}/dictionary", dictionary_export, "dataset.view"),
        ("GET", "/quality/overview", quality_overview, "dataset.view"),
        ("POST", "/query/pivot", pivot_view, "query.run"),
        ("POST", "/query/pivot/cells", pivot_cells, "query.run"),
        ("POST", "/query/forecast", forecast_view, "query.run"),
        ("POST", "/query/forecast/accuracy", forecast_accuracy, "query.run"),
        ("GET", "/insights/overview", insight_overview, "dashboard.view"),
        ("GET", "/insights/datasets/{id}", insight_dataset, "dashboard.view"),
        ("GET", "/search", global_search, "dashboard.view"),
        ("GET", "/search/hints", search_hints, "dashboard.view"),
        ("GET", "/notify/stats", notify_stats, "alert.view"),
        ("POST", "/notify/test", notify_test, "alert.manage"),
        ("PUT", "/notify/settings", notify_settings, "system.setting"),
        ("GET", "/reports/push/history", push_history, "report.view"),
        ("POST", "/reports/push/{task_id}", push_now, "report.manage"),
        ("POST", "/reports/push/retry/{task_id}", push_retry, "report.manage"),
        ("GET", "/reports/push/stats", push_stats, "report.view"),
        ("GET", "/dashboards/{id}/snapshots", snapshots, "dashboard.edit"),
        ("POST", "/dashboards/{id}/snapshots", snapshots, "dashboard.edit"),
        ("GET", "/dashboards/{id}/snapshots/diff", snapshot_diff, "dashboard.edit"),
        ("POST", "/dashboards/{id}/snapshots/restore", snapshot_restore, "dashboard.edit"),
        ("GET", "/dashboards/{id}/layout", layout_check, "dashboard.edit"),
        ("POST", "/layout/repair", layout_repair, "dashboard.edit"),
        ("GET", "/dictionary", dictionary_all, "dataset.view"),
        ("GET", "/audit/modules", query_audit, "audit.view"),
        ("GET", "/targets", target_rows, "dashboard.view"),
        ("POST", "/targets", target_save, "dashboard.edit"),
        ("POST", "/targets/batch", target_batch, "dashboard.edit"),
        ("DELETE", "/targets/{period}/{code}", target_remove, "dashboard.edit"),
        ("GET", "/targets/progress", target_progress, "dashboard.view"),
        ("GET", "/targets/suggest", target_suggest, "dashboard.view"),
        ("POST", "/targets/adopt", target_adopt, "dashboard.edit"),
        ("GET", "/templates", template_rows, "dashboard.view"),
        ("GET", "/templates/{code}", template_detail, "dashboard.view"),
        ("POST", "/templates/{code}/apply", template_apply, "dashboard.edit"),
        ("POST", "/templates", template_save, "dashboard.edit"),
        ("DELETE", "/templates/{code}", template_delete, "dashboard.edit"),
        ("GET", "/datasets/{id}/clean", clean_plan, "dataset.view"),
        ("POST", "/datasets/{id}/clean", clean_apply, "dataset.manage"),
        ("GET", "/datasets/{id}/clean/backups", clean_backups, "dataset.view"),
        ("POST", "/datasets/{id}/clean/rollback", clean_rollback, "dataset.manage"),
        ("GET", "/digest/latest", digest_latest, "report.view"),
        ("GET", "/digest/recent", digest_recent, "report.view"),
        ("POST", "/digest", digest_build, "report.manage"),
        ("POST", "/ask", ask_question, "query.run"),
        ("POST", "/ask/plan", ask_plan, "query.run"),
        ("POST", "/ask/batch", ask_batch, "query.run"),
        ("GET", "/ask/examples", ask_examples, "query.run"),
        ("GET", "/ask/suggest", ask_suggest, "query.run"),
        ("GET", "/metrics/{code}/brief", metric_brief, "metric.view"),
        ("GET", "/ask/history", ask_history, "query.run"),
        ("DELETE", "/ask/history", ask_clear, "query.run"),
        ("POST", "/exports", export_build, "query.run"),
        ("GET", "/exports", export_list, "query.run"),
        ("GET", "/exports/stats", export_stats, "query.run"),
        ("GET", "/exports/download", export_download, "query.run"),
        ("GET", "/exports/preview", export_preview, "query.run"),
        ("DELETE", "/exports/{name}", export_delete, "query.run"),
        ("POST", "/exports/cleanup", export_cleanup, "dataset.manage"),
        ("GET", "/exports/templates", export_templates, "query.run"),
        ("POST", "/exports/templates/{code}", export_template_run, "query.run"),
    ]
    for method, pattern, handler, perm in routes:
        router.add(method, pattern, handler, perm=perm)
