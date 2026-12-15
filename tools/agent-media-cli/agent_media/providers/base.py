"""Provider-agnostic MediaProvider interface (Plan -> Execute contract).

Adding a new provider (OpenAI, ElevenLabs, local FLUX/Kokoro, etc.):
  1. Subclass MediaProvider in providers/<name>.py.
  2. Register it in providers/__init__.py.
  3. Add its ModelSpec entries and bundled doc in registry.py & docs/.
CLI verbs, --dry-run, monthly spend ledger, key safety, and .meta.json sidecars
all work automatically with zero CLI verb changes.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from ..http_util import redact_payload
from ..registry import ModelSpec


@dataclass
class ExecutionPlan:
    """Validated, offline execution plan produced before any network call or key lookup."""

    provider: str
    capability: str
    verb: str
    model_spec: ModelSpec
    endpoint: str
    payloads: list[dict[str, Any]]
    cost_estimate: dict[str, Any]
    output_targets: dict[str, Any]
    api_base: str
    context: dict[str, Any] = field(default_factory=dict)

    def resolved_metadata(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "capability": self.capability,
            "verb": self.verb,
            "model": self.model_spec.model_id,
            "model_display_name": self.model_spec.display_name,
            "endpoint": self.endpoint,
            "doc_path": str(self.model_spec.doc_path),
            "official_docs_url": self.model_spec.official_docs_url,
            "last_verified": self.model_spec.last_verified,
        }

    def dry_run_dict(self, budget_projection: dict[str, Any]) -> dict[str, Any]:
        return {
            "dry_run": True,
            "resolved": self.resolved_metadata(),
            "output_targets": self.output_targets,
            "cost_estimate": self.cost_estimate,
            "budget": budget_projection,
            "payloads": [redact_payload(p) for p in self.payloads],
        }


@dataclass
class ExecutionResult:
    """Structured result returned after executing a live provider call."""

    outputs: dict[str, Any]
    usage: dict[str, Any] | None
    elapsed_ms: float
    summary_line: str
    meta: dict[str, Any]
    warnings: list[str] = field(default_factory=list)


class MediaProvider(ABC):
    """Abstract base class for pluggable media providers."""

    name: str
    api_key_env: str
    default_api_base: str

    @abstractmethod
    def plan(
        self,
        capability: str,
        verb: str,
        spec: ModelSpec,
        params: dict[str, Any],
        *,
        api_base: str | None = None,
    ) -> ExecutionPlan:
        """Validate inputs, build API payload(s), and estimate cost offline (no network, no key)."""

    @abstractmethod
    def execute(
        self,
        plan: ExecutionPlan,
        *,
        api_key: str,
        timeout: float,
    ) -> ExecutionResult:
        """Run the planned call(s), write media outputs to disk, and return structured metadata."""
