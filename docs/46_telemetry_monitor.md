# 心智引擎监控面板

状态：本地只读监控  
日期：2026-12-02

## 0. 随开发栈自启动

`scripts/start_stack.ps1` 默认会启动 8780 监控：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start_stack.ps1
```

不启动监控：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start_stack.ps1 -NoMonitor
```

启动并打开 App 窗口：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start_stack.ps1 -OpenMonitor
```

停止时也会关闭 8780。

## 1. 启动

```powershell
python -m integrations.monitor.server `
  --port 8780 `
  --session-id pet:main `
  --personality chubby_ab
```

打开：

```text
http://127.0.0.1:8780/
```

## 2. 数据来源

监控服务器只调用：

```text
GET /v1/telemetry?session_id=...&personality=...
```

它**不调用** `/v1/decide`，因此不会：

```text
增加 turn
改变 affect
写 audit
污染实验
```

## 3. 曲线

浏览器每 2 秒采样一次，保留 120 个点：

```text
约 4 分钟窗口
```

横轴使用真实时间戳，不是等距点。

超过 10 秒没有采样时，曲线会断开，不再把空白时间段画成连续恢复。

三组曲线：

```text
affect        valence / arousal
body          energy / sleep_debt / tension
relationship  trust / affection / patience
```

指标文字颜色与曲线一致：

```text
valence       蓝
arousal       粉
energy        绿
sleep_debt    黄
tension       红
trust         青
affection     紫
patience      浅绿
```

## 3.1 affect 基线

telemetry 同时返回：

```json
{"ref_valence": -0.3, "ref_arousal": 0.25}
```

OU 情绪应回落到基线，不是回到事件前的值。若曲线看起来“回到原值”，先检查：

```text
是否有会话重启 / 采样断档
是否被连续事件重新推满
是否只是被压缩的时间轴
```

## 4. 阈值

| 指标 | 低阈值 | 高阈值 |
|---|---:|---:|
| affect.valence | -0.8 | +0.8 |
| affect.arousal | — | 0.85 |
| body.energy | 0.2 | — |
| body.sleep_debt | — | 0.8 |
| body.tension | — | 0.8 |
| relationship.trust | 0.2 | — |
| relationship.affection | 0.1 | — |
| relationship.patience | 0.2 | — |
| relationship.fatigue | — | 0.8 |

越界指标以红色 chip 显示。

## 5. Telemetry 内容

只返回聚合值：

```text
traits
affect
body
relationship
last_decision
attention（无正文）
memory counts
audit last hash / timestamp
```

不返回：

```text
聊天原文
记忆正文
用户名
B站标题
系统音频转写
```

## 6. 失败行为

```text
sidecar 不可用
  → /api/telemetry 返回 502
  → 页面显示 offline
  → 不缓存假数据
```

## 7. 当前限制

```text
审计只报告 last_hash 是否存在
不每次轮询全量 verify_chain
曲线只在浏览器内存中
刷新页面会清空曲线
```

## 8. 后续

```text
服务端环形缓冲
SSE / WebSocket
阈值可配置
导出快照
```
