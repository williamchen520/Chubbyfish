# 与上游桌宠代码的隔离边界

## 结论

- **模型、记忆、审计**全部在 Chubbyfish 自己的仓库与 sidecar 里；
- 上游 `dsh-chatting-pet` 的源码**没有**复制进本仓库；
- 本仓库只保留一个**兼容 shim**，用于在用户本机把 `chat_directive` 注入已安装的桌宠包。

## 这个 shim 具体做什么

`patch-chatting-pet.mjs`：

1. 读取用户已安装的 `<pkg>/lib/index.js`；
2. 只替换**我们之前注入的** `POSITIVE / textFeedback / chubbyAnchor` 块；
3. 写入前保留 `index.js.bak`；
4. 锚点必须精确匹配一次，否则拒绝修改；
5. 不复制、不打包、不再分发修改后的 `lib/index.js`。

因此：

- 本仓库不含上游 `lib/index.js`；
- 本仓库不重新发布上游包；
- 修改只发生在用户本机、可回滚、版本固定。

## 许可证

- `dsh-chatting-pet` 0.3.3：MIT，**Copyright (c) 2026 PC2005-cloud**；
- `dsh-dafeiyu`：MIT（补丁仅通过 PR / patch 方式提供）；
- 本仓库：MIT，**Copyright (c) 2026 Chubbyfish contributors**。

本仓库的适配器是独立实现，只通过 HTTP 调用 sidecar；不包含上游源码，也不把上游源码作为本仓库的衍生作品分发。

## 版权声明是否被保留

- shim **不修改**上游的 `LICENSE`；
- shim **不修改**上游 `package.json` 的 `license` / `version` 字段；
- shim 只改 `lib/index.js`，且保留 `index.js.bak`；
- 本仓库的 `THIRD_PARTY_NOTICES.md` 同时列出上游版权人和本仓库版权人，二者是独立作品。

## 使用约束

- 升级桌宠后必须重新跑 `ensure-patch.mjs --check`；
- 不要把修改后的 `lib/index.js` 提交到任何仓库或再分发；
- 需要干净环境时，直接用 `index.js.bak` 回滚，或重装上游包；
- 如果上游提供正式扩展点，优先使用扩展点，删除本 shim。

## 长期方向

- 上游 `personaAnchor` 配置 / 回调；
- 或 DSH `agent/pre-step` 注入；
- 两者任一落地后，本目录的 patch 只保留为历史兼容，不再作为推荐接入方式。

## 上游 PR

已提交一个 docs-only PR：

- <https://github.com/flhy666/dsh-chatting-pet/pull/3>

只新增 `CHUBBYFISH.md`，介绍可选心智/感知层；不修改上游运行时代码。
