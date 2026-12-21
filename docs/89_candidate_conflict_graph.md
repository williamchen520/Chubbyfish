# 89. Candidate conflict graph

Status: implemented as a local canvas in the candidate UI.

## UI

```text
http://127.0.0.1:8766/memory/ui
```

The canvas shows:

```text
left:  pending candidates
right: active memories that conflict with them
edges: possible_conflict (orange) / possible_duplicate (blue)
label: overlap value
```

The API supplies `other_text` on each conflict so the graph can label the active
target without a second request.

## Limits

```text
simple two-column layout, no force-directed physics
no click-through navigation
no candidate-to-candidate edges
no graph export
```

## Tests

```text
conflict entry includes other_text
```

Suite: 538 passed.
