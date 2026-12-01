# ADR 0001：记录架构决策

- 状态：Accepted
- 日期：2026-12-01
- 决策者：Chubbyfish maintainer
- 相关：`GOVERNANCE.md`、`contracts/module_registry.json`

## 背景

Chubbyfish 已经从一个“场景 → 姿态”的查表组件，长成包含自我、意图、他人模型、身体、情绪、注意、成长、价值、未来与情绪弧的小型心智引擎。

代码规模约 4 万行后，最容易丢失的不是实现，而是：

```text
为什么这样分层
为什么某个状态由引擎还是宿主拥有
为什么某个机制默认关闭
为什么某条影响必须限幅
```

只在聊天记录或 commit message 里保留这些信息，几个月后不可检索。

## 决策

采用轻量架构决策记录（ADR）：

```text
docs/adr/NNNN-<slug>.md
```

每条 ADR 至少包含：

```text
Status
Context
Decision
Consequences
Alternatives
```

只记录**难以逆转、会影响边界或状态所有权**的决策，不为每个函数写 ADR。

## 后果

好的：

```text
以后能查到“为什么不是另一种做法”
代码评审可以引用 ADR
Falsification 卡可以引用 ADR
```

代价：

```text
每个 L2/L3 架构变更多一个短文档
```

## 备选方案

1. 只写 commit message
   - 成本低，但不可检索、不可链接。
2. 全量 SDD 规格
   - 对个人项目过重，容易过期。
3. 只维护 README
   - README 适合当前状态，不适合记录被否决的方案。

## 模板

```markdown
# ADR NNNN：标题

- 状态：Proposed / Accepted / Superseded / Deprecated
- 日期：
- 决策者：
- 相关：

## 背景

## 决策

## 后果

## 备选方案
```
