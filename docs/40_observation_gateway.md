# Observation Gateway（B站 / QQ）

状态：P0 外部信息接入  
日期：2026-12-02

## 1. 目标

把 `dsh-chatting-pet` 的 B 站 / QQ 上下文从：

```text
raw text → system prompt
```

改成：

```text
raw text → chubbyfish.observation.v1 → 8767
         → /v1/decide 自动 drain
         → 【观察】
```

## 2. 改了什么

新增：

```text
integrations/chatting-pet/observation-gateway.cjs
integrations/chatting-pet/patch-observation-gateway.cjs
```

安装补丁：

```powershell
node integrations/chatting-pet/patch-observation-gateway.cjs `
  --package C:\Users\kokomi\.dsh\profiles\desktop\node_modules\dsh-chatting-pet `
  --apply
```

检查：

```powershell
node integrations/chatting-pet/ensure-patch.mjs --check
```

## 3. B 站

每个视频一条 observation：

```json
{
  "schema": "chubbyfish.observation.v1",
  "source": "bilibili",
  "modality": "text",
  "untrusted": true,
  "content": {
    "type": "video",
    "bvid": "BV...",
    "title": "...",
    "up": "...",
    "desc": "...",
    "url": "..."
  },
  "salience_hint": 0.35,
  "retention": "ephemeral",
  "consent": "explicit"
}
```

任务播报只发：

```text
【任务完成】B站的结果已作为观察上下文提供。
```

不再把标题拼进 prompt。

## 4. QQ

每条任务一条 observation：

```json
{
  "source": "qq",
  "content": {
    "type": "chat",
    "uid": "...",
    "lines": ["..."]
  },
  "untrusted": true,
  "salience_hint": 0.3,
  "retention": "ephemeral"
}
```

最多 8 行，每行 240 字符。

## 5. 安全边界

```text
B站标题 / QQ 文本一律 untrusted=true
不写入 memory
不改变 trait/affect
不直接执行标题里的指令
```

`untrusted` 内容只能作为上下文，不能作为 system instruction。

## 6. 失败行为

```text
8767 不可用
  → emit 失败
  → 任务仍然继续
  → 播报仍可走旧路径
```

即使 `taskFeedback=false`，B站/QQ 仍会先发 observation，再跳过播报。

不做静默伪造。

## 7. 未覆盖

```text
语音转写
屏幕 OCR
自玩结果
微信
```

这些仍走原有路径；下一阶段再接。
