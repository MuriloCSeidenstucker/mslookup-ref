from fastapi.testclient import TestClient

from src.main import DEFAULT_CORS_ORIGINS, app, get_cors_allowed_origins


def test_cors_preflight_allows_local_frontend_origins():
    client = TestClient(app)

    for origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
        response = client.options(
            "/conferences/",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type",
            },
        )
        assert response.status_code == 200
        assert response.headers.get("access-control-allow-origin") == origin
        assert "POST" in (response.headers.get("access-control-allow-methods") or "")


def test_cors_blocks_unlisted_origin_and_exposes_content_disposition():
    client = TestClient(app)

    blocked = client.options(
        "/conferences/",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert blocked.headers.get("access-control-allow-origin") is None

    allowed_get = client.get(
        "/medical-devices/metadata",
        headers={"Origin": "http://localhost:5173"},
    )
    assert allowed_get.headers.get("access-control-allow-origin") == (
        "http://localhost:5173"
    )
    expose = allowed_get.headers.get("access-control-expose-headers") or ""
    assert "Content-Disposition" in expose


def test_get_cors_allowed_origins_rejects_wildcard(monkeypatch):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "*, http://localhost:4173/")
    assert get_cors_allowed_origins() == ["http://localhost:4173"]

    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "*")
    assert get_cors_allowed_origins() == DEFAULT_CORS_ORIGINS
