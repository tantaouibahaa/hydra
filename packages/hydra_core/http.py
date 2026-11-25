"""Shared HTTP helpers so every outbound request carries an explicit User-Agent."""

from typing import Any

import httpx

from hydra_core.config import get_settings


def default_headers() -> dict[str, str]:
    return {"User-Agent": get_settings().http_user_agent, "Accept-Encoding": "gzip, deflate"}


def http_get(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    timeout: float | None = None,
    follow_redirects: bool = True,
) -> httpx.Response:
    return httpx.get(
        url,
        params=params,
        headers=default_headers(),
        timeout=timeout or get_settings().request_timeout_seconds,
        follow_redirects=follow_redirects,
    )


def http_post_json(
    url: str,
    *,
    json_body: Any,
    timeout: float | None = None,
) -> httpx.Response:
    return httpx.post(
        url,
        json=json_body,
        headers=default_headers(),
        timeout=timeout or get_settings().request_timeout_seconds,
    )
