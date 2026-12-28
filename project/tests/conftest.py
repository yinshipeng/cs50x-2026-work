"""Shared fixtures. Every test gets its own SQLite database."""

from datetime import date
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import app as app_module  # noqa: E402
import seed_data  # noqa: E402

TODAY = date(2026, 12, 28)


@pytest.fixture()
def db(tmp_path):
    path = tmp_path / "pantrypilot-test.db"
    seed_data.reset_database(path, TODAY)
    conn = seed_data.fresh_connection(path)
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture()
def app(tmp_path):
    path = tmp_path / "routes-test.db"
    seed_data.reset_database(path, date.today())
    application = app_module.create_app(
        {"TESTING": True, "DATABASE": str(path), "SECRET_KEY": "test-key"}
    )
    return application


@pytest.fixture()
def client(app):
    return app.test_client()
