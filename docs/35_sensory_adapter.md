# Sensory World 适配器（跨仓库）

状态：显式桥接  
日期：2026-12-02  
代码位置：`D:\Sensory\sensory\adapter.py`

## 1. 链路

```text
Sensory World
  → sensory.adapter
  → POST 127.0.0.1:8767 /v1/observations
  → Chubbyfish observation host
  → 调用方 drain
  → POST 127.0.0.1:8765 /v1/decide
```

不是自动接入：

```text
core 不轮询 host
adapter 不调用 /v1/decide
Sensory person_id 不映射 user_id
```

## 2. 转换

Sensory `Observation`：

```text
modality face / voice / fusion
person_id p_...
confidence
content
```

转成：

```json
{
  "schema": "chubbyfish.observation.v1",
  "source": "sensory.face",
  "modality": "face",
  "content": {"sensory_person_id": "p_...", "backend": "..."},
  "person_claim": {"person_id": "p_...", "confidence": 0.99},
  "consent": "explicit",
  "retention": "ephemeral",
  "untrusted": true
}
```

## 3. 运行

```powershell
cd D:\Sensory
python -m sensory.adapter `
  --db sensory.db `
  --host http://127.0.0.1:8767 `
  --session-id mao `
  --image D:\path\alice.jpg
```

## 4. 结果

host 队列：

```json
{"ok": true, "session_id": "mao", "queued": 1}
```

之后调用方：

```text
GET /v1/observations?session_id=mao
POST /v1/decide {"observations":[...]}
```

## 5. 边界

```text
adapter 只发送派生观察
不发送原始图片/音频
不写 core DB
不改 affect / memory
```

Sensory 的 `person_id` 是外部身份，不等于 Chubbyfish `user_id`。
