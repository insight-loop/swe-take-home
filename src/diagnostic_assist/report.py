"""Human-readable catalogue report: what a reviewer opens after each build."""

from __future__ import annotations

from collections.abc import Iterable

from .catalogue.model import FamilyCatalogue


def render_markdown(catalogues: Iterable[FamilyCatalogue]) -> str:
    out: list[str] = ["# Cause catalogue review", ""]
    for cat in catalogues:
        used = sum(c.n_cases for c in cat.causes)
        out += [
            f"## {cat.family}",
            "",
            f"{cat.n_cases} cases, {used} used as cause labels, {len(cat.excluded)} excluded. "
            f"Embedder `{cat.embedder}`, threshold {cat.merge_threshold:.2f}, extractor `{cat.extractor_version}`.",
            "",
            "| cause_id | support | cases | aliases | parts | types |",
            "| --- | ---: | ---: | --- | --- | --- |",
        ]
        for c in cat.causes:
            aliases = "; ".join(a.display for a in c.aliases)
            parts = ", ".join(f"{sku}×{n}" for sku, n in sorted(c.parts.items())) or "—"
            types = ", ".join(f"{t} {w:g}" for t, w in sorted(c.support_by_type.items()))
            out.append(f"| `{c.cause_id}` | {c.support:g} | {c.n_cases} | {aliases} | {parts} | {types} |")
        out += ["", "**Needs review**", ""]
        out += [
            f"- `{r.kind.value}` {' / '.join(r.subjects)} (distance {r.text_distance:.2f}): {r.note}" for r in cat.review
        ] or ["- nothing close to the threshold, no part/name disagreements"]
        out += ["", "**Excluded cases**", ""]
        out += [f"- {e.case_id} ({e.outcome}): {'; '.join(e.reasons)}" for e in cat.excluded] or ["- none"]
        out.append("")
    return "\n".join(out)
