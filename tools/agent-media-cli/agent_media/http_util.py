"""Zero-SDK HTTP utilities (`urllib.request`) and payload redaction."""

from __future__ import annotations

import base64
import hashlib
import json
import urllib.error
import urllib.request

from .config import sanitize_secret
from .errors import MediaApiError


def redact_payload(payload):
    """Deep copy replacing long base64 data blobs with deterministic size+sha256 summaries."""
    if isinstance(payload, dict):
        out = {}
        for k, v in payload.items():
            if k in ("data", "bytesBase64Encoded") and isinstance(v, str) and len(v) > 64:
                try:
                    raw = base64.b64decode(v)
                    out[k] = f"<base64 {len(raw)} bytes sha256:{hashlib.sha256(raw).hexdigest()[:12]}>"
                except Exception:
                    out[k] = f"<redacted {len(v)} chars>"
            else:
                out[k] = redact_payload(v)
        return out
    if isinstance(payload, list):
        return [redact_payload(v) for v in payload]
    return payload


def http_post_json(
    url: str,
    payload: dict,
    *,
    api_key: str,
    timeout: float,
    headers: dict[str, str] | None = None,
    key_header: str = "x-goog-api-key",
) -> dict:
    """POST JSON; API key travels only in header and is scrubbed from any error."""
    req_headers = {
        key_header: api_key,
        "Content-Type": "application/json",
        **(headers or {}),
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers=req_headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=float(timeout)) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        safe_url = sanitize_secret(url, api_key)
        safe_detail = sanitize_secret(detail, api_key)
        raise MediaApiError(f"HTTP {exc.code} from {safe_url}: {safe_detail}") from None
    except urllib.error.URLError as exc:
        safe_url = sanitize_secret(url, api_key)
        safe_reason = sanitize_secret(str(exc.reason), api_key)
        raise MediaApiError(f"network error calling {safe_url}: {safe_reason}") from None
    except json.JSONDecodeError as exc:
        safe_url = sanitize_secret(url, api_key)
        raise MediaApiError(f"invalid JSON response from {safe_url}: {exc}") from None


def http_get_json(
    url: str,
    *,
    api_key: str,
    timeout: float,
    headers: dict[str, str] | None = None,
    key_header: str = "x-goog-api-key",
) -> dict:
    """GET JSON; API key travels only in header and is scrubbed from any error."""
    req_headers = {key_header: api_key, **(headers or {})}
    req = urllib.request.Request(url, method="GET", headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=float(timeout)) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        safe_url = sanitize_secret(url, api_key)
        safe_detail = sanitize_secret(detail, api_key)
        raise MediaApiError(f"HTTP {exc.code} from {safe_url}: {safe_detail}") from None
    except urllib.error.URLError as exc:
        safe_url = sanitize_secret(url, api_key)
        safe_reason = sanitize_secret(str(exc.reason), api_key)
        raise MediaApiError(f"network error calling {safe_url}: {safe_reason}") from None
    except json.JSONDecodeError as exc:
        safe_url = sanitize_secret(url, api_key)
        raise MediaApiError(f"invalid JSON response from {safe_url}: {exc}") from None


def http_download_bytes(
    url: str,
    *,
    api_key: str,
    timeout: float,
    headers: dict[str, str] | None = None,
    key_header: str = "x-goog-api-key",
) -> bytes:
    """GET binary asset bytes (e.g. Veo MP4 download URI); never leaks key."""
    req_headers = {key_header: api_key, **(headers or {})}
    req = urllib.request.Request(url, method="GET", headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=float(timeout)) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:600]
        safe_url = sanitize_secret(url, api_key)
        safe_detail = sanitize_secret(detail, api_key)
        raise MediaApiError(f"HTTP {exc.code} downloading {safe_url}: {safe_detail}") from None
    except urllib.error.URLError as exc:
        safe_url = sanitize_secret(url, api_key)
        safe_reason = sanitize_secret(str(exc.reason), api_key)
        raise MediaApiError(f"network error downloading {safe_url}: {safe_reason}") from None
