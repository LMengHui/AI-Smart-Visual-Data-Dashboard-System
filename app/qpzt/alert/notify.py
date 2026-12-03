import json
import os

from .. import config, logger, numfmt, timex
from ..store import repo_setting

CHANNELS = ("desktop", "file", "webhook")
SETTING_KEY = "notify_channels"
WEBHOOK_KEY = "notify_webhook"
MAX_RECENT = 200


def notify_dir():
    path = os.path.join(config.DATA_DIR, "notify")
    os.makedirs(path, exist_ok=True)
    return path


def _queue_path(day=None):
    day = day or timex.today().strftime("%Y%m%d")
    return os.path.join(notify_dir(), "notify-%s.jsonl" % day)


def active_channels():
    raw = repo_setting.get(SETTING_KEY)
    if not raw:
        return ["desktop", "file"]
    try:
        values = json.loads(raw)
    except (TypeError, ValueError):
        values = []
    result = [item for item in values if item in CHANNELS]
    return result or ["file"]


def webhook_target():
    return repo_setting.get(WEBHOOK_KEY) or ""


def level_text(level):
    return config.ALERT_LEVELS.get(level, level or "")


def recipients(text):
    if not text:
        return []
    pieces = []
    for chunk in str(text).replace("；", ",").replace(";", ",").replace("、", ",").split(","):
        name = chunk.strip()
        if name and name not in pieces:
            pieces.append(name)
    return pieces


def render_text(payload):
    lines = [
        "【%s】%s" % (level_text(payload.get("level")), payload.get("rule_name") or "指标告警"),
        "指标：%s" % (payload.get("metric_name") or ""),
        "触发值：%s　阈值：%s" % (
            numfmt.thousands(payload.get("trigger_value") or 0, 2),
            numfmt.thousands(payload.get("threshold") or 0, 2),
        ),
        "时间：%s" % (payload.get("fired_at") or timex.now_str()),
    ]
    if payload.get("condition_text"):
        lines.append("条件：%s" % payload["condition_text"])
    if payload.get("dashboard_name"):
        lines.append("相关看板：%s" % payload["dashboard_name"])
    return "\n".join(lines)


def render_html(payload):
    color = {"critical": "#e2445c", "warn": "#f5a524", "info": "#2f6fed"}.get(payload.get("level"), "#2f6fed")
    rows = [
        ("指标", payload.get("metric_name") or ""),
        ("触发值", numfmt.thousands(payload.get("trigger_value") or 0, 2)),
        ("阈值", numfmt.thousands(payload.get("threshold") or 0, 2)),
        ("触发时间", payload.get("fired_at") or ""),
        ("条件", payload.get("condition_text") or ""),
    ]
    body = "".join(
        '<tr><td style="padding:6px 12px;color:#64748b">%s</td><td style="padding:6px 12px">%s</td></tr>' % (key, value)
        for key, value in rows
    )
    return (
        '<div style="font-family:Segoe UI,Arial;border-left:4px solid %s;padding:12px 16px;background:#f8fafc">'
        '<div style="font-size:15px;font-weight:600;color:%s">%s</div>'
        '<table style="margin-top:8px;font-size:13px">%s</table></div>'
        % (color, color, payload.get("rule_name") or "指标告警", body)
    )


def _payload_of(record, rule=None, dashboard=None):
    payload = {
        "record_id": record.get("id"),
        "rule_id": record.get("rule_id"),
        "rule_name": record.get("rule_name") or (rule or {}).get("name") or "",
        "metric_name": record.get("metric_name") or "",
        "metric_code": record.get("metric_code") or "",
        "level": record.get("level") or "",
        "trigger_value": record.get("trigger_value"),
        "threshold": record.get("threshold"),
        "fired_at": record.get("fired_at") or timex.now_str(),
        "status": record.get("status") or "open",
        "dataset_name": (rule or {}).get("dataset_name") or "",
        "dashboard_name": (dashboard or {}).get("name") or "",
        "condition_text": (rule or {}).get("condition_text") or "",
    }
    payload["text"] = render_text(payload)
    payload["html"] = render_html(payload)
    return payload


def _append(channel, payload):
    entry = {
        "channel": channel,
        "record_id": payload.get("record_id"),
        "rule_name": payload.get("rule_name"),
        "level": payload.get("level"),
        "text": payload.get("text"),
        "created_at": timex.now_str(),
    }
    path = _queue_path()
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def _desktop(payload):
    logger.info("桌面提示：%s %s" % (payload.get("rule_name"), numfmt.thousands(payload.get("trigger_value") or 0, 2)))
    return _append("desktop", payload)


def _file(payload):
    target = os.path.join(notify_dir(), "alerts.log")
    with open(target, "a", encoding="utf-8") as handle:
        handle.write(payload.get("text") or "")
        handle.write("\n" + "-" * 32 + "\n")
    return _append("file", payload)


def _webhook(payload):
    target = webhook_target()
    entry = _append("webhook", payload)
    entry["target"] = target
    if not target:
        entry["state"] = "skipped"
        entry["reason"] = "未配置 Webhook 地址"
        return entry
    box = os.path.join(notify_dir(), "webhook-queue.jsonl")
    message = {
        "target": target,
        "sent_at": timex.now_str(),
        "payload": {
            "text": payload.get("text"),
            "level": payload.get("level"),
            "rule": payload.get("rule_name"),
            "value": payload.get("trigger_value"),
        },
    }
    with open(box, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(message, ensure_ascii=False) + "\n")
    entry["state"] = "queued"
    return entry


HANDLERS = {"desktop": _desktop, "file": _file, "webhook": _webhook}


def deliver(record, rule=None, dashboard=None):
    payload = _payload_of(record, rule, dashboard)
    results = []
    for channel in active_channels():
        handler = HANDLERS.get(channel)
        if not handler:
            continue
        try:
            results.append(handler(payload))
        except OSError as exc:
            logger.warn("通知写入失败 %s：%s" % (channel, exc))
            results.append({"channel": channel, "state": "failed", "reason": str(exc)})
    return {"channels": results, "text": payload["text"], "html": payload["html"]}


def notify_resolution(record, status, operator=""):
    payload = _payload_of(record)
    payload["text"] = "%s\n处置：%s　操作人：%s" % (payload["text"], status, operator or "系统")
    if "file" in active_channels():
        return _file(payload)
    return _append("file", payload)


def recent(limit=20):
    folder = notify_dir()
    files = sorted([name for name in os.listdir(folder) if name.startswith("notify-")], reverse=True)
    rows = []
    for name in files[:3]:
        path = os.path.join(folder, name)
        with open(path, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
    rows.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    return rows[: min(limit, MAX_RECENT)]


def stats():
    rows = recent(MAX_RECENT)
    channels = {}
    levels = {}
    for item in rows:
        channels[item.get("channel")] = channels.get(item.get("channel"), 0) + 1
        levels[item.get("level")] = levels.get(item.get("level"), 0) + 1
    today = timex.today().strftime("%Y-%m-%d")
    recent_count = len([item for item in rows if str(item.get("created_at") or "").startswith(today)])
    return {
        "total": len(rows),
        "today": recent_count,
        "channels": channels,
        "levels": levels,
        "active": active_channels(),
        "webhook": webhook_target(),
    }


def test_channel(channel="file"):
    payload = {
        "record_id": 0,
        "rule_id": 0,
        "rule_name": "通知通道自检",
        "metric_name": "示例指标",
        "level": "info",
        "trigger_value": 100,
        "threshold": 90,
        "fired_at": timex.now_str(),
        "condition_text": "静态阈值 > 90",
    }
    payload["text"] = render_text(payload)
    payload["html"] = render_html(payload)
    handler = HANDLERS.get(channel)
    if not handler:
        return {"ok": False, "message": "不支持的通道：%s" % channel}
    entry = handler(payload)
    return {"ok": True, "entry": entry}


def save_channels(channels, webhook=""):
    values = [item for item in channels or [] if item in CHANNELS]
    repo_setting.put(SETTING_KEY, json.dumps(values, ensure_ascii=False))
    repo_setting.put(WEBHOOK_KEY, str(webhook or "").strip())
    return {"channels": values, "webhook": str(webhook or "").strip()}
