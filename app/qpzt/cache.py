import hashlib
import json
import threading
import time


class CacheEntry:
    __slots__ = ("value", "expire_at", "hits")

    def __init__(self, value, ttl):
        self.value = value
        self.expire_at = time.time() + ttl
        self.hits = 0

    def alive(self):
        return time.time() < self.expire_at


class LRU:
    def __init__(self, capacity=256):
        self.capacity = capacity
        self.data = {}
        self.order = []
        self.lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def key(self, parts):
        text = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
        return hashlib.sha1(text.encode("utf-8")).hexdigest()

    def get(self, key):
        with self.lock:
            entry = self.data.get(key)
            if entry is None:
                self.misses += 1
                return None
            if not entry.alive():
                self.data.pop(key, None)
                if key in self.order:
                    self.order.remove(key)
                self.misses += 1
                return None
            entry.hits += 1
            self.hits += 1
            if key in self.order:
                self.order.remove(key)
            self.order.append(key)
            return entry.value

    def put(self, key, value, ttl=60):
        if ttl <= 0:
            return
        with self.lock:
            self.data[key] = CacheEntry(value, ttl)
            if key in self.order:
                self.order.remove(key)
            self.order.append(key)
            while len(self.order) > self.capacity:
                oldest = self.order.pop(0)
                self.data.pop(oldest, None)

    def invalidate(self, prefix=None):
        with self.lock:
            if prefix is None:
                self.data.clear()
                self.order = []
                return
            for key in list(self.data.keys()):
                if key.startswith(prefix):
                    self.data.pop(key, None)
                    if key in self.order:
                        self.order.remove(key)

    def stats(self):
        with self.lock:
            total = self.hits + self.misses
            return {
                "size": len(self.data),
                "capacity": self.capacity,
                "hits": self.hits,
                "misses": self.misses,
                "hit_rate": round(self.hits * 100.0 / total, 1) if total else 0.0,
            }


_store = LRU(256)


def key_of(parts):
    return _store.key(parts)


def get(key):
    return _store.get(key)


def put(key, value, ttl=60):
    _store.put(key, value, ttl)


def invalidate_all():
    _store.invalidate(None)


def stats():
    return _store.stats()
