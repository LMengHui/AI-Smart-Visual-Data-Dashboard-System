import json
import os

from .. import config, timex
from . import repo_dashboard


def root():
    path = os.path.join(config.DATA_DIR, "snapshot")
    os.makedirs(path, exist_ok=True)
    return path


def folder_of(dashboard_id):
    path = os.path.join(root(), "db-%d" % int(dashboard_id))
    os.makedirs(path, exist_ok=True)
    return path


def _stamp():
    return timex.now().strftime("%Y%m%d-%H%M%S")


def save(dashboard_id, page_id=None, note=""):
    dashboard = repo_dashboard.get_dashboard(dashboard_id, with_pages=True)
    if not dashboard:
        raise ValueError("看板不存在")
    pages = dashboard.get("pages") or []
    if page_id:
        pages = [item for item in pages if int(item.get("id") or 0) == int(page_id)]
    payload = {
        "dashboard": {"id": dashboard["id"], "name": dashboard["name"], "code": dashboard["code"]},
        "page_id": page_id,
        "pages": pages,
        "note": note or "手动快照",
        "created_at": timex.now_str(),
    }
    stamp = _stamp()
    name = "page-%s-%s.json" % (page_id or "all", stamp)
    path = os.path.join(folder_of(dashboard_id), name)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    return {
        "file": name,
        "dashboard_id": int(dashboard_id),
        "page_id": page_id,
        "pages": len(pages),
        "widgets": sum(len((item.get("dsl") or {}).get("widgets") or []) for item in pages),
        "bytes": os.path.getsize(path),
        "created_at": payload["created_at"],
    }


def listing(dashboard_id, limit=20):
    folder = folder_of(dashboard_id)
    names = sorted([item for item in os.listdir(folder) if item.endswith(".json")], reverse=True)
    rows = []
    for name in names[:limit]:
        path = os.path.join(folder, name)
        rows.append(
            {
                "file": name,
                "bytes": os.path.getsize(path),
                "created_at": timex.stamp(timex.datetime.fromtimestamp(os.path.getmtime(path))),
            }
        )
    return rows


def load(dashboard_id, file_name):
    path = os.path.join(folder_of(dashboard_id), os.path.basename(file_name))
    if not os.path.isfile(path):
        raise ValueError("快照文件不存在")
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _widget_map(payload):
    result = {}
    for page in payload.get("pages") or []:
        dsl = page.get("dsl") or {}
        for widget in dsl.get("widgets") or []:
            key = "%s#%s" % (page.get("id"), widget.get("id"))
            result[key] = widget
    return result


def diff(dashboard_id, first_file, second_file):
    left = _widget_map(load(dashboard_id, first_file))
    right = _widget_map(load(dashboard_id, second_file))
    added = [key for key in right if key not in left]
    removed = [key for key in left if key not in right]
    changed = []
    for key in left:
        if key not in right:
            continue
        before = left[key]
        after = right[key]
        changes = []
        if (before.get("type") or "") != (after.get("type") or ""):
            changes.append("类型 %s → %s" % (before.get("type"), after.get("type")))
        if (before.get("title") or "") != (after.get("title") or ""):
            changes.append("标题改为 %s" % after.get("title"))
        for field in ("x", "y", "w", "h"):
            if int(before.get(field) or 0) != int(after.get(field) or 0):
                changes.append("%s %s → %s" % (field, before.get(field), after.get(field)))
        if (before.get("query") or {}) != (after.get("query") or {}):
            changes.append("查询口径有调整")
        if changes:
            changed.append({"widget": key, "changes": changes})
    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "left": first_file,
        "right": second_file,
        "same": len([key for key in left if key in right]) - len(changed),
    }


def restore(dashboard_id, file_name, page_id=None):
    payload = load(dashboard_id, file_name)
    pages = payload.get("pages") or []
    if page_id:
        pages = [item for item in pages if int(item.get("id") or 0) == int(page_id)]
    restored = 0
    for page in pages:
        dsl = page.get("dsl") or {}
        if not page.get("id"):
            continue
        repo_dashboard.save_page(int(dashboard_id), int(page["id"]), dsl)
        restored += 1
    return {"restored": restored, "from": file_name}


def prune(dashboard_id, keep=20):
    folder = folder_of(dashboard_id)
    names = sorted([item for item in os.listdir(folder) if item.endswith(".json")], reverse=True)
    removed = 0
    for name in names[keep:]:
        try:
            os.remove(os.path.join(folder, name))
            removed += 1
        except OSError:
            continue
    return {"removed": removed, "kept": min(len(names), keep)}


def stats():
    base = root()
    total = 0
    bytes_total = 0
    per_dashboard = []
    for name in os.listdir(base):
        path = os.path.join(base, name)
        if not os.path.isdir(path):
            continue
        files = [item for item in os.listdir(path) if item.endswith(".json")]
        size = sum(os.path.getsize(os.path.join(path, item)) for item in files)
        total += len(files)
        bytes_total += size
        per_dashboard.append({"folder": name, "files": len(files), "bytes": size})
    per_dashboard.sort(key=lambda item: item["files"], reverse=True)
    return {"total": total, "bytes": bytes_total, "dashboards": per_dashboard}
