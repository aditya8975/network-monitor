"""Alert generation with de-duplication and auto-resolution."""
from database import db
from models import records

SEVERITIES = ("Critical", "Warning", "Information")


def raise_alert(key, severity, category, title, description="", device_id=None):
    """Create an alert unless an open (active/acknowledged) alert with the same key exists."""
    with db.connection() as c:
        exists = c.execute("SELECT 1 FROM alerts WHERE dedup_key=? AND status!='resolved'", (key,)).fetchone()
        if exists:
            return False
        c.execute("INSERT INTO alerts(severity,category,title,description,device_id,dedup_key,created_at) "
                  "VALUES(?,?,?,?,?,?,?)", (severity, category, title, description, device_id, key, db.now()))
    return True


def resolve_key(key):
    """Auto-resolve open alerts when the condition clears."""
    db.execute("UPDATE alerts SET status='resolved', resolved_at=? WHERE dedup_key=? AND status!='resolved'",
               (db.now(), key))


def evaluate_device(dev, reachable, loss, prev_status):
    key = f"device_down:{dev['id']}"
    if not reachable:
        raise_alert(key, "Critical", "Device", f"Device unreachable: {dev['name']}",
                    f"{dev['name']} ({dev['ip_address']}) did not respond to ping.", dev["id"])
        resolve_key(f"device_loss:{dev['id']}")
        return
    if prev_status == "offline":
        resolve_key(key)
        raise_alert(f"device_up:{dev['id']}:{db.now()}", "Information", "Device",
                    f"Device recovered: {dev['name']}", f"{dev['name']} ({dev['ip_address']}) is reachable again.",
                    dev["id"])
    else:
        resolve_key(key)
    lkey = f"device_loss:{dev['id']}"
    if loss >= 50:
        raise_alert(lkey, "Warning", "Device", f"High packet loss: {dev['name']}",
                    f"Estimated packet loss to {dev['ip_address']} is {loss:.0f}%.", dev["id"])
    else:
        resolve_key(lkey)


def _severity(value):
    return "Critical" if value >= 95 else "Warning"


def evaluate_system(sample, cfg):
    checks = [("cpu", "CPU", sample.get("cpu_percent"), cfg["cpu_threshold"]),
              ("ram", "RAM", sample.get("ram_percent"), cfg["ram_threshold"]),
              ("disk", "Disk", sample.get("disk_percent"), cfg["disk_threshold"])]
    for code, label, value, limit in checks:
        key = f"{code}_high"
        if value is None:
            continue
        if value > limit:
            raise_alert(key, _severity(value), "System", f"{label} usage above threshold",
                        f"{label} usage is {value:.1f}% (threshold {limit}%).")
        else:
            resolve_key(key)
    ok = sample.get("internet_ok")
    if ok is False:
        raise_alert("internet_down", "Critical", "Network", "Network connectivity failure",
                    "Unable to reach external hosts (1.1.1.1 / 8.8.8.8 on port 53).")
    elif ok:
        resolve_key("internet_down")


def evaluate_maintenance(cfg):
    from datetime import date
    today = date.today().isoformat()
    due = records.due_maintenance(cfg["maintenance_warning_days"])
    due_keys = set()
    for r in due:
        key = f"maint_due:{r['device_id']}:{r['due']}"
        due_keys.add(key)
        overdue = r["due"] < today
        raise_alert(key, "Warning" if overdue else "Information", "Maintenance",
                    f"Maintenance {'overdue' if overdue else 'due soon'}: {r['name']}",
                    f"Next maintenance for {r['name']} is scheduled for {r['due']}.", r["device_id"])
    for a in db.query_all("SELECT dedup_key FROM alerts WHERE category='Maintenance' AND status!='resolved'"):
        if a["dedup_key"] not in due_keys:
            resolve_key(a["dedup_key"])


def acknowledge(alert_id):
    _must_exist(alert_id)
    db.execute("UPDATE alerts SET status='acknowledged', acknowledged_at=? WHERE id=? AND status='active'",
               (db.now(), alert_id))


def resolve(alert_id):
    _must_exist(alert_id)
    db.execute("UPDATE alerts SET status='resolved', resolved_at=? WHERE id=? AND status!='resolved'",
               (db.now(), alert_id))


def _must_exist(alert_id):
    if not db.query_one("SELECT id FROM alerts WHERE id=?", (alert_id,)):
        raise LookupError("Alert not found")


def list_alerts(status=None, severity=None, limit=500):
    sql = ("SELECT a.*, d.name AS device_name FROM alerts a LEFT JOIN devices d ON d.id=a.device_id WHERE 1=1")
    args = []
    if status == "open":
        sql += " AND a.status!='resolved'"
    elif status in ("active", "acknowledged", "resolved"):
        sql += " AND a.status=?"
        args.append(status)
    if severity in SEVERITIES:
        sql += " AND a.severity=?"
        args.append(severity)
    return db.query_all(sql + " ORDER BY a.id DESC LIMIT ?", (*args, int(limit)))


def counts_by_day(days=7):
    return db.query_all(
        "SELECT substr(created_at,1,10) AS day, "
        "SUM(severity='Critical') AS critical, SUM(severity='Warning') AS warning, "
        "SUM(severity='Information') AS information FROM alerts "
        "WHERE created_at >= datetime('now', ?) GROUP BY day ORDER BY day", (f"-{int(days)} days",))
