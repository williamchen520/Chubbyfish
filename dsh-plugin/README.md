# dsh-plugin-chubbyfish

DSH Host 插件：把 Chubbyfish sidecar 的决策、解释、审计暴露成三个模型工具。

- 包清单：`package.json`（`dsh.bundle.patch`）
- 插件入口：`index.js`（`defineTool` 来自 `@deepseek-ai/dsh-tools`）
- 无 DSH 依赖的 HTTP 客户端：`lib/client.js`，可用 `node test-client.mjs` 单独冒烟
- 安装：DSH 的 **Plugins** → **Add plugin** → 选择本目录；或 `plugin_manager` 的 `install_bundle`，target 为本目录绝对路径

运行前先启动 sidecar：

```powershell
python -m service.app --port 8765
```

说明与限制见 `docs/DETAIL.md`。
