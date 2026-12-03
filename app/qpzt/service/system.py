import os

from .. import cache, config, logger, numfmt, timex
from ..alert import service as alert_service
from ..query import runner
from ..report import exporter
from ..schedule import runner as scheduler_runner
from ..store import connection, repo_audit, repo_dashboard, repo_dataset, repo_metric, repo_report, repo_setting


def overview():
    datasets = repo_dataset.counts()
    dashboards = repo_dashboard.counts()
    metrics = repo_metric.summary()
    alerts = alert_service.stats()
    reports = repo_report.stats()
    storage = connection.stats()
    return {
        "datasets": datasets,
        "dashboards": dashboards,
        "metrics": metrics,
        "alerts": alerts,
        "reports": reports,
        "storage": {
            "path": storage["path"],
            "bytes": numfmt.human_bytes(storage["bytes"]),
            "tables": storage["tables"],
            "journal": storage["journal"],
        },
        "performance": runner.performance(),
        "scheduler": scheduler_runner.instance().status(),
        "recent": repo_audit.listing(limit=8)["rows"],
        "alerts_recent": alerts.get("recent") or [],
        "generated_at": timex.now_str(),
    }


def backup():
    stamp = timex.now().strftime("%Y%m%d-%H%M%S")
    target = os.path.join(config.BACKUP_DIR, "qpzt-%s.db" % stamp)
    connection.vacuum_into(target)
    size = os.path.getsize(target) if os.path.exists(target) else 0
    repo_setting.put("last_backup_at", timex.now_str())
    logger.info("数据库备份 -> %s (%s)" % (target, numfmt.human_bytes(size)))
    return {"file": os.path.basename(target), "path": target, "bytes": size, "text": numfmt.human_bytes(size)}


def backups():
    if not os.path.isdir(config.BACKUP_DIR):
        return []
    result = []
    for name in sorted(os.listdir(config.BACKUP_DIR), reverse=True):
        if not name.endswith(".db"):
            continue
        path = os.path.join(config.BACKUP_DIR, name)
        result.append(
            {
                "file": name,
                "bytes": os.path.getsize(path),
                "text": numfmt.human_bytes(os.path.getsize(path)),
                "created_at": timex.stamp(timex.datetime.fromtimestamp(os.path.getmtime(path))),
            }
        )
    return result


def restore(file_name):
    source = os.path.join(config.BACKUP_DIR, os.path.basename(file_name))
    if not os.path.isfile(source):
        raise ValueError("备份文件不存在")
    current = config.DB_PATH + ".before-restore"
    try:
        if os.path.exists(config.DB_PATH):
            os.replace(config.DB_PATH, current)
        with open(source, "rb") as handle:
            payload = handle.read()
        with open(config.DB_PATH, "wb") as handle:
            handle.write(payload)
    except OSError as exc:
        raise ValueError("恢复失败：%s" % exc)
    connection.reset()
    cache.invalidate_all()
    return {"restored": os.path.basename(source), "previous": current}


def export_all():
    payload = {
        "exported_at": timex.now_str(),
        "datasets": repo_dataset.list_datasets(),
        "metrics": repo_metric.list_metrics(),
        "dashboards": repo_dashboard.list_dashboards(),
        "alert_rules": connection.query("SELECT * FROM alert_rule"),
        "settings": repo_setting.all_settings(),
    }
    stamp = timex.now().strftime("%Y%m%d-%H%M%S")
    path = os.path.join(config.REPORT_DIR, "export-%s.json" % stamp)
    import json

    exporter.ensure_dir(path)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    return {"file": os.path.basename(path), "path": path}


def clean_reports(days=30):
    return exporter.cleanup(days)


def health():
    checks = []
    try:
        connection.scalar("SELECT 1", default=0)
        checks.append({"name": "数据库连接", "ok": True, "detail": "正常"})
    except Exception as exc:
        checks.append({"name": "数据库连接", "ok": False, "detail": str(exc)})
    checks.append(
        {
            "name": "静态资源目录",
            "ok": os.path.isdir(config.WEB_DIR),
            "detail": config.WEB_DIR,
        }
    )
    checks.append(
        {
            "name": "报表目录",
            "ok": os.path.isdir(config.REPORT_DIR),
            "detail": config.REPORT_DIR,
        }
    )
    state = scheduler_runner.instance().status()
    checks.append(
        {
            "name": "调度器",
            "ok": state["running"] or not state["queued"],
            "detail": ("运行中" if state["running"] else "手动模式") + " · 队列 %d 项" % state["queued"],
        }
    )
    checks.append({"name": "缓存", "ok": True, "detail": "命中率 %.1f%%" % cache.stats()["hit_rate"]})
    return {"checks": checks, "ok": all(item["ok"] for item in checks)}
