"""The API also serves the built frontend (decision D21)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings

INDEX_HTML = "<!doctype html><title>built frontend</title>"


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    """A directory shaped like the output of `pnpm build`."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(INDEX_HTML)
    (dist / "favicon.svg").write_text("<svg/>")
    (dist / "assets" / "index-abc123.js").write_text("console.log('app')")
    (tmp_path / "outside.txt").write_text("not part of the frontend")
    return dist


@pytest.fixture
def client(dist: Path) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings(frontend_dist_dir=dist))) as client:
        yield client


@pytest.mark.parametrize("path", ["/", "/login", "/calendar", "/settings/goals"])
def test_page_addresses_get_the_single_page_app(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 200
    assert response.text == INDEX_HTML
    assert response.headers["content-type"].startswith("text/html")


def test_index_is_revalidated_so_a_new_deploy_shows_up(client: TestClient) -> None:
    assert client.get("/").headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("path", ["/", "/calendar/activity/one", "/assets/index-abc123.js"])
def test_the_browsers_own_referrer_policy_is_left_alone(client: TestClient, path: str) -> None:
    """OpenStreetMap refuses tiles to a page that sends no `Referer` (spec 4.1). The browser's
    default sends the origin alone."""
    assert "referrer-policy" not in client.get(path).headers


def test_built_files_are_served(client: TestClient) -> None:
    script = client.get("/assets/index-abc123.js")
    icon = client.get("/favicon.svg")

    assert script.text == "console.log('app')"
    assert "javascript" in script.headers["content-type"]
    assert icon.text == "<svg/>"


def test_hashed_assets_are_cached_for_good(client: TestClient) -> None:
    response = client.get("/assets/index-abc123.js")

    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"


@pytest.mark.parametrize("path", ["/assets/missing.js", "/robots.txt", "/old-image.png"])
def test_missing_file_is_404_not_the_app(client: TestClient, path: str) -> None:
    # Answering a script or image request with index.html hides the real error.
    response = client.get(path)

    assert response.status_code == 404
    assert response.text != INDEX_HTML


@pytest.mark.parametrize("path", ["/api", "/api/v1/does-not-exist", "/api/internal/jobs/sync"])
def test_unknown_api_path_is_a_json_404_not_the_app(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/json"


def test_api_routes_are_not_shadowed(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/v1/auth/me").status_code == 401


@pytest.mark.parametrize(
    "path",
    ["/../outside.txt", "/%2e%2e/outside.txt", "/assets/..%2f..%2foutside.txt"],
)
def test_files_outside_the_build_directory_are_never_served(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert "not part of the frontend" not in response.text


def test_without_a_build_directory_only_the_api_answers() -> None:
    # Development: the Vite dev server serves the frontend instead.
    with TestClient(create_app(make_settings())) as client:
        assert client.get("/").status_code == 404
        assert client.get("/health").status_code == 200


def test_build_directory_without_index_html_stops_start_up(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match=r"index\.html"):
        create_app(make_settings(frontend_dist_dir=tmp_path))
