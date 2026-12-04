"""Fuzzy-trace theory (FTT) view layer (T-02).

Source rows remain the verbatim record. A consolidated row is the slower gist
trace. When a source row's verbatim window has passed, recall sees the gist
row marked ``reconstructed`` instead of the exact source row. Nothing is
written back to the source text.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def _expired(row: Dict[str, Any], current_turn: Optional[int]) -> bool:
    if current_turn is None:
        return False
    try:
        until = int(row.get("verbatim_until", -1))
    except (TypeError, ValueError):
        return False
    return until >= 0 and int(current_turn) > until


def apply_view(rows: List[Dict[str, Any]],
               current_turn: Optional[int]) -> List[Dict[str, Any]]:
    """Return recallable rows with FTT tracing applied.

    * expired verbatim sources are hidden when a gist row covers them;
    * expired sources without a gist are hidden (the exact trace is gone);
    * gist rows whose sources are all expired are copied with
      ``reconstructed=True``.
    """
    if current_turn is None:
        return list(rows)

    by_turn = {}
    for row in rows:
        try:
            by_turn[int(row.get("turn", -1))] = row
        except (TypeError, ValueError):
            continue

    visible: List[Dict[str, Any]] = []
    for row in rows:
        if row.get("kind") == "consolidated":
            sources = [by_turn.get(int(turn)) for turn in (row.get("source_turns") or [])]
            source_rows = [source for source in sources if source is not None]
            if source_rows and all(_expired(source, current_turn) for source in source_rows):
                copy = dict(row)
                copy["reconstructed"] = True
                visible.append(copy)
            else:
                visible.append(row)
            continue

        if _expired(row, current_turn):
            # The exact trace is no longer directly recallable.
            continue
        visible.append(row)
    return visible
