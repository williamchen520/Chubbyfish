"""Human-readable candidate export helpers."""

from __future__ import annotations

from typing import Dict, Iterable, List


def render_candidates_markdown(rows: Iterable[Dict], session_id: str = "") -> str:
    rows = list(rows)
    lines: List[str] = [
        "# Chubbyfish Candidate Memories",
        "",
        f"session: {session_id or 'all'}",
        f"count: {len(rows)}",
        "",
    ]
    for index, row in enumerate(rows, start=1):
        lines.extend([
            f"## Candidate {index}",
            f"- memory_id: {row.get('memory_id', '')}",
            f"- turn: {row.get('turn', '?')}",
            f"- behavior: {row.get('behavior', '')}",
            f"- importance: {row.get('importance', '')}",
            "",
        ])
        conflicts = list(row.get("conflicts") or []) + list(row.get("peer_conflicts") or [])
        if conflicts:
            lines.append("### Conflicts")
            for item in conflicts:
                lines.append(
                    f"- {item.get('kind', 'related')} with {item.get('memory_id', '')} "
                    f"(overlap {item.get('overlap', '')})"
                )
                if item.get("other_text"):
                    lines.append(f"  other: {item['other_text']}")
            lines.append("")
        lines.extend(["### Text", "", str(row.get("text", "")), ""])
    return "\n".join(lines).rstrip() + "\n"
