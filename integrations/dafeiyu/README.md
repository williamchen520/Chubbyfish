# 大肥鱼 × Chubbyfish

把我们的姿态模型接进 [QCYTSN/dsh-dafeiyu](https://github.com/QCYTSN/dsh-dafeiyu)：鱼的气泡里多一行「人格 设边界/拒绝（set_boundary） 35% · defensive」，动画与任务状态不变。

## 文件

| 文件 | 作用 |
|---|---|
| `persona-bridge.mjs` | 调 sidecar `/v1/decide`，把结果追加到 `state`/`pulse` 的 `detail`；sidecar 不可用时静默跳过 |
| `animation-map.mjs` | 影子映射：behavior → dafeiyu `state/activity`，附 `apply` 守卫；不改实际动画 |
| `preview-animation.mjs` | 干跑映射表，打印不同 host 状态下的计划 |
| `patch-plugin.mjs` | 给已安装的 pet 包打 6 个锚点补丁；锚点必须唯一匹配，写 `.bak` |
| `test-bridge.mjs` | 纯 Node 断言，不需要 DSH |
| `animation-map.test.mjs` | 映射与 host 冲突守卫的 Node 测试 |

## 动画原型：影子模式

当前只把计划挂在 `message.persona.animation`，helper 会忽略未知字段，所以**动画不会变**。

| behavior | state | activity | apply |
|---|---|---|---|
| `deliberate` / `probe` | `THINKING` | — | host 空闲才可应用 |
| `tool_report` | `WORKING` | `using-tool` | host 空闲才可应用 |
| `terse` | `IDLE` | — | host 空闲才可应用 |
| `handoff` | `WAITING` | — | host 空闲才可应用 |
| `soothe` / `banter` / `set_boundary` | — | — | 只走气泡 |

没有 `soothe`、`banter` 专用 clip；`set_boundary` 也不映射到 `ERROR`（那是任务失败）。`head_pat` / `poke` 是本地点击动作，不在协议里，不能由 persona 触发。

```powershell
node preview-animation.mjs
node preview-animation.mjs --json
```

## 上游正式协议

PR [#106](https://github.com/QCYTSN/dsh-dafeiyu/pull/106) 已推进到正式 `PERSONA` 消息：

- `protocol.js` 增加 `persona` kind 与 `animation.state` 校验；
- `personaAnimate` 默认 `false`，开启后 helper 只在 `IDLE` 时播放 `ttlMs` 短脉冲；
- `soothe/banter/set_boundary` 仍只走气泡；
- 本目录的 `animation-map.mjs` 是不装补丁时的影子预览，两者映射保持一致。

## 用法

```powershell
node test-bridge.mjs
node --test animation-map.test.mjs
node patch-plugin.mjs --package "$env:USERPROFILE\.dsh\profiles\desktop\node_modules\dsh-dafeiyu" --dry-run
node patch-plugin.mjs --package "$env:USERPROFILE\.dsh\profiles\desktop\node_modules\dsh-dafeiyu" --apply
```

然后重启 DSH，在插件设置里打开「气泡显示人格姿态」，并保证：

```powershell
python -m service.app --port 8765
```

## 回滚

```powershell
Copy-Item "$pkg\src\plugin.js.bak" "$pkg\src\plugin.js" -Force
```

## 注意

- 补丁针对 `dsh-dafeiyu@0.1.23`；升级后锚点可能失效，重跑会拒绝打补丁而不是写坏文件。
- 代码 MIT；角色素材另有 `ASSET_LICENSE.md`，对外分发前核对。
- 设计细节与限制见 `docs/17_大肥鱼接入.md`。
