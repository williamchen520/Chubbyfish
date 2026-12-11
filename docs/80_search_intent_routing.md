# 80. Search intent routing

Status: implemented; live search waits for a provider key.

## Bridge

User text is checked for:

```text
搜一下 / 搜索一下 / 搜索 / 查一下 / 查一查 / 查查 / 找一下 / 帮我找
```

If matched:

```text
bridge
  -> POST /v1/web-search
  -> network.search observation
  -> /v1/decide observations
  -> 【观察】
```

If the endpoint returns 503 or the key is missing:

```text
固定回复：
我现在没有可用的搜索服务。
你可以把搜索结果的标题、摘要或链接发给我，我来帮你整理。
```

No LLM role-play is used for the missing-search branch.

## Search key

Default file:

```text
C:\Users\kokomi\.dsh\chubbyfish\search.key
```

Accepted:

```text
plain key
or JSON {"brave": "...", "serper": "..."}
```

Environment still wins:

```text
BRAVE_SEARCH_API_KEY
BING_SEARCH_API_KEY
SERPER_API_KEY
TAVILY_API_KEY
```

## Smoke without key

```text
用户：搜一下 DeepSeek
→ /v1/web-search HTTP 503
→ search_unavailable
→ 固定回复，不调用模型
```

## With key

```text
用户：搜一下 DeepSeek
→ search
→ network.search observation
→ decide
→ Mao 基于标题/摘要/URL 回答
```

## Tests

```text
search-intent extraction
bridge route syntax
service search with env key
service search with key file
missing key rejected
```

## Boundaries

```text
official search API only
no scraping
no browser automation
untrusted results
no automatic memory write
```
