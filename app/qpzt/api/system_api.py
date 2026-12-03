import os

from .. import logger, numfmt, timex
from ..service import auth as auth_service
from ..service import system as system_service
from ..store import repo_audit, repo_setting, repo_user
from .common import note


def register(router):
    @router.get("/system/overview", perm="dashboard.view")
    def overview(req):
        return system_service.overview()

    @router.get("/system/info", anonymous=True)
    def info(req):
        return repo_setting.info()

    @router.get("/system/health", perm="system.setting")
    def health(req):
        return system_service.health()

    @router.get("/system/routes", perm="system.setting")
    def routes(req):
        return {"rows": req.server_listing if hasattr(req, "server_listing") else []}

    @router.get("/system/settings", perm="system.setting")
    def settings(req):
        return repo_setting.all_settings()

    @router.put("/system/settings", perm="system.setting")
    def save_settings(req):
        payload = req.json()
        result = repo_setting.put_many(payload)
        note(req, "修改系统设置", "系统", ",".join(payload.keys()), "")
        return result

    @router.post("/system/backup", perm="system.setting")
    def backup(req):
        result = system_service.backup()
        note(req, "备份数据库", "系统", result["file"], result["text"])
        return result

    @router.get("/system/backups", perm="system.setting")
    def backups(req):
        return {"rows": system_service.backups()}

    @router.post("/system/restore", perm="system.setting")
    def restore(req):
        payload = req.json()
        result = system_service.restore(payload.get("file") or "")
        note(req, "恢复数据库", "系统", result["restored"], "")
        return result

    @router.post("/system/export", perm="system.setting")
    def export(req):
        result = system_service.export_all()
        note(req, "导出配置", "系统", result["file"], "")
        return result

    @router.post("/system/clean", perm="system.setting")
    def clean(req):
        payload = req.json()
        removed = system_service.clean_reports(int(payload.get("days") or 30))
        return {"removed": removed}

    @router.get("/system/logs", perm="system.setting")
    def logs(req):
        return {"rows": logger.tail(req.arg_int("limit", 120))}

    @router.get("/users", perm="user.manage")
    def users(req):
        return {
            "rows": repo_user.list_users(keyword=req.arg("keyword"), role_code=req.arg("role")),
            "roles": repo_user.roles(),
        }

    @router.post("/users", perm="user.manage")
    def create_user(req):
        row = repo_user.create_user(req.json())
        note(req, "新增账号", "系统", row["name"], row["account"])
        return row

    @router.put("/users/{id}", perm="user.manage")
    def update_user(req):
        row = repo_user.update_user(req.param("id"), req.json())
        if not row:
            raise ValueError("账号不存在")
        note(req, "修改账号", "系统", row["name"], row["role_code"])
        return row

    @router.post("/users/{id}/reset", perm="user.manage")
    def reset_password(req):
        payload = req.json()
        repo_user.reset_password(req.param("id"), payload.get("password") or "")
        note(req, "重置密码", "系统", req.param("id"), "")
        return {"ok": True}

    @router.get("/roles", perm="user.manage")
    def roles(req):
        return {"rows": repo_user.roles()}

    @router.get("/permissions", perm="user.manage")
    def permissions(req):
        grouped = {}
        for item in repo_user.permissions():
            grouped.setdefault(item["module"], []).append(item)
        return {"rows": repo_user.permissions(), "grouped": grouped}

    @router.get("/roles/{code}/permissions", perm="user.manage")
    def role_permissions(req):
        code = req.param("code")
        if not any(item["code"] == code for item in repo_user.roles()):
            raise ValueError("角色不存在")
        return {
            "role": code,
            "codes": repo_user.permissions_of(code),
            "all": repo_user.permissions(),
        }

    @router.put("/roles/{code}/permissions", perm="user.manage")
    def set_permissions(req):
        payload = req.json()
        codes = payload.get("codes") or []
        result = repo_user.set_role_permissions(req.param("code"), codes)
        note(req, "调整角色权限", "系统", req.param("code"), "%d 个权限点" % len(result))
        return {"codes": result}

    @router.get("/audit", perm="audit.view")
    def audit(req):
        return repo_audit.listing(
            module=req.arg("module") or None,
            keyword=req.arg("keyword") or None,
            limit=req.arg_int("limit", 100),
            offset=req.arg_int("offset", 0),
        )

    @router.get("/audit/stats", perm="audit.view")
    def audit_stats(req):
        data = repo_audit.stats()
        data["daily"] = repo_audit.daily(7)
        data["modules"] = repo_audit.modules()
        return data

    @router.get("/system/storage", perm="system.setting")
    def storage(req):
        from ..store import connection

        detail = connection.stats()
        detail["bytes_text"] = numfmt.human_bytes(detail["bytes"])
        detail["data_dir"] = os.path.dirname(detail["path"])
        detail["updated_at"] = timex.now_str()
        return detail
