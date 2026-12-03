import hashlib
import os
import secrets

from .. import timex
from ..errors import ApiError
from . import connection

ITERATIONS = 120000


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(8)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), ITERATIONS)
    return digest.hex(), salt


def verify_password(password, salt, expected):
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), ITERATIONS)
    return secrets.compare_digest(digest.hex(), expected)


def list_users(keyword=None, role_code=None):
    sql = "SELECT u.*, r.name AS role_name FROM sys_user u LEFT JOIN sys_role r ON r.code = u.role_code WHERE 1=1"
    params = []
    if keyword:
        sql += " AND (u.account LIKE ? OR u.name LIKE ?)"
        params.extend(["%%%s%%" % keyword, "%%%s%%" % keyword])
    if role_code:
        sql += " AND u.role_code = ?"
        params.append(role_code)
    sql += " ORDER BY u.id ASC"
    rows = connection.query(sql, params)
    for row in rows:
        row.pop("pwd_hash", None)
        row.pop("salt", None)
        row["status_text"] = "启用" if row["status"] else "停用"
    return rows


def get_user(user_id):
    row = connection.one("SELECT * FROM sys_user WHERE id = ?", (user_id,))
    if row:
        row.pop("pwd_hash", None)
        row.pop("salt", None)
    return row


def get_by_account(account):
    return connection.one("SELECT * FROM sys_user WHERE account = ?", (account,))


def create_user(payload):
    account = (payload.get("account") or "").strip()
    name = (payload.get("name") or "").strip()
    password = payload.get("password") or ""
    role_code = payload.get("role_code") or "viewer"
    if not account or not name:
        raise ApiError("账号与姓名不能为空")
    if len(password) < 6:
        raise ApiError("密码至少 6 位")
    if get_by_account(account):
        raise ApiError("账号 %s 已存在" % account)
    if not connection.one("SELECT code FROM sys_role WHERE code = ?", (role_code,)):
        raise ApiError("角色不存在")
    digest, salt = hash_password(password)
    user_id = connection.insert(
        "INSERT INTO sys_user(account, name, pwd_hash, salt, role_code, dept, status, created_at) VALUES(?,?,?,?,?,?,?,?)",
        (account, name, digest, salt, role_code, payload.get("dept") or "", int(payload.get("status", 1)), timex.now_str()),
    )
    return get_user(user_id)


def update_user(user_id, payload):
    current = connection.one("SELECT * FROM sys_user WHERE id = ?", (user_id,))
    if not current:
        return None
    connection.execute(
        "UPDATE sys_user SET name=?, role_code=?, dept=?, status=? WHERE id=?",
        (
            payload.get("name", current["name"]),
            payload.get("role_code", current["role_code"]),
            payload.get("dept", current["dept"]),
            int(payload.get("status", current["status"])),
            user_id,
        ),
    )
    return get_user(user_id)


def reset_password(user_id, password):
    if len(password or "") < 6:
        raise ApiError("密码至少 6 位")
    digest, salt = hash_password(password)
    connection.execute("UPDATE sys_user SET pwd_hash=?, salt=? WHERE id=?", (digest, salt, user_id))
    return True


def change_password(user_id, old_password, new_password):
    current = connection.one("SELECT * FROM sys_user WHERE id = ?", (user_id,))
    if not current:
        raise ApiError("账号不存在")
    if not verify_password(old_password, current["salt"], current["pwd_hash"]):
        raise ApiError("原密码不正确")
    return reset_password(user_id, new_password)


def touch_login(user_id):
    connection.execute("UPDATE sys_user SET last_login_at=? WHERE id=?", (timex.now_str(), user_id))


def roles():
    rows = connection.query("SELECT * FROM sys_role ORDER BY level ASC")
    for row in rows:
        row["user_count"] = connection.scalar(
            "SELECT COUNT(1) FROM sys_user WHERE role_code = ?", (row["code"],), default=0
        )
        row["perm_count"] = connection.scalar(
            "SELECT COUNT(1) FROM sys_role_permission WHERE role_code = ?", (row["code"],), default=0
        )
    return rows


def permissions():
    return connection.query("SELECT * FROM sys_permission ORDER BY module ASC, code ASC")


def role_permissions(role_code):
    return [
        row["perm_code"]
        for row in connection.query("SELECT perm_code FROM sys_role_permission WHERE role_code = ?", (role_code,))
    ]


def permissions_of(role_code):
    if role_code == "admin":
        return [row["code"] for row in permissions()]
    return role_permissions(role_code)


def set_role_permissions(role_code, codes):
    if role_code == "admin":
        raise ApiError("管理员角色权限固定，不能修改")
    with connection.transaction() as conn:
        conn.execute("DELETE FROM sys_role_permission WHERE role_code = ?", (role_code,))
        for code in codes:
            conn.execute(
                "INSERT OR IGNORE INTO sys_role_permission(role_code, perm_code) VALUES(?,?)", (role_code, code)
            )
    return role_permissions(role_code)


def ensure_admin(default_password="admin123"):
    exists = connection.scalar("SELECT COUNT(1) FROM sys_user", default=0)
    if exists:
        return False
    digest, salt = hash_password(default_password)
    connection.insert(
        "INSERT INTO sys_user(account, name, pwd_hash, salt, role_code, dept, status, created_at) VALUES(?,?,?,?,?,?,?,?)",
        ("admin", "系统管理员", digest, salt, "admin", "信息技术部", 1, timex.now_str()),
    )
    return True


def token_secret():
    from .. import config

    if os.path.exists(config.SECRET_PATH):
        with open(config.SECRET_PATH, "r", encoding="utf-8") as handle:
            secret = handle.read().strip()
        if secret:
            return secret
    secret = secrets.token_hex(32)
    os.makedirs(os.path.dirname(config.SECRET_PATH), exist_ok=True)
    with open(config.SECRET_PATH, "w", encoding="utf-8") as handle:
        handle.write(secret)
    return secret
