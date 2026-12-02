"""M10 status — the UI status strip's data source (AC-52)."""
from fastapi.testclient import TestClient

from src.main import app

client = TestClient(app)


def test_status_returns_json_object():
    r = client.get("/api/v1/status")
    assert r.status_code == 200
    body = r.json()
    assert isinstance(body, dict)
    assert body, "status payload must not be empty"


def test_status_is_repeatable():
    # the strip polls this endpoint — two consecutive calls both succeed
    assert client.get("/api/v1/status").status_code == 200
    assert client.get("/api/v1/status").status_code == 200


# v129 (loader retirement): the status payload keeps the RAM readout and the
# web flag; the script-model rows (nemotron_*, models, loadable_gb) are gone.
def test_status_existing_fields_survive():
    body = client.get("/api/v1/status").json()
    for key in ("ram_used_gb", "ram_total_gb", "web_configured"):
        assert key in body, f"status field {key} must remain"
