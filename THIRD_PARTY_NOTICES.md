# Third-party notices

本仓库**不包含**任何第三方源代码（no vendored code）。所有实现为自写。

借鉴的公式与架构思想（非代码）：

- GAMYGDALA（MIT）—— 指数/几何衰减形式 `I(t+1)=I(t)·δ^Δt`，见 `chubbyfish/affect.py` 的半衰期参数化。
- FAtiMA Toolkit（Apache-2.0）—— appraisal → emotion → decision 的分层思路。
- Russell circumplex / Mehrabian PAD —— 二维情绪空间的维度选择。
- Mischel & Shoda CAPS —— if-then 条件剖面的形式化。
- VIVy（MIT）、SOTOPIA（MIT）、Persona-CAPS（NOASSERTION）—— 结构参考（动作先于文本、审计轨迹）。

完整清单、许可证与复用判断见 `docs/02_开源与许可证清单.md`。

依赖：

- Python（PSF License）
- numpy（BSD-3-Clause），仅路线 B 需要

## 桌宠集成

- `dsh-chatting-pet` 0.3.3（MIT，Copyright (c) 2026 PC2005-cloud）：**不 vendor 源码**。`integrations/chatting-pet/` 只包含独立适配器与兼容 shim；shim 在用户本机修改已安装包，保留 `.bak`，不重新分发修改后的 `lib/index.js`，也不删除上游的 `LICENSE` / `package.json` 元数据。详见 [`integrations/chatting-pet/ISOLATION.md`](integrations/chatting-pet/ISOLATION.md)。
- `dsh-dafeiyu`（MIT）：仅通过 fork 分支 / PR 提供补丁，不在本仓库复制其源码。
- 本仓库（Chubbyfish）：MIT，Copyright (c) 2026 Chubbyfish contributors。与上游是**独立作品**；适配器只通过 HTTP 调用 sidecar，不包含上游源码。
