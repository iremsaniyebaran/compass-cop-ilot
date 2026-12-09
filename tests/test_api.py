"""Feature 01 API checks without an HTTP client.

fastapi.testclient needs httpx, which is not in techContext.md yet (feature 09 will need it:
ask the team before adding). Until then the route and the CORS setup are checked directly.
"""

from fastapi.middleware.cors import CORSMiddleware

from api.main import app, health


def test_health_route_returns_ok():
    paths = {getattr(r, "path", None): r for r in app.routes}
    assert "/api/health" in paths
    assert "GET" in paths["/api/health"].methods
    assert health() == {"status": "ok"}


def test_cors_allows_only_the_dev_web_origin():
    cors = [m for m in app.user_middleware if m.cls is CORSMiddleware]
    assert len(cors) == 1
    assert cors[0].kwargs["allow_origins"] == ["http://localhost:5173"]
