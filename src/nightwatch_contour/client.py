"""Optional, explicit network access to the Nightwatch Data API."""

from __future__ import annotations

import json
import os
import re
import time
from http.client import HTTPException, HTTPSConnection
from typing import Any


class SnapshotError(RuntimeError):
    """A snapshot could not be retrieved. The exception never includes the key."""


def get_heatmap_snapshot(ticker: str, *, api_key: str | None = None) -> dict[str, Any]:
    """Fetch one completed five-minute snapshot. Reuse it across contract comparisons."""
    symbol = ticker.strip().upper() if isinstance(ticker, str) else ""
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]*", symbol):
        raise ValueError("Expected a ticker symbol.")
    key = (api_key if api_key is not None else os.environ.get("GEX_API_KEY", "")).strip()
    if not key or not key.isascii() or not key.isprintable():
        raise SnapshotError("Provide a valid GEX_API_KEY or pass api_key explicitly.")

    route = f"/v1/derived/heatmap/{symbol}/snapshot"
    for attempt in range(2):
        if attempt:
            time.sleep(0.5)
        connection = HTTPSConnection("api.yehangshe.com", timeout=3)
        try:
            connection.request("GET", route, headers={"Authorization": f"Bearer {key}"})
            response = connection.getresponse()
            status = response.status
            retry_after = response.getheader("Retry-After")
            if status == 200:
                body = response.read()
                break
            if status in (502, 503, 504) and not attempt and not retry_after:
                continue
            message = {
                401: "Check the API key.",
                402: "Check that your Nightwatch subscription is active.",
                403: "Check account access.",
                404: "No snapshot for this ticker.",
                429: "Rate limit reached.",
            }.get(status, "Snapshot unavailable.")
            if retry_after and retry_after.isdecimal():
                message += f" Retry after {retry_after} seconds."
            raise SnapshotError(f"{symbol} HTTP {status}. {message}")
        except (OSError, HTTPException) as exc:
            if attempt:
                reason = "timeout" if isinstance(exc, TimeoutError) else "connection failure"
                raise SnapshotError(f"{symbol} snapshot {reason} after two attempts.") from None
        finally:
            connection.close()

    try:
        payload = json.loads(body)
    except ValueError:
        raise SnapshotError(f"{symbol} returned invalid JSON.") from None
    data = payload.get("data") if isinstance(payload, dict) else None
    cells = data.get("cells") if isinstance(data, dict) else None
    if not isinstance(cells, list) or not cells or data.get("ticker") != symbol:
        raise SnapshotError(f"{symbol} returned missing or mismatched snapshot data.")
    return payload
