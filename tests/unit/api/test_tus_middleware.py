"""The TUS response adjustments, on a bare app standing in for tuspyserver."""

import pytest
from fastapi import FastAPI, Response
from fastapi.testclient import TestClient

from lib.api.tus_middleware import TusRelativeLocationMiddleware


def _client(location: str) -> TestClient:
    app = FastAPI()
    app.add_middleware(TusRelativeLocationMiddleware)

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
        "https://api.example.com/tus/3aa7bb8",
        "/tus/3aa7bb8",
    ],
)
def test_upload_location_becomes_a_path(location: str) -> None:
    response = _client(location).post("/tus/")
    assert response.headers["location"] == "/tus/3aa7bb8"


def test_other_routes_keep_their_location() -> None:
    response = _client("https://example.com/next").get(
        "/elsewhere", follow_redirects=False
    )
    assert response.headers["location"] == "https://example.com/next"
