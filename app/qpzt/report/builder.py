import os
import time

from .. import config, logger, numfmt, timex
from ..chart import spec as chart_spec
from ..query import dsl, runner
from ..store import repo_dashboard, repo_report
from . import exporter


def _sections_for(page, widget_limit=12):
    data = page.get("dsl") or {}
    widgets = data.get("widgets") or []
    sections = []
    for widget in widgets[:widget_limit]:
        query_payload = widget.get("query")
        if not query_payload:
            continue
        try:
            query = dsl.normalize_query(query_payload)
            query["limit"] = min(int(query.get("limit") or 200), 500)
            result = runner.execute(query, use_cache=True)
        except Exception as exc:
            sections.append({"title": widget.get("title") or "组件", "error": str(exc)})
            continue
        built = chart_spec.build(result, widget)
        meta = built.get("meta") or {}
        totals = []
        for measure in result.get("measures", []):
            code = measure["code"]
            value = result.get("totals", {}).get(code, 0)
            totals.append(
                {
                    "name": measure["name"],
                    "text": numfmt.thousands(value, measure.get("decimals", 2)),
                    "unit": measure.get("unit") or "",
                }
            )
        rows = result.get("rows", [])
        x_field = result.get("x_field")
        spark = ""
        if x_field and rows:
            points = [{"key": row.get(x_field), "value": row.get(result["measures"][0]["code"])} for row in rows]
            spark = exporter.sparkline(points[-60:])
        table = ""
        if rows:
            columns = [{"key": item["field"], "label": item["label"]} for item in result.get("dimensions", [])]
            for measure in result.get("measures", []):
                columns.append({"key": measure["code"], "label": measure["name"]})
            table = exporter.table_html(columns, rows)
        sections.append(
            {
                "title": "%s · %s" % (widget.get("title") or "组件", meta.get("kind") or ""),
                "totals": totals,
                "spark": spark,
                "table": table,
            }
        )
    return sections


def build(task_id, operator=""):
    task = repo_report.get_task(task_id)
    if not task:
        raise ValueError("报表任务不存在")
    started_at = timex.now_str()
    clock = time.time()
    dashboard = repo_dashboard.get_dashboard(task["dashboard_id"])
    if not dashboard:
        raise ValueError("看板已被删除")
    page = None
    for item in dashboard.get("pages", []):
        if task.get("page_id") and item["id"] == task["page_id"]:
            page = item
            break
    if page is None and dashboard.get("pages"):
        page = dashboard["pages"][0]
    if page is None:
        raise ValueError("看板没有可用页签")
    sections = _sections_for(page)
    stamp = timex.now().strftime("%Y-%m-%d %H%M%S")
    csv_path = exporter.report_path(task["name"], stamp, "csv")
    html_path = exporter.report_path(task["name"], stamp, "html")
    header = ["组件", "指标", "数值", "单位"]
    rows = []
    for section in sections:
        for item in section.get("totals") or []:
            rows.append({"组件": section["title"], "指标": item["name"], "数值": item["text"], "单位": item.get("unit") or ""})
    exporter.write_csv(csv_path, header, rows)
    exporter.write_html(
        html_path,
        "%s 数据快照" % task["name"],
        "生成时间 %s · 看板 %s · 页签 %s" % (started_at, dashboard["name"], page["name"]),
        sections,
        meta={
            "数据看板": dashboard["name"],
            "页签": page["name"],
            "组件数": len(sections),
            "接收人": task.get("receivers") or "本机",
            "生成人": operator or "系统调度",
        },
    )
    cost_ms = int((time.time() - clock) * 1000)
    repo_report.log_run(
        task_id,
        task["name"],
        "success",
        started_at,
        timex.now_str(),
        cost_ms,
        os.path.relpath(html_path, config.DATA_DIR),
        "%d 个组件，%d 行汇总" % (len(sections), len(rows)),
    )
    logger.info("报表任务 %s 生成完成，耗时 %d ms" % (task["name"], cost_ms))
    return {
        "task_id": task_id,
        "files": [html_path, csv_path],
        "sections": len(sections),
        "cost_ms": cost_ms,
        "started_at": started_at,
    }


def preview(task_id):
    task = repo_report.get_task(task_id)
    if not task:
        raise ValueError("报表任务不存在")
    dashboard = repo_dashboard.get_dashboard(task["dashboard_id"])
    page = dashboard["pages"][0] if dashboard and dashboard.get("pages") else None
    if not page:
        raise ValueError("看板没有可用页签")
    sections = _sections_for(page, widget_limit=4)
    return {"task": task, "sections": sections}


def resolve_file(relative):
    target = os.path.normpath(os.path.join(config.DATA_DIR, relative))
    if not target.startswith(os.path.normpath(config.REPORT_DIR)):
        raise ValueError("仅允许访问报表目录")
    if not os.path.isfile(target):
        raise ValueError("文件不存在")
    return target
