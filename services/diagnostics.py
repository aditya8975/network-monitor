"""Network diagnostics toolkit. Fixed command lists only; every input is validated."""
import os
import shutil
import socket
import time

from services import network_monitor as nm
from services import system_monitor


def ping_host(host, count=4):
    return nm.ping(host, count=count)


def dns_lookup(host):
    host = nm.validate_host(host)
    result = {"host": host, "addresses": [], "reverse": None, "nslookup": None}
    try:
        infos = socket.getaddrinfo(host, None)
        result["addresses"] = sorted({i[4][0] for i in infos})
    except socket.gaierror as exc:
        result["error"] = f"Could not resolve {host}: {exc.strerror or exc}"
    try:
        socket.inet_pton(socket.AF_INET6 if ":" in host else socket.AF_INET, host)
        try:
            result["reverse"] = socket.gethostbyaddr(host)[0]
        except (socket.herror, socket.gaierror, OSError):
            result["reverse"] = None
    except OSError:
        pass
    if shutil.which("nslookup"):
        try:
            _, out = nm.run_command(["nslookup", host], timeout=10)
            result["nslookup"] = out.strip()
        except RuntimeError as exc:
            result["nslookup"] = str(exc)
    return result


def check_port(host, port):
    host = nm.validate_host(host)
    try:
        port = int(port)
    except (TypeError, ValueError):
        raise ValueError("Port must be a number")
    if not 1 <= port <= 65535:
        raise ValueError("Port must be between 1 and 65535")
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=3):
            return {"host": host, "port": port, "open": True,
                    "latency_ms": round((time.perf_counter() - start) * 1000, 1), "message": "Connection succeeded"}
    except socket.timeout:
        msg = "Connection timed out (port filtered or host down)"
    except ConnectionRefusedError:
        msg = "Connection refused (host reachable, port closed)"
    except OSError as exc:
        msg = f"Connection failed: {exc.strerror or exc}"
    return {"host": host, "port": port, "open": False, "latency_ms": None, "message": msg}


def ip_config():
    """Structured interface data plus raw ipconfig /all (Windows) or ip addr (Linux)."""
    raw = None
    cmd = ["ipconfig", "/all"] if os.name == "nt" else (["ip", "addr"] if shutil.which("ip") else ["ifconfig"])
    try:
        _, raw = nm.run_command(cmd, timeout=10)
        raw = raw.strip()
    except RuntimeError as exc:
        raw = str(exc)
    return {"hostname": socket.gethostname(), "interfaces": system_monitor.interfaces(), "raw": raw}
