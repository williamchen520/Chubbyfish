# 插件 Daemon

状态：本地运维工具  
日期：2026-12-02

## 1. 作用

让外部插件进程由同一个 daemon 持有：

```text
start
health loop
状态文件
stop_all
```

它不属于 core，也不改变心智引擎。

## 2. 启动

```powershell
cd D:\Chubbyfish

python scripts\plugin_daemon.py `
  --config D:\Sensory\contracts\plugin_processes.json `
  --state D:\Chubbyfish\out\plugin_daemon.json `
  --interval 10
```

一次性检查：

```powershell
python scripts\plugin_daemon.py `
  --config D:\Sensory\contracts\plugin_processes.json `
  --once
```

## 3. 配置

```json
{
  "sandbox": {"enabled": true, "memory_mb": 1024, "max_processes": 4},
  "plugins": [
    {
      "plugin_id": "perception.sensory",
      "command": ["python", "-m", "sensory.plugin_server",
                  "--port", "8770",
                  "--media-root", "D:\\Sensory\\media",
                  "--observation-host", "http://127.0.0.1:8767"],
      "cwd": "D:\\Sensory",
      "permissions": ["camera", "microphone", "filesystem"],
      "health_url": "http://127.0.0.1:8770/health",
      "log_path": "D:\\Sensory\\out\\perception.sensory.log"
    }
  ]
}
```

## 4. 状态文件

```json
{
  "processes": {
    "plugins": [
      {"plugin_id": "perception.sensory", "state": "running", "pid": 159580}
    ]
  },
  "health": {
    "perception.sensory": {"ok": true, "status": 200}
  }
}
```

## 5. 生命周期

```text
daemon 启动
  → start_all
  → 持有 Windows Job Object

daemon 退出
  → stop_all
  → Job Object kill-on-close
```

所以 daemon 必须持续运行，插件才处于受控状态。

## 6. 自动重启

```text
--restart-max 5
--backoff-base 1
--backoff-max 60
```

规则：

```text
插件退出
  → 1s, 2s, 4s ... 退避
  → 最多 5 次
  → health 恢复后计数重置
```

状态文件包含：

```json
{"restart_attempts": {"perception.sensory": 0}}
```

## 7. 边界

```text
不改 core
不改 affect/memory
不自动把 observation 送进 decide
不自动启动 Mao
```

当前链路：

```text
daemon → 8770 Sensory plugin
       → 8767 observation host
       → 8765 /v1/decide auto-drain
```

## 7. 测试

```powershell
python -m unittest tests.test_plugin_daemon -v
```
