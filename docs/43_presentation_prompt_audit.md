# 表现层 prompt 路径审计

状态：已审计并修复  
日期：2026-12-02  
范围：`dsh-chatting-pet` 表现层，不含 Chubbyfish 心智引擎与 Sensory 感知单元。

## 1. 审计对象

```text
runtime/electron-helper/voice-module.js
runtime/electron-helper/sprite.js
runtime/electron-helper/main.js
lib/index.js
lib/client.js
src/host/*
```

重点检查所有：

```text
hostRequest('/chat')
prompt / memoryBlock 拼接
recentChats 读取
```

## 2. 发现的问题

### P0：idle prompt 被当成用户输入

已修。

```text
【你脑子里的记忆】…
请从记忆或桌面上…
  → chubby-anchor
  → 被当成用户话术
  → attention / memory 污染
  → 负向 echo
  → set_boundary
```

修复：`chubby-anchor` 识别 synthetic prompt，改为控制文本。

### P0：task prompt 被当成用户输入

已修。

```text
【任务完成】…
【执行结果】…
  → 同样进入 memory
```

修复：控制文本：

```text
（任务完成）
```

### P1：执行器结果绕过 observation

已修。

原代码有 3 处直接：

```js
hostRequest('/chat', { text: '【执行结果】' + summary + ... })
```

现在改为：

```js
announceTask('executor', summary)
announceTask('bili', '已经在浏览器里打开 B 站并刷了刷首页')
```

统一走：

```text
taskObservation → 8767 → /v1/decide
```

### P1：recentChats 会重新带回 synthetic prompt

已修。

`recentChats()` 现在过滤：

```text
【你脑子里的记忆】
【可聊的素材】
【任务完成】
【执行结果】
【自己玩电脑】
请从记忆或桌面上
```

防止桌宠自己的指令再次被拼进 prompt。

## 3. 仍然保留的 `/chat` 调用

```text
announceTask()
  → 已走 observation

idle chat
  → 已发 screen / B站 / QQ / task observation
  → anchor 只收到控制文本

runSelfPlay()
  → 已发 self_play observation
  → prompt 不含窗口标题
  → anchor 只收到控制文本

用户主动聊天 / 语音
  → 本来就是用户输入，保留
```

## 4. 检查过但未发现问题的区域

```text
sprite.js
  右键菜单 / B站 / QQ / 自玩动作
  不直接构造 LLM prompt

main.js
  hostRequest 传输层
  不拼人格 prompt

lib/index.js
  用户聊天入口
  anchor 负责人格注入

lib/client.js
  sidecar HTTP 客户端
  不拼 prompt

src/host/*
  路由与会话状态
  不拼外部 prompt
```

## 5. 测试

```text
node --test integrations/chatting-pet/chubby-anchor.test.mjs
6 tests OK
```

覆盖：

```text
idle prompt → 控制文本
task prompt → 控制文本
真实 speaker prompt → 用户文本
纯提示块 → 空
```

## 6. 补丁链

```text
patch-chatting-pet.mjs
patch-observation-gateway.cjs
patch-observation-idle.cjs
patch-observation-executor.cjs
ensure-patch.mjs
```

`ensure-patch --check` 当前：

```text
index patched: true
module current: true
observation patched: true
screen/self-play patched: true
executor result patched: true
observation module current: true
ok: patch is current
```
