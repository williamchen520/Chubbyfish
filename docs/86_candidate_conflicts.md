# 86. Candidate conflict pre-screen

Status: implemented.

## What it does

`memory.candidate_conflicts(session_id)` compares each pending candidate with
active memories in the same session:

```text
Jaccard token overlap >= threshold (default 0.25)
```

It attaches:

```json
{
  "conflicts": [
    {
      "memory_id": "ep_...",
      "turn": 1,
      "overlap": 0.4,
      "kind": "possible_conflict"
    }
  ]
}
```

Kinds:

```text
possible_duplicate  high lexical overlap, no correction/negation cue
possible_conflict   overlap plus a cue such as 不是/没有/不再/更喜欢/改成/其实/但是/却/错了
```

This is a **lexical pre-screen**, not an NLI verdict.  It never auto-merges,
auto-promotes or auto-deletes.

## API

Listing candidates:

```http
POST /v1/memory/candidates
{"session_id": "mao", "limit": 100}
```

Each returned candidate includes `conflicts`.

Adding a candidate also returns the enriched candidate with `conflicts`.

## Tests

```text
active "用户喜欢短回复"
candidate "用户不喜欢短回复"
→ possible_conflict detected
```

Suite: 537 passed.

## Remaining

```text
no candidate UI
no NLI/LLM conflict judgment
no conflict graph between multiple candidates
```
