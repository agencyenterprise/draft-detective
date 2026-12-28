"""The TUS response adjustments, on a bare app standing in for tuspyserver."""

import pytest
from fastapi import FastAPI, Response
from fastapi.testclient import TestClient

from lib.api.tus_middleware import TusPublicLocationMiddleware

PUBLIC_TUS_URL = "https://api.example.com/tus"


def _client(location: str, tus_url: str = PUBLIC_TUS_URL) -> TestClient:
    app = FastAPI()
    app.add_middleware(TusPublicLocationMiddleware, tus_url=tus_url)

    @app.post("/tus/")
    def create() -> Response:
        return Response(status_code=201, headers={"Location": location})

    @app.get("/elsewhere")
    def elsewhere() -> Response:
        return Response(status_code=307, headers={"Location": location})

    return TestClient(app)


@pytest.mark.parametrize(
    "location",
    [
        # What it built behind CloudFront and a plain-HTTP load balancer
        "http://d111111abcdef8.cloudfront.net:8000/tus/3aa7bb8",
        "http://10.0.1.5:8000/tus/3aa7bb8",
        "/tus/3aa7bb8",
    ],
)
def test_upload_location_takes_the_public_address(location: str) -> None:
    response = _client(location).post("/tus/")
    assert response.headers["location"] == "https://api.example.com/tus/3aa7bb8"


def test_a_local_address_keeps_the_servers_location() -> None:
    location = "http://api.internal:8000/tus/3aa7bb8"
    response = _client(location, tus_url="http://localhost:8000/tus").post("/tus/")
    assert response.headers["location"] == location


def test_other_routes_keep_their_location() -> None:
    response = _client("https://example.com/next").get(
        "/elsewhere", follow_redirects=False
    )
    assert response.headers["location"] == "https://example.com/next"
