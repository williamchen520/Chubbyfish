# 58. StructMem-style event binding for Chubbyfish

Status: optional layer implemented; not wired into `PersonalityEngine.step`.

This document adapts the useful parts of StructMem / LightMem without copying
its runtime dependency or its global state.  The decision engine remains the
only policy authority; this layer only changes how interaction memory is
written, consolidated and read.

## 1. Scope

In scope:

```text
event_id
factual / relational dual extraction
source timestamp
periodic cross-event summary
event reconstruction on recall
```

Out of scope:

```text
graph database
Qdrant
LLM-specific client
changing behaviour probabilities
changing traits, affect or relationship state
```

The code lives in:

```text
chubbyfish/memory/structmem.py
tests/test_structmem.py
```

## 2. Why it is additive

`PersonalityMemory.add()` now accepts four optional fields:

```python
event_id: str | None
entry_type: str | None       # "factual" | "relational"
occurred_at: str | None
source_message_id: str | None
```

Legacy callers pass none of them and their rows are unchanged.

The summary layer uses a separate file:

```text
out/memory_summaries.jsonl
```

It does not enter ACT-R activation, does not consume the per-session memory
cap, and can be deleted/rebuild without changing `personality_memory.jsonl`.

The new row fields are also included in the existing `payload_mac` preimage.
Legacy rows have no event fields, so their MAC preimage is unchanged; a
tampered `event_id` on a new row fails `verify()`.

## 3. Data shape

One interaction becomes one event:

```json
{
  "event_id": "sm_...",
  "source_message_id": "mao-001",
  "entry_type": "factual",
  "text": "主人答应帮阿微查资料",
  "occurred_at": "2026-12-04",
  "created_at": 1760000000.0,
  "turn": 12
}
```

The same `event_id` is shared by all fact/relation rows extracted from that
message.  This replaces StructMem's exact-timestamp join with an explicit key,
which is safer when two events happen in the same second.

Summary rows are separate:

```json
{
  "summary_id": "sms_...",
  "session_id": "s1",
  "text": "12 月初主人答应查资料，后来资料发到了邮箱。",
  "event_ids": ["sm_a", "sm_b"],
  "covered_event_ids": ["sm_a", "sm_b"],
  "seed_event_ids": ["sm_old"],
  "time_range": {"start": "...", "end": "..."},
  "version": 1
}
```

## 4. API

```python
from chubbyfish.memory import PersonalityMemory, StructMem

memory = PersonalityMemory("out/personality_memory.jsonl")

struct = StructMem(
    memory,
    extractor=extractor,       # optional; injected LLM or rule-based
    summarizer=summarizer,     # optional; injected LLM
    summary_window_seconds=3600,
    max_events_per_window=20,
    top_k_seeds=8,
    summary_k=3,
    min_events=2,
)
```

### 4.1 Record

```python
result = struct.record(
    session_id="s1",
    turn=12,
    text="谢谢，你帮我查资料",
    behavior="soothe",
    source_message_id="mao-001",
    occurred_at="2026-12-04",
)
```

`extractor(text)` returns either:

```python
{
  "factual": [
    {"text": "主人帮阿微查资料", "occurred_at": "2026-12-04"},
  ],
  "relational": [
    "阿微感谢主人",
  ],
}
```

or a plain list of strings/dicts for factual-only extraction.

If extraction fails or returns empty, the original text is stored as one
factual row.  This is deliberate: extraction must never lose the source turn.

Duplicate calls for the same `(session_id, turn, text)` return the existing
event instead of appending duplicate rows.

### 4.2 Consolidate

```python
result = struct.consolidate("s1")
```

The method:

1. groups active rows by `event_id`;
2. skips events already covered by a summary;
3. takes the oldest uncovered events inside one time window;
4. selects seeds **strictly earlier** than the buffer;
5. expands each seed to the whole event;
6. calls the injected summarizer;
7. appends one summary row.

There is no `GLOBAL_LAST_SUMMARY_TIME`.  Every instance derives its state from
the memory and summary files, so two sessions or two callers do not share a
cursor.

### 4.3 Recall

```python
result = struct.recall("s1", "资料", k=3)
text = struct.format_context(result)
```

`recall()`:

```text
PersonalityMemory.recall()
  -> base rows
  -> expand by event_id
  -> add matching cross-event summaries
```

The returned dictionary is:

```python
{"entries": [...], "summaries": [...], "query": "..."}
```

## 5. Correcting the LightMem issues

| LightMem issue | Chubbyfish adaptation |
|---|---|
| `retrieval_scope="global"` can seed from future events | seeds require `created_at < buffer_start` |
| module-global summary cursor | cursor derived from per-session summary rows |
| `source_id * 2` assumes alternating turns | explicit `event_id`; no sequence arithmetic |
| summaries built before offline update | summaries are separate and only cover committed rows |
| summary not invalidated when sources change | `covered_event_ids` is explicit; a future reconsolidation job can rebuild by deleting the summary file/rows |
| `user_only` drops assistant text | extractor receives the caller's exact text; caller decides which side to pass |
| no event object | `event_id` is the event identity |

The last point about invalidation is intentionally not automated in this
layer.  Invalidation belongs to the reconsolidation policy, not to the summary
writer.

## 6. Wiring points (do not change step)

### 6.1 After a decision

The service already has the raw user text and the decision record:

```python
# service/core.py, after engine.step(...)
if struct_cfg.enabled and payload.get("text"):
    struct.record(
        session_id,
        out.turn,
        payload["text"],
        behavior=out.behavior,
        source_message_id=payload.get("message_id"),
        occurred_at=payload.get("occurred_at"),
    )
```

This is a side effect after the decision; it cannot alter behaviour.

### 6.2 Sleep / idle maintenance

Call from the existing offline maintenance path, not from `step`:

```python
struct.summarize_all(session_id)
```

Recommended trigger:

```text
sleep action
or idle gap > memory.consolidation.gap_seconds
or after N new events
```

### 6.3 Prompt assembly

When a consumer needs long-horizon context:

```python
recalled = struct.recall(session_id, query, k=3)
context = struct.format_context(recalled)
```

Keep this text separate from the decision prompt.  It is a realisation-layer
input, not a policy input.

## 7. Suggested config

Not yet added to `contracts/config.schema.json`; add only when wiring starts.

```json
{
  "memory": {
    "structmem": {
      "enabled": false,
      "summary_window_seconds": 3600,
      "max_events_per_window": 20,
      "top_k_seeds": 8,
      "summary_k": 3,
      "min_events": 2,
      "max_summary_chars": 320
    }
  }
}
```

`enabled=false` by default.  The module is inert until a caller instantiates it.

## 8. Tests

```powershell
python -m pytest tests\test_structmem.py -q
python -m pytest tests\test_store.py tests\test_consolidation.py tests\test_activation.py -q
```

Covered now:

```text
fact + relation share event_id
occurred_at survives
duplicate record is idempotent
summary excludes future events
summary uses historical seed
summary is idempotent
recall expands event neighbours
```

## 9. Rollout

1. Keep the layer disabled; run tests only.
2. Add extraction/summarisation callables in the service, still disabled.
3. Enable recording for one session; verify row shape and audit.
4. Enable sleep consolidation; verify summaries against source events.
5. Enable recall in the realisation layer only.
6. Compare on a small Chinese temporal/multi-hop set before defaulting on.

## 10. Rollback

Because the layer is additive:

```text
delete out/memory_summaries.jsonl
stop calling struct.record()
legacy rows remain valid
```

No migration or engine rollback is required.
