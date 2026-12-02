# 提示词所有权

状态：生效  
日期：2026-12-02  
范围：Chubbyfish `prompting.py`、Mao bridge `interaction-server.mjs`

---

## 1. 为什么要分所有权

Chubbyfish 负责：

```text
采样姿态
状态 / 情绪 / 关系 / 记忆
structured output
```

LLM 负责：

```text
把姿态实现成自然语言
```

两者之间的提示词可以由不同层拥有：

```text
Chubbyfish 实现层
宿主 / DSH 实现层
无实现层
```

直接删除提示词会让语言层失去姿态信息；因此提供开关，而不是硬删。

---

## 2. Chubbyfish 的 `prompting.mode`

配置位置：

```json
"prompting": {
  "mode": "full"
}
```

### `full`

当前行为：

```text
SYSTEM_CONTRACT
人格锚 / 自我 / 身体 / 情绪 / 注意 / 未来
行为姿态
执行要求
风格系数
相关记忆
```

### `state_only`

不输出人格散文，也不输出“你是……”系统契约，只输出结构化状态：

```text
【状态】{"behavior":"...","style":{...},"affect":{...},"states":{...},...}
```

适合：

```text
宿主已有自己的角色提示词
宿主希望自己决定语言风格
```

### `off`

```text
render_directive() -> ""
render_chat_anchor() -> ""
build_messages() -> 只有 user message
```

适合：

```text
纯行为/视觉测试
宿主完全接管语言层
对照实验的“无实现层”条件
```

默认：

```text
full
```

---

## 3. Mao bridge 的 `GHOST_PROMPT_MODE`

环境变量：

```text
GHOST_PROMPT_MODE=builtin | host | none
```

### `builtin`

使用 bridge 自带的系统提示词：

```text
“你是桌面 Live2D 角色……”
```

### `host`

使用宿主提供的提示词：

```powershell
$env:GHOST_PROMPT_MODE = "host"
$env:GHOST_SYSTEM_PROMPT = "你的角色设定……"
```

如果没有提供 `GHOST_SYSTEM_PROMPT`，就不发送 system message。

### `none`

不发送任何 system message，用于纯模型/对照测试。

默认：

```text
builtin
```

---

## 4. 当前默认

```text
Chubbyfish  prompting.mode       = full
Mao bridge  GHOST_PROMPT_MODE    = builtin
```

所以本次改动**不改变默认行为**。

---

## 5. 实验用法

```text
A  full       + builtin
B  state_only + host
C  off        + none
```

不要在同一段 30 天数据里切换，否则语言层变化会和心智引擎效果混在一起。

建议先跑 pilot，再决定是否做 B/C 对照。

---

## 6. 注意

```text
state_only 仍然包含 behavior / style / affect / states
off 不再给语言层任何姿态信息
```

如果使用 `off`，请确认宿主自己的提示词能承担角色实现，否则 Live2D 有表情，语言会变得通用。


## Identity in directive

`render_directive()` 现在直接包含 `【关于你】` 身份摘要。`render_chat_anchor()` 也单独包含同一摘要；不会只依赖工具层额外注入。
