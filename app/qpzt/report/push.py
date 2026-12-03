import json
import os

from .. import config, numfmt, timex
from ..store import repo_report
from . import builder, exporter

SETTING_KEY = "report_push"
MAX_ATTEMPTS = 3


def push_dir():
    path = os.path.join(config.DATA_DIR, "notify")
    os.makedirs(path, exist_ok=True)
    return path


def record_path():
    return os.path.join(push_dir(), "report-push.jsonl")


def recipients_of(task):
    raw = task.get("receivers") or ""
    pieces = []
    for chunk in str(raw).replace("；", ",").replace(";", ",").replace("、", ",").split(","):
        name = chunk.strip()
        if name and name not in pieces:
            pieces.append(name)
    return pieces


def subject_of(task, preview=None):
    period = {"daily": "日报", "weekly": "周报", "monthly": "月报", "hourly": "小时报"}.get(
        (task.get("period") or "daily").lower(), "报表"
    )
    return "%s %s" % (task.get("name") or "经营报表", period)


def summary_lines(preview):
    lines = []
    for section in preview.get("sections") or []:
        if section.get("error"):
            lines.append("- %s：取数失败（%s）" % (section.get("title"), section["error"]))
            continue
        totals = section.get("totals") or []
        if not totals:
            continue
        parts = []
        for item in totals[:3]:
            parts.append("%s %s%s" % (item.get("name"), item.get("text"), item.get("unit") or ""))
        lines.append("- %s：%s" % (section.get("title"), "，".join(parts)))
    return lines


def compose(task, preview):
    lines = [
        "## %s" % subject_of(task, preview),
        "",
        "统计时间：%s" % timex.now_str(),
        "看板：%s" % (task.get("dashboard_name") or task.get("dashboard_id") or ""),
        "",
        "### 核心指标",
    ]
    lines.extend(summary_lines(preview) or ["- 本次没有可汇总的组件"])
    lines.append("")
    lines.append("### 接收人")
    names = recipients_of(task)
    lines.append("、".join(names) if names else "未设置")
    lines.append("")
    lines.append("> 本邮件内容由系统按看板组件自动汇总，明细见随附的 HTML 与 CSV 文件。")
    markdown = "\n".join(lines)
    html = _to_html(markdown)
    return {"subject": subject_of(task, preview), "markdown": markdown, "html": html, "receivers": names}


def _to_html(markdown):
    blocks = []
    for line in markdown.split("\n"):
        if line.startswith("## "):
            blocks.append('<h2 style="font-size:17px;margin:14px 0 8px">%s</h2>' % line[3:])
        elif line.startswith("### "):
            blocks.append('<h3 style="font-size:14px;margin:12px 0 6px;color:#334155">%s</h3>' % line[4:])
        elif line.startswith("- "):
            blocks.append('<div style="font-size:13px;line-height:1.9;color:#475569">• %s</div>' % line[2:])
        elif line.startswith("> "):
            blocks.append('<div style="margin-top:10px;font-size:12px;color:#94a3b8">%s</div>' % line[2:])
        elif line.strip():
            blocks.append('<div style="font-size:13px;color:#475569">%s</div>' % line)
    return '<div style="font-family:Segoe UI,Arial;max-width:680px">%s</div>' % "".join(blocks)


def _append(entry):
    with open(record_path(), "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def deliver(task, preview=None, channel="mail"):
    preview = preview or builder.preview(task["id"])
    message = compose(task, preview)
    entry = {
        "task_id": task.get("id"),
        "task_name": task.get("name"),
        "channel": channel,
        "subject": message["subject"],
        "receivers": message["receivers"],
        "status": "queued",
        "attempts": 1,
        "sent_at": timex.now_str(),
        "size": len(message["html"]),
    }
    target_dir = os.path.join(push_dir(), "outbox")
    os.makedirs(target_dir, exist_ok=True)
    stamp = timex.now().strftime("%Y%m%d-%H%M%S")
    path = os.path.join(target_dir, "%s-%s.html" % (task.get("name") or "report", stamp))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(message["html"])
    entry["path"] = path
    entry["status"] = "delivered" if message["receivers"] else "pending"
    if not message["receivers"]:
        entry["note"] = "任务未配置接收人，已存入待发送目录"
    _append(entry)
    return entry


def history(task_id=None, limit=30):
    path = record_path()
    if not os.path.isfile(path):
        return []
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if task_id and int(item.get("task_id") or 0) != int(task_id):
                continue
            rows.append(item)
    rows.sort(key=lambda item: item.get("sent_at") or "", reverse=True)
    return rows[:limit]


def retry(task_id):
    task = repo_report.get_task(task_id)
    if not task:
        return {"ok": False, "message": "报表任务不存在"}
    rows = history(task_id, 1)
    attempts = (rows[0].get("attempts") if rows else 0) + 1
    if attempts > MAX_ATTEMPTS:
        return {"ok": False, "message": "重试次数已达上限 %d 次" % MAX_ATTEMPTS}
    result = deliver(task, None, "retry")
    result["attempts"] = attempts
    _append(result)
    return {"ok": True, "entry": result}


def stats():
    rows = history(None, 200)
    delivered = len([item for item in rows if item.get("status") == "delivered"])
    pending = len([item for item in rows if item.get("status") == "pending"])
    today = timex.today()
    recent = len([item for item in rows if str(item.get("sent_at") or "").startswith(today)])
    return {
        "total": len(rows),
        "delivered": delivered,
        "pending": pending,
        "today": recent,
        "channels": {"mail": len(rows)},
    }


def save_settings(payload):
    payload = payload or {}
    from ..store import repo_setting

    current = {}
    stored = repo_setting.get(SETTING_KEY)
    if stored:
        try:
            current = json.loads(stored)
        except ValueError:
            current = {}
    current["reply_to"] = str(payload.get("reply_to") or current.get("reply_to") or "")
    current["signature"] = str(payload.get("signature") or current.get("signature") or "")
    repo_setting.put(SETTING_KEY, json.dumps(current, ensure_ascii=False))
    return current


def outbox(limit=20):
    folder = os.path.join(push_dir(), "outbox")
    if not os.path.isdir(folder):
        return []
    names = sorted(os.listdir(folder), reverse=True)[:limit]
    result = []
    for name in names:
        path = os.path.join(folder, name)
        result.append({"file": name, "bytes": os.path.getsize(path), "text": numfmt.human_bytes(os.path.getsize(path))})
    return result


def cleanup(days=15):
    folder = os.path.join(push_dir(), "outbox")
    if not os.path.isdir(folder):
        return {"removed": 0}
    limit = timex.now().timestamp() - days * 86400
    removed = 0
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        try:
            if os.path.getmtime(path) < limit:
                os.remove(path)
                removed += 1
        except OSError:
            continue
    return {"removed": removed}
