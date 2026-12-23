"""Trailing-slash redirects behind a proxy, on a bare app with the real router."""

import pytest
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.testclient import TestClient

from lib.api.redirect_middleware import RelativeSlashRedirectMiddleware

# What the app sees behind CloudFront and a load balancer on plain HTTP
PROXIED_ORIGIN = "http://example.com:8000"


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    app.add_middleware(RelativeSlashRedirectMiddleware)

    @app.api_route("/items", methods=["GET", "POST"])
    def items() -> str:
        return "items"

    @app.get("/folder/")
    def folder() -> str:
        return "folder"

    @app.get("/go")
    def go(to: str, status: int) -> RedirectResponse:
        return RedirectResponse(to, status_code=status)

    mounted = FastAPI()
    mounted.get("/inner")(items)
    app.mount("/mounted", mounted)

    return TestClient(app, base_url=PROXIED_ORIGIN, follow_redirects=False)


@pytest.mark.parametrize(
    ("requested", "location"),
    [
        ("/items/", "/items"),
        ("/folder", "/folder/"),
        ("/items/?page=2&q=a%20b", "/items?page=2&q=a%20b"),
        ("/mounted/inner/", "/mounted/inner"),
    ],
)
def test_slash_redirect_is_a_path(
    client: TestClient, requested: str, location: str
) -> None:
    response = client.get(requested)

    assert response.status_code == 307
    assert response.headers["location"] == location


def test_slash_redirect_can_be_followed_with_its_method(client: TestClient) -> None:
    response = client.post("/items/", follow_redirects=True)

    assert response.status_code == 200
    assert response.request.method == "POST"
    assert str(response.url) == f"{PROXIED_ORIGIN}/items"


@pytest.mark.parametrize("status", [302, 307])
@pytest.mark.parametrize(
    "location",
    [
        "https://accounts.google.com/o/oauth2/v2/auth?client_id=x",
        "http://localhost:33418/callback?code=x",
        # Starts with the request's origin, but is another host
        f"{PROXIED_ORIGIN}0/items",
    ],
)
def test_redirect_to_another_site_is_untouched(
    client: TestClient, location: str, status: int
) -> None:
    response = client.get("/go", params={"to": location, "status": status})

    assert response.status_code == status
    assert response.headers["location"] == location


def test_double_slash_path_never_becomes_another_host(client: TestClient) -> None:
    location = f"{PROXIED_ORIGIN}//evil.example/items"

    response = client.get("/go", params={"to": location, "status": 307})

    assert response.headers["location"] == location
