# 96. Production memory audit

Status: audit harness added and run against a temporary copy.

## Run

```powershell
python harness\memory_audit.py
```

No memory text is printed; the production file is copied to a temp directory
before loading.

## Result

```text
total rows        123
active             39
deleted            82
superseded          2
sessions           26
candidates          0
safety_guard active 0
anchor stored active 0
anchor computed active 0
L1 anchor missing   0
recall top1        38 / 39
recall top3        39 / 39
noise hits          0
pending conflicts   0
emotion knots       2
```

Top1 miss:

```text
memory_id ede6341a2b0645a8b7be9feb19cbf778 (turn 231)
```

The miss is still in top3, so the audit reports it separately rather than as a
complete recall failure.

## Interpretation

```text
no candidate backlog
no safety_guard rows yet
no technical anchors in current active memories
retrieval quality is good on current probes
two active emotion_knot memories exist
```

Safety-critical memories still need explicit `memory_flag`; the auditor does
not infer safety from tags or emotion.

## Remaining

```text
safety_guard coverage is zero -> manual review needed
FTS/CSR still intentionally not added
StructMem candidate_mode still intentionally off
```
