import json
import os
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config, logger
from .errors import ApiError, NotFound, Unauthorized, wrap_unexpected
from .router import require_perm


class Request:
    def __init__(self, method, path, query, headers, body, remote):
        self.method = method
        self.path = path
        self.query = query
        self.headers = headers
        self.body = body
        self.remote = remote
        self.params = {}
        self.fields = {}
        self.files = {}
        self.token = ""
        self.user = None
        self.perms = []
        self.started = time.time()

    def header(self, name, default=""):
        return self.headers.get(name.lower(), default)

    def param(self, name, default=None):
        return self.params.get(name, default)

    def arg(self, name, default=None):
        values = self.query.get(name)
        if not values:
            return default
        return values[0]

    def arg_int(self, name, default=0):
        raw = self.arg(name)
        try:
            return int(raw)
        except (TypeError, ValueError):
            return default

    def json(self):
        if not self.body:
            return {}
        try:
            payload = json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError("请求体不是合法 JSON")
        if not isinstance(payload, dict):
            raise ApiError("请求体必须是 JSON 对象")
        return payload

    def field(self, name, default=""):
        if name in self.fields:
            return self.fields[name]
        return default


class Response:
    def __init__(self, data=None, msg="ok", code=0, status=200):
        self.data = data
        self.msg = msg
        self.code = code
        self.status = status

    def body(self):
        return json.dumps({"code": self.code, "msg": self.msg, "data": self.data}, ensure_ascii=False)


def parse_multipart(body, boundary):
    fields = {}
    files = {}
    marker = b"--" + boundary.encode("utf-8")
    chunks = body.split(marker)
    for chunk in chunks[1:]:
        if chunk.startswith(b"--"):
            break
        if chunk.startswith(b"\r\n"):
            chunk = chunk[2:]
        head, sep, payload = chunk.partition(b"\r\n\r\n")
        if not sep:
            continue
        if payload.endswith(b"\r\n"):
            payload = payload[:-2]
        name = ""
        filename = ""
        content_type = "application/octet-stream"
        for line in head.decode("utf-8", "replace").split("\r\n"):
            lower = line.lower()
            if lower.startswith("content-disposition"):
                for piece in line.split(";"):
                    piece = piece.strip()
                    if piece.startswith("name="):
                        name = piece[5:].strip('"')
                    elif piece.startswith("filename="):
                        filename = piece[9:].strip('"')
            elif lower.startswith("content-type"):
                content_type = line.split(":", 1)[1].strip()
        if not name:
            continue
        if filename:
            files[name] = {"filename": os.path.basename(filename), "content": payload, "type": content_type}
        else:
            fields[name] = payload.decode("utf-8", "replace")
    return fields, files


class Application:
    def __init__(self, router, authenticate, on_start=None):
        self.router = router
        self.authenticate = authenticate
        self.on_start = on_start
        self.started_at = time.strftime("%Y-%m-%d %H:%M:%S")
        self.counter = 0
        self.lock = threading.Lock()

    def bump(self):
        with self.lock:
            self.counter += 1
        return self.counter

    def dispatch(self, req):
        route, params = self.router.resolve(req.method, req.path)
        req.params = params
        token = req.header("x-token")
        if not token:
            auth = req.header("authorization")
            if auth.lower().startswith("bearer "):
                token = auth[7:].strip()
        req.token = token
        if token:
            user, perms = self.authenticate(token)
            req.user = user
            req.perms = perms
        if not route.anonymous and req.user is None:
            raise Unauthorized()
        require_perm(req, route.perm)
        result = route.handler(req)
        if isinstance(result, Response):
            return result
        return Response(result)


class Handler(BaseHTTPRequestHandler):
    server_version = "qpzt/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        logger.debug("%s %s" % (self.address_string(), fmt % args))

    def _read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return b""
        remaining = length
        buffer = []
        while remaining > 0:
            block = self.rfile.read(min(65536, remaining))
            if not block:
                break
            buffer.append(block)
            remaining -= len(block)
        return b"".join(buffer)

    def _build_request(self):
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        headers = {key.lower(): value for key, value in self.headers.items()}
        body = self._read_body()
        req = Request(self.command, path, query, headers, body, self.client_address[0])
        content_type = headers.get("content-type", "")
        if body and content_type.startswith("multipart/form-data"):
            boundary = ""
            for piece in content_type.split(";"):
                piece = piece.strip()
                if piece.startswith("boundary="):
                    boundary = piece[9:].strip('"')
            if boundary:
                req.fields, req.files = parse_multipart(body, boundary)
        return req

    def _send(self, status, payload, content_type, extra=None, cache=False):
        raw = payload.encode("utf-8") if isinstance(payload, str) else payload
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if cache:
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "no-store")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)

    def _send_json(self, response):
        body = response.body().encode("utf-8")
        self.send_response(response.status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _static(self, path):
        relative = path.lstrip("/") or "index.html"
        if relative.endswith("/"):
            relative += "index.html"
        if relative in ("favicon.ico", "apple-touch-icon.png"):
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            return
        candidate = os.path.normpath(os.path.join(config.WEB_DIR, relative))
        if not candidate.startswith(os.path.normpath(config.WEB_DIR)):
            raise NotFound("资源不存在")
        if not os.path.isfile(candidate):
            if "." in os.path.basename(relative):
                raise NotFound("资源不存在")
            candidate = os.path.join(config.WEB_DIR, "index.html")
            if not os.path.isfile(candidate):
                raise NotFound("页面不存在")
        suffix = os.path.splitext(candidate)[1].lower()
        content_type = config.STATIC_TYPES.get(suffix, "application/octet-stream")
        with open(candidate, "rb") as handle:
            payload = handle.read()
        stamp = time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(os.path.getmtime(candidate)))
        self._send(200, payload, content_type, extra={"Last-Modified": stamp}, cache=suffix not in (".html", ".js", ".css"))

    def _handle(self):
        app = self.server.app
        try:
            req = self._build_request()
        except ApiError:
            raise
        if req.path.startswith("/api/"):
            try:
                response = app.dispatch(req)
            except ApiError as exc:
                response = Response(None, exc.message, exc.code, exc.code)
                if exc.detail:
                    response.data = exc.detail
            except Exception as exc:
                logger.exception(exc, "dispatch %s %s" % (req.method, req.path))
                wrapped = wrap_unexpected(exc)
                response = Response(None, wrapped.message, 500, 500)
            self._send_json(response)
            logger.info("%s %s -> %s" % (req.method, req.path, response.status))
        else:
            self._static(req.path)

    def do_GET(self):
        try:
            self._handle()
        except NotFound as exc:
            self._send_json(Response(None, exc.message, 404, 404))
        except Exception as exc:
            logger.exception(exc, "GET")
            self._send(500, "服务异常", "text/plain; charset=utf-8")

    do_POST = do_GET
    do_PUT = do_GET
    do_DELETE = do_GET
    do_HEAD = do_GET


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, app):
        super().__init__(address, Handler)
        self.app = app
        self.boot_at = time.time()


def create(router, authenticate, port=None):
    app = Application(router, authenticate)
    desired = port or config.DEFAULT_PORT
    last_error = None
    for candidate in range(desired, desired + 20):
        try:
            httpd = Server((config.HOST, candidate), app)
            logger.info("服务已绑定 %s:%s" % (config.HOST, candidate))
            return httpd
        except OSError as exc:
            last_error = exc
            continue
    raise RuntimeError("无法绑定端口: %s" % last_error)
