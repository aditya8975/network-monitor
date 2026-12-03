"""Network & System Monitoring Dashboard - application entry point."""
import atexit
import logging
import os
import signal
import sys
from logging.handlers import RotatingFileHandler

from flask import Flask, jsonify, request

from config import Config
from database import db
from routes import api, pages
from services.scheduler import Monitor

monitor = Monitor()


def setup_logging(log_dir):
    os.makedirs(log_dir, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    fh = RotatingFileHandler(os.path.join(log_dir, "monitor.log"), maxBytes=1_000_000, backupCount=3,
                             encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    root = logging.getLogger()
    root.handlers = [fh, sh]
    root.setLevel(logging.INFO)
    logging.getLogger("werkzeug").setLevel(logging.WARNING)


def create_app(config=None, start_monitor=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config:
        app.config.update(config)
    setup_logging(app.config["LOG_DIR"])
    db.init_db(app.config["DATABASE"])
    app.register_blueprint(pages.bp)
    app.register_blueprint(api.bp)

    @app.errorhandler(404)
    def not_found(e):
        if request.path.startswith("/api/"):
            return jsonify(error="Not found"), 404
        return "Page not found", 404

    @app.after_request
    def headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    if start_monitor if start_monitor is not None else app.config["START_MONITOR"]:
        monitor.start()
    return app


def _shutdown(*_):
    monitor.stop()
    sys.exit(0)


if __name__ == "__main__":
    application = create_app()
    atexit.register(monitor.stop)
    signal.signal(signal.SIGINT, _shutdown)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _shutdown)
    cfg = application.config
    print(f"Network Monitor running at http://{cfg['HOST']}:{cfg['PORT']}  (Ctrl+C to stop)")
    try:
        application.run(host=cfg["HOST"], port=cfg["PORT"], debug=False, threaded=True, use_reloader=False)
    finally:
        monitor.stop()
