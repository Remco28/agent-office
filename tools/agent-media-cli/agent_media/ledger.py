"""Append-only monthly spend ledger and soft budget cap guard.

Ledger location: ~/.local/share/agent-media/ledger.jsonl
(overridable via AGENT_MEDIA_DATA_DIR or AGENT_MEDIA_LEDGER_PATH).
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .config import get_monthly_budget_usd, ledger_path
from .errors import MediaBudgetError


def current_month_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def read_entries(path: Path | None = None, *, month: str | None = None) -> list[dict]:
    p = path or ledger_path()
    if not p.is_file():
        return []
    out: list[dict] = []
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(row, dict):
            continue
        if month is not None and row.get("month") != month:
            continue
        out.append(row)
    return out


def monthly_summary(
    *,
    month: str | None = None,
    path: Path | None = None,
    cap_usd: float | None = None,
) -> dict:
    target_month = month or current_month_utc()
    cap = get_monthly_budget_usd() if cap_usd is None else float(cap_usd)
    p = path or ledger_path()
    entries = read_entries(p, month=target_month)
    spent = round(sum(float(e.get("estimated_usd", 0.0) or 0.0) for e in entries), 6)
    by_model: dict[str, dict] = {}
    by_capability: dict[str, dict] = {}
    for e in entries:
        cost = float(e.get("estimated_usd", 0.0) or 0.0)
        m = str(e.get("model") or "unknown")
        bm = by_model.setdefault(m, {"calls": 0, "estimated_usd": 0.0})
        bm["calls"] += 1
        bm["estimated_usd"] = round(bm["estimated_usd"] + cost, 6)

        c = str(e.get("capability") or "unknown")
        bc = by_capability.setdefault(c, {"calls": 0, "estimated_usd": 0.0})
        bc["calls"] += 1
        bc["estimated_usd"] = round(bc["estimated_usd"] + cost, 6)

    remaining = round(cap - spent, 6)
    return {
        "month": target_month,
        "ledger_path": str(p),
        "monthly_budget_usd": round(cap, 4),
        "spent_usd": round(spent, 4),
        "remaining_usd": round(remaining, 4),
        "over_budget": spent > cap,
        "calls": len(entries),
        "by_capability": by_capability,
        "by_model": by_model,
    }


def project_budget(
    estimated_usd: float,
    *,
    month: str | None = None,
    path: Path | None = None,
    cap_usd: float | None = None,
) -> dict:
    """Compute pre-call budget projection (used by both --dry-run and live guard)."""
    summary = monthly_summary(month=month, path=path, cap_usd=cap_usd)
    est = round(float(estimated_usd), 6)
    spent_after = round(summary["spent_usd"] + est, 6)
    remaining_after = round(summary["monthly_budget_usd"] - spent_after, 6)
    would_exceed = spent_after > summary["monthly_budget_usd"] + 1e-9
    return {
        "month": summary["month"],
        "monthly_budget_usd": summary["monthly_budget_usd"],
        "spent_before_usd": summary["spent_usd"],
        "estimated_call_usd": round(est, 4),
        "spent_after_est_usd": round(spent_after, 4),
        "remaining_before_usd": summary["remaining_usd"],
        "remaining_after_est_usd": round(remaining_after, 4),
        "would_exceed_budget": would_exceed,
    }


def check_budget_guard(
    estimated_usd: float,
    *,
    allow_over_budget: bool = False,
    month: str | None = None,
    path: Path | None = None,
    cap_usd: float | None = None,
) -> dict:
    """Enforce monthly soft budget cap before a live network call."""
    proj = project_budget(estimated_usd, month=month, path=path, cap_usd=cap_usd)
    if proj["would_exceed_budget"] and not allow_over_budget:
        raise MediaBudgetError(
            f"monthly budget soft cap would be exceeded for {proj['month']}: "
            f"spent ${proj['spent_before_usd']:.4f} + est ${proj['estimated_call_usd']:.4f} "
            f"= ${proj['spent_after_est_usd']:.4f} > cap ${proj['monthly_budget_usd']:.2f}. "
            f"Pass --allow-over-budget to proceed, or adjust via `agent-media budget --set-cap <USD>`."
        )
    return proj


def record_spend(
    *,
    provider: str,
    capability: str,
    verb: str,
    model: str,
    endpoint: str,
    estimated_usd: float,
    usage: dict | None = None,
    out: str | None = None,
    status: str = "ok",
    extra: dict | None = None,
    path: Path | None = None,
) -> dict:
    """Append one completed call record to ledger.jsonl. Never writes secrets."""
    p = path or ledger_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    entry = {
        "ts": now.isoformat().replace("+00:00", "Z"),
        "month": now.strftime("%Y-%m"),
        "provider": provider,
        "capability": capability,
        "verb": verb,
        "model": model,
        "endpoint": endpoint,
        "estimated_usd": round(float(estimated_usd), 6),
        "usage": usage,
        "out": out,
        "cwd": os.getcwd(),
        "status": status,
    }
    if extra:
        entry["extra"] = extra
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry
