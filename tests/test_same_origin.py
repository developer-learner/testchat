"""Regression tests for same-origin protection on mutating API routes (AC-422).

Surface gate (INV-4): imports src.main:app only.
"""

from fastapi.testclient import TestClient

from src.main import app


def test_same_origin_blocks_cross_origin_mutations_and_allows_local(tmp_path, monkeypatch):
    """AC-422: cross-origin / cross-site mutating API calls get 403; local and GET calls succeed."""
    monkeypatch.setenv("TESTCHAT_SETTINGS", str(tmp_path / "settings.json"))
    client = TestClient(app)

    # Cross-origin POST/PUT/DELETE/PATCH to /api/* must be rejected with 403.
    for method in ("POST", "PUT", "DELETE", "PATCH"):
        resp = client.request(
            method,
            "/api/v1/settings",
            headers={"Origin": "https://evil.example"},
            json={"system_prompt": "pwned"},
        )
        assert resp.status_code == 403, f"{method} with evil Origin got {resp.status_code}"

    # Null origin must also be rejected.
    resp_null = client.put(
        "/api/v1/settings",
        headers={"Origin": "null"},
        json={"system_prompt": "pwned"},
    )
    assert resp_null.status_code == 403

    # Sec-Fetch-Site: cross-site without Origin must be rejected.
    resp_sfs = client.put(
        "/api/v1/settings",
        headers={"Sec-Fetch-Site": "cross-site"},
        json={"system_prompt": "pwned"},
    )
    assert resp_sfs.status_code == 403

    # Safe GET with cross-origin headers is still allowed.
    resp_get = client.get(
        "/api/v1/settings",
        headers={"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"},
    )
    assert resp_get.status_code == 200

    # Same-origin local Origin and no-Origin clients are allowed.
    resp_local = client.put(
        "/api/v1/settings",
        headers={"Origin": "http://localhost:8080", "Sec-Fetch-Site": "same-origin"},
        json={"system_prompt": "local ok"},
    )
    assert resp_local.status_code == 200

    resp_ip = client.put(
        "/api/v1/settings",
        headers={"Origin": "http://127.0.0.1:8080"},
        json={"system_prompt": "ip ok"},
    )
    assert resp_ip.status_code == 200

    resp_direct = client.put(
        "/api/v1/settings",
        json={"system_prompt": "direct ok"},
    )
    assert resp_direct.status_code == 200
