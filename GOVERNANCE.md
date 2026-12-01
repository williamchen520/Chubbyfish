# Chubbyfish 治理规则

状态：生效  
版本：1  
日期：2026-12-01  
范围：`chubbyfish/`、`service/`、`contracts/`、`docs/`、`tests/`

这份文档的目的不是增加流程，而是防止以后忘记：

```text
为什么有这个模块
它的边界是什么
什么情况下应该关掉它
什么证据能证明它错了
参数和状态应该在哪里
```

治理原则只有一句：

> **SDD 管“为什么做”，Falsify 管“怎么证明做对了”，Codemap 管“参数和模块在哪里”。**

---

## 1. 自适应 SDD

规格深度与改动影响半径成正比，而不是每个改动都写完整规格。

| 级别 | 改动 | 最低要求 |
|---|---|---|
| L0 | 文档、注释、图片 | 链接可用；不破坏生成脚本 |
| L1 | prompt、文案、小模块、纯函数 | 单元测试；参数进入 contracts |
| L2 | 状态、持久化、API、schema | 迁移；向后兼容；集成测试 |
| L3 | 决策、affect、情绪弧、关系、修复 | Falsification 卡；消融；kill switch；回滚说明 |

### 1.1 新状态四件套

任何跨轮或跨会话状态，必须同时有：

```text
owner
schema / migration
decay / clear policy
rollback
```

缺一项，不允许新增。

### 1.2 新行为机制必须有 kill switch

L3 机制必须能在配置中关闭，并且：

```text
enabled = false 时
  → 输出与引入前逐位一致
  → 不改变旧测试
```

### 1.3 常数外置

代码里不允许出现可调的行为阈值。所有可调参数进入：

```text
contracts/behavior_codemap.json
contracts/config.schema.json
contracts/personalities/*.json
```

### 1.4 不允许无证据的“更像人”

L3 机制必须有 Falsification 卡：

```text
Claim
Prediction
Measurement
Pass threshold
Kill criterion
Ablation
Rollback
```

没有卡，不进入稳定状态。

---

## 2. Codemap / 模块治理表

`contracts/module_registry.json` 是模块级事实源，登记：

```text
id
path
status
owner
blast_radius
inputs / outputs
contracts
tests
kill_switch
falsification
```

规则：

```text
每个 L3 模块必须有 kill_switch 和 falsification
每个 tests 路径必须存在
每个 kill_switch 必须能在 codemap 中解析
每个模块必须能从 path 找到实现
```

模块状态：

```text
experimental  允许快速变化，但必须有测试
stable        正常维护，必须满足本文件规则
legacy        只修 bug，不再扩展
deprecated    计划删除，禁止新增依赖
```

---

## 3. 变更流程

### L0

```text
改文档
跑链接/生成检查
提交
```

### L1

```text
改代码或配置
补单元测试
更新 codemap/schema
跑测试
提交
```

### L2

```text
写迁移
保留旧字段兼容
补集成测试
更新 README/schema
提交
```

### L3

```text
先写 Falsification 卡
再登记 module_registry
实现
开关默认值写清楚
补端到端测试
跑消融/对照
提交
```

---

## 4. Falsify 的最小要求

一个 L3 机制至少回答：

```text
如果它成立，观察量应该怎么变？
如果它不成立，哪个测试会失败？
关掉它，差异是否超过噪声？
什么结果说明应该删除它？
```

禁止：

```text
“感觉更自然”
“更像人”
“效果更好”
```

但没有指标、没有对照、没有失败条件。

---

## 5. 文档与图

```text
README 架构图
README 路由/决策图
docs/24_core_loop.md
docs/25_design_supplement.md
docs/26_emotion_arc_closure.md
```

图和 README 必须能由脚本重新生成：

```powershell
python scripts/make_diagrams.py
```

如果图是手工改的，必须同时改生成脚本，否则视为文档漂移。

---

## 6. 架构 JSON 是生成物

`docs/architecture.json` 从 `contracts/module_registry.json` 生成：

```powershell
python scripts/build_architecture.py
python scripts/build_architecture.py --check
```

规则：

```text
registry 是唯一事实源
architecture.json 不允许手改
CI 用 --check 阻止漂移
```

`layer` / `diagram_group` / `depends_on` 都在 registry 中维护。

## 7. CI 门禁

本地：

```powershell
python scripts/check.py
```

CI 在 `.github/workflows/ci.yml`，至少包含：

```text
governance_check.py
compileall
Python tests
Node tests
Node syntax
secret scan
```

`governance_check.py` 检查：

```text
module_registry 完整性
测试路径存在
L3 kill switch / falsification
README 测试计数
架构图 / 路由图存在
JSON 合约可解析
Falsification 卡字段完整
```

---

## 8. 例外与债务

历史模块可以标为 `legacy`，但：

```text
legacy 不享受“以后补”
legacy 不允许新增功能
legacy 改动必须至少补一个测试
```

治理不是一次性清理，而是防止债务继续增长。

---

## 9. 一句话检查表

提交前问自己：

```text
[ ] 这是 L0 / L1 / L2 / L3 哪一级？
[ ] 新状态有 owner / schema / decay / rollback 吗？
[ ] 新机制有 kill switch 吗？
[ ] 参数进 contracts 了吗？
[ ] 有测试或 Falsification 卡吗？
[ ] 图和 README 会漂移吗？
[ ] module_registry 更新了吗？
```
