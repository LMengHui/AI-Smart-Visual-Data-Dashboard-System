from . import connection

DDL = [
    """
    CREATE TABLE IF NOT EXISTS sys_user (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        pwd_hash TEXT NOT NULL,
        salt TEXT NOT NULL,
        role_code TEXT NOT NULL,
        dept TEXT DEFAULT '',
        status INTEGER DEFAULT 1,
        created_at TEXT NOT NULL,
        last_login_at TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sys_role (
        code TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        level INTEGER DEFAULT 9,
        description TEXT DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sys_permission (
        code TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        module TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sys_role_permission (
        role_code TEXT NOT NULL,
        perm_code TEXT NOT NULL,
        PRIMARY KEY (role_code, perm_code)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS datasource (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        kind TEXT DEFAULT 'upload',
        origin TEXT DEFAULT '',
        file_name TEXT DEFAULT '',
        row_count INTEGER DEFAULT 0,
        status INTEGER DEFAULT 1,
        remark TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dataset (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        group_code TEXT DEFAULT 'media',
        datasource_id INTEGER,
        table_name TEXT NOT NULL,
        refresh_mode TEXT DEFAULT 'replace',
        row_count INTEGER DEFAULT 0,
        status INTEGER DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dataset_field (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        dataset_id INTEGER NOT NULL,
        field TEXT NOT NULL,
        label TEXT DEFAULT '',
        data_type TEXT DEFAULT 'text',
        is_dim INTEGER DEFAULT 0,
        is_metric INTEGER DEFAULT 0,
        ordinal INTEGER DEFAULT 0,
        sample TEXT DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dimension (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        dataset_id INTEGER NOT NULL,
        field TEXT NOT NULL,
        level_index INTEGER DEFAULT 1,
        parent_code TEXT DEFAULT '',
        description TEXT DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS metric (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        metric_type TEXT DEFAULT 'atomic',
        dataset_id INTEGER NOT NULL,
        field TEXT DEFAULT '',
        agg TEXT DEFAULT 'sum',
        formula TEXT DEFAULT '',
        unit TEXT DEFAULT '',
        decimals INTEGER DEFAULT 2,
        caliber TEXT DEFAULT '',
        status INTEGER DEFAULT 1,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dashboard (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        group_code TEXT DEFAULT 'media',
        status TEXT DEFAULT 'draft',
        owner_id INTEGER,
        description TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        published_at TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dashboard_page (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        dashboard_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        sort_no INTEGER DEFAULT 1,
        dsl_json TEXT NOT NULL,
        canvas_w INTEGER DEFAULT 1920,
        canvas_h INTEGER DEFAULT 1080,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dashboard_version (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        dashboard_id INTEGER NOT NULL,
        version_no INTEGER NOT NULL,
        dsl_json TEXT NOT NULL,
        note TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dashboard_share (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        dashboard_id INTEGER NOT NULL,
        token TEXT NOT NULL UNIQUE,
        readonly INTEGER DEFAULT 1,
        expire_at TEXT,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS alert_rule (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        metric_id INTEGER NOT NULL,
        metric_code TEXT DEFAULT '',
        scope_json TEXT DEFAULT '{}',
        condition_type TEXT DEFAULT 'threshold',
        operator TEXT DEFAULT '>',
        threshold REAL DEFAULT 0,
        level TEXT DEFAULT 'warn',
        silence_min INTEGER DEFAULT 60,
        window_n INTEGER DEFAULT 3,
        receivers TEXT DEFAULT '',
        status INTEGER DEFAULT 1,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS alert_record (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        rule_id INTEGER NOT NULL,
        rule_name TEXT DEFAULT '',
        metric_name TEXT DEFAULT '',
        trigger_value REAL DEFAULT 0,
        threshold REAL DEFAULT 0,
        level TEXT DEFAULT 'warn',
        fired_at TEXT NOT NULL,
        handle_status TEXT DEFAULT 'open',
        handle_by TEXT DEFAULT '',
        handle_at TEXT,
        detail_json TEXT DEFAULT '{}'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS report_task (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        dashboard_id INTEGER NOT NULL,
        page_id INTEGER,
        period TEXT DEFAULT 'day',
        run_time TEXT DEFAULT '09:00',
        weekday INTEGER DEFAULT 1,
        monthday INTEGER DEFAULT 1,
        receivers TEXT DEFAULT '',
        formats TEXT DEFAULT 'png,csv',
        status INTEGER DEFAULT 1,
        next_run_at TEXT,
        last_run_at TEXT,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS report_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id INTEGER NOT NULL,
        task_name TEXT DEFAULT '',
        status TEXT DEFAULT 'success',
        started_at TEXT NOT NULL,
        finished_at TEXT,
        cost_ms INTEGER DEFAULT 0,
        file_path TEXT DEFAULT '',
        message TEXT DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS op_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        account TEXT DEFAULT '',
        action TEXT NOT NULL,
        module TEXT DEFAULT '',
        target TEXT DEFAULT '',
        detail TEXT DEFAULT '',
        ip TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS query_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        dataset_id INTEGER,
        dsl_json TEXT DEFAULT '',
        cost_ms INTEGER DEFAULT 0,
        row_count INTEGER DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sys_setting (
        key TEXT PRIMARY KEY,
        value TEXT DEFAULT '',
        updated_at TEXT NOT NULL
    )
    """,
]

INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_field_dataset ON dataset_field(dataset_id, ordinal)",
    "CREATE INDEX IF NOT EXISTS idx_metric_dataset ON metric(dataset_id)",
    "CREATE INDEX IF NOT EXISTS idx_page_dashboard ON dashboard_page(dashboard_id, sort_no)",
    "CREATE INDEX IF NOT EXISTS idx_version_dashboard ON dashboard_version(dashboard_id, version_no)",
    "CREATE INDEX IF NOT EXISTS idx_alert_rule_metric ON alert_rule(metric_id)",
    "CREATE INDEX IF NOT EXISTS idx_alert_record_time ON alert_record(fired_at)",
    "CREATE INDEX IF NOT EXISTS idx_alert_record_status ON alert_record(handle_status)",
    "CREATE INDEX IF NOT EXISTS idx_report_log_task ON report_log(task_id)",
    "CREATE INDEX IF NOT EXISTS idx_op_log_time ON op_log(created_at)",
    "CREATE INDEX IF NOT EXISTS idx_query_log_time ON query_log(created_at)",
]

PERMISSIONS = [
    ("dataset.view", "查看数据集", "数据"),
    ("dataset.manage", "维护数据集", "数据"),
    ("metric.view", "查看指标", "指标"),
    ("metric.manage", "维护指标口径", "指标"),
    ("dashboard.view", "查看看板", "看板"),
    ("dashboard.edit", "编辑看板", "看板"),
    ("dashboard.publish", "发布看板", "看板"),
    ("alert.view", "查看告警", "告警"),
    ("alert.manage", "维护告警规则", "告警"),
    ("report.view", "查看报表任务", "报表"),
    ("report.manage", "维护报表任务", "报表"),
    ("query.run", "执行查询", "查询"),
    ("audit.view", "查看审计日志", "系统"),
    ("user.manage", "账号与角色管理", "系统"),
    ("system.setting", "系统设置与备份", "系统"),
]

ROLES = [
    ("admin", "系统管理员", 1, "全部模块与设置权限"),
    ("designer", "看板设计者", 2, "负责看板搭建、发布与告警配置"),
    ("analyst", "数据分析员", 3, "负责数据接入、指标维护与看板搭建"),
    ("viewer", "看板浏览者", 4, "仅查看看板、报表与告警"),
]

ROLE_PERMISSIONS = {
    "admin": [code for code, _, _ in PERMISSIONS],
    "designer": [
        "dataset.view",
        "metric.view",
        "metric.manage",
        "dashboard.view",
        "dashboard.edit",
        "dashboard.publish",
        "alert.view",
        "alert.manage",
        "report.view",
        "report.manage",
        "query.run",
    ],
    "analyst": [
        "dataset.view",
        "dataset.manage",
        "metric.view",
        "metric.manage",
        "dashboard.view",
        "dashboard.edit",
        "alert.view",
        "alert.manage",
        "report.view",
        "query.run",
    ],
    "viewer": [
        "dataset.view",
        "metric.view",
        "dashboard.view",
        "alert.view",
        "report.view",
        "query.run",
    ],
}


def create_all():
    conn = connection.get()
    for statement in DDL:
        conn.execute(statement)
    for statement in INDEXES:
        conn.execute(statement)
    conn.commit()


def seed_access():
    conn = connection.get()
    for code, name, module in PERMISSIONS:
        conn.execute(
            "INSERT INTO sys_permission(code, name, module) VALUES(?,?,?) ON CONFLICT(code) DO UPDATE SET name=excluded.name, module=excluded.module",
            (code, name, module),
        )
    for code, name, level, description in ROLES:
        conn.execute(
            "INSERT INTO sys_role(code, name, level, description) VALUES(?,?,?,?) ON CONFLICT(code) DO UPDATE SET name=excluded.name, level=excluded.level, description=excluded.description",
            (code, name, level, description),
        )
    for role, codes in ROLE_PERMISSIONS.items():
        for code in codes:
            conn.execute(
                "INSERT OR IGNORE INTO sys_role_permission(role_code, perm_code) VALUES(?,?)",
                (role, code),
            )
    conn.commit()


def insert_default_value(key, value, now):
    conn = connection.get()
    conn.execute(
        "INSERT OR IGNORE INTO sys_setting(key, value, updated_at) VALUES(?,?,?)",
        (key, value, now),
    )
    conn.commit()
