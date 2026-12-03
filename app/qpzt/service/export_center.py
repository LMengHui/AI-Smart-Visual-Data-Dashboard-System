import base64
import csv
import json
import os
import re
import time
import zipfile

from .. import config, numfmt, timex
from ..errors import ApiError
from ..query import dsl, runner
from ..store import repo_dataset, repo_metric, repo_setting

EXPORT_DIR = os.path.join(config.DATA_DIR, "export")
INDEX_KEY = "export:index"
MAX_INDEX = 200

FORMATS = ("csv", "xlsx", "json", "markdown", "html")
MIME = {
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "json": "application/json",
    "markdown": "text/markdown",
    "html": "text/html",
}
SUFFIX = {"csv": ".csv", "xlsx": ".xlsx", "json": ".json", "markdown": ".md", "html": ".html"}


def ensure_dir():
    os.makedirs(EXPORT_DIR, exist_ok=True)
    return EXPORT_DIR


def safe_name(text):
    cleaned = re.sub(r"[\\/:*?\"<>|\r\n\t]+", "_", str(text or "").strip())
    cleaned = re.sub(r"\s+", "", cleaned)
    return cleaned[:60] or "导出数据"


def label_map(dataset_id):
    labels = {}
    for item in repo_dataset.fields_of(dataset_id):
        labels[item["field"]] = item.get("label") or item["field"]
    return labels


def metric_map(dataset_id):
    rows = {}
    for item in repo_metric.dataset_metrics(dataset_id):
        rows[item["code"]] = item
    return rows


def normalize_payload(payload):
    dataset_id = int(payload.get("dataset_id") or 0)
    if not dataset_id:
        raise ApiError("缺少数据集")
    metrics = payload.get("metrics") or []
    if not metrics:
        raise ApiError("至少选择一个指标")
    dimensions = payload.get("dimensions") or []
    query = dsl.normalize_query(
        {
            "dataset_id": dataset_id,
            "metrics": metrics[:6],
            "dimensions": dimensions[:3],
            "filters": payload.get("filters") or [],
            "time": payload.get("time"),
            "order": payload.get("order") or ({"by": metrics[0], "desc": True} if dimensions else None),
            "limit": int(payload.get("limit") or 2000),
            "compare": payload.get("compare"),
        }
    )
    return query


def matrix_of(query, result):
    labels = label_map(query["dataset_id"])
    metrics = metric_map(query["dataset_id"])
    dims = [item for item in query.get("dimensions") or []]
    header = [labels.get(item, item) for item in dims]
    for code in query["metrics"]:
        metric = metrics.get(code) or {}
        unit = metric.get("unit") or ""
        header.append(metric.get("name") or code)
    rows = []
    for row in result.get("rows") or []:
        item = []
        for field in dims:
            value = row.get(field)
            item.append("" if value is None else str(value))
        for code in query["metrics"]:
            value = numfmt.to_float(row.get(code))
            item.append(numfmt.round_half_up(value, 2))
        rows.append(item)
    totals = result.get("totals") or {}
    if dims and totals:
        summary = ["合计"] + [""] * (len(dims) - 1)
        for code in query["metrics"]:
            summary.append(numfmt.round_half_up(numfmt.to_float(totals.get(code)), 2))
        rows.append(summary)
    return header, rows, metrics


def column_name(index):
    name = ""
    current = index + 1
    while current > 0:
        current, rest = divmod(current - 1, 26)
        name = chr(65 + rest) + name
    return name


def cell_xml(row_index, col_index, value):
    ref = "%s%d" % (column_name(col_index), row_index)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return '<c r="%s"><v>%s</v></c>' % (ref, numfmt.round_half_up(value, 4))
    text = str(value if value is not None else "")
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return '<c r="%s" t="inlineStr"><is><t>%s</t></is></c>' % (ref, text)


def sheet_xml(header, rows):
    body = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>']
    body.append('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">')
    widths = ['<cols>']
    for index in range(len(header)):
        widths.append('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (index + 1, index + 1, 18 if index == 0 else 14))
    widths.append("</cols>")
    body.append("".join(widths))
    body.append("<sheetData>")
    body.append('<row r="1">%s</row>' % "".join(cell_xml(1, index, value) for index, value in enumerate(header)))
    for offset, row in enumerate(rows):
        cells = "".join(cell_xml(offset + 2, index, value) for index, value in enumerate(row))
        body.append('<row r="%d">%s</row>' % (offset + 2, cells))
    body.append("</sheetData></worksheet>")
    return "".join(body)


CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/xl/workbook.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
    '<Override PartName="/xl/worksheets/sheet1.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
    "</Types>"
)

ROOT_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
    'Target="xl/workbook.xml"/></Relationships>'
)

WORKBOOK_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
    'Target="worksheets/sheet1.xml"/></Relationships>'
)


def workbook_xml(sheet_title):
    title = str(sheet_title or "数据")[:28].replace("&", "&amp;")
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="%s" sheetId="1" r:id="rId1"/></sheets></workbook>' % title
    )


def write_xlsx(path, header, rows, sheet_title):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES)
        archive.writestr("_rels/.rels", ROOT_RELS)
        archive.writestr("xl/workbook.xml", workbook_xml(sheet_title))
        archive.writestr("xl/_rels/workbook.xml.rels", WORKBOOK_RELS)
        archive.writestr("xl/worksheets/sheet1.xml", sheet_xml(header, rows))


def write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for row in rows:
            writer.writerow(row)


def write_markdown(path, header, rows, title):
    lines = ["# " + title, "", "| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * len(header)) + " |"]
    for row in rows:
        cells = []
        for value in row:
            if isinstance(value, float):
                cells.append(numfmt.thousands(value, 2))
            else:
                cells.append(str(value))
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    lines.append("导出时间：%s" % timex.now_str())
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write("\n".join(lines))


def write_json(path, header, rows, meta):
    payload = {"meta": meta, "columns": header, "rows": [dict(zip(header, row)) for row in rows]}
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, indent=2))


def write_html(path, header, rows, title):
    head = "".join("<th>%s</th>" % item for item in header)
    body = []
    for row in rows:
        cells = []
        for value in row:
            if isinstance(value, float):
                cells.append('<td class="num">%s</td>' % numfmt.thousands(value, 2))
            else:
                cells.append("<td>%s</td>" % value)
        body.append("<tr>%s</tr>" % "".join(cells))
    document = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>%s</title>
<style>
body{font-family:"Microsoft YaHei",sans-serif;margin:24px;color:#1f2937}
h1{font-size:18px}
table{border-collapse:collapse;width:100%%;font-size:13px}
th,td{border-bottom:1px solid #e5e7eb;padding:7px 10px;text-align:left}
th{background:#f8fafc;color:#475569;font-weight:600}
td.num{text-align:right;font-variant-numeric:tabular-nums}
.foot{margin-top:14px;font-size:12px;color:#94a3b8}
</style></head><body>
<h1>%s</h1>
<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>
<div class="foot">导出自企政通 AI 智能可视化数据看板系统 · %s</div>
</body></html>""" % (title, title, head, "".join(body), timex.now_str())
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(document)


def build(payload, user_id=None):
    fmt = (payload.get("format") or "csv").lower()
    if fmt not in FORMATS:
        raise ApiError("不支持的导出格式：%s" % fmt)
    query = normalize_payload(payload)
    result = runner.execute(query, user_id=user_id, use_cache=True)
    header, rows, _metrics = matrix_of(query, result)
    if not rows:
        raise ApiError("所选条件没有数据，无法导出")
    dataset = repo_dataset.get_dataset(query["dataset_id"], with_fields=False) or {}
    title = payload.get("title") or (dataset.get("name") or "数据集")
    ensure_dir()
    stamp = timex.now().strftime("%Y%m%d-%H%M%S")
    name = "%s-%s%s" % (safe_name(title), stamp, SUFFIX[fmt])
    path = os.path.join(EXPORT_DIR, name)
    meta = {
        "title": title,
        "dataset": dataset.get("name") or "",
        "dataset_id": query["dataset_id"],
        "metrics": query["metrics"],
        "dimensions": query.get("dimensions") or [],
        "time": query.get("time"),
        "rows": len(rows),
        "format": fmt,
        "generated_at": timex.now_str(),
    }
    if fmt == "csv":
        write_csv(path, header, rows)
    elif fmt == "xlsx":
        write_xlsx(path, header, rows, dataset.get("name") or "数据")
    elif fmt == "json":
        write_json(path, header, rows, meta)
    elif fmt == "markdown":
        write_markdown(path, header, rows, title)
    else:
        write_html(path, header, rows, title)
    size = os.path.getsize(path)
    meta.update({"name": name, "path": path, "size": size, "mime": MIME[fmt], "sql": result.get("sql")})
    record(meta, user_id)
    return meta


def listing(limit=30):
    ensure_dir()
    items = []
    for entry in os.scandir(EXPORT_DIR):
        if not entry.is_file():
            continue
        stat = entry.stat()
        items.append(
            {
                "name": entry.name,
                "size": stat.st_size,
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stat.st_mtime)),
                "format": os.path.splitext(entry.name)[1].lstrip("."),
            }
        )
    items.sort(key=lambda item: item["created_at"], reverse=True)
    return items[: int(limit)]


def index_rows():
    raw = repo_setting.get(INDEX_KEY)
    if not raw:
        return []
    try:
        rows = json.loads(raw)
    except (TypeError, ValueError):
        return []
    return rows if isinstance(rows, list) else []


def record(meta, user_id=None):
    rows = index_rows()
    entry = {
        "name": meta["name"],
        "title": meta.get("title") or "",
        "dataset": meta.get("dataset") or "",
        "rows": meta.get("rows") or 0,
        "format": meta.get("format") or "",
        "size": meta.get("size") or 0,
        "operator": user_id or 0,
        "at": meta.get("generated_at") or timex.now_str(),
    }
    rows.insert(0, entry)
    repo_setting.put(INDEX_KEY, json.dumps(rows[:MAX_INDEX], ensure_ascii=False))
    return entry


def describe(items):
    index = {item["name"]: item for item in index_rows()}
    merged = []
    for item in items:
        extra = index.get(item["name"]) or {}
        row = dict(item)
        row["title"] = extra.get("title") or os.path.splitext(item["name"])[0]
        row["dataset"] = extra.get("dataset") or ""
        row["rows"] = extra.get("rows") or 0
        merged.append(row)
    for stale in [item for item in index_rows() if item["name"] not in {one["name"] for one in items}]:
        merged.append(
            {
                "name": stale["name"],
                "size": stale.get("size") or 0,
                "created_at": stale.get("at") or "",
                "format": stale.get("format") or "",
                "title": stale.get("title") or "",
                "dataset": stale.get("dataset") or "",
                "rows": stale.get("rows") or 0,
                "missing": True,
            }
        )
    return merged


def history(limit=20):
    return describe(listing(MAX_INDEX))[: int(limit)]


def by_dataset():
    counts = {}
    for item in index_rows():
        name = item.get("dataset") or "其他"
        counts[name] = counts.get(name, 0) + 1
    return counts


def today_count():
    today = timex.today().strftime("%Y-%m-%d")
    return len([item for item in index_rows() if str(item.get("at") or "")[:10] == today])


def prune_index(names):
    keep = set(names)
    rows = [item for item in index_rows() if item["name"] in keep]
    repo_setting.put(INDEX_KEY, json.dumps(rows, ensure_ascii=False))
    return len(rows)


def resolve(name):
    if not name or os.path.basename(name) != name:
        raise ApiError("文件名不合法", 400)
    path = os.path.join(EXPORT_DIR, name)
    if not os.path.isfile(path):
        raise ApiError("导出文件不存在", 404)
    return path


def read(name):
    path = resolve(name)
    with open(path, "rb") as handle:
        payload = handle.read()
    return {"name": name, "size": len(payload), "content_base64": base64.b64encode(payload).decode("ascii")}


def remove(name):
    path = resolve(name)
    os.remove(path)
    prune_index({item["name"] for item in listing(MAX_INDEX)})
    return {"ok": True, "name": name}


def cleanup(days=7):
    keep = max(int(days or 7), 1)
    deadline = timex.now().timestamp() - keep * 86400
    removed = []
    for entry in os.scandir(EXPORT_DIR):
        if not entry.is_file():
            continue
        if entry.stat().st_mtime < deadline:
            os.remove(entry.path)
            removed.append(entry.name)
    prune_index({item["name"] for item in listing(MAX_INDEX)})
    return {"removed": removed, "count": len(removed), "days": keep}


def preview(name, limit=20):
    path = resolve(name)
    suffix = os.path.splitext(name)[1].lower()
    if suffix == ".csv":
        rows = []
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            for index, row in enumerate(reader):
                if index > int(limit):
                    break
                rows.append(row)
        return {"header": rows[0] if rows else [], "rows": rows[1:]}
    if suffix == ".json":
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        return {"header": payload.get("columns") or [], "rows": [list(item.values()) for item in (payload.get("rows") or [])][:limit]}
    if suffix == ".md":
        with open(path, "r", encoding="utf-8") as handle:
            return {"text": handle.read()[:4000]}
    return {"message": "该格式请在本地打开查看"}


def stats():
    ensure_dir()
    total = 0
    size = 0
    by_format = {}
    for entry in os.scandir(EXPORT_DIR):
        if not entry.is_file():
            continue
        total += 1
        size += entry.stat().st_size
        suffix = os.path.splitext(entry.name)[1].lstrip(".") or "other"
        by_format[suffix] = by_format.get(suffix, 0) + 1
    return {
        "total": total,
        "bytes": size,
        "human": numfmt.human_bytes(size),
        "formats": by_format,
        "today": today_count(),
        "datasets": by_dataset(),
        "dir": EXPORT_DIR,
    }


def quick_export(dataset_code, metric_codes, dimension, fmt="csv", days=30, user_id=None):
    dataset = repo_dataset.get_dataset_by_code(dataset_code)
    if not dataset:
        raise ApiError("数据集不存在")
    end = timex.today()
    start = timex.add_days(end, -int(days) + 1)
    field = ""
    for item in repo_dataset.fields_of(dataset["id"]):
        if item.get("data_type") == "date":
            field = item["field"]
            break
    payload = {
        "dataset_id": dataset["id"],
        "metrics": metric_codes,
        "dimensions": [dimension] if dimension else [],
        "format": fmt,
        "time": {"field": field, "start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d"), "period": "day"} if field else None,
    }
    return build(payload, user_id=user_id)


def templates():
    return [
        {"code": "media_daily", "name": "媒体投放明细", "dataset": "ds_media", "metrics": ["media_cost", "media_click", "media_convert"], "dimension": "channel"},
        {"code": "business_ledger", "name": "商务回款台账", "dataset": "ds_business", "metrics": ["biz_order", "biz_received", "biz_rate"], "dimension": "client"},
        {"code": "promotion_funnel", "name": "推广拉新明细", "dataset": "ds_promotion", "metrics": ["promo_new", "promo_active", "promo_cost"], "dimension": "region"},
        {"code": "compute_cost", "name": "算力成本明细", "dataset": "ds_compute", "metrics": ["cmp_gpu", "cmp_energy", "cmp_cost"], "dimension": "project"},
    ]


def template_of(code):
    for item in templates():
        if item["code"] == code:
            return item
    raise ApiError("导出模板不存在", 404)


def run_template(code, payload, user_id=None):
    tpl = template_of(code)
    return quick_export(
        tpl["dataset"],
        payload.get("metrics") or tpl["metrics"],
        payload.get("dimension") or tpl["dimension"],
        payload.get("format") or "csv",
        payload.get("days") or 30,
        user_id,
    )
