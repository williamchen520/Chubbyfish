# 插件进程 Containment（Phase 5）

状态：Windows Job Object 封装  
日期：2026-12-02

## 1. 能力

```text
kill-on-job-close
process memory limit
active process limit
```

用于限制本地受信任插件进程。

## 2. 配置

```json
{
  "sandbox": {
    "enabled": true,
    "memory_mb": 512,
    "max_processes": 4
  },
  "plugins": [
    {
      "plugin_id": "perception.audio",
      "command": ["python", "-m", "sensory_plugin.audio"],
      "cwd": "D:\\Sensory",
      "permissions": ["microphone"],
      "health_url": "http://127.0.0.1:8770/health"
    }
  ]
}
```

## 3. 行为

```text
start
  → CreateJobObject
  → SetInformationJobObject
  → Popen
  → AssignProcessToJobObject

stop
  → TerminateJobObject
  → close job
```

如果 Job Object 创建/绑定失败：

```text
终止刚启动的进程
返回 sandbox unavailable
```

## 4. 限制

```text
Windows only
Assign 发生在 Popen 之后，存在极短 race
不是完整沙箱
```

仍未提供：

```text
文件系统隔离
网络隔离
独立用户
AppContainer
```

所以：

> 只运行自己写的插件，不要把 Job Object 当安全边界。

## 5. 代码

```text
chubbyfish/plugin_sandbox.py
chubbyfish/plugin_process.py
```

## 6. 测试

```text
Job Object 创建/绑定
sandboxed start/stop
状态里 sandbox=true
```

测试只启动休眠进程，不访问摄像头/麦克风。
