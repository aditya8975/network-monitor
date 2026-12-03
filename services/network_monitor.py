"""Ping-based device monitoring. Uses subprocess argument lists only (no shell)."""
import logging
import os
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from models import devices, settings
from services import alert_service

log = logging.getLogger(__name__)
_TTL = re.compile(r"ttl[=:]", re.I)
_TIME = re.compile(r"time\s*([=<])\s*([\d.]+)\s*ms", re.I)
HOST_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9\-\.]*[A-Za-z0-9])?$")


def validate_host(value):
    """Accept an IP address or a conservative hostname; reject anything else (incl. leading '-')."""
    value = str(value or "").strip()
    if not value:
        raise ValueError("Host is required")
    try:
        return devices.validate_ip(value)
    except ValueError:
        pass
    if not HOST_RE.match(value) or ".." in value:
        raise ValueError("Enter a valid IP address or hostname")
    return value


def run_command(args, timeout):
    """Run a command without a shell. Returns (returncode, output)."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        p = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=timeout,
                           shell=False, creationflags=flags)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except FileNotFoundError:
        raise RuntimeError(f"Command not available on this system: {args[0]}")
    except subprocess.TimeoutExpired:
        raise RuntimeError("The command timed out")


def parse_ping(output, sent, elapsed_ms):
    received = len(_TTL.findall(output))
    received = min(received, sent)
    times = []
    for op, val in _TIME.findall(output):
        times.append(float(val) if op == "=" else max(0.5, float(val) - 0.5))
    avg = round(sum(times) / len(times), 1) if times else None
    if received and avg is None:  # localized output: fall back to wall-clock estimate
        avg = round(elapsed_ms / max(sent, 1), 1)
    return {"reachable": received > 0, "sent": sent, "received": received,
            "packet_loss": round((sent - received) / sent * 100, 1),
            "avg_ms": avg if received else None}


def ping(host, count=4, timeout_ms=1000):
    host = validate_host(host)
    count = max(1, min(int(count), 10))
    timeout_ms = max(200, min(int(timeout_ms), 5000))
    if os.name == "nt":
        args = ["ping", "-n", str(count), "-w", str(timeout_ms), host]
    else:
        args = ["ping", "-c", str(count), "-W", str(max(1, round(timeout_ms / 1000))), host]
    if not shutil.which(args[0]):
        raise RuntimeError("The 'ping' command is not available on this system")
    start = time.perf_counter()
    _, out = run_command(args, timeout=count * (timeout_ms / 1000 + 1) + 5)
    result = parse_ping(out, count, (time.perf_counter() - start) * 1000)
    result.update(host=host, output=out.strip())
    return result


def check_device(device_id):
    """Ping one device, persist the result and update alerts."""
    dev = devices.get(device_id)
    if not dev:
        raise LookupError("Device not found")
    cfg = settings.get_all()
    try:
        r = ping(dev["ip_address"], count=4, timeout_ms=cfg["ping_timeout_ms"])
    except RuntimeError as exc:
        log.error("Ping failed for %s: %s", dev["ip_address"], exc)
        r = {"reachable": False, "avg_ms": None, "packet_loss": 100.0}
    prev = devices.record_check(device_id, r["reachable"], r["avg_ms"], r["packet_loss"])
    alert_service.evaluate_device(dev, r["reachable"], r["packet_loss"], prev)
    return devices.get(device_id)


def check_all_devices():
    ids = [d["id"] for d in devices.list_all()]
    if not ids:
        return []
    results = []
    with ThreadPoolExecutor(max_workers=min(8, len(ids))) as pool:
        for fut in [pool.submit(check_device, i) for i in ids]:
            try:
                results.append(fut.result())
            except Exception:
                log.exception("Device check failed")
    return results
