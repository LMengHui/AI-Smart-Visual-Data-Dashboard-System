from .errors import NotFound, Denied


class Route:
    def __init__(self, method, pattern, handler, perm=None, anonymous=False):
        self.method = method.upper()
        self.pattern = pattern
        self.handler = handler
        self.perm = perm
        self.anonymous = anonymous
        self.segments = [part for part in pattern.strip("/").split("/") if part]

    def match(self, segments):
        if len(segments) != len(self.segments):
            return None
        params = {}
        for expected, actual in zip(self.segments, segments):
            if expected.startswith("{") and expected.endswith("}"):
                name = expected[1:-1]
                if not actual:
                    return None
                params[name] = actual
            elif expected != actual:
                return None
        return params


class Router:
    def __init__(self):
        self.routes = []
        self.prefix = ""

    def group(self, prefix):
        child = Router()
        child.prefix = self.prefix + prefix.rstrip("/")
        child.routes = self.routes
        return child

    def add(self, method, pattern, handler, perm=None, anonymous=False):
        full = self.prefix + pattern
        if not full.startswith("/"):
            full = "/" + full
        self.routes.append(Route(method, full, handler, perm, anonymous))
        return handler

    def get(self, pattern, perm=None, anonymous=False):
        def decorator(func):
            self.add("GET", pattern, func, perm, anonymous)
            return func

        return decorator

    def post(self, pattern, perm=None, anonymous=False):
        def decorator(func):
            self.add("POST", pattern, func, perm, anonymous)
            return func

        return decorator

    def put(self, pattern, perm=None, anonymous=False):
        def decorator(func):
            self.add("PUT", pattern, func, perm, anonymous)
            return func

        return decorator

    def delete(self, pattern, perm=None, anonymous=False):
        def decorator(func):
            self.add("DELETE", pattern, func, perm, anonymous)
            return func

        return decorator

    def include(self, other):
        self.routes.extend(other.routes)

    def resolve(self, method, path):
        segments = [part for part in path.strip("/").split("/") if part]
        allowed = set()
        for route in self.routes:
            params = route.match(segments)
            if params is None:
                continue
            if route.method != method.upper():
                allowed.add(route.method)
                continue
            return route, params
        if allowed:
            raise NotFound("该地址不支持 %s 请求" % method.upper())
        raise NotFound("接口不存在")

    def listing(self):
        return [{"method": r.method, "path": r.pattern, "perm": r.perm or "-"} for r in self.routes]


def require_perm(ctx, perm):
    if not perm:
        return
    if ctx.user is None:
        raise Denied("请先登录")
    if ctx.user.get("role_code") == "admin":
        return
    if perm not in ctx.perms:
        raise Denied("缺少权限点 %s" % perm)
