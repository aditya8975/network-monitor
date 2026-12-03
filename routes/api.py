"""JSON API. Handlers are thin: validation lives in models/services."""
import logging

from flask import Blueprint, Response, current_app, jsonify, request

from database import db
from models import devices, records, settings
from services import alert_service, diagnostics, network_monitor, reports, system_monitor

bp = Blueprint("api", __name__, url_prefix="/api")
log = logging.getLogger(__name__)


@bp.errorhandler(ValueError)
def _bad(e):
    return jsonify(error=str(e)), 400


@bp.errorhandler(LookupError)
def _missing(e):
    return jsonify(error=str(e.args[0] if e.args else "Not found")), 404


@bp.errorhandler(RuntimeError)
def _runtime(e):
    return jsonify(error=str(e)), 503


@bp.errorhandler(Exception)
def _unexpected(e):
    log.exception("Unhandled API error")
    return jsonify(error="Internal server error. See logs for details."), 500


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Request body must be a JSON object")
    return data


# ---------- dashboard & system ----------
@bp.get("/dashboard")
def dashboard():
    devs = devices.list_all()
    online = [d for d in devs if d["status"] == "online"]
    cur = system_monitor.latest_sample()
    lat = [d["response_time_ms"] for d in online if d["response_time_ms"] is not None]
    if lat:
        avg, src = round(sum(lat) / len(lat), 1), "devices"
    else:
        avg, src = cur.get("internet_latency_ms"), "internet"
    return jsonify(
        devices={"total": len(devs), "online": len(online),
                 "offline": sum(d["status"] == "offline" for d in devs),
                 "unknown": sum(d["status"] == "unknown" for d in devs)},
        active_alerts=len(alert_service.list_alerts("open")), recent_alerts=alert_service.list_alerts("open", limit=5),
        system=cur, avg_latency=avg, latency_source=src,
        history=records.metric_history(30), alerts_by_day=alert_service.counts_by_day(7),
        availability=devices.availability(24))


@bp.get("/system/current")
def system_current():
    return jsonify(system_monitor.latest_sample())


@bp.get("/system/info")
def system_info():
    return jsonify(info=system_monitor.static_info(), interfaces=system_monitor.interfaces())


@bp.get("/system/history")
def system_history():
    minutes = max(1, min(request.args.get("minutes", 60, type=int), 7 * 24 * 60))
    return jsonify(records.metric_history(minutes))


# ---------- devices ----------
@bp.get("/devices")
def devices_list():
    return jsonify(devices.list_all())


@bp.post("/devices")
def devices_create():
    new_id = devices.create(body())
    return jsonify(devices.get(new_id)), 201


@bp.put("/devices/<int:device_id>")
def devices_update(device_id):
    devices.update(device_id, body())
    return jsonify(devices.get(device_id))


@bp.delete("/devices/<int:device_id>")
def devices_delete(device_id):
    devices.delete(device_id)
    return jsonify(ok=True)


@bp.post("/devices/<int:device_id>/check")
def devices_check(device_id):
    return jsonify(network_monitor.check_device(device_id))


@bp.post("/devices/check-all")
def devices_check_all():
    return jsonify(network_monitor.check_all_devices())


@bp.get("/devices/<int:device_id>/history")
def devices_history(device_id):
    if not devices.get(device_id):
        raise LookupError("Device not found")
    return jsonify(devices.history(device_id, 100))


# ---------- alerts ----------
@bp.get("/alerts")
def alerts_list():
    return jsonify(alert_service.list_alerts(request.args.get("status"), request.args.get("severity")))


@bp.post("/alerts/<int:alert_id>/acknowledge")
def alerts_ack(alert_id):
    alert_service.acknowledge(alert_id)
    return jsonify(ok=True)


@bp.post("/alerts/<int:alert_id>/resolve")
def alerts_resolve(alert_id):
    alert_service.resolve(alert_id)
    return jsonify(ok=True)


# ---------- maintenance ----------
@bp.get("/maintenance")
def maintenance_list():
    return jsonify(records.list_maintenance(request.args.get("device_id", type=int)))


@bp.post("/maintenance")
def maintenance_create():
    records.add_maintenance(body())
    alert_service.evaluate_maintenance(settings.get_all())
    return jsonify(ok=True), 201


@bp.delete("/maintenance/<int:rec_id>")
def maintenance_delete(rec_id):
    records.delete_maintenance(rec_id)
    alert_service.evaluate_maintenance(settings.get_all())
    return jsonify(ok=True)


# ---------- diagnostics ----------
@bp.post("/diagnostics/ping")
def diag_ping():
    d = body()
    return jsonify(diagnostics.ping_host(d.get("host"), d.get("count", 4)))


@bp.post("/diagnostics/dns")
def diag_dns():
    return jsonify(diagnostics.dns_lookup(body().get("host")))


@bp.post("/diagnostics/port")
def diag_port():
    d = body()
    return jsonify(diagnostics.check_port(d.get("host"), d.get("port")))


@bp.get("/diagnostics/ipconfig")
def diag_ipconfig():
    return jsonify(diagnostics.ip_config())


# ---------- reports ----------
@bp.get("/reports/<name>")
def report(name):
    if name not in reports.REPORTS:
        raise LookupError("Unknown report")
    headers, rows = reports.REPORTS[name]()
    if request.args.get("format") == "csv":
        text = reports.to_csv(headers, rows)
        reports.save_copy(name, text, current_app.config["REPORTS_DIR"])
        stamp = db.now().replace(" ", "_").replace(":", "")
        return Response("\ufeff" + text, mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename={name}_{stamp}.csv"})
    return jsonify(headers=headers, rows=rows)


# ---------- settings ----------
@bp.get("/settings")
def settings_get():
    return jsonify(settings.get_all())


@bp.put("/settings")
def settings_put():
    return jsonify(settings.update(body()))
