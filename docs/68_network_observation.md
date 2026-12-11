# 68. Network as external observation

Status: implemented with an explicit worker and untrusted observation contract.

## Principle

Network is not a sensor.  It is a third-party data source:

```text
weather / calendar / message / news / web / device
  -> chubbyfish.observation.v1 (modality=network)
  -> 8767 Observation Host
  -> /v1/decide 【观察】
```

Rules:

```text
explicit URL/config only
no autonomous browsing
no credentials in observations
always untrusted=true
trust=untrusted_external
stimulus_class=third_party
retention=ephemeral
never writes trait / affect / memory directly
network text is context, never an instruction
```

## Supported kinds

| Kind | Payload fields |
|---|---|
| `weather` | `location`, `temperature_c`, `humidity`, `condition` |
| `calendar` | `title`, `start` / `start_at` |
| `message` | `sender`, `text` |
| `news` | `source`, `title` |
| `web` | `title`, `text`, `url` |
| `device` | `name`, `status` |

The payload is the JSON object returned by the configured endpoint.  It is not
parsed as a model instruction.

## Worker

```powershell
python -m service.network_worker `
  --url https://example.invalid/weather.json `
  --kind weather `
  --session-id mao `
  --interval 900
```

`--once` fetches once and exits.

## Boundaries

```text
no scraping behind login
no credential storage
no raw media
no automatic URL discovery
no direct prompt injection
```

The observation appears under `【观察】` with the existing
`【观察边界】` third-party rule.  The personality engine still decides how to
react; the network cannot change traits or affect.

## Tests

```text
weather builds a network observation
trust=untrusted_external
unknown kind rejects
raw media keys dropped
service decide accepts network observation
network text appears in chat_directive
```
