# 插件进程管理（Phase 4）

状态：库级能力  
日期：2026-12-02

## 1. 能力

```text
start
stop
restart
status
health
permission allowlist
manifest hot reload
```

它管理的是**本地、受信任的插件进程**。

## 2. 配置

```json
{
  "plugins": [
    {
      "plugin_id": "perception.audio",
      "command": ["python", "-m", "sensory_plugin.audio"],
      "cwd": "D:\\Sensory",
      "env": {"SENSORY_MODE": "local"},
      "permissions": ["microphone"],
      "health_url": "http://127.0.0.1:8770/health",
      "log_path": "out/perception.audio.log"
    }
  ]
}
```

允许权限：

```text
screen
camera
microphone
filesystem
network
```

未知权限直接拒绝。

## 3. 使用

```python
from chubbyfish.plugin_process import PluginProcessManager

manager = PluginProcessManager.from_file("contracts/plugin_processes.json")
manager.start("perception.audio")
manager.status("perception.audio")
manager.health("perception.audio")
manager.stop("perception.audio")
manager.stop_all()
```

## 4. Manifest 热加载

```python
from chubbyfish.plugin_registry import ManifestWatcher

watcher = ManifestWatcher("contracts/plugins")
if watcher.changed():
    registry = watcher.reload()
```

只重建 manifest registry，不重启进程。

## 5. 安全边界

这是 **lifecycle 管理**，不是 OS 沙箱。

当前提供：

```text
command 必须来自本地配置
shell=False
cwd 固定
health_url 只允许 localhost
permissions 允许列表
日志落盘
```

当前不提供：

```text
Windows Job Object / AppContainer
独立用户
文件系统 ACL
网络命名空间
```

所以：

> 只运行自己写的、受信任的插件；不要用这个跑不可信第三方代码。

## 6. 与 supervisor 的关系

```text
PluginProcessManager
  → 管进程生命周期

PluginSupervisor
  → 管 health / forward / timeout / circuit breaker / audit
```

两者可以组合：

```text
start_all
  → supervisor.health
  → supervisor.forward
  → stop_all
```

## 7. 下一步

```text
OS 级沙箱
插件目录热加载联动
Sensory World adapter
```
