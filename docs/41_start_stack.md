# 一键启动开发栈

状态：本地运维脚本  
日期：2026-12-02

## 1. 作用

DSH 重启后，原来的子进程会被结束。  
这个脚本恢复：

```text
8767  Observation Host
8765  Chubbyfish sidecar
8770  Sensory plugin（由 Plugin Daemon 启动）
     system audio worker（由 Plugin Daemon 启动）
8780  Telemetry monitor（只读）
```

## 2. 启动

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start_stack.ps1
```

脚本会：

```text
检查 8767/8765/8770 是否已监听
只启动缺失的进程
等待 3 秒
检查 /v1/health
打印 plugin daemon 状态
```

## 2.1 监控

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start_stack.ps1 -OpenMonitor
```

默认启动 8780，`-NoMonitor` 可关闭。

## 3. 不等待

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start_stack.ps1 -NoWait
```

## 4. 停止

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start_stack.ps1 -Stop
```

停止顺序：

```text
plugin-daemon
sidecar
observation-host
残留端口
```

## 5. 日志

```text
D:\Chubbyfish\out\stack\
  observation-host.*.log
  sidecar.*.log
  plugin-daemon.*.log
  *.pid
```

## 6. 注意

```text
脚本不会启动 Mao 8766
脚本不会修改 DSH
脚本不会自动开机启动
```

system audio 是否启动由：

```text
D:\Sensory\contracts\plugin_processes.json
```

决定。
