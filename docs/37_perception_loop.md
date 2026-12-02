# 感知回路（自动 drain）

状态：已接入开发实例  
日期：2026-12-02

## 1. 链路

```text
Sensory / adapter
  → POST 8767 /v1/observations
  → host 队列
  → core /v1/decide 自动 drain
  → attention / prompt
```

## 2. 开启

启动 sidecar 时指定：

```powershell
python -m service.app `
  --port 8765 `
  --observation-host http://127.0.0.1:8767
```

或环境变量：

```powershell
$env:CHUBBYFISH_OBSERVATION_HOST = "http://127.0.0.1:8767"
$env:CHUBBYFISH_PLUGIN_TOKEN = "..."
```

关闭：

```powershell
python -m service.app --no-observation
```

## 3. 行为

每次 `/v1/decide`：

```text
drain host for session_id
  → merge with payload.observations
  → validate
  → observation percepts
  → prompt 【观察】
```

返回：

```json
{
  "observations": [...],
  "perception_loop": {
    "enabled": true,
    "host": "http://127.0.0.1:8767",
    "last_count": 1,
    "last_error": ""
  }
}
```

## 4. 失败

```text
host 不可用
  → 1.5s 超时
  → 返回 []
  → 对话继续
  → perception_loop.last_error 记录
```

不会因为 host 挂了阻断心智引擎。

## 5. 边界

```text
adapter 仍然显式触发
host 队列 TTL 300s
core 不主动截图/录音
core 不自动生成回复
```

这一步只是把“已有的 observation”在决策时自动拉进来。

## 6. 冻结

Mao 8766 是冻结副本，不启用这个参数。

主开发实例：

```text
8765 + observation-host 8767
```

## 7. 测试

```text
ObservationClient drain
fail-open
token
service auto-drain
prompt 【观察】
```
