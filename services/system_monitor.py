"""Local system monitoring using psutil (all calls are non-blocking or short)."""
import logging
import os
import platform
import socket
import threading
import time

import psutil

from database import db

log = logging.getLogger(__name__)
_lock = threading.Lock()
_latest = None
_internet = {"ok": None, "latency_ms": None, "checked": 0.0}
INTERNET_TARGETS = [("1.1.1.1", 53), ("8.8.8.8", 53)]


def _disk_path():
    return (os.environ.get("SystemDrive", "C:") + "\\") if os.name == "nt" else "/"


def uptime_seconds():
    return max(0, int(time.time() - psutil.boot_time()))


def check_internet(timeout=2.0):
    """TCP connect to well-known public DNS servers; returns (ok, latency_ms)."""
    for host, port in INTERNET_TARGETS:
        start = time.perf_counter()
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True, round((time.perf_counter() - start) * 1000, 1)
        except OSError:
            continue
    return False, None


def refresh_internet(max_age=30):
    if time.time() - _internet["checked"] >= max_age:
        ok, ms = check_internet()
        _internet.update(ok=ok, latency_ms=ms, checked=time.time())
    return _internet["ok"], _internet["latency_ms"]


def collect_sample(include_internet=True):
    """Collect one metrics sample. cpu_percent(None) is non-blocking (delta since last call)."""
    mem = psutil.virtual_memory()
    try:
        disk = psutil.disk_usage(_disk_path())
        disk_vals = (disk.percent, disk.used, disk.total)
    except OSError as exc:
        log.warning("Disk usage unavailable: %s", exc)
        disk_vals = (None, None, None)
    try:
        io = psutil.net_io_counters()
        sent, recv = io.bytes_sent, io.bytes_recv
    except Exception:
        sent = recv = None
    ok, ms = refresh_internet() if include_internet else (None, None)
    sample = {
        "ts": db.now(), "cpu_percent": psutil.cpu_percent(interval=None),
        "ram_percent": mem.percent, "ram_used": mem.used, "ram_total": mem.total,
        "ram_available": mem.available,
        "disk_percent": disk_vals[0], "disk_used": disk_vals[1], "disk_total": disk_vals[2],
        "net_sent": sent, "net_recv": recv, "internet_ok": ok, "internet_latency_ms": ms,
        "uptime_seconds": uptime_seconds(),
    }
    global _latest
    with _lock:
        _latest = sample
    return sample


def latest_sample():
    with _lock:
        if _latest:
            return dict(_latest)
    return collect_sample()


def static_info():
    info = {
        "hostname": socket.gethostname(), "os": platform.system() + " " + platform.release(),
        "os_version": platform.version(), "architecture": platform.machine(),
        "processor": platform.processor() or "Unknown",
        "cpu_physical_cores": psutil.cpu_count(logical=False), "cpu_logical_cores": psutil.cpu_count(),
        "boot_time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(psutil.boot_time())),
        "disk_path": _disk_path(), "disks": [],
    }
    try:
        freq = psutil.cpu_freq()
        info["cpu_freq_mhz"] = round(freq.current) if freq else None
    except Exception:
        info["cpu_freq_mhz"] = None
    for part in psutil.disk_partitions(all=False):
        try:
            u = psutil.disk_usage(part.mountpoint)
            info["disks"].append({"mount": part.mountpoint, "fstype": part.fstype, "total": u.total,
                                  "used": u.used, "percent": u.percent})
        except (PermissionError, OSError):
            continue  # e.g. empty CD drive or access denied
    return info


def interfaces():
    out = []
    try:
        addrs, stats = psutil.net_if_addrs(), psutil.net_if_stats()
        io = psutil.net_io_counters(pernic=True)
    except Exception as exc:
        log.warning("Interface info unavailable: %s", exc)
        return out
    for name, items in addrs.items():
        ipv4 = [a.address for a in items if a.family == socket.AF_INET]
        ipv6 = [a.address.split("%")[0] for a in items if a.family == socket.AF_INET6]
        mac = next((a.address for a in items if a.family == psutil.AF_LINK), "")
        st = stats.get(name)
        c = io.get(name)
        out.append({"name": name, "is_up": bool(st and st.isup), "speed_mbps": st.speed if st else 0,
                    "mtu": st.mtu if st else None, "ipv4": ipv4, "ipv6": ipv6, "mac": mac,
                    "bytes_sent": c.bytes_sent if c else 0, "bytes_recv": c.bytes_recv if c else 0})
    return sorted(out, key=lambda i: (not i["is_up"], i["name"]))
