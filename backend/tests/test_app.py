import sys
import uuid
from pathlib import Path
import pytest
from starlette.testclient import TestClient

THIS_DIR = Path(__file__).resolve().parent
BACKEND_DIR = THIS_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

# Auto-run migrations at session start so tests see the latest schema
from alembic.config import Config
from alembic import command

@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")
    yield

from main import app  # noqa: E402


def test_auth_and_usage_flow(migrated_db):
    with TestClient(app, base_url="http://localhost") as client:
        email = f"user+{uuid.uuid4().hex[:8]}@example.com"
        username = f"user_{uuid.uuid4().hex[:6]}"
        password = "Secret123!"

        reg = client.post(
            "/api/v1/auth/register",
            json={"email": email, "username": username, "full_name": "Test User", "password": password},
        )
        assert reg.status_code == 200, reg.text
        user_id = reg.json()["id"]

        login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]

        me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200, me.text
        assert me.json()["id"] == user_id

        key_resp = client.post(
            "/api/v1/users/api-keys",
            json={"name": "pytest", "rate_limit": 1000},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert key_resp.status_code == 200, key_resp.text
        key_data = key_resp.json()
        api_key = key_data["api_key"]
        key_id = key_data["key_id"]

        ds = client.get("/api/v1/datasets/", headers={"x-api-key": api_key})
        assert ds.status_code in (200, 204), ds.text

        usage = client.get("/api/v1/billing/usage/", headers={"Authorization": f"Bearer {token}"})
        assert usage.status_code == 200, usage.text
        records = usage.json()
        assert any(r["api_key_id"] == key_id and r["endpoint"].startswith("/api/v1/datasets/") for r in records)


def test_ws_token_auth(migrated_db):
    with TestClient(app, base_url="http://localhost") as client:
        email = f"user+{uuid.uuid4().hex[:8]}@example.com"
        username = f"user_{uuid.uuid4().hex[:6]}"
        password = "Secret123!"

        reg = client.post(
            "/api/v1/auth/register",
            json={"email": email, "username": username, "full_name": "WS User", "password": password},
        )
        assert reg.status_code == 200, reg.text
        user_id = reg.json()["id"]

        login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]

        with client.websocket_connect(f"/api/v1/ws/notifications?token={token}") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "connected"
            assert msg["user_id"] == user_id
            ws.send_text("ping")