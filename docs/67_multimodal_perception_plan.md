# 67. Multimodal perception plan

Status: A–G implemented; Sensory face/voice adapter included; real thermal/tactile hardware out of scope.

## Goal

Use only the signals we already have or can simulate:

```text
video   -> visual scene / face / motion
audio   -> prosody / environment / speaker
text    -> self-report
```

Do not pretend to measure true touch, skin temperature, ambient temperature or
pressure without a sensor.

## Phase table

| Phase | Task | Acceptance | Status |
|---|---|---|---|
| A | Observation contract: modality / channel / unit / confidence / TTL | mixed modalities normalize | done |
| B | Video-derived percepts | light, visual warmth, motion, gaze | done |
| C | Audio-derived percepts | prosody, noise, pause, laughter/sigh | done |
| D | Self-report path | temperature/touch/comfort from user text | done |
| E | Fusion + appraisal | comfort / overload / engagement / fatigue | done |
| F | Simulation harness | warm room vs noisy focus vs cold self-report | done |
| G | Sensory face/voice adapter | expression/prosody -> multimodal rows | done |
| G2 | `/v1/decide` consumes sensory observations | auto-drain from 8767; summary appended; safety suppresses it | done |
| H | Real thermal/tactile hardware | later |
| H | Hardware adapters | real thermal / touch / humidity sensors | later |

## Boundaries

```text
visual_warmth != temperature
color temperature != room temperature
vocal_warmth != social warmth
self-report outranks inference
no raw video/audio retained
no diagnosis
```

## API

```text
POST /v1/perception/fuse
{
  "observations": [
    {"modality": "visual", "channel": "light_cct_k", "value": 2700},
    {"modality": "audio", "channel": "noise_db", "value": 38},
    {"modality": "self_report", "channel": "comfort", "value": 0.8}
  ]
}
```

Returns percepts plus appraisal:

```text
visual_warmth
light_level
noise_level
vocal_arousal
engagement
fatigue
overload
comfort
self_report.temperature_c (only if self-reported)
```

## Tests

```text
unknown modality rejected
visual temperature is not invented
warm/quiet/slow -> higher comfort
noisy/fast -> higher overload
self-report overrides inferred comfort
service round-trip
```
