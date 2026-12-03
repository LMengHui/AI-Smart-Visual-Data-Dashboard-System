import base64
import hashlib
import hmac
import json
import threading
import time

from .. import config
from ..errors import ApiError, Unauthorized
from ..store import repo_audit, repo_user

_revoked = set()
_lock = threading.Lock()
_secret = None


def secret():
    global _secret
    if _secret is None:
        _secret = repo_user.token_secret()
    return _secret


def _b64(raw):
    return base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")


def _unb64(text):
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def issue(user):
    payload = {
        "uid": user["id"],
        "acc": user["account"],
        "role": user["role_code"],
        "exp": int(time.time()) + config.SESSION_TTL,
    }
    body = _b64(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    signature = hmac.new(secret().encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()[:32]
    return "%s.%s" % (body, signature)


def decode(token):
    if not token or "." not in token:
        raise Unauthorized()
    body, signature = token.rsplit(".", 1)
    expected = hmac.new(secret().encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(signature, expected):
        raise Unauthorized()
    try:
        payload = json.loads(_unb64(body).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise Unauthorized()
    if int(payload.get("exp") or 0) < int(time.time()):
        raise Unauthorized("登录已过期，请重新登录")
    with _lock:
        if token in _revoked:
            raise Unauthorized()
    return payload


def login(account, password, ip=""):
    user = repo_user.get_by_account((account or "").strip())
    if not user:
        raise ApiError("账号或密码不正确")
    if not user["status"]:
        raise ApiError("账号已停用，请联系管理员")
    if not repo_user.verify_password(password or "", user["salt"], user["pwd_hash"]):
        raise ApiError("账号或密码不正确")
    repo_user.touch_login(user["id"])
    safe_user = repo_user.get_user(user["id"])
    perms = repo_user.permissions_of(user["role_code"])
    repo_audit.write("登录系统", "系统", user["name"], "登录成功", user=safe_user, ip=ip)
    return {"token": issue(user), "user": safe_user, "perms": perms}


def logout(token, user=None, ip=""):
    if token:
        with _lock:
            _revoked.add(token)
    if user:
        repo_audit.write("退出登录", "系统", user.get("name", ""), "", user=user, ip=ip)
    return True


def resolve(token):
    payload = decode(token)
    user = repo_user.get_user(payload.get("uid"))
    if not user:
        raise Unauthorized()
    if not user["status"]:
        raise Unauthorized("账号已停用")
    user["role_code"] = payload.get("role") or user.get("role_code")
    return user, repo_user.permissions_of(user["role_code"])


def profile(token):
    user, perms = resolve(token)
    return {
        "user": user,
        "perms": perms,
        "role": next((item for item in repo_user.roles() if item["code"] == user["role_code"]), None),
        "menus": menus_for(perms),
    }


def menus_for(perms):
    catalog = [
        {"code": "overview", "name": "总览", "icon": "grid", "perm": ""},
        {"code": "dashboards", "name": "看板管理", "icon": "layout", "perm": "dashboard.view"},
        {"code": "datasets", "name": "数据接入", "icon": "database", "perm": "dataset.view"},
        {"code": "metrics", "name": "指标中心", "icon": "target", "perm": "metric.view"},
        {"code": "alerts", "name": "阈值告警", "icon": "bell", "perm": "alert.view"},
        {"code": "reports", "name": "定时报表", "icon": "clock", "perm": "report.view"},
        {"code": "system", "name": "系统设置", "icon": "settings", "perm": "system.setting"},
        {"code": "users", "name": "账号权限", "icon": "users", "perm": "user.manage"},
        {"code": "audit", "name": "操作日志", "icon": "list", "perm": "audit.view"},
    ]
    return [item for item in catalog if not item["perm"] or item["perm"] in perms or "admin" in perms]


def require(user, perm):
    if not user:
        raise Unauthorized()
    if user.get("role_code") == "admin":
        return True
    if perm not in repo_user.permissions_of(user["role_code"]):
        raise ApiError("缺少权限：%s" % perm, 403)
    return True
