# 鲸鱼娘 × Chubbyfish（Phase A）

把 Chubbyfish 的姿态映射成 [dsh-whale-girl-live2d](https://github.com/Andersen216/dsh-whale-girl-live2d) 的本地控制指令。

## 隔离

上游克隆在：

```
D:\Chubbyfish\dsh-whale-girl-live2d
```

已写入 `.gitignore`，并由 `scripts/check_isolation.py` 检查，**不会进入本仓库**。这里只放适配器代码，不复制模型、贴图、动作。

## 映射

| behavior | mood |
|---|---|
| `deliberate` | `thinking` |
| `terse` | `neutral` |
| `probe` | `listening` |
| `soothe` | `shy` |
| `banter` | `playful` |
| `tool_report` | `reading` |
| `set_boundary` | `grumpy` |
| `handoff` | `neutral` |

覆盖规则：

- `safety < .3` → `alert`
- `fatigue > .7` → `sleepy`
- `anger > .55` → `grumpy`
- `sadness > .5` → `sad`
- `anxiety > .5` → `sweat`
- `joy > .5` → `happy` / `excited`
- `set_boundary` 固定 `grumpy`，不被高兴覆盖

只用 `mood`，不直接写 44 个 `expression`；动作只给 `banter` 发 `selfieQuick`。

## 用法

```powershell
node integrations/whale-girl/preview.mjs
node --test integrations/whale-girl/control-map.test.mjs
```

真实发送：

```js
import { createWhaleBridge } from "./integrations/whale-girl/bridge.mjs";

const bridge = createWhaleBridge();
const result = await bridge.apply({
  behavior: "set_boundary",
  sequence: ["set_boundary", "soothe"],
});
```

`bridge` 会：

- 读 `~/.dsh/dsh-live2d-pet-desktop.json` 的 `token` / `port`；
- 发 `x-dsh-pet-desk` 头；
- 超时 1.2s；
- 失败返回 `false`，不影响聊天。

## 限制

- 控制是“外部表演”，鲸鱼娘自己的 `session/event` 状态机可能在下一条事件覆盖它；
- 没有“安抚/设边界”专用动作，只能 mood + 气泡；
- 端口由 DSH 宿主决定，默认 3080，实际读 token 文件里的 `port`；
- 模型素材 CC BY-NC-SA 4.0，仅技术验证，不对外分发。
