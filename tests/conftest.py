import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import create_app  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    return create_app({"DATABASE": str(tmp_path / "t.db"), "LOG_DIR": str(tmp_path / "logs"),
                       "REPORTS_DIR": str(tmp_path / "reports"), "TESTING": True}, start_monitor=False)


@pytest.fixture()
def client(app):
    return app.test_client()
