from app.client import endpoint


def test_endpoint_uses_configured_url(monkeypatch):
    monkeypatch.setenv("API_URL", "http://localhost:9000")
    assert endpoint("users") == "http://localhost:9000/users"
