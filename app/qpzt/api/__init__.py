from ..router import Router
from . import analysis_api, alert_api, auth_api, dashboard_api, data_api, metric_api, query_api, report_api, system_api
from .common import note, public_user

MODULES = (
    auth_api,
    data_api,
    metric_api,
    dashboard_api,
    query_api,
    alert_api,
    report_api,
    system_api,
    analysis_api,
)


def build():
    root = Router()
    api = root.group("/api")
    for module in MODULES:
        module.register(api)
    return root


__all__ = ["build", "note", "public_user"]
