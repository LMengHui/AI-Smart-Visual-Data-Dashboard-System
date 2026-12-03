from ..store import repo_audit


def note(req, action, module, target="", detail=""):
    try:
        repo_audit.write(action, module, target, detail, user=req.user, ip=req.remote)
    except Exception:
        return None
    return True


def public_user(user):
    if not user:
        return None
    data = dict(user)
    data.pop("pwd_hash", None)
    data.pop("salt", None)
    return data
