"""HTTP-level integration test fixtures.

Runs against a live API from the compose test profile. Set API_URL to run
against another instance.
"""

from __future__ import annotations

import os
import time

import httpx
import pytest


@pytest.fixture(scope="session")
def api_url() -> str:
    return os.environ.get("API_URL", "http://localhost:5001").rstrip("/")


@pytest.fixture(scope="session")
def client(api_url: str) -> httpx.Client:
    deadline = time.monotonic() + 30
    last_exc: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with httpx.Client(base_url=api_url, timeout=5.0) as probe:
                resp = probe.get("/healthz")
                if resp.status_code == 200:
                    break
        except httpx.HTTPError as exc:
            last_exc = exc
        time.sleep(1)
    else:
        raise RuntimeError(f"API did not become healthy at {api_url}") from last_exc

    with httpx.Client(
        base_url=api_url,
        headers={"X-Organization": "default"},
        timeout=10.0,
    ) as c:
        yield c
