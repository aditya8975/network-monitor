"""Maintenance records and system metrics."""
from datetime import date

from database import db


def _date(value, field, required=True):
    value = (value or "").strip() if isinstance(value, str) else value
    if not value:
        if required:
            raise ValueError(f"{field} is required")
        return None
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise ValueError(f"{field} must be a date in YYYY-MM-DD format")


def add_maintenance(data):
    from models import devices
    if not isinstance(data, dict):
        raise ValueError("Invalid request body")
    try:
        device_id = int(data.get("device_id"))
    except (TypeError, ValueError):
        raise ValueError("Select a device")
    if not devices.get(device_id):
        raise ValueError("Selected device does not exist")
    tech = str(data.get("technician", "")).strip()
    issue = str(data.get("issue", "")).strip()
    resolution = str(data.get("resolution", "") or "").strip()
    if not tech or len(tech) > 100:
        raise ValueError("Technician name is required (max 100 characters)")
    if not issue or len(issue) > 1000 or len(resolution) > 1000:
        raise ValueError("Issue description is required (max 1000 characters)")
    mdate = _date(data.get("maintenance_date"), "Maintenance date")
    nxt = _date(data.get("next_maintenance_date"), "Next maintenance date", required=False)
    if nxt and nxt < mdate:
        raise ValueError("Next maintenance date cannot be before the maintenance date")
    return db.execute("INSERT INTO maintenance_records(device_id,maintenance_date,technician,issue,resolution,"
                      "next_maintenance_date,created_at) VALUES(?,?,?,?,?,?,?)",
                      (device_id, mdate, tech, issue, resolution, nxt, db.now()))


def list_maintenance(device_id=None):
    sql = ("SELECT m.*, d.name AS device_name, d.ip_address FROM maintenance_records m "
           "JOIN devices d ON d.id=m.device_id")
    args = ()
    if device_id:
        sql += " WHERE m.device_id=?"
        args = (int(device_id),)
    return db.query_all(sql + " ORDER BY m.maintenance_date DESC, m.id DESC", args)


def delete_maintenance(rec_id):
    if not db.query_one("SELECT id FROM maintenance_records WHERE id=?", (rec_id,)):
        raise LookupError("Record not found")
    db.execute("DELETE FROM maintenance_records WHERE id=?", (rec_id,))


def due_maintenance(within_days):
    """Latest next_maintenance_date per device that is overdue or due within N days."""
    return db.query_all(
        "SELECT d.id AS device_id, d.name, MAX(m.next_maintenance_date) AS due FROM maintenance_records m "
        "JOIN devices d ON d.id=m.device_id WHERE m.next_maintenance_date IS NOT NULL "
        "GROUP BY d.id HAVING due <= date('now', ?)", (f"+{int(within_days)} days",))


def insert_metric(s):
    db.execute("INSERT INTO system_metrics(ts,cpu_percent,ram_percent,ram_used,ram_total,disk_percent,disk_used,"
               "disk_total,net_sent,net_recv,internet_ok,internet_latency_ms) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
               (s["ts"], s["cpu_percent"], s["ram_percent"], s["ram_used"], s["ram_total"], s["disk_percent"],
                s["disk_used"], s["disk_total"], s["net_sent"], s["net_recv"],
                None if s["internet_ok"] is None else int(s["internet_ok"]), s["internet_latency_ms"]))


def metric_history(minutes, max_points=240):
    rows = db.query_all("SELECT ts,cpu_percent,ram_percent,disk_percent,internet_ok,internet_latency_ms "
                        "FROM system_metrics WHERE ts >= datetime('now', ?) ORDER BY ts",
                        (f"-{int(minutes)} minutes",))
    step = max(1, len(rows) // max_points)
    return rows[::step]


def purge_old(days):
    db.execute("DELETE FROM system_metrics WHERE ts < datetime('now', ?)", (f"-{int(days)} days",))
    db.execute("DELETE FROM monitoring_history WHERE checked_at < datetime('now', ?)", (f"-{int(days)} days",))
