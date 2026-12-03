import threading
import time

from .. import logger, timex
from ..alert import service as alert_service
from ..report import builder
from ..store import connection, repo_report
from . import cron, heap


class Scheduler:
    def __init__(self, interval=20):
        self.interval = interval
        self.queue = heap.MinHeap()
        self.thread = None
        self.stopping = threading.Event()
        self.last_alert_scan = 0.0
        self.last_report_scan = 0.0
        self.executed = 0
        self.failures = 0

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stopping.clear()
        self.reload()
        self.thread = threading.Thread(target=self._loop, name="qpzt-scheduler", daemon=True)
        self.thread.start()
        logger.info("调度器已启动，队列 %d 项" % len(self.queue))

    def stop(self):
        self.stopping.set()
        if self.thread:
            self.thread.join(timeout=3)

    def reload(self):
        tasks = repo_report.list_tasks()
        pairs = []
        for item in tasks:
            if not item.get("status"):
                continue
            if not item.get("next_run_at"):
                moment = cron.next_run(item)
                repo_report.set_next_run(item["id"], moment.strftime("%Y-%m-%d %H:%M:%S"))
                item["next_run_at"] = moment.strftime("%Y-%m-%d %H:%M:%S")
            pairs.append((item["next_run_at"], item))
        self.queue.rebuild(pairs)

    def _loop(self):
        while not self.stopping.is_set():
            try:
                self.tick()
            except Exception as exc:
                logger.exception(exc, "scheduler tick")
            self.stopping.wait(self.interval)

    def tick(self):
        now = timex.now()
        text = now.strftime("%Y-%m-%d %H:%M:%S")
        due = self.queue.drain_until(text)
        for task in due:
            self.execute(task)
        if time.time() - self.last_alert_scan > 300:
            self.last_alert_scan = time.time()
            try:
                outcome = alert_service.scan()
                if outcome.get("fired"):
                    logger.info("告警扫描命中 %d 条" % len(outcome["fired"]))
            except Exception as exc:
                logger.exception(exc, "alert scan")
        return {"due": len(due), "queued": len(self.queue)}

    def execute(self, task):
        started = time.time()
        try:
            builder.build(task["id"], operator="调度器")
            self.executed += 1
        except Exception as exc:
            self.failures += 1
            logger.exception(exc, "task %s" % task.get("id"))
            repo_report.log_run(
                task["id"],
                task.get("name") or "",
                "failed",
                timex.now_str(),
                timex.now_str(),
                int((time.time() - started) * 1000),
                "",
                str(exc),
            )
        fresh = repo_report.get_task(task["id"])
        if fresh:
            moment = cron.next_run(fresh)
            stamp = moment.strftime("%Y-%m-%d %H:%M:%S")
            repo_report.set_next_run(fresh["id"], stamp, timex.now_str())
            if fresh.get("status"):
                self.queue.push(stamp, {**fresh, "next_run_at": stamp})

    def status(self):
        return {
            "running": bool(self.thread and self.thread.is_alive()),
            "queued": len(self.queue),
            "executed": self.executed,
            "failures": self.failures,
            "interval": self.interval,
            "upcoming": cron.upcoming(self.queue.listing(), 5),
        }

    def run_now(self, task_id):
        task = repo_report.get_task(task_id)
        if not task:
            raise ValueError("任务不存在")
        self.execute(task)
        return repo_report.get_task(task_id)


_scheduler = Scheduler()


def instance():
    return _scheduler


def start():
    _scheduler.start()


def stop():
    _scheduler.stop()


def reload():
    _scheduler.reload()


def task_count_hint():
    return connection.scalar("SELECT COUNT(1) FROM report_task WHERE status=1", default=0)
