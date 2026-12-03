from .. import config
from ..service import auth as auth_service
from ..store import repo_user
from .common import note

CHART_CATALOG = [
    {"type": "line", "name": "折线图", "desc": "看趋势", "need_dim": True},
    {"type": "area", "name": "面积图", "desc": "看趋势与体量", "need_dim": True},
    {"type": "bar", "name": "柱状图", "desc": "比大小", "need_dim": True},
    {"type": "stack_bar", "name": "堆叠柱图", "desc": "看构成", "need_dim": True},
    {"type": "pie", "name": "饼图", "desc": "看占比", "need_dim": True},
    {"type": "donut", "name": "环形图", "desc": "看占比", "need_dim": True},
    {"type": "funnel", "name": "漏斗图", "desc": "看转化", "need_dim": True},
    {"type": "radar", "name": "雷达图", "desc": "看多维对比", "need_dim": True},
    {"type": "kpi", "name": "指标卡", "desc": "看单值", "need_dim": False},
    {"type": "table", "name": "明细表", "desc": "看明细", "need_dim": True},
    {"type": "text", "name": "文本", "desc": "标题与说明", "need_dim": False},
    {"type": "divider", "name": "分割线", "desc": "版式分区", "need_dim": False},
]

AGG_CATALOG = [
    {"code": "sum", "name": "求和"},
    {"code": "avg", "name": "平均"},
    {"code": "count", "name": "计数"},
    {"code": "count_distinct", "name": "去重计数"},
    {"code": "max", "name": "最大值"},
    {"code": "min", "name": "最小值"},
]


def register(router):
    @router.post("/auth/login", anonymous=True)
    def login(req):
        payload = req.json()
        result = auth_service.login(payload.get("account"), payload.get("password"), req.remote)
        return result

    @router.post("/auth/logout")
    def logout(req):
        auth_service.logout(req.token, req.user, req.remote)
        return {"ok": True}

    @router.get("/auth/profile")
    def profile(req):
        return auth_service.profile(req.token)

    @router.post("/auth/password")
    def change_password(req):
        payload = req.json()
        repo_user.change_password(req.user["id"], payload.get("old_password") or "", payload.get("new_password") or "")
        note(req, "修改密码", "系统", req.user["account"], "")
        return {"ok": True}

    @router.get("/meta", anonymous=True)
    def meta(req):
        groups = [{"code": code, "name": name} for code, name in config.DEFAULT_GROUPS]
        return {
            "app": {
                "name": config.APP_NAME,
                "version": config.APP_VERSION,
                "code": config.APP_CODE,
            },
            "groups": groups,
            "charts": CHART_CATALOG,
            "aggs": AGG_CATALOG,
            "levels": [
                {"code": "info", "name": "提示"},
                {"code": "warn", "name": "警告"},
                {"code": "critical", "name": "严重"},
            ],
            "conditions": [
                {"code": "threshold", "name": "静态阈值"},
                {"code": "mom", "name": "环比偏离"},
                {"code": "yoy", "name": "同比偏离"},
                {"code": "volatility", "name": "波动率"},
                {"code": "streak", "name": "连续周期不达标"},
            ],
            "operators": [">", ">=", "<", "<=", "="],
            "periods": [
                {"code": "day", "name": "日"},
                {"code": "week", "name": "周"},
                {"code": "month", "name": "月"},
            ],
            "weekdays": [{"value": index + 1, "name": name} for index, name in enumerate(
                ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
            )],
            "permissions": repo_user.permissions(),
        }
