# 87. Candidate memory inbox UI

Status: implemented; local read/action page.

## URL

```text
http://127.0.0.1:8766/memory/ui
```

The page is served without authentication but contains no memory data.  The
operator enters the sidecar bearer token in the page; the browser sends it to
the JSON APIs as `Authorization: Bearer ...`.

## Features

```text
session selector (default mao)
list pending candidates
show behavior / turn / memory id
show candidate conflicts with active memories
Promote button
Dismiss button
```

The token is kept only in `sessionStorage`; the session name is stored in
`localStorage`.  Memory text is rendered with `textContent`, not raw HTML.

## Security

```text
same-origin fetch only
CSP: default-src 'self'
no inline external scripts
no data embedded in the HTML
no auth bypass for /v1 APIs
```

The UI HTML itself is public because it contains no memory data.

## Tests

No new unit test count; live GET verified.  Existing suite remains 537 passed.

## Remaining

```text
no edit-before-promote
no multi-select
no conflict graph visualization
```
