# 79. Web search worker and network.search

Status: implemented; live search not run because no search API key is set.

## Worker

```text
service/web_search_worker.py
```

Providers:

```text
brave   BRAVE_SEARCH_API_KEY
bing    BING_SEARCH_API_KEY
serper  SERPER_API_KEY
tavily  TAVILY_API_KEY
```

Run:

```powershell
$env:BRAVE_SEARCH_API_KEY = "..."
python -m service.web_search_worker `
  --provider brave `
  --query "DeepSeek" `
  --session-id mao `
  --count 5
```

Output:

```text
network.search observation
source = network.search
modality = network
untrusted = true
stimulus_class = third_party
```

Then Mao's next `/v1/decide` drains it into:

```text
【观察】
网络搜索：DeepSeek；...
```

## Boundary

```text
official search API only
no HTML scraping
no browser automation
no login/cookies
only titles, URLs, short snippets
untrusted
no direct trait/affect/memory write
```

## Tests

```text
brave response normalization
network.search observation validation
provider normalization
unknown provider rejected
missing key rejected
```

## Not done

```text
no search API key
no automatic intent detection in the bridge
no live search validation
```

## Next

```text
set a search API key
run one search
confirm it appears in Mao's observation
add intent routing ("搜一下/查一下")
```
