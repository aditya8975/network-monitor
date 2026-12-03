"""HTML page routes."""
from flask import Blueprint, render_template

from models.devices import DEVICE_TYPES

bp = Blueprint("pages", __name__)

PAGES = {
    "dashboard": ("/", "Dashboard", "bi-speedometer2"),
    "system": ("/system", "System Health", "bi-cpu"),
    "devices": ("/devices", "Network Devices", "bi-hdd-network"),
    "diagnostics": ("/diagnostics", "Network Diagnostics", "bi-activity"),
    "alerts": ("/alerts", "Alerts", "bi-bell"),
    "maintenance": ("/maintenance", "Maintenance", "bi-tools"),
    "reports": ("/reports", "Reports", "bi-file-earmark-bar-graph"),
    "settings": ("/settings", "Settings", "bi-gear"),
}


def _make(name):
    def view():
        return render_template(f"{name}.html", page=name, title=PAGES[name][1], device_types=DEVICE_TYPES)
    view.__name__ = f"page_{name}"
    return view


for _name, (_url, _t, _i) in PAGES.items():
    bp.add_url_rule(_url, view_func=_make(_name))


@bp.app_context_processor
def inject_nav():
    return {"nav": [(k, v[0], v[1], v[2]) for k, v in PAGES.items()]}
