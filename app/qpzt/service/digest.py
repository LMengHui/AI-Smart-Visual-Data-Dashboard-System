import json
import os

from .. import config, logger, numfmt, timex
from ..alert import service as alert_service
from ..query import dsl, quality, runner
from ..store import repo_dataset, repo_metric, repo_setting
from . import insight, target

DIGEST_DIR = os.path.join(config.DATA_DIR, "reports", "digest")
INDEX_KEY = "digest:latest"


def ensure_dir():
    os.makedirs(DIGEST_DIR, exist_ok=True)
    return DIGEST_DIR


def _date_field(dataset_id):
    for item in repo_dataset.fields_of(dataset_id):
        if item.get("data_type") == "date":
            return item["field"]
    return ""


def _day_bounds(day=None):
    text = str(day or timex.today().strftime("%Y-%m-%d"))
    moment = timex.parse_date(text)
    previous = timex.add_days(moment, -1)
    return {
        "day": moment.strftime("%Y-%m-%d"),
        "previous": previous.strftime("%Y-%m-%d"),
        "label": moment.strftime("%m月%d日"),
    }


def _total_of(dataset_id, code, day):
    field = _date_field(dataset_id)
    if not field:
        return 0.0
    query = dsl.normalize_query(
        {
            "dataset_id": dataset_id,
            "metrics": [code],
            "time": {"field": field, "start": day, "end": day, "period": "day"},
            "limit": 1,
        }
    )
    result = runner.execute(query, use_cache=True)
    return numfmt.to_float((result.get("totals") or {}).get(code))


def _top_of(dataset_id, code, field, day, limit=3):
    date_field = _date_field(dataset_id)
    rows = []
    try:
        query = dsl.normalize_query(
            {
                "dataset_id": dataset_id,
                "metrics": [code],
                "dimensions": [field],
                "time": {"field": date_field, "start": day, "end": day, "period": "day"},
                "order": {"by": code, "desc": True},
                "limit": limit,
            }
        )
        result = runner.execute(query, use_cache=True)
        for row in result.get("rows") or []:
            rows.append({"label": str(row.get(field) or ""), "value": numfmt.to_float(row.get(code))})
    except Exception as exc:
        logger.warn("摘要取维度失败：%s" % exc)
    return rows


def _core_codes(dataset_id):
    metrics = repo_metric.atomic_metrics(dataset_id)
    ordered = []
    for item in metrics:
        if (item.get("agg") or "sum") in ("sum", "avg") and item.get("unit") != "%":
            ordered.append(item)
    return ordered[:2] if ordered else metrics[:2]


def collect(day=None):
    bounds = _day_bounds(day)
    sections = []
    for dataset in repo_dataset.list_datasets():
        codes = _core_codes(dataset["id"])
        if not codes:
            continue
        dims = [item["field"] for item in repo_dataset.dimension_fields(dataset["id"])]
        date_field = _date_field(dataset["id"])
        dim = next((name for name in dims if name != date_field), "")
        items = []
        for metric in codes:
            today_value = _total_of(dataset["id"], metric["code"], bounds["day"])
            before_value = _total_of(dataset["id"], metric["code"], bounds["previous"])
            rate = numfmt.change_rate(today_value, before_value) or 0.0
            entry = {
                "code": metric["code"],
                "name": metric["name"],
                "unit": metric.get("unit") or "",
                "decimals": int(metric.get("decimals") or 0),
                "value": round(today_value, 2),
                "previous": round(before_value, 2),
                "rate": round(rate, 2),
                "text": numfmt.thousands(today_value, int(metric.get("decimals") or 0)),
            }
            if dim:
                entry["top"] = _top_of(dataset["id"], metric["code"], dim, bounds["day"])
            items.append(entry)
        sections.append({"dataset": dataset["name"], "group": dataset.get("group_name") or "", "items": items})
    alerts = alert_service.stats()
    goals = target.overview(target.current_period())
    quality_rows = quality.overview()
    return {
        "bounds": bounds,
        "sections": sections,
        "alerts": {"open": alerts.get("open") or 0, "today": alerts.get("today") or 0, "critical": alerts.get("critical") or 0},
        "targets": {"average": goals["average"], "risky": goals["risky"], "text": goals["text"], "count": goals["count"]},
        "quality": {"average": quality_rows["average"], "checked": quality_rows["checked"]},
        "insight": insight.overview(30)["text"],
        "generated_at": timex.now_str(),
    }


def render_text(data):
    bounds = data["bounds"]
    lines = ["%s经营日报（%s）" % (config.APP_NAME, bounds["day"]), ""]
    for section in data["sections"]:
        pieces = []
        for item in section["items"]:
            direction = "增长" if item["rate"] > 0 else "下滑" if item["rate"] < 0 else "持平"
            pieces.append("%s %s（%s %.1f%%）" % (item["name"], item["text"], direction, abs(item["rate"])))
        if pieces:
            lines.append("【%s】%s" % (section["dataset"], "；".join(pieces)))
            for item in section["items"]:
                if item.get("top"):
                    tops = "、".join("%s %s" % (row["label"], numfmt.thousands(row["value"], item["decimals"])) for row in item["top"])
                    lines.append("　· %s 主要来自：%s" % (item["name"], tops))
    lines.append("")
    lines.append("【目标进度】%s" % data["targets"]["text"])
    lines.append("【告警】今日新增 %d 条，未处理 %d 条，其中严重 %d 条" % (data["alerts"]["today"], data["alerts"]["open"], data["alerts"]["critical"]))
    lines.append("【数据质量】已体检 %d 个数据集，平均 %s 分" % (data["quality"]["checked"], data["quality"]["average"]))
    lines.append("【智能洞察】%s" % data["insight"])
    lines.append("")
    lines.append("生成时间：%s" % data["generated_at"])
    return "\n".join(lines)


def render_markdown(data):
    bounds = data["bounds"]
    lines = ["# %s经营日报" % bounds["label"], "", "> 统计日期：%s　生成时间：%s" % (bounds["day"], data["generated_at"]), ""]
    lines.append("## 一、经营指标")
    lines.append("")
    lines.append("| 数据域 | 指标 | 当日值 | 前一日 | 环比 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for section in data["sections"]:
        for item in section["items"]:
            lines.append(
                "| %s | %s | %s | %s | %+.2f%% |"
                % (
                    section["dataset"],
                    item["name"],
                    item["text"],
                    numfmt.thousands(item["previous"], item["decimals"]),
                    item["rate"],
                )
            )
    lines.append("")
    lines.append("## 二、结构亮点")
    lines.append("")
    for section in data["sections"]:
        for item in section["items"]:
            if not item.get("top"):
                continue
            tops = "、".join("%s %s" % (row["label"], numfmt.thousands(row["value"], item["decimals"])) for row in item["top"])
            lines.append("- %s · %s：%s" % (section["dataset"], item["name"], tops))
    lines.append("")
    lines.append("## 三、目标与告警")
    lines.append("")
    lines.append("- 目标进度：%s" % data["targets"]["text"])
    lines.append(
        "- 告警情况：今日 %d 条，未处理 %d 条，严重 %d 条"
        % (data["alerts"]["today"], data["alerts"]["open"], data["alerts"]["critical"])
    )
    lines.append("- 数据质量：已体检 %d 个数据集，平均 %s 分" % (data["quality"]["checked"], data["quality"]["average"]))
    lines.append("")
    lines.append("## 四、智能洞察")
    lines.append("")
    lines.append(data["insight"])
    lines.append("")
    return "\n".join(lines)


def render_html(data):
    bounds = data["bounds"]
    rows = []
    for section in data["sections"]:
        for item in section["items"]:
            color = "#c0392b" if item["rate"] < 0 else "#1b7f4b"
            rows.append(
                '<tr><td class="dim">%s</td><td>%s</td><td class="num">%s</td><td class="num">%s</td>'
                '<td class="num" style="color:%s">%+.2f%%</td></tr>'
                % (
                    section["dataset"],
                    item["name"],
                    item["text"],
                    numfmt.thousands(item["previous"], item["decimals"]),
                    color,
                    item["rate"],
                )
            )
    highlights = []
    for section in data["sections"]:
        for item in section["items"]:
            if item.get("top"):
                tops = "、".join("%s %s" % (row["label"], numfmt.thousands(row["value"], item["decimals"])) for row in item["top"])
                highlights.append("<li><b>%s</b>：%s</li>" % (item["name"], tops))
    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        "<title>%s经营日报</title><style>"
        "body{font-family:'Microsoft YaHei',Arial;margin:32px;color:#1f2937;background:#fbfbfa}"
        "h1{font-size:22px;margin:0 0 6px}.meta{color:#6b7280;font-size:13px;margin-bottom:20px}"
        "h2{font-size:16px;margin:26px 0 10px;padding-left:10px;border-left:4px solid #2f6fed}"
        "table{border-collapse:collapse;width:100%%;font-size:13px;background:#fff}"
        "th,td{border-bottom:1px solid #e5e7eb;padding:8px 10px;text-align:left}"
        "th{background:#f3f4f6;font-weight:600}.num{text-align:right;font-variant-numeric:tabular-nums}"
        ".dim{color:#6b7280}ul{font-size:13px;line-height:1.9}"
        ".card{background:#fff;border:1px solid #e5e7eb;border-radius:6px;padding:14px 18px;font-size:13px;line-height:1.9}"
        "</style></head><body><h1>%s经营日报</h1>"
        '<div class="meta">统计日期 %s　生成时间 %s</div>'
        "<h2>一、经营指标</h2><table><thead><tr><th>数据域</th><th>指标</th><th>当日值</th><th>前一日</th><th>环比</th></tr></thead>"
        "<tbody>%s</tbody></table>"
        "<h2>二、结构亮点</h2><ul>%s</ul>"
        '<h2>三、目标与告警</h2><div class="card">目标进度：%s<br>告警情况：今日 %d 条，未处理 %d 条，严重 %d 条<br>'
        "数据质量：已体检 %d 个数据集，平均 %s 分</div>"
        "<h2>四、智能洞察</h2><div class=\"card\">%s</div></body></html>"
        % (
            config.APP_NAME,
            config.APP_NAME,
            bounds["day"],
            data["generated_at"],
            "".join(rows),
            "".join(highlights),
            data["targets"]["text"],
            data["alerts"]["today"],
            data["alerts"]["open"],
            data["alerts"]["critical"],
            data["quality"]["checked"],
            data["quality"]["average"],
            data["insight"],
        )
    )


def build(day=None, write=True):
    data = collect(day)
    data["text"] = render_text(data)
    data["markdown"] = render_markdown(data)
    data["html"] = render_html(data)
    if write:
        folder = ensure_dir()
        stem = "经营日报-%s" % data["bounds"]["day"]
        md_path = os.path.join(folder, stem + ".md")
        html_path = os.path.join(folder, stem + ".html")
        with open(md_path, "w", encoding="utf-8") as handle:
            handle.write(data["markdown"])
        with open(html_path, "w", encoding="utf-8") as handle:
            handle.write(data["html"])
        data["files"] = {"markdown": md_path, "html": html_path, "size": os.path.getsize(html_path)}
        repo_setting.put(INDEX_KEY, json.dumps({"day": data["bounds"]["day"], "html": html_path, "markdown": md_path, "generated_at": data["generated_at"]}, ensure_ascii=False))
    return data


def latest():
    raw = repo_setting.get(INDEX_KEY)
    if not raw:
        return {"ok": False, "message": "尚未生成经营日报"}
    try:
        return {"ok": True, "info": json.loads(raw)}
    except (TypeError, ValueError):
        return {"ok": False, "message": "日报索引损坏"}


def recent(limit=20):
    folder = ensure_dir()
    rows = []
    for name in sorted(os.listdir(folder), reverse=True):
        if not name.endswith(".html"):
            continue
        path = os.path.join(folder, name)
        stat = os.stat(path)
        rows.append(
            {
                "name": name,
                "path": path,
                "size": stat.st_size,
                "day": name.replace("经营日报-", "").replace(".html", ""),
                "modified_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stat.st_mtime)),
            }
        )
        if len(rows) >= int(limit):
            break
    return {"rows": rows, "count": len(rows)}
