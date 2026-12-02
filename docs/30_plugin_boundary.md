# 插件边界（Phase 1）

状态：契约与注册表  
日期：2026-12-02

## 1. 目标

把感知/模型从心智核心里拿出来，但不让插件改脑。

```text
插件 → Observation → Core
Core → attention / memory / affect
```

插件不能：

```text
改 trait
改 affect
改 relationship
直接写 memory
直接写 self_model
```

## 2. 契约

观察：

```text
contracts/observation.schema.json
```

插件清单：

```text
contracts/plugin_manifest.schema.json
```

代码：

```text
chubbyfish/plugin_api.py
chubbyfish/plugin_registry.py
chubbyfish/plugin_host.py
```

## 3. 观察格式

```json
{
  "schema": "chubbyfish.observation.v1",
  "source": "perception.audio",
  "modality": "audio",
  "started_at": "2026-12-02T11:00:00+08:00",
  "content": {"transcript": "你好"},
  "consent": "explicit",
  "confidence": 0.8,
  "salience_hint": 0.8,
  "retention": "ephemeral"
}
```

原始图片/音频不允许进入 core：

```text
image / audio / pixels / bytes / base64
  → 拒绝
```

## 4. 调用

`/v1/decide` 可以直接带插件观察：

```http
POST /v1/decide
{
  "session_id": "...",
  "personality": "mao",
  "text": "你听到了什么",
  "observations": [
    {
      "schema": "chubbyfish.observation.v1",
      "source": "perception.audio",
      "modality": "audio",
      "started_at": "...",
      "content": {"transcript": "你好"},
      "consent": "explicit",
      "confidence": 0.8,
      "salience_hint": 0.8
    }
  ]
}
```

结果包含：

```text
observations
percepts
chat_directive 中的【观察】
```

## 5. 插件清单

```json
{
  "plugin_id": "perception.audio",
  "version": "0.1.0",
  "capabilities": ["audio.capture", "asr"],
  "permissions": ["microphone"],
  "emits": "chubbyfish.observation.v1",
  "requires_core": ">=0.14,<1.0"
}
```

`GET /v1/plugins` 返回已注册清单和 host 状态：

```json
{
  "plugins": [],
  "host": {"mode": "in-process", "max_observations": 32, "plugins": 0}
}
```

当前 host 是进程内验证/转换层；只注册 manifest，不加载第三方插件代码。

## 6. 下一步

```text
Phase 2
  插件 host
  进程外感知
  插件健康/超时/熔断

Phase 3
  Sensory World 作为 perception.audio / perception.vision 接入
```

接入前仍然不改 core 的 affect/memory 所有权。
