# 插件 Supervisor（Phase 3）

状态：库级能力，未自动接入  
日期：2026-12-02

## 1. 角色

```text
Chubbyfish / caller
  → PluginSupervisor
  → 本地插件 HTTP endpoint
```

它只做：

```text
health
forward
timeout
circuit breaker
versioned audit
```

不做：

```text
启动插件进程
加载插件代码
改 core 状态
```

## 2. Endpoint 配置

```json
{
  "plugins": [
    {
      "plugin_id": "perception.audio",
      "base_url": "http://127.0.0.1:8770",
      "health_path": "/health",
      "observe_path": "/v1/observations",
      "timeout_s": 3,
      "permissions": ["microphone"]
    }
  ]
}
```

只允许：

```text
127.0.0.1
localhost
::1
```

拒绝公网 endpoint。

## 3. 使用

```python
from chubbyfish.plugin_supervisor import PluginSupervisor

supervisor = PluginSupervisor.from_file(
    "contracts/plugin_endpoints.json",
    audit_path="out/plugin_supervisor.jsonl",
)

supervisor.health("perception.audio")
supervisor.forward("perception.audio", "session", observation)
supervisor.status()
```

## 4. 熔断

```text
默认 threshold = 3
默认 cooldown = 30s

closed
  → 正常调用

open
  → 直接拒绝，不发请求

half-open
  → 放行一次探测
  → 成功回 closed
  → 失败回 open
```

## 5. 审计

每行：

```json
{
  "at": "2026-12-02T12:00:00+0800",
  "plugin_id": "perception.audio",
  "plugin_version": "0.1.0",
  "action": "forward",
  "outcome": "ok",
  "latency_ms": 12.4,
  "error": ""
}
```

用于实验归因：

```text
哪个插件
哪个版本
是否超时
是否熔断
```

## 6. 边界

```text
supervisor 是库，不是常驻服务
不自动启动插件
不自动把 observation 送进 core
```

需要 caller 明确：

```text
health → forward → 收集结果
```

## 7. 下一步

```text
插件进程启动/停止
权限沙箱
插件目录热加载
Sensory World 作为插件接入
```
