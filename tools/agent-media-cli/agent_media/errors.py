"""Typed errors and standardized exit codes for agent-media."""

from __future__ import annotations


class MediaError(Exception):
    """Base error for agent-media."""

    exit_code: int = 1


class MediaUsageError(MediaError):
    """Invalid CLI arguments, files, or model constraints (exit 2)."""

    exit_code: int = 2


class MediaAuthError(MediaError):
    """Missing API key or unsafe key-file permissions (exit 2)."""

    exit_code: int = 2


class MediaBudgetError(MediaError):
    """Monthly soft budget cap would be exceeded without --allow-over-budget (exit 3)."""

    exit_code: int = 3


class MediaApiError(MediaError):
    """Remote provider API failure, unexpected payload, or polling timeout (exit 1)."""

    exit_code: int = 1
