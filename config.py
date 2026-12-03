"""Application configuration. Override with environment variables (NM_*)."""
import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("NM_SECRET_KEY", "change-me-in-production")
    DATABASE = os.environ.get("NM_DATABASE", os.path.join(BASE_DIR, "database", "monitor.db"))
    HOST = os.environ.get("NM_HOST", "127.0.0.1")  # localhost only by default
    PORT = int(os.environ.get("NM_PORT", "5000"))
    DEBUG = os.environ.get("NM_DEBUG", "0") == "1"
    REPORTS_DIR = os.environ.get("NM_REPORTS_DIR", os.path.join(BASE_DIR, "reports"))
    LOG_DIR = os.environ.get("NM_LOG_DIR", os.path.join(BASE_DIR, "logs"))
    START_MONITOR = os.environ.get("NM_START_MONITOR", "1") == "1"


# Defaults for runtime settings (editable on the Settings page, stored in SQLite).
# key: (default, min, max)
SETTING_SPEC = {
    "system_interval": (5, 2, 300),          # seconds between system samples
    "device_interval": (60, 10, 3600),       # seconds between device ping sweeps
    "cpu_threshold": (90, 1, 100),
    "ram_threshold": (90, 1, 100),
    "disk_threshold": (90, 1, 100),
    "ping_timeout_ms": (1000, 200, 5000),
    "maintenance_warning_days": (7, 0, 90),  # alert this many days before due date
    "retention_days": (30, 1, 365),          # purge history older than this
}
