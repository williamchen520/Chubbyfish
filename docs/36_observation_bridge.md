# Drain → Core 显式桥接

状态：可用  
日期：2026-12-02

## 1. 作用

一条显式命令完成：

```text
host 8767 drain
  → core 8765 /v1/decide
```

不轮询，不定时，不自动运行。

## 2. 使用

```powershell
python -m service.observation_bridge `
  --host http://127.0.0.1:8767 `
  --core http://127.0.0.1:8765 `
  --session-id mao `
  --text "你看到谁了" `
  --consent
```

需要：

```text
host 上已有 observations
core 8765 正在运行
```

## 3. 选项

```text
--peek        只读，不移除
--dry-run     只打印计划
--full        输出完整 decision
--out FILE    保存结果
```

Token：

```text
host: CHUBBYFISH_PLUGIN_TOKEN
core: CHUBBYFISH_TOKEN 或 ~/.dsh/chubbyfish/sidecar.token
```

也可以显式：

```text
--host-token-file
--core-token-file
```

## 4. 输出

```json
{
  "ok": true,
  "drained": 1,
  "sources": ["sensory.face"],
  "session_id": "mao",
  "behavior": "probe",
  "prompt_has_observations": true,
  "percepts": [
    {"kind": "observation", "text": "[face] person=p_..."}
  ]
}
```

## 5. 边界

```text
显式 --consent
不自动 drain
不自动写记忆
不映射 Sensory person_id → user_id
```

它只是把 host 队列里的 observation 交给 core 做一次 decide。

## 6. 失败

```text
host 不可用       → exit 1
core 不可用       → exit 1
缺少 --consent    → exit 2
HTTP 401/400      → exit 1，带错误摘要
```
