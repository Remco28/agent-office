"""Provider registry for agent-media."""

from __future__ import annotations

from ..errors import MediaUsageError
from .base import MediaProvider
from .google import GoogleProvider

_PROVIDERS: dict[str, MediaProvider] = {
    "google": GoogleProvider(),
}


def get_provider(name: str) -> MediaProvider:
    key = name.strip().lower()
    prov = _PROVIDERS.get(key)
    if prov is None:
        known = ", ".join(sorted(_PROVIDERS))
        raise MediaUsageError(f"unknown provider '{name}'. Available providers: {known}")
    return prov


def list_providers() -> list[str]:
    return sorted(_PROVIDERS)
