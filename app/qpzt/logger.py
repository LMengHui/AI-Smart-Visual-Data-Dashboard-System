import os
import sys
import time
import threading

from . import config

_lock = threading.Lock()
_LEVELS = {"DEBUG": 10, "INFO": 20, "WARN": 30, "ERROR": 40}
_threshold = _LEVELS["INFO"]
_max_bytes = 4 * 1024 * 1024
_stream = None


def _resolve_path():
    config.ensure_dirs()
    return os.path.join(config.LOG_DIR, "app.log")


def _rotate(path):
    if not os.path.exists(path):
        return
    try:
        if os.path.getsize(path) < _max_bytes:
            return
    except OSError:
        return
    stamp = time.strftime("%Y%m%d%H%M%S")
    target = path.replace(".log", "-%s.log" % stamp)
    try:
        os.replace(path, target)
    except OSError:
        pass


def configure(level="INFO"):
    global _threshold, _stream
    _threshold = _LEVELS.get(str(level).upper(), 20)
    path = _resolve_path()
    with _lock:
        if _stream is not None:
            try:
                _stream.close()
            except Exception:
                pass
        _rotate(path)
        _stream = open(path, "a", encoding="utf-8")


def _write(level, message):
    if _LEVELS.get(level, 20) < _threshold:
        return
    line = "%s [%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), level, message)
    with _lock:
        if _stream is None:
            configure()
        try:
            _stream.write(line)
            _stream.flush()
        except Exception:
            sys.stderr.write(line)
    if _LEVELS.get(level, 20) >= 40:
        sys.stderr.write(line)


def debug(message):
    _write("DEBUG", message)


def info(message):
    _write("INFO", message)


def warn(message):
    _write("WARN", message)


def error(message):
    _write("ERROR", message)


def exception(exc, prefix=""):
    head = prefix or exc.__class__.__name__
    detail = "%s: %s" % (head, exc)
    _write("ERROR", detail)


def tail(limit=200):
    path = _resolve_path()
    if not os.path.exists(path):
        return []
    size = os.path.getsize(path)
    offset = max(0, size - limit * 220)
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        handle.seek(offset)
        lines = handle.readlines()
    return [line.rstrip("\n") for line in lines[-limit:]]
