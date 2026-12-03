"""Report builders and CSV export (with spreadsheet formula-injection protection)."""
import csv
import io
import os

from database import db
from models import devices


def _safe(v):
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@") else v


def device_availability():
    avail = {a["id"]: a for a in devices.availability(24)}
    rows = []
    for d in devices.list_all():
        a = avail.get(d["id"], {})
        pct = round(a["up"] / a["checks"] * 100, 1) if a.get("checks") else None
        rows.append([d["name"], d["ip_address"], d["device_type"], d["location"], d["status"],
                     d["response_time_ms"], d["packet_loss"], d["last_checked"], d["last_success"],
                     a.get("checks", 0), pct])
    return (["Device", "IP address", "Type", "Location", "Status", "Last response (ms)", "Last packet loss (%)",
             "Last checked (UTC)", "Last success (UTC)", "Checks (24h)", "Availability 24h (%)"], rows)


def system_health():
    r = db.query_all(
        "SELECT substr(ts,1,13)||':00' AS hour, COUNT(*) n, ROUND(AVG(cpu_percent),1) cpu_avg, "
        "ROUND(MAX(cpu_percent),1) cpu_max, ROUND(AVG(ram_percent),1) ram_avg, ROUND(MAX(ram_percent),1) ram_max, "
        "ROUND(MAX(disk_percent),1) disk, SUM(internet_ok=0) net_fail, ROUND(AVG(internet_latency_ms),1) lat "
        "FROM system_metrics GROUP BY hour ORDER BY hour DESC LIMIT 168")
    return (["Hour (UTC)", "Samples", "CPU avg (%)", "CPU max (%)", "RAM avg (%)", "RAM max (%)", "Disk (%)",
             "Internet failures", "Avg internet latency (ms)"],
            [[x["hour"], x["n"], x["cpu_avg"], x["cpu_max"], x["ram_avg"], x["ram_max"], x["disk"],
              x["net_fail"], x["lat"]] for x in r])


def alert_history():
    r = db.query_all("SELECT a.*, d.name AS device_name FROM alerts a LEFT JOIN devices d ON d.id=a.device_id "
                     "ORDER BY a.id DESC")
    return (["ID", "Severity", "Category", "Title", "Description", "Device", "Status", "Created (UTC)",
             "Acknowledged (UTC)", "Resolved (UTC)"],
            [[a["id"], a["severity"], a["category"], a["title"], a["description"], a["device_name"], a["status"],
              a["created_at"], a["acknowledged_at"], a["resolved_at"]] for a in r])


def maintenance():
    r = db.query_all("SELECT m.*, d.name AS device_name, d.ip_address FROM maintenance_records m "
                     "JOIN devices d ON d.id=m.device_id ORDER BY m.maintenance_date DESC")
    return (["Device", "IP address", "Maintenance date", "Technician", "Issue", "Resolution", "Next maintenance"],
            [[m["device_name"], m["ip_address"], m["maintenance_date"], m["technician"], m["issue"],
              m["resolution"], m["next_maintenance_date"]] for m in r])


REPORTS = {"device-availability": device_availability, "system-health": system_health,
           "alert-history": alert_history, "maintenance": maintenance}


def to_csv(headers, rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    for row in rows:
        w.writerow([_safe(c) for c in row])
    return buf.getvalue()


def save_copy(name, text, reports_dir):
    """Keep a copy of every export in the reports/ folder."""
    try:
        os.makedirs(reports_dir, exist_ok=True)
        stamp = db.now().replace(" ", "_").replace(":", "")
        with open(os.path.join(reports_dir, f"{name}_{stamp}.csv"), "w", encoding="utf-8-sig", newline="") as f:
            f.write(text)
    except OSError:
        pass
