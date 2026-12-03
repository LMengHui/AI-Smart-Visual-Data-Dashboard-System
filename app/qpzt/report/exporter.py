import csv
import os

from .. import config, numfmt


def ensure_dir(path):
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    return path


def write_csv(path, header, rows):
    ensure_dir(path)
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for row in rows:
            if isinstance(row, dict):
                writer.writerow([row.get(name, "") for name in header])
            else:
                writer.writerow(row)
    return path


def sparkline(points, width=560, height=96, color="#38bdf8"):
    if not points:
        return ""
    values = [numfmt.to_float(item.get("value")) for item in points]
    low = min(values)
    high = max(values)
    span = (high - low) or 1.0
    step = width / float(max(1, len(values) - 1))
    coords = []
    for index, value in enumerate(values):
        x = index * step
        y = height - 6 - (value - low) / span * (height - 16)
        coords.append((x, y))
    line = "M" + " L".join("%.1f,%.1f" % pair for pair in coords)
    area = line + " L%.1f,%d L0,%d Z" % (width, height, height)
    labels = []
    for index, item in enumerate(points):
        if index % max(1, len(points) // 6) == 0:
            labels.append(
                '<text x="%.1f" y="%d" fill="#7c8ea3" font-size="10" text-anchor="middle">%s</text>'
                % (coords[index][0], height + 12, _short(item.get("key")))
            )
    return (
        '<svg width="%d" height="%d" viewBox="0 0 %d %d" xmlns="http://www.w3.org/2000/svg">'
        '<path d="%s" fill="%s" fill-opacity="0.16" stroke="none"/>'
        '<path d="%s" fill="none" stroke="%s" stroke-width="1.8"/>'
        "%s</svg>"
    ) % (width, height + 16, width, height + 16, area, color, line, color, "".join(labels))


def _short(key):
    text = str(key or "")
    return text[5:] if len(text) > 7 else text


def table_html(columns, rows, max_rows=12):
    if not columns:
        return "<p class='muted'>无可用数据</p>"
    head = "".join("<th>%s</th>" % item.get("label") for item in columns)
    body = []
    for row in rows[:max_rows]:
        cells = []
        for item in columns:
            value = row.get(item.get("key"))
            if isinstance(value, float):
                value = numfmt.thousands(value, 2)
            cells.append("<td>%s</td>" % ("" if value is None else value))
        body.append("<tr>%s</tr>" % "".join(cells))
    return "<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (head, "".join(body))


def write_html(path, title, subtitle, sections, meta=None):
    ensure_dir(path)
    blocks = []
    for section in sections:
        piece = ['<section><h2>%s</h2>' % section.get("title", "")]
        if section.get("totals"):
            tiles = []
            for item in section["totals"]:
                tiles.append(
                    "<div class='kpi'><span class='kpi-name'>%s</span><b>%s</b><em>%s</em></div>"
                    % (item.get("name"), item.get("text"), item.get("unit") or "")
                )
            piece.append("<div class='kpis'>%s</div>" % "".join(tiles))
        if section.get("spark"):
            piece.append(section["spark"])
        if section.get("table"):
            piece.append(section["table"])
        piece.append("</section>")
        blocks.append("".join(piece))
    info = ""
    for key, value in (meta or {}).items():
        info += "<li><span>%s</span><b>%s</b></li>" % (key, value)
    html = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>%s</title>
<style>
body{margin:0;padding:28px;background:#0f1c2e;color:#e2e8f0;font-family:"Microsoft YaHei",Arial,sans-serif;}
h1{font-size:20px;margin:0 0 6px;}
.sub{color:#7c8ea3;font-size:13px;margin-bottom:18px;}
section{background:rgba(20,36,58,0.72);border:1px solid rgba(148,163,184,0.18);border-radius:8px;padding:16px;margin-bottom:14px;}
section h2{font-size:14px;margin:0 0 12px;color:#cbd5e1;font-weight:600;}
.kpis{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:10px;}
.kpi{background:rgba(56,189,248,0.08);border:1px solid rgba(56,189,248,0.24);border-radius:6px;padding:10px 14px;min-width:150px;}
.kpi-name{display:block;font-size:12px;color:#7c8ea3;margin-bottom:4px;}
.kpi b{font-size:19px;color:#e2e8f0;}
.kpi em{font-style:normal;font-size:11px;color:#38bdf8;margin-left:4px;}
table{width:100%%;border-collapse:collapse;font-size:12.5px;}
th,td{padding:7px 9px;text-align:left;border-bottom:1px solid rgba(148,163,184,0.12);}
th{color:#7c8ea3;font-weight:500;}
td{color:#dbe4ee;}
ul.info{list-style:none;padding:0;margin:0 0 18px;display:flex;flex-wrap:wrap;gap:18px;font-size:12.5px;}
ul.info li span{color:#7c8ea3;margin-right:6px;}
.muted{color:#7c8ea3;font-size:12.5px;}
</style></head><body>
<h1>%s</h1><div class="sub">%s</div>
<ul class="info">%s</ul>
%s
</body></html>""" % (title, title, subtitle, info, "".join(blocks))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(html)
    return path


def report_path(task_name, stamp, suffix):
    safe_name = "".join(ch for ch in task_name if ch not in '\\/:*?"<>|').strip() or "报表"
    folder = os.path.join(config.REPORT_DIR, stamp[:10])
    return os.path.join(folder, "%s-%s.%s" % (safe_name, stamp.replace(":", "").replace(" ", "-"), suffix))


def cleanup(days=30):
    import time

    removed = 0
    if not os.path.isdir(config.REPORT_DIR):
        return removed
    for folder in os.listdir(config.REPORT_DIR):
        target = os.path.join(config.REPORT_DIR, folder)
        if not os.path.isdir(target):
            continue
        if time.time() - os.path.getmtime(target) > days * 86400:
            for name in os.listdir(target):
                try:
                    os.remove(os.path.join(target, name))
                    removed += 1
                except OSError:
                    continue
            try:
                os.rmdir(target)
            except OSError:
                pass
    return removed
