"""Rubric schema loader, deterministic scorer, wildcard selector, and Swiss/pairwise ranker.

Powers `agent-media judge eval` and `agent-media judge rank` using `gemini-decision-2`
(1..1,000 atomic questions per single forward pass, $0 output tokens).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from .errors import MediaUsageError

RUBRIC_SCHEMA = "agent-media-rubric/v1"
MAX_QUESTIONS_PER_CALL = 1000


def load_rubric(path: Path) -> dict[str, Any]:
    """Load and validate a project-local `rubric.json` file."""
    p = Path(path)
    if not p.is_file():
        raise MediaUsageError(f"--rubric-file not found: {p}")
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise MediaUsageError(f"invalid JSON in rubric file {p}: {exc}") from None
    if not isinstance(raw, dict):
        raise MediaUsageError(f"rubric file {p} must contain a JSON object")

    gates = raw.get("gates") or []
    axes = raw.get("axes") or []
    if not isinstance(gates, list) or not isinstance(axes, list):
        raise MediaUsageError("rubric 'gates' and 'axes' must be JSON arrays")
    if not gates and not axes:
        raise MediaUsageError("rubric must define at least one entry in 'gates' or 'axes'")

    seen_ids: set[str] = set()
    norm_gates: list[dict[str, Any]] = []
    for i, g in enumerate(gates):
        if not isinstance(g, dict):
            raise MediaUsageError(f"rubric gates[{i}] must be an object")
        gid = str(g.get("id") or f"gate_{i + 1}").strip()
        if not gid or gid in seen_ids:
            raise MediaUsageError(f"duplicate or empty rubric gate id '{gid}'")
        seen_ids.add(gid)
        instr = str(g.get("instructions") or "").strip()
        if not instr:
            raise MediaUsageError(f"rubric gate '{gid}' requires non-empty 'instructions'")
        fail_when = str(g.get("fail_when") or "yes").strip().lower()
        if fail_when not in ("yes", "no"):
            raise MediaUsageError(f"rubric gate '{gid}' fail_when must be 'yes' or 'no'")
        min_conf = float(g.get("min_conf", 0.75))
        warn_conf = float(g.get("warn_conf", max(0.45, min_conf - 0.20)))
        norm_gates.append({
            "id": gid,
            "instructions": instr,
            "fail_when": fail_when,
            "min_conf": min_conf,
            "warn_conf": warn_conf,
            "severity": str(g.get("severity") or "fail").strip().lower(),
        })

    norm_axes: list[dict[str, Any]] = []
    for i, ax in enumerate(axes):
        if not isinstance(ax, dict):
            raise MediaUsageError(f"rubric axes[{i}] must be an object")
        aid = str(ax.get("id") or f"axis_{i + 1}").strip()
        if not aid or aid in seen_ids:
            raise MediaUsageError(f"duplicate or empty rubric axis id '{aid}'")
        seen_ids.add(aid)
        qtype = str(ax.get("type") or "score").strip().lower()
        if qtype not in ("score", "noul", "choice"):
            raise MediaUsageError(f"rubric axis '{aid}' type must be 'score', 'noul', or 'choice'")
        instr = str(ax.get("instructions") or "").strip()
        if not instr:
            raise MediaUsageError(f"rubric axis '{aid}' requires non-empty 'instructions'")
        weight = float(ax.get("weight", 1.0))
        if weight < 0:
            raise MediaUsageError(f"rubric axis '{aid}' weight must be >= 0")

        entry: dict[str, Any] = {
            "id": aid,
            "type": qtype,
            "instructions": instr,
            "weight": weight,
            "wildcard_eligible": bool(ax.get("wildcard_eligible", True)),
        }
        if qtype == "score":
            crit = ax.get("criteria")
            if not isinstance(crit, list) or len(crit) < 2 or len(crit) > 255:
                raise MediaUsageError(f"rubric score axis '{aid}' needs 'criteria' list of 2..255 ordered levels")
            entry["criteria"] = [str(c) for c in crit]
        elif qtype == "noul":
            prefer = str(ax.get("prefer") or "yes").strip().lower()
            if prefer not in ("yes", "no"):
                raise MediaUsageError(f"rubric noul axis '{aid}' prefer must be 'yes' or 'no'")
            entry["prefer"] = prefer
        elif qtype == "choice":
            crit = ax.get("criteria")
            if not isinstance(crit, dict) or len(crit) < 2 or len(crit) > 255:
                raise MediaUsageError(f"rubric choice axis '{aid}' needs 'criteria' dict of 2..255 options")
            entry["criteria"] = {str(k): str(v) for k, v in crit.items()}
            # Optional explicit score map per option (0..1), or single preferred key
            if isinstance(ax.get("option_scores"), dict):
                entry["option_scores"] = {str(k): float(v) for k, v in ax["option_scores"].items()}
            elif ax.get("prefer") is not None:
                pref = str(ax["prefer"])
                if pref not in entry["criteria"]:
                    raise MediaUsageError(f"rubric choice axis '{aid}' prefer '{pref}' not in criteria keys")
                entry["prefer"] = pref
            else:
                raise MediaUsageError(
                    f"rubric choice axis '{aid}' needs either 'prefer' (key in criteria) or 'option_scores' map"
                )
        norm_axes.append(entry)

    total_q = len(norm_gates) + len(norm_axes)
    if total_q > MAX_QUESTIONS_PER_CALL:
        raise MediaUsageError(
            f"rubric defines {total_q} total questions; Decisions API supports at most {MAX_QUESTIONS_PER_CALL} per call"
        )

    context_files: list[str] = []
    for cf in raw.get("context_files") or []:
        cp = Path(cf)
        if not cp.is_absolute():
            cp = (p.parent / cp).resolve()
        if not cp.is_file():
            raise MediaUsageError(f"rubric context_file not found: {cp}")
        context_files.append(str(cp))

    return {
        "schema": raw.get("schema") or RUBRIC_SCHEMA,
        "name": str(raw.get("name") or p.stem),
        "path": str(p.resolve()),
        "goal": str(raw.get("goal") or "").strip(),
        "instruction": str(raw.get("instruction") or "").strip(),
        "compare_criteria": str(raw.get("compare_criteria") or raw.get("goal") or "").strip(),
        "context_files": context_files,
        "gates": norm_gates,
        "axes": norm_axes,
        "question_count": total_q,
    }


def rubric_to_decisions_questions(rubric: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Compile normalized rubric into the Decisions API `questions` map."""
    questions: dict[str, dict[str, Any]] = {}
    for g in rubric["gates"]:
        questions[g["id"]] = {"type": "noul", "instructions": g["instructions"]}
    for ax in rubric["axes"]:
        q: dict[str, Any] = {"type": ax["type"], "instructions": ax["instructions"]}
        if "criteria" in ax:
            q["criteria"] = ax["criteria"]
        questions[ax["id"]] = q
    return questions


def evaluate_rubric_answers(rubric: dict[str, Any], answers: dict[str, Any]) -> dict[str, Any]:
    """Deterministically score one candidate from raw Decisions API `answers`."""
    gate_findings: list[dict[str, Any]] = []
    gate_results: dict[str, dict[str, Any]] = {}
    hard_failed = False

    for g in rubric["gates"]:
        gid = g["id"]
        ans = answers.get(gid) or {}
        p_yes = float(ans.get("noul", ans.get("probability", 0.0)))
        p_trigger = p_yes if g["fail_when"] == "yes" else (1.0 - p_yes)
        conf = float(ans.get("confidence", max(p_yes, 1.0 - p_yes)))
        if p_trigger >= g["min_conf"]:
            status = "fail" if g["severity"] == "fail" else "warn"
            if status == "fail":
                hard_failed = True
            gate_findings.append({
                "id": gid,
                "severity": status,
                "p_yes": round(p_yes, 4),
                "p_trigger": round(p_trigger, 4),
                "confidence": round(conf, 4),
                "instructions": g["instructions"],
            })
        elif p_trigger >= g["warn_conf"]:
            status = "warn"
            gate_findings.append({
                "id": gid,
                "severity": "warn",
                "p_yes": round(p_yes, 4),
                "p_trigger": round(p_trigger, 4),
                "confidence": round(conf, 4),
                "instructions": g["instructions"],
            })
        else:
            status = "pass"
        gate_results[gid] = {
            "status": status,
            "p_yes": round(p_yes, 4),
            "p_trigger": round(p_trigger, 4),
            "confidence": round(conf, 4),
        }

    axis_scores: dict[str, dict[str, Any]] = {}
    weighted_sum = 0.0
    total_weight = 0.0
    norm_values: list[float] = []

    for ax in rubric["axes"]:
        aid = ax["id"]
        ans = answers.get(aid) or {}
        weight = float(ax["weight"])
        qtype = ax["type"]
        conf = float(ans.get("confidence", 0.0))

        if qtype == "score":
            levels = len(ax["criteria"])
            raw_val = float(ans.get("score", ans.get("value", 0.0)))
            norm = max(0.0, min(1.0, raw_val / float(max(1, levels - 1))))
        elif qtype == "noul":
            p_yes = float(ans.get("noul", ans.get("probability", 0.0)))
            raw_val = p_yes
            norm = p_yes if ax["prefer"] == "yes" else (1.0 - p_yes)
        else:  # choice
            probs = ans.get("probabilities") or {}
            chosen = ans.get("choice") or ans.get("value")
            raw_val = chosen
            if "option_scores" in ax:
                if probs:
                    norm = sum(float(probs.get(k, 0.0)) * float(s) for k, s in ax["option_scores"].items())
                else:
                    norm = float(ax["option_scores"].get(str(chosen), 0.0))
            else:
                pref = ax["prefer"]
                if probs and pref in probs:
                    norm = float(probs[pref])
                else:
                    norm = 1.0 if chosen == pref else 0.0
            norm = max(0.0, min(1.0, norm))

        axis_scores[aid] = {
            "type": qtype,
            "weight": weight,
            "raw": round(raw_val, 4) if isinstance(raw_val, float) else raw_val,
            "normalized": round(norm, 4),
            "confidence": round(conf, 4),
        }
        if weight > 0:
            weighted_sum += weight * norm
            total_weight += weight
            norm_values.append(norm)

    if total_weight > 0:
        score_0_1 = weighted_sum / total_weight
    else:
        score_0_1 = 0.0 if hard_failed else 1.0

    # Axis dispersion (standard deviation across normalized axis scores) helps spot bold/polarizing wildcards
    if len(norm_values) >= 2:
        mean_v = sum(norm_values) / len(norm_values)
        axis_std = math.sqrt(sum((v - mean_v) ** 2 for v in norm_values) / len(norm_values))
    else:
        axis_std = 0.0

    overall_status = "FAIL" if hard_failed else ("WARN" if gate_findings else "PASS")
    return {
        "status": overall_status,
        "passed_gates": not hard_failed,
        "score": round(score_0_1 * 100.0, 2),
        "score_0_1": round(score_0_1, 4),
        "axis_std": round(axis_std, 4),
        "gate_findings": gate_findings,
        "gates": gate_results,
        "axes": axis_scores,
    }


def select_stage1_shortlist(
    evaluated: list[dict[str, Any]],
    *,
    stage1_top: int,
    wildcards: int = 1,
    include_failed_if_needed: bool = True,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Select top K passing candidates + up to `wildcards` single-axis/polarizing outliers.

    Returns (shortlist, dropped). Each shortlisted row gets `selection_reason`.
    """
    passing = [r for r in evaluated if r["passed_gates"]]
    failed = [r for r in evaluated if not r["passed_gates"]]
    pool = passing if (passing or not include_failed_if_needed) else list(evaluated)

    ranked_pool = sorted(pool, key=lambda r: (-r["score"], r["candidate"]))
    picked_keys: set[str] = set()
    shortlist: list[dict[str, Any]] = []

    for row in ranked_pool[: max(1, int(stage1_top))]:
        tagged = {**row, "selection_reason": "top_rubric"}
        shortlist.append(tagged)
        picked_keys.add(row["candidate"])

    # Wildcard picks from remaining passing candidates: best single-axis champion or highest dispersion
    remaining = [r for r in ranked_pool if r["candidate"] not in picked_keys]
    added_wildcards = 0
    if remaining and wildcards > 0:
        # 1. Check single-axis champions among remaining candidates
        axis_ids = list((ranked_pool[0].get("axes") or {}).keys()) if ranked_pool else []
        candidates_by_wildcard_merit: list[tuple[float, str, dict[str, Any]]] = []
        for row in remaining:
            axes = row.get("axes") or {}
            best_axis_id = ""
            best_axis_val = -1.0
            for aid in axis_ids:
                val = float((axes.get(aid) or {}).get("normalized", 0.0))
                if val > best_axis_val:
                    best_axis_val = val
                    best_axis_id = aid
            merit = best_axis_val + 0.5 * float(row.get("axis_std", 0.0))
            reason = f"wildcard:{best_axis_id}={best_axis_val:.2f},std={row.get('axis_std', 0.0):.2f}"
            candidates_by_wildcard_merit.append((merit, reason, row))
        candidates_by_wildcard_merit.sort(key=lambda t: (-t[0], t[2]["candidate"]))
        for _, reason, row in candidates_by_wildcard_merit:
            if added_wildcards >= wildcards:
                break
            shortlist.append({**row, "selection_reason": reason})
            picked_keys.add(row["candidate"])
            added_wildcards += 1

    dropped = [r for r in evaluated if r["candidate"] not in picked_keys]
    return shortlist, dropped


def generate_swiss_pairs(items: list[dict[str, Any]], *, max_pairs: int | None = None) -> list[tuple[int, int]]:
    """Build balanced candidate index pairs for Stage 2 pairwise comparisons.

    For <= 6 candidates: full round-robin (every pair).
    For > 6 candidates: seeded Swiss-style neighborhood + cross-tier pairings so
    every candidate gets multiple informative matches without O(N^2) explosion.
    """
    n = len(items)
    if n < 2:
        return []
    pairs: list[tuple[int, int]] = []
    if n <= 6:
        for i in range(n):
            for j in range(i + 1, n):
                pairs.append((i, j))
    else:
        seen: set[tuple[int, int]] = set()
        # Adjacent ranks + stride-2 + half-table cross matches
        strides = (1, 2, max(3, n // 2))
        for stride in strides:
            for i in range(n):
                j = (i + stride) % n
                if i == j:
                    continue
                pair = (min(i, j), max(i, j))
                if pair not in seen:
                    seen.add(pair)
                    pairs.append(pair)
    if max_pairs is not None and len(pairs) > max_pairs:
        pairs = pairs[:max_pairs]
    return pairs


def aggregate_pairwise_results(
    shortlist: list[dict[str, Any]],
    match_records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Aggregate position-debiased pairwise win probabilities into final rankings."""
    stats: dict[str, dict[str, Any]] = {}
    for row in shortlist:
        c = row["candidate"]
        stats[c] = {
            **row,
            "matches": 0,
            "win_prob_sum": 0.0,
            "wins": 0,
            "position_agreements": 0,
            "position_disagreements": 0,
        }

    for m in match_records:
        ca, cb = m["candidate_a"], m["candidate_b"]
        pa = float(m["debiased_p_a"])
        pb = float(m["debiased_p_b"])
        stats[ca]["matches"] += 1
        stats[cb]["matches"] += 1
        stats[ca]["win_prob_sum"] += pa
        stats[cb]["win_prob_sum"] += pb
        if pa >= pb:
            stats[ca]["wins"] += 1
        else:
            stats[cb]["wins"] += 1
        if m.get("position_consistent") is True:
            stats[ca]["position_agreements"] += 1
            stats[cb]["position_agreements"] += 1
        elif m.get("position_consistent") is False:
            stats[ca]["position_disagreements"] += 1
            stats[cb]["position_disagreements"] += 1

    ranked: list[dict[str, Any]] = []
    for c, s in stats.items():
        m_cnt = max(1, s["matches"])
        win_rate = round(s["win_prob_sum"] / m_cnt, 4)
        # Blend tournament win rate (70%) + Stage 1 rubric score (30%) for tie-breaking stability
        composite = round(0.70 * (win_rate * 100.0) + 0.30 * float(s["score"]), 2)
        ranked.append({
            **{k: v for k, v in s.items() if k != "win_prob_sum"},
            "pairwise_win_rate": win_rate,
            "composite_score": composite,
        })

    ranked.sort(key=lambda r: (-r["pairwise_win_rate"], -r["score"], r["candidate"]))
    for idx, row in enumerate(ranked, start=1):
        row["rank"] = idx
        if idx < len(ranked):
            gap = round(row["pairwise_win_rate"] - ranked[idx]["pairwise_win_rate"], 4)
            row["margin_over_next"] = gap
            row["close_call_with_next"] = gap < 0.10
        else:
            row["margin_over_next"] = None
            row["close_call_with_next"] = False
    return ranked
