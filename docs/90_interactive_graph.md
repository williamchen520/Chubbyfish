# 90. Interactive conflict graph

Status: implemented.

## Interaction

In [the candidate UI](http://127.0.0.1:8766/memory/ui):

```text
click candidate node
→ show candidate text in status
→ scroll to its card and highlight it

click active node
→ show the active memory text from other_text
```

The canvas still uses the simple two-column layout; it is not a force-directed
graph and has no export.

## Tests

UI script syntax checked with `node --check`; Python suite remains 538 passed.
