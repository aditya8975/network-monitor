from services import network_monitor as nm


def test_pages_render(client):
    for url in ["/", "/system", "/devices", "/diagnostics", "/alerts", "/maintenance", "/reports", "/settings"]:
        r = client.get(url)
        assert r.status_code == 200 and b"Network Monitor" in r.data, url


def test_device_api_flow_with_mocked_ping(client, monkeypatch):
    monkeypatch.setattr(nm, "ping", lambda host, count=4, timeout_ms=1000: {
        "reachable": False, "avg_ms": None, "packet_loss": 100.0})
    r = client.post("/api/devices", json={"name": "Switch", "ip_address": "192.168.1.2", "device_type": "Switch"})
    assert r.status_code == 201
    did = r.get_json()["id"]
    assert client.post("/api/devices", json={"name": "S2", "ip_address": "192.168.1.2"}).status_code == 400
    assert client.post("/api/devices", json={"name": "S2", "ip_address": "nope"}).status_code == 400
    assert client.post(f"/api/devices/{did}/check").get_json()["status"] == "offline"
    dash = client.get("/api/dashboard").get_json()
    assert dash["devices"] == {"total": 1, "online": 0, "offline": 1, "unknown": 0}
    assert dash["active_alerts"] >= 1
    assert client.get(f"/api/devices/{did}/history").get_json()[0]["status"] == "offline"
    alert = client.get("/api/alerts?status=open").get_json()[0]
    assert client.post(f"/api/alerts/{alert['id']}/acknowledge").status_code == 200
    assert client.delete(f"/api/devices/{did}").status_code == 200
    assert client.delete(f"/api/devices/{did}").status_code == 404


def test_maintenance_and_reports(client):
    did = client.post("/api/devices", json={"name": "P", "ip_address": "10.1.1.1"}).get_json()["id"]
    assert client.post("/api/maintenance", json={"device_id": did, "maintenance_date": "2025-01-01",
                                                  "technician": "Ana", "issue": "Fan"}).status_code == 201
    assert client.post("/api/maintenance", json={"device_id": did}).status_code == 400
    for name in ["device-availability", "system-health", "alert-history", "maintenance"]:
        assert client.get(f"/api/reports/{name}").status_code == 200
        r = client.get(f"/api/reports/{name}?format=csv")
        assert r.status_code == 200 and r.mimetype == "text/csv"
    assert "Ana" in client.get("/api/reports/maintenance?format=csv").get_data(as_text=True)
    assert client.get("/api/reports/unknown").status_code == 404


def test_diagnostics_validation(client):
    assert client.post("/api/diagnostics/ping", json={"host": "8.8.8.8; calc.exe"}).status_code == 400
    assert client.post("/api/diagnostics/dns", json={"host": "-x"}).status_code == 400
    assert client.post("/api/diagnostics/port", json={"host": "127.0.0.1", "port": 99999}).status_code == 400
    assert client.post("/api/diagnostics/ping", data="notjson").status_code == 400
    r = client.get("/api/diagnostics/ipconfig")
    assert r.status_code == 200 and "interfaces" in r.get_json()


def test_port_check_local_socket(client):
    import socket
    srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
    port = srv.getsockname()[1]
    r = client.post("/api/diagnostics/port", json={"host": "127.0.0.1", "port": port}).get_json()
    srv.close()
    assert r["open"] is True
    assert client.post("/api/diagnostics/port", json={"host": "127.0.0.1", "port": port}).get_json()["open"] is False


def test_system_and_settings_api(client):
    assert "cpu_percent" in client.get("/api/system/current").get_json()
    assert "hostname" in client.get("/api/system/info").get_json()["info"]
    assert client.put("/api/settings", json={"cpu_threshold": 75}).get_json()["cpu_threshold"] == 75
    assert client.put("/api/settings", json={"cpu_threshold": 500}).status_code == 400
    assert client.get("/api/nothing").status_code == 404
