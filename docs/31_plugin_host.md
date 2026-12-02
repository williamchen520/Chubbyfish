# 进程外 Observation Host（Phase 2）

状态：可运行  
日期：2026-12-02  
端口：`8767`

## 1. 角色

```text
插件 / 感知进程
  → POST /v1/observations
  → 独立 host 队列
  → 调用方 drain
  → /v1/decide observations
```

它不访问 Chubbyfish 状态：

```text
不写 DB
不改 affect
不写 memory
不加载插件代码
```

## 2. 启动

```powershell
python -m service.plugin_host --port 8767
```

带 token：

```powershell
$env:CHUBBYFISH_PLUGIN_TOKEN = "..."
python -m service.plugin_host --port 8767
```

## 3. API

### 健康

```http
GET /health
```

```json
{
  "ok": true,
  "mode": "out-of-process",
  "queue": {"sessions": 0, "items": 0, "ttl_seconds": 300},
  "plugins": 0
}
```

### 插件清单

```http
GET /v1/plugins
```

### 推入观察

```http
POST /v1/observations
{
  "session_id": "mao",
  "observation": {
    "schema": "chubbyfish.observation.v1",
    "source": "perception.audio",
    "modality": "audio",
    "started_at": "...",
    "content": {"transcript": "你好"},
    "consent": "explicit",
    "confidence": 0.8
  }
}
```

### 读取

```http
GET /v1/observations?session_id=mao
```

### 取走

```http
POST /v1/observations
{"session_id":"mao","action":"drain"}
```

### 清空

```http
DELETE /v1/observations?session_id=mao
```

## 4. 队列

```text
内存队列
TTL 300 秒
每 session 最多 64 条
drain 后删除
进程重启丢失
```

这不是持久记忆，只是感知中转。

## 5. 接入 core

调用方：

```text
GET /v1/observations?session_id=...
  → 取出 observations
  → POST /v1/decide {"observations": [...]}
```

目前不自动接入，避免感知在实验期间改变心智行为。

## 6. 下一步

```text
插件 supervisor
  health
  timeout
  circuit breaker
  插件版本审计
```
