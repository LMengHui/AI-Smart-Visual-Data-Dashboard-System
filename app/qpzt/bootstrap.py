import time

from . import config, logger, timex
from .store import connection, repo_setting, repo_user, schema, seed


def boot(reset=False):
    config.ensure_dirs()
    logger.configure()
    if reset:
        import os

        for name in ("qpzt.db", "qpzt.db-wal", "qpzt.db-shm"):
            path = os.path.join(config.DATA_DIR, name)
            if os.path.exists(path):
                os.remove(path)
        connection.reset()
    schema.create_all()
    schema.seed_access()
    for key, value in repo_setting.DEFAULTS.items():
        schema.insert_default_value(key, value, timex.now_str())
    admin_created = repo_user.ensure_admin()
    started = time.time()
    outcome = seed.ensure_seed()
    elapsed = int((time.time() - started) * 1000)
    summary = {
        "admin_created": admin_created,
        "seed": outcome,
        "seed_cost_ms": elapsed,
        "db": config.DB_PATH,
    }
    logger.info("初始化完成 %s" % summary)
    return summary


def reset_demo():
    return boot(reset=True)
