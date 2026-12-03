# Network & System Monitoring Dashboard

A local IT-monitoring web app for Windows (also runs on Linux/macOS): Flask + SQLite + psutil + Bootstrap 5 + Chart.js.
All frontend libraries are bundled in `static/vendor/`, so it works **offline** with no paid services.

---
![images](images/nm1.PNG)
---
---
![images](images/nm2.PNG)
---
---
![images](images/nm3.PNG)
---
---
![images](images/nm4.PNG)
---


## Quick start (Windows)
1. Install Python 3.9+ from python.org (tick **Add python.exe to PATH**).
2. Double-click **`run.bat`**. It creates a virtual environment, installs dependencies, starts the server and opens
   <http://127.0.0.1:5000>.
3. Stop with **Ctrl+C** in the console (the background monitor shuts down cleanly).

Manual start: `python -m venv venv && venv\Scripts\activate && pip install -r requirements.txt && python app.py`

## Features
| Page | What it does |
|---|---|
| Dashboard | Device counts, active alerts, CPU/RAM/disk, uptime, internet status, average latency; charts for CPU, memory, disk, device availability, alert history |
| System Health | Live utilization, history chart (15 min - 24 h), host/OS/CPU info, drives, interfaces, upload/download rates |
| Network Devices | Add/edit/delete devices (IP validated), ping check (4 packets), status, response time, packet loss, last success/checked, availability history, search + filters, "Check all" |
| Network Diagnostics | Ping, DNS lookup (+ `nslookup`), TCP port test, local IP config (`ipconfig /all`), interface status |
| Alerts | Critical/Warning/Information alerts, acknowledge/resolve, full history, filters |
| Maintenance | Records per device (date, technician, issue, resolution, next date), overdue/due-soon alerts |
| Reports | Device availability, system health, alert history, maintenance - preview and **CSV export** (copies saved to `reports/`) |
| Settings | Monitoring intervals and alert thresholds |

Automatic alerts: device unreachable (and recovered), high packet loss, CPU/RAM/disk above threshold, internet connectivity failure,
maintenance due/overdue. An open alert with the same key is never duplicated; it auto-resolves when the condition clears.

## Configuring intervals and thresholds
Open **Settings** - changes apply within a second, no restart needed.

| Setting | Default | Range |
|---|---|---|
| System sampling interval | 5 s | 2-300 |
| Device check interval | 60 s | 10-3600 |
| Ping timeout per packet | 1000 ms | 200-5000 |
| CPU / RAM / Disk thresholds | 90 % | 1-100 |
| Maintenance reminder lead time | 7 days | 0-90 |
| History retention | 30 days | 1-365 |

Environment variables (optional): `NM_HOST`, `NM_PORT`, `NM_DATABASE`, `NM_SECRET_KEY`, `NM_LOG_DIR`, `NM_REPORTS_DIR`, `NM_START_MONITOR`.
Example: `set NM_PORT=8080 && python app.py`.

## Project structure
```
app.py  config.py  run.bat  requirements.txt
database/db.py          schema + parameterized query helpers (devices, monitoring_history, alerts,
                        maintenance_records, system_metrics, settings)
models/                 validation + data access (devices, records, settings)
services/               system_monitor, network_monitor, alert_service, diagnostics, reports, scheduler (background thread)
routes/                 pages.py (HTML) and api.py (JSON)
templates/  static/     UI (Bootstrap, Chart.js, vanilla JS)
tests/                  27 pytest tests      logs/  reports/
```

## Tests
`python -m pytest -q`

## Security notes
- Binds to `127.0.0.1` only by default. There is no login, so do not expose it to a network without adding authentication.
- Commands run via `subprocess` argument lists (never a shell), with strict host/IP/port validation and timeouts.
- All SQL is parameterized; output is HTML-escaped; CSV cells are protected against spreadsheet formula injection.
- Nothing scans networks automatically - only devices you register are pinged.

## Limitations and troubleshooting
- **Ping needs ICMP allowed.** Devices that block ICMP show as offline; use the port test in Diagnostics for those.
- **Packet loss** is estimated from 4 pings per check, so it moves in 25 % steps.
- **Internet check** connects to 1.1.1.1:53 and 8.8.8.8:53; networks that block these will report "Down" and raise an alert.
- **Some drives/interfaces missing:** psutil skips ones the account cannot read (e.g. an empty optical drive).
- **`python` not found:** reinstall Python with "Add to PATH", or use `py -m venv venv`.
- **Port already in use:** another copy is running - close it or change `NM_PORT`.
- **Logs:** `logs/monitor.log`. **Reset all data:** stop the app and delete `database/monitor.db`.
- Timestamps are stored in UTC and shown in local time in the UI (UTC in CSV exports).

## Interview demo script
1. Dashboard: show live cards/charts. 2. Network Devices: add your router (e.g. `192.168.1.1`), click Check.
3. Add a non-existent IP: it goes Offline and a Critical alert appears; acknowledge it in Alerts.
4. Diagnostics: ping, DNS lookup, port 443 test. 5. Settings: lower the CPU threshold to 1 % to trigger a Warning alert.
6. Maintenance: add a record with a past "next date" to see the overdue alert. 7. Reports: export CSV.
