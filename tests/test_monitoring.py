import pytest

from database import db
from models import devices, records, settings
from services import alert_service, diagnostics, network_monitor as nm, reports, system_monitor

WIN_OK = """Pinging 8.8.8.8 with 32 bytes of data:
Reply from 8.8.8.8: bytes=32 time=12ms TTL=117
Reply from 8.8.8.8: bytes=32 time<1ms TTL=117
Request timed out.
Reply from 8.8.8.8: bytes=32 time=14ms TTL=117"""
LINUX_OK = "64 bytes from 1.1.1.1: icmp_seq=1 ttl=57 time=10.5 ms\n64 bytes from 1.1.1.1: icmp_seq=2 ttl=57 time=11.5 ms"


def test_parse_ping_windows_partial_loss():
    r = nm.parse_ping(WIN_OK, 4, 100)
    assert r["reachable"] and r["received"] == 3 and r["packet_loss"] == 25.0 and r["avg_ms"] == 8.8


def test_parse_ping_linux_and_total_loss():
    assert nm.parse_ping(LINUX_OK, 2, 50)["avg_ms"] == 11.0
    r = nm.parse_ping("Destination host unreachable.", 4, 10)
    assert not r["reachable"] and r["packet_loss"] == 100.0 and r["avg_ms"] is None


@pytest.mark.parametrize("bad", ["", "-c 5 x", "a;b", "host name", "a..b", "$(id)", "1.2.3.999;ls"])
def test_host_validation_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        nm.validate_host(bad)


def test_host_validation_accepts_good_input():
    assert nm.validate_host("example.com") == "example.com"
    assert nm.validate_host("192.168.1.1") == "192.168.1.1"


def test_port_validation():
    for p in (0, 70000, "abc"):
        with pytest.raises(ValueError):
            diagnostics.check_port("127.0.0.1", p)


def test_device_crud_and_unique_ip(app):
    did = devices.create({"name": "Router", "ip_address": "192.168.1.1", "device_type": "Router"})
    assert devices.get(did)["status"] == "unknown"
    with pytest.raises(ValueError):
        devices.create({"name": "Dup", "ip_address": "192.168.1.1"})
    with pytest.raises(ValueError):
        devices.create({"name": "Bad", "ip_address": "999.1.1.1"})
    with pytest.raises(ValueError):
        devices.create({"name": "Bad", "ip_address": "10.0.0.1", "device_type": "Toaster"})
    devices.update(did, {"name": "Core Router", "ip_address": "192.168.1.1", "device_type": "Router"})
    assert devices.get(did)["name"] == "Core Router"
    devices.delete(did)
    assert devices.list_all() == []


def test_sql_injection_is_inert(app):
    did = devices.create({"name": "x'); DROP TABLE devices;--", "ip_address": "10.0.0.5"})
    assert devices.get(did)["name"].startswith("x')")
    assert db.query_one("SELECT COUNT(*) c FROM devices")["c"] == 1


def test_record_check_history_and_availability(app):
    did = devices.create({"name": "PC", "ip_address": "10.0.0.2"})
    assert devices.record_check(did, True, 5.0, 0.0) == "unknown"
    assert devices.record_check(did, False, None, 100.0) == "online"
    d = devices.get(did)
    assert d["status"] == "offline" and d["last_success"]
    assert len(devices.history(did)) == 2
    assert devices.availability(24)[0]["up"] == 1


def test_alert_dedup_and_auto_resolve(app):
    did = devices.create({"name": "SRV", "ip_address": "10.0.0.3"})
    dev = devices.get(did)
    for _ in range(5):
        alert_service.evaluate_device(dev, False, 100.0, "offline")
    assert len(alert_service.list_alerts()) == 1
    alert_service.evaluate_device(dev, True, 0.0, "offline")
    alerts = alert_service.list_alerts()
    assert {a["status"] for a in alerts if a["severity"] == "Critical"} == {"resolved"}
    assert any(a["severity"] == "Information" for a in alerts)


def test_threshold_alerts(app):
    cfg = settings.get_all()
    s = {"cpu_percent": 97.0, "ram_percent": 10.0, "disk_percent": 91.0, "internet_ok": False}
    alert_service.evaluate_system(s, cfg)
    alert_service.evaluate_system(s, cfg)
    titles = sorted(a["title"] for a in alert_service.list_alerts("open"))
    assert titles == ["CPU usage above threshold", "Disk usage above threshold", "Network connectivity failure"]
    assert next(a for a in alert_service.list_alerts() if a["category"] == "System" and "CPU" in a["title"])["severity"] == "Critical"
    s.update(cpu_percent=5.0, disk_percent=10.0, internet_ok=True)
    alert_service.evaluate_system(s, cfg)
    assert alert_service.list_alerts("open") == []


def test_acknowledge_and_resolve(app):
    alert_service.raise_alert("k", "Warning", "System", "t")
    aid = alert_service.list_alerts()[0]["id"]
    alert_service.acknowledge(aid)
    assert alert_service.list_alerts()[0]["status"] == "acknowledged"
    assert not alert_service.raise_alert("k", "Warning", "System", "t")  # still open -> deduped
    alert_service.resolve(aid)
    assert alert_service.raise_alert("k", "Warning", "System", "t")      # new after resolved
    with pytest.raises(LookupError):
        alert_service.resolve(9999)


def test_maintenance_validation_and_due_alert(app):
    did = devices.create({"name": "PRN", "ip_address": "10.0.0.9", "device_type": "Printer"})
    with pytest.raises(ValueError):
        records.add_maintenance({"device_id": did, "maintenance_date": "31-01-2024", "technician": "A", "issue": "x"})
    with pytest.raises(ValueError):
        records.add_maintenance({"device_id": did, "maintenance_date": "2024-02-01", "technician": "A", "issue": "x",
                                 "next_maintenance_date": "2024-01-01"})
    records.add_maintenance({"device_id": did, "maintenance_date": "2024-01-01", "technician": "Sam", "issue": "Toner",
                             "next_maintenance_date": "2024-02-01"})
    alert_service.evaluate_maintenance(settings.get_all())
    a = alert_service.list_alerts("open")
    assert len(a) == 1 and "overdue" in a[0]["title"]
    alert_service.evaluate_maintenance(settings.get_all())
    assert len(alert_service.list_alerts("open")) == 1
    assert len(records.list_maintenance(did)) == 1


def test_settings_validation(app):
    assert settings.update({"cpu_threshold": "80"})["cpu_threshold"] == 80
    for bad in ({"cpu_threshold": 0}, {"system_interval": 1}, {"nope": 1}, {"ram_threshold": "x"}):
        with pytest.raises(ValueError):
            settings.update(bad)


def test_system_sample_and_metrics_storage(app):
    s = system_monitor.collect_sample(include_internet=False)
    assert 0 <= s["ram_percent"] <= 100 and s["ram_total"] > 0
    records.insert_metric(s)
    assert len(records.metric_history(5)) == 1
    assert system_monitor.static_info()["hostname"]
    assert isinstance(system_monitor.interfaces(), list)


def test_csv_formula_injection_guard():
    assert reports.to_csv(["a"], [["=cmd()"], ["ok"]]).splitlines()[1] == "'=cmd()"
