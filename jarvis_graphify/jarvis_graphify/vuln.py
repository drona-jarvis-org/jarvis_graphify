"""Library enrichment placeholder.

Internet-based version checks (PyPI) and live vulnerability lookups (OSV.dev)
are intentionally disabled in v1.0 — they will be added in the next release.

Library nodes are enriched entirely via the configured LLM backend in enricher.py,
which covers: WHAT / WHY / IMPACT / DECAY rating / known CVEs from training data.
"""
from __future__ import annotations

from .scanner import CodeNode


def enrich_imports(nodes: list[CodeNode], verbose: bool = False) -> None:
    """No-op in v1.0.

    Internet-based PyPI version checks and OSV.dev CVE lookups are coming in v1.1.
    Import nodes are already handled by enricher.enrich_nodes() via the LLM.
    """
    pass  # coming in v1.1: PyPI latest-version diff + OSV.dev live CVE feed
