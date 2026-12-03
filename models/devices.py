"""Device model: validation, CRUD, status updates and availability history."""
import ipaddress
import sqlite3

from database import db

DEVICE_TYPES = ["Computer", "Server", "Router", "Switch", "Printer", "Other"]


def validate_ip(value):
    try:
        return str(ipaddress.ip_address(str(value).strip()))
    except ValueError:
        raise ValueError("Enter a valid IPv4 or IPv6 address")


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid request body")
    name = str(data.get("name", "")).strip()
    if not 1 <= len(name) <= 100:
        raise ValueError("Device name is required (max 100 characters)")
    dtype = str(data.get("device_type", "Other")).strip()
    if dtype not in DEVICE_TYPES:
        raise ValueError("Device type must be one of: " + ", ".join(DEVICE_TYPES))
    location = str(data.get("location", "") or "").strip()
    desc = str(data.get("description", "") or "").strip()
    if len(location) > 100 or len(desc) > 500:
        raise ValueError("Location (max 100) or description (max 500) is too long")
    return {"name": name, "ip_address": validate_ip(data.get("ip_address", "")),
            "device_type": dtype, "location": location, "description": desc}


def create(data):
    d = validate(data)
    try:
        return db.execute(
            "INSERT INTO devices(name,ip_address,device_type,location,description,created_at) "
            "VALUES(?,?,?,?,?,?)",
            (d["name"], d["ip_address"], d["device_type"], d["location"], d["description"], db.now()))
    except sqlite3.IntegrityError:
        raise ValueError("A device with this IP address is already registered")


def update(device_id, data):
    d = validate(data)
    if not get(device_id):
        raise LookupError("Device not found")
    try:
        db.execute("UPDATE devices SET name=?, ip_address=?, device_type=?, location=?, description=? WHERE id=?",
                   (d["name"], d["ip_address"], d["device_type"], d["location"], d["description"], device_id))
    except sqlite3.IntegrityError:
        raise ValueError("A device with this IP address is already registered")


def delete(device_id):
    if not get(device_id):
        raise LookupError("Device not found")
    db.execute("DELETE FROM devices WHERE id=?", (device_id,))


def get(device_id):
    return db.query_one("SELECT * FROM devices WHERE id=?", (device_id,))


def list_all():
    return db.query_all("SELECT * FROM devices ORDER BY name COLLATE NOCASE")


def record_check(device_id, reachable, response_ms, loss):
    """Store a check result. Returns the previous status ('online'/'offline'/'unknown')."""
    prev = get(device_id)
    if not prev:
        raise LookupError("Device not found")
    status = "online" if reachable else "offline"
    ts = db.now()
    with db.connection() as c:
        c.execute("UPDATE devices SET status=?, response_time_ms=?, packet_loss=?, last_checked=?, "
                  "last_success=CASE WHEN ?='online' THEN ? ELSE last_success END WHERE id=?",
                  (status, response_ms, loss, ts, status, ts, device_id))
        c.execute("INSERT INTO monitoring_history(device_id,checked_at,status,response_time_ms,packet_loss) "
                  "VALUES(?,?,?,?,?)", (device_id, ts, status, response_ms, loss))
    return prev["status"]


def history(device_id, limit=100):
    return db.query_all("SELECT checked_at,status,response_time_ms,packet_loss FROM monitoring_history "
                        "WHERE device_id=? ORDER BY id DESC LIMIT ?", (device_id, int(limit)))


def availability(hours=24):
    """Per-device availability % and avg latency over the last N hours."""
    return db.query_all(
        "SELECT d.id, d.name, COUNT(h.id) AS checks, "
        "SUM(CASE WHEN h.status='online' THEN 1 ELSE 0 END) AS up, "
        "ROUND(AVG(CASE WHEN h.status='online' THEN h.response_time_ms END),1) AS avg_ms "
        "FROM devices d LEFT JOIN monitoring_history h ON h.device_id=d.id "
        "AND h.checked_at >= datetime('now', ?) GROUP BY d.id ORDER BY d.name COLLATE NOCASE",
        (f"-{int(hours)} hours",))
