# 81. Memory anchors, safety guards and progressive views

Status: implemented (P0/P1 subset of the agy-palace comparison).

## What changed

### 1. Exact anchors

`chubbyfish/memory/anchors.py` extracts conservative technical anchors:

```text
Windows/Unix/relative paths
URLs
backticked commands
error codes
versions
hex IDs
filenames
IPs
ports after 端口/port
```

Only SHA-256 prefixes are stored:

```json
{"anchor_hashes": ["..."]}
```

The plaintext stays in the encrypted memory text.

Anchors:

```text
survive compression
can match even when token overlap is zero
boost activation
do not replace ACT-R
```

### 2. Safety guards

New memory field:

```json
{"safety_guard": true}
```

If a safety-guard row has relevance/anchor relevance:

```text
it is selected regardless of activation probability
it is ordered before ordinary memories
it is marked [安全约束] in rendered prompts
```

Stored in the HMAC preimage for new rows.

### 3. Progressive views

`chubbyfish/memory/views.py` renders the same row as:

```text
L0  signpost: memory id + behavior + safety marker
L1  bounded essence (default 240 chars in prompts)
L2  full text
```

The row remains the single source of truth; views are projections, not copies.

Config:

```json
{"memory": {"view_depth": "L2"}}
```

`L2` remains the default for backward compatibility.  Set `L1`/`L0` to reduce
injected prompt length.

### 4. Service API

`memory_admit` now accepts:

```json
{"anchors": ["out/plugin_sessions.db"], "safety_guard": true}
```

## Tests

```text
anchor extraction and hashing
anchor persistence and HMAC verification
exact-anchor recall without lexical overlap
safety guard through activation probability
L0/L1/L2 progressive views
```

Suite: 532 passed.

## Not done yet

```text
no FTS5/CSR index (O(n) scan remains)
no standalone benchmark harness for anchors
no UI panel
safety forcing is implemented in activated recall
no automatic candidate inbox
```
