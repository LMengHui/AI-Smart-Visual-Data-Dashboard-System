import os

from .. import config, timex
from ..store import repo_dataset, repo_metric


def _field_rows(dataset_id):
    rows = []
    for item in repo_dataset.fields_of(dataset_id):
        rows.append(
            {
                "field": item["field"],
                "label": item.get("label") or item["field"],
                "type": item.get("data_type") or "text",
                "role": "维度" if item.get("is_dim") else "指标" if item.get("is_metric") else "普通字段",
                "sample": item.get("sample") or "",
            }
        )
    return rows


def build(dataset_id):
    dataset = repo_dataset.get_dataset(dataset_id, with_fields=False)
    if not dataset:
        raise ValueError("数据集不存在")
    fields = _field_rows(dataset_id)
    metrics = []
    for item in repo_metric.dataset_metrics(dataset_id):
        metrics.append(
            {
                "code": item["code"],
                "name": item["name"],
                "type": item.get("metric_type") or "atomic",
                "unit": item.get("unit") or "",
                "caliber": item.get("caliber") or "",
            }
        )
    dimensions = []
    for item in repo_dataset.list_dimensions(dataset_id):
        dimensions.append(
            {
                "code": item["code"],
                "name": item["name"],
                "field": item["field"],
                "level": item.get("level_index") or 1,
                "description": item.get("description") or "",
            }
        )
    return {
        "dataset": {"id": dataset_id, "name": dataset["name"], "code": dataset["code"], "table": dataset["table_name"]},
        "fields": fields,
        "metrics": metrics,
        "dimensions": dimensions,
        "generated_at": timex.now_str(),
    }


def to_markdown(payload):
    lines = [
        "# %s 数据字典" % payload["dataset"]["name"],
        "",
        "- 数据集编码：%s" % payload["dataset"]["code"],
        "- 物理表：%s" % payload["dataset"]["table"],
        "- 生成时间：%s" % payload["generated_at"],
        "",
        "## 字段清单",
        "",
        "| 字段 | 名称 | 类型 | 角色 | 示例 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in payload["fields"]:
        lines.append(
            "| %s | %s | %s | %s | %s |"
            % (item["field"], item["label"], item["type"], item["role"], item["sample"])
        )
    lines.extend(["", "## 指标口径", ""])
    if payload["metrics"]:
        lines.append("| 编码 | 名称 | 类型 | 单位 | 口径 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for item in payload["metrics"]:
            lines.append(
                "| %s | %s | %s | %s | %s |"
                % (item["code"], item["name"], item["type"], item["unit"], item["caliber"])
            )
    else:
        lines.append("尚未建立指标")
    lines.extend(["", "## 维度层级", ""])
    if payload["dimensions"]:
        for item in payload["dimensions"]:
            lines.append(
                "- 第 %s 层 %s（%s，字段 %s）%s"
                % (item["level"], item["name"], item["code"], item["field"], item["description"])
            )
    else:
        lines.append("尚未登记层级维度")
    return "\n".join(lines)


def to_html(payload):
    rows = []
    for item in payload["fields"]:
        rows.append(
            "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
            % (item["field"], item["label"], item["type"], item["role"], item["sample"])
        )
    metric_rows = []
    for item in payload["metrics"]:
        metric_rows.append(
            "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
            % (item["code"], item["name"], item["type"], item["unit"], item["caliber"])
        )
    return (
        "<html><head><meta charset='utf-8'><title>%s 数据字典</title></head>"
        "<body style='font-family:Segoe UI,Arial;padding:24px;color:#1f2937'>"
        "<h1 style='font-size:22px'>%s 数据字典</h1>"
        "<p style='color:#64748b'>数据集 %s · 物理表 %s · 生成时间 %s</p>"
        "<h2 style='font-size:16px;margin-top:24px'>字段清单</h2>"
        "<table border='1' cellspacing='0' cellpadding='6' style='border-collapse:collapse;font-size:13px'>"
        "<tr style='background:#f1f5f9'><th>字段</th><th>名称</th><th>类型</th><th>角色</th><th>示例</th></tr>%s</table>"
        "<h2 style='font-size:16px;margin-top:24px'>指标口径</h2>"
        "<table border='1' cellspacing='0' cellpadding='6' style='border-collapse:collapse;font-size:13px'>"
        "<tr style='background:#f1f5f9'><th>编码</th><th>名称</th><th>类型</th><th>单位</th><th>口径</th></tr>%s</table>"
        "</body></html>"
        % (
            payload["dataset"]["name"],
            payload["dataset"]["name"],
            payload["dataset"]["code"],
            payload["dataset"]["table"],
            payload["generated_at"],
            "".join(rows),
            "".join(metric_rows) or "<tr><td colspan='5'>尚未建立指标</td></tr>",
        )
    )


def export(dataset_id):
    payload = build(dataset_id)
    folder = os.path.join(config.REPORT_DIR, "dictionary")
    os.makedirs(folder, exist_ok=True)
    stamp = timex.now().strftime("%Y%m%d-%H%M%S")
    markdown_path = os.path.join(folder, "%s-%s.md" % (payload["dataset"]["code"], stamp))
    html_path = os.path.join(folder, "%s-%s.html" % (payload["dataset"]["code"], stamp))
    with open(markdown_path, "w", encoding="utf-8") as handle:
        handle.write(to_markdown(payload))
    with open(html_path, "w", encoding="utf-8") as handle:
        handle.write(to_html(payload))
    return {
        "markdown": {"file": os.path.basename(markdown_path), "path": markdown_path},
        "html": {"file": os.path.basename(html_path), "path": html_path},
    }


def all_markdown():
    blocks = []
    for dataset in repo_dataset.list_datasets():
        payload = build(dataset["id"])
        blocks.append(to_markdown(payload))
    return "\n\n---\n\n".join(blocks)


def vocabulary():
    items = []
    for dataset in repo_dataset.list_datasets():
        for field in repo_dataset.fields_of(dataset["id"]):
            items.append(
                {
                    "dataset": dataset["name"],
                    "field": field["field"],
                    "label": field.get("label") or field["field"],
                    "type": field.get("data_type") or "text",
                }
            )
    return {"items": items, "total": len(items)}
