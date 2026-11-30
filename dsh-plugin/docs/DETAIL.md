# Chubbyfish personality policy

在模型动笔之前先决定「这一轮用什么姿态」，再把姿态与风格系数作为翻译契约交给模型。模型不拥有人格解释权，只负责把姿态说成自然语言。

## 功能

| 工具 | 用途 |
|---|---|
| `chubbyfish_decide` | 决定本轮行为姿态（八选一的概率采样），返回姿态、概率、风格系数与执行指令 |
| `chubbyfish_explain` | 解释某个场景下各分支 logit 的构成（base / trait / affect 的精确加和） |
| `chubbyfish_audit` | 查看本会话最近的决策记录 |

姿态池：斟酌、直述、追问、安抚、闲聊、工具汇报、设边界、转交。

## 前置条件

本插件不内置人格模型，必须同时运行 Chubbyfish sidecar：

```powershell
python -m service.app --port 8765
```

健康检查：`GET http://127.0.0.1:8765/v1/health`。

## 使用

安装后，模型会在回答前调用 `chubbyfish_decide`，把用户消息交给策略层。返回示例：

```
[Chubbyfish] posture=set_boundary（设边界/拒绝） p=35.0%  turn=6
scenario=user_hostility  route=hostility/0.86  top: set_boundary=35.0%  soothe=17.0%  deliberate=13.0%
style: warmth×0.92 energy×1.68 verbosity×0.88 directness×1.07 caution×1.13

【行为姿态】设边界/拒绝（set_boundary）
【执行要求】用一句话说明边界与原因，给一个替代方案；不指责、不长篇解释、不为拒绝反复道歉。
【风格系数】warmth×0.92，energy×1.68，verbosity×0.88，directness×1.07，caution×1.13（只影响措辞与篇幅，不改变姿态）
【边界】只实现本姿态；不得自行切换语气、不得补充未给出的结论。
```

插件激活时会向新会话注入一次提示，说明该工具的存在与用法。此后由模型按需调用。

## 配置

在插件行的 `config` 中调整（见 `cordis.patch.yml`）：

| 字段 | 默认 | 说明 |
|---|---|---|
| `baseUrl` | `http://127.0.0.1:8765` | sidecar 地址 |
| `personality` | `chubby_calm` | 默认人格 id，可被单次调用覆盖 |
| `timeoutMs` | 8000 | 请求超时 |
| `failOpen` | true | sidecar 不可用时返回说明而不是让工具调用失败，避免人格层拖垮对话 |

## 工作方式与限制

- 当前是**工具模式**：模型先调用策略工具，再按指令生成。决策仍然发生在模型之外（采样、概率、审计都在 sidecar），但调用动作由模型发起。
- 目标形态是 **`agent/pre-step` 重写**：在模型看到消息之前完成决策并直接改写进入该步的上下文，模型完全退出这个环节。该 waterfall 的签名需要对着运行中的 Harness 确认后再落地，本版本的 `index.js` 注释里标了这一点。
- 会话 id 优先取 agent 的 session id；取不到时回退为 `dsh-shared`，此时多个会话会共享人格状态。
- sidecar 默认只绑 127.0.0.1，没有鉴权；对外暴露前需要自行加 token 与限流。
- 审计与逐分支概率落在 sidecar 的 `out/audit.jsonl`，插件只读最近记录。

## 验证状态

- `lib/client.js` 已用 Node 直连 sidecar 做过 decide / explain / audit 冒烟（`node test-client.mjs`）。
- 插件安装后的实际调用、图标与详情页渲染，需要在 DSH 中安装后验证；本仓库不声称已完成该步。
