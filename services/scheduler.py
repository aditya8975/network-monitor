"""Background monitoring thread (keeps Flask request handlers free of slow work)."""
import logging
import threading
import time

import psutil

from models import records, settings
from services import alert_service, network_monitor, system_monitor

log = logging.getLogger(__name__)


class Monitor:
    def __init__(self):
        self._stop = threading.Event()
        self._thread = None
        self._last = {}

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="monitor", daemon=True)
        self._thread.start()
        log.info("Background monitor started")

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=10)
        log.info("Background monitor stopped")

    def _due(self, name, interval):
        now = time.monotonic()
        if now - self._last.get(name, -1e9) >= interval:
            self._last[name] = now
            return True
        return False

    def _safe(self, label, fn, *args):
        try:
            fn(*args)
        except Exception:
            log.exception("Monitor task failed: %s", label)

    def _run(self):
        psutil.cpu_percent(interval=None)  # prime the counter
        while not self._stop.is_set():
            try:
                cfg = settings.get_all()
            except Exception:
                log.exception("Could not load settings")
                cfg = None
            if cfg:
                if self._due("system", cfg["system_interval"]):
                    self._safe("system", self._system_tick, cfg)
                if self._due("devices", cfg["device_interval"]):
                    self._safe("devices", network_monitor.check_all_devices)
                    self._safe("maintenance", alert_service.evaluate_maintenance, cfg)
                if self._due("purge", 3600):
                    self._safe("purge", records.purge_old, cfg["retention_days"])
            self._stop.wait(1)

    @staticmethod
    def _system_tick(cfg):
        s = system_monitor.collect_sample()
        records.insert_metric(s)
        alert_service.evaluate_system(s, cfg)
