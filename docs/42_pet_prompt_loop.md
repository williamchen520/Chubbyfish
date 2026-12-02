# 桌宠 idle prompt 回流修复

状态：已修复  
日期：2026-12-02  
备份：`out/plugin_sessions.db.bak-prompt-loop-2026-12-02`

## 1. 症状

长时间不主动说话后，桌宠连续输出：

```text
行，那我真不吭声了啊，你忙。
行，我不说话了，真不说了。再吭声算我输。
行，我不说了。再开口我是鱼。
```

## 2. 审计

`out/plugin_audit.jsonl`：

```text
turn 252  casual_chat  set_boundary  p=0.482
turn 254  casual_chat  set_boundary  p=0.484
turn 255  casual_chat  set_boundary  p=0.484
turn 256  casual_chat  set_boundary  p=0.478
turn 258  casual_chat  set_boundary  p=0.469
```

```text
events = []
scenario = casual_chat
affect.valence = -1.0
affect.arousal = 1.0
tension = 1.0
```

## 3. 根因

`chubby-anchor` 把桌宠 idle prompt 当成用户输入：

```text
【你脑子里的记忆】
请从记忆或桌面上正在做的事里挑一个具体的话题，主动跟主人开口……
```

`userUtterance()` 去掉 `【...】` 后，把后面的**指令文本**当成用户话术，送进 `/v1/decide`。

结果：

```text
指令文本 → attention / memory
  → 负向 echo
  → affect 推到 -1
  → set_boundary
```

不是长沉默事件，也没有 `long_silence`。

## 4. 修复

`chubby-anchor.mjs` 增加 synthetic prompt 识别：

```text
请从记忆或桌面上
你脑子里的记忆
可聊的素材
自己玩电脑
任务完成
执行结果
当前桌面
```

映射为控制文本：

```text
（安静了一会儿，主动找话题）
（自己玩电脑）
（任务完成）
```

不再把指令原文写入 memory / attention。

带真实 speaker label 的渲染 prompt 仍然正常提取：

```text
【...】主人：今天有点累
  → 今天有点累
```

## 5. 状态修复

已备份并清理 `pet:main`：

```text
removed_attention = 3
affect → valence 0.0 / arousal 0.25
last_behavior → probe
```

备份：

```text
out/plugin_sessions.db.bak-prompt-loop-2026-12-02
```

## 6. 测试

```text
node --test integrations/chatting-pet/chubby-anchor.test.mjs
6 tests OK
```

新增用例：

```text
idle prompt → 控制文本
task prompt → 控制文本
真实 speaker prompt → 用户文本
纯提示块 → 空
```

## 7. 边界

```text
不改上游 dsh-chatting-pet 源码
只改本地 anchor shim
ensure-patch 可重放
```
