# 95. Force-directed conflict graph

Status: implemented as an optional UI layout.

## UI

The candidate inbox has a layout selector:

```text
Two-column   (default)
Force        (deterministic spring/repulsion layout)
```

Force mode uses:

```text
repulsion between all candidate/active nodes
spring attraction along candidate-active and candidate-candidate edges
weak gravity toward canvas center
90 iterations, deterministic
```

Candidate-active edges remain solid; candidate-candidate edges remain dashed.
Node clicking still scrolls/highlights candidate cards or shows active text.

## Tests

`node --check` on the UI script; Python suite remains 540 passed.
