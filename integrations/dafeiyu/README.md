# 大肥鱼 × Chubbyfish

把我们的姿态模型接进 [QCYTSN/dsh-dafeiyu](https://github.com/QCYTSN/dsh-dafeiyu)：鱼的气泡里多一行「人格 设边界/拒绝（set_boundary） 35% · defensive」，动画与任务状态不变。

## 文件

| 文件 | 作用 |
|---|---|
| `persona-bridge.mjs` | 调 sidecar `/v1/decide`，把结果追加到 `state`/`pulse` 的 `detail`；sidecar 不可用时静默跳过 |
| `patch-plugin.mjs` | 给已安装的 pet 包打 6 个锚点补丁；锚点必须唯一匹配，写 `.bak` |
| `test-bridge.mjs` | 纯 Node 断言，不需要 DSH |

## 用法

```powershell
node test-bridge.mjs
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
