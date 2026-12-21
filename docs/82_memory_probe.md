# 82. Memory probe and L1 enablement

Status: probe passed; Mao now renders memories at L1.

## Harness

```powershell
python harness\memory_probe.py
```

Runs against a temporary copy of the production memory file; never prints memory
text or queries, and does not mutate production.

## Result

```text
active memories        39
recall top1            38 / 39
recall top3            39 / 39
noise hits             0
L1 anchor missing      0
sessions               26
```

Synthetic probes:

```text
anchor recall          true
safety guard forced    true
L1 keeps anchor        true
```

## Config change

`contracts/personalities/mao.json`:

```json
"memory": {
  "view_depth": "L1"
}
```

L1 still:

```text
keeps safety_guard marker
backfills missing technical anchors
truncates ordinary prose to the view budget
```

L2 remains the full source and is available via memory API/audit.

## Test suite

```text
532 passed
```

## Remaining

```text
production memory has no safety_guard rows yet
production rows have no stored anchor_hashes (computed for new rows)
no FTS/CSR index yet
no memory UI
```
