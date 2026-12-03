# 记忆证据链审计层与召回有效性自评估（预研）

状态：预研计划（E-01 已执行；E-02 字段冻结；E-03/E-04/E-05 最小实现已落地）  
日期：2026-12-03  
代码冻结：Chubbyfish `b2bd3d1`（与本文档原始冻结标记 `b52700b` 不同，见 §3.5）

> 来源：对 Rolling-Memory（`D:\Rolling-Memory`，v0.0.21）源码分析的移植预研。
> 只借鉴其两项**外围工程纪律**，不引入其信息论检索内核，不动 ACT-R 激活数学。
> 相关文件：`internal/episodic/episodicunit.go`（内容寻址）、`internal/memory/localvault/canonical_store.go`（`payload_mac` HMAC）、
> `internal/efficacy/`（账本与 ROI）、`internal/hooks/efficacy.go`（事件记账）。
> 本文档只记录**尚未实现**的事项。预研不等于承诺。

---

## 1. 背景与现状盘点

当前记忆栈（见 `docs/memory_activation.md`）：

```text
存储      PersonalityMemory（JSONL，max_per_session=200，max_total_rows=5000，FIFO 丢弃）
加密      text 字段对称加密（crypto.py），无完整性校验
激活      ACT-R：B = ln(Σ age^-d)；A = B + semantic + importance + mood + noise
召回      P = sigmoid((A - τ)/s)，τ=0.35 / s=0.25 / d=0.5 / noise=0.25 均为手工设定
巩固      consolidation.py 有损 gist（「关于「X」」摘要），记录 source_turns 血缘但无校验
反馈      无：召回后是否被采纳、是否帮到行为，完全没有记录
```

两个缺口：

1. **完整性缺口**：JSONL 手工编辑、崩溃截断、 consolidation 血缘断链都无法被发现；
   5000 行 FIFO 硬删与墓碑机制缺失，删了就是删了。
2. **反馈缺口**：`activation_score` 的 τ/scale/semantic_weight 从未接受数据校准——
   高 P(recall) 的记忆到底有没有真的进入行为？没有账本，就没有回答的依据。

### 1.1 补位总览

两个方案各自补一层：方案 A 在记忆官能**之下**垫「记录层」，方案 B 在其**之上**加「元认知层」；
人格情感层与 ACT-R 数学均不触碰。

![补位总览：记录层垫底，元认知层反馈](assets/memory_layer_position.svg)

### 1.2 两方案对比

| 维度 | 方案 A · 证据链（记录层） | 方案 B · efficacy 账本（元认知层） |
|---|---|---|
| **回答的问题** | 「这段记忆还是不是当时写下的原样」 | 「召回了这么多次，到底有没有被用上」 |
| **补位的层** | 记忆官能**之下**：垫底稿 | 记忆官能**之上**：加自我监控 |
| **数据结构** | 行字段（memory_id / text_hash / payload_mac / ref）+ append-only 哈希链账本 | 独立事件账本（RECALL_ISSUED / USAGE_SIGNAL / CORRECTION） |
| **核心算法** | sha256 内容寻址 + HMAC-SHA256 完整性 + 链式 prev_hash 防改历史 | 窗口内 token Jaccard ≥ θ 采纳判定 + P(recall) 分桶-采纳率校准曲线 |
| **写入时机** | store.add 时逐行（append / consolidate / delete） | activated.recall 返回前 + 信号窗口（K=4 turn）结束时 |
| **校验时机** | 加载时抽样 + verify 命令全量 + 巩固行召回时回源 | 周报脚本离线汇总，不在主循环 |
| **失败行为** | fail-open：WARN/ALARM 记日志放行，不阻断主循环 | 无失败态：数据缺失即报告留空 |
| **运行时开销** | 单行微秒级；全量 verify 5000 行 < 100ms | 主循环内一次记账（O(1)），汇总全部离线 |
| **触碰的代码** | memory/store.py、memory/consolidation.py（挂接点）；activation.py 不动 | memory/activated.py（recall 尾部挂接点）；数学参数读取不动 |
| **隐私边界** | 账本只存哈希；HMAC key 复用 crypto.py | 账本只存 query_hash 与 memory_id，不存原文 |
| **关联预研项** | E-01 盘点 / E-03 实现 / E-04 审计链 | E-05 账本 / E-06 校准实验 |
| **明确不做** | 不做零拷贝、不替换 FIFO 遗忘、不防持钥攻击者 | 不自动改 cfg、不回答「记忆是否有益」、采纳判定只是弱证据 |

两方案共享同一批边界：不引入向量、不改激活公式、账本不存原文；E-03 起均需逐项授权后实施。

---

## 2. 方案 A：情景记忆证据链（防篡改审计层）

### 2.1 设计原则

- **只增不改**：审计字段只追加，永不改写已入库行的激活语义；
- **fail-open**：校验失败只记日志并放行（与现有 hooks 哲学一致），不阻断桌宠主循环；
- **内核隔离**：`activation.py` 一行不动；本方案全部发生在 `memory/store.py` 存储层与外围脚本。

### 2.2 数据结构

```text
每行新增字段（惰性迁移：旧行缺字段不报错，访问时补算）
  memory_id    "ep_" + sha256(session_id | turn | text)[:24]   内容寻址
  text_hash    sha256(解密后明文)                                交付前可验
  payload_mac  HMAC-SHA256(key, memory_id | turn | ts | text_hash)
               key 复用 crypto.py 现有密钥管理，不新增密钥面
  ref          可选指针 "@ref:{session_id}:{turn}#{index}"
               consolidation 行指向源行；导入内容指向外部源文件路径+行区间

审计账本 out/memory_audit.jsonl（append-only，每行一个事件）
  { seq, ts, kind: append|consolidate|delete|verify, entry_hash, prev_hash }
  entry_hash = sha256(memory_id | text_hash | payload_mac | kind)
  prev_hash  = 上一条账本 entry_hash            # 哈希链：改历史必断链
  只存哈希，不存原文（隐私边界与 Rolling-Memory efficacy 账本一致）
```

### 2.3 核心算法（伪代码）

```text
写入（store.add 尾部挂接）:
  id        = content_address(text)
  mac       = hmac(key, id | turn | ts | sha256(text))
  append row(id, text_hash, mac, ...)
  ledger.append(kind="append", entry_hash, prev_hash)

校验（verify 命令 / 加载时抽样）:
  for row in rows:
      if sha256(明文) != row.text_hash        -> 报 "内容被改" (WARN)
      if hmac(...)     != row.payload_mac     -> 报 "来源不可信" (WARN)
  for entry in ledger:
      if sha256(entry.prev_hash | entry_hash 规则) 断链 -> 报 "历史被改" (ALARM)
  输出报告；一律 fail-open

回源验证（consolidation 行召回时）:
  按 source_turns 回读源行 -> 逐行验 text_hash
  通过 -> 交付摘要；失败 -> 降级为只交付源行原文（宁给证据不给转述）
```

### 2.4 与 Rolling-Memory 的取舍差异

| RM 的做法 | 本方案的做法 | 理由 |
|---|---|---|
| 零拷贝指针，正文不进库 | 正文照旧进库（JSONL 体量小） | 桌宠语料千行级，零拷贝收益为零，反而增加 I/O 依赖 |
| HMAC 全量强校验 | 加载时抽样 + verify 命令全量 | fail-open 优先，不拖慢主循环 |
| 墓碑可恢复删除 | 不做（FIFO 语义保留） | 「遗忘是特性」是 ACT-R 侧的设计决定，不动 |

---

## 3. 方案 B：召回有效性自评估闭环

### 3.1 事件模型

```text
RECALL_ISSUED   activated.recall() 返回前记账
                { ts, session_id, query_hash, k,
                  hits: [{memory_id, activation, probability, level}] }

USAGE_SIGNAL    信号窗口内（默认其后 K=4 个 turn）扫描：
                  a) 输出文本 token 集与命中记忆 token 集的 Jaccard ≥ θ(默认 0.15)
                  b) 或 memory_id / memory_key 直接出现在决策输入
                命中 -> 记 { memory_id, signal: "adopted", jaccard, turn_gap }
                窗口结束未命中 -> 记 { memory_id, signal: "silent" }

CORRECTION      检测到对已采纳记忆的反驳/撤回（弱信号，词典先行）
```

### 3.2 指标定义

```text
adoption_rate = adopted / delivered               # 采纳率
silence_rate  = silent  / delivered               # 沉默率（召回了但没用上）
funnel        = issued -> delivered -> adopted -> correction
校准曲线      按 probability 分桶（0-0.2/0.2-0.4/...）对实际 adopted 率画 reliability curve
              高 P 桶采纳率不高于低 P 桶 => τ/scale 需要重标
分档归因      working / archival / cold 三层的采纳率差 => level() 边界值是否有据
```

### 3.3 闭环用法（关键约束）

```text
账本 -> 周报脚本（独立 tools/ 脚本，不进引擎）
报告只给「调参建议」：例如 "threshold 0.35 -> 建议 0.28（数据：P>0.5 桶采纳率仅 31%）"
绝不自动改 cfg / 绝不自动改 activation.py 参数 —— 人工确认后手工调
（与本项目「实现交给实现、用户独立验证」的协作纪律一致）

校准主张已按证伪卡片格式预注册：
docs/falsification/0003_recall_calibration.md（状态 draft，E-05 落地后可测）。
```

### 3.4 边界（诚实条款，沿袭 Rolling-Memory README §5 的自白风格）

1. 采纳 ≠ 有用：token 重现只是弱证据，照抄原文也可能是复读而非受益；
2. 静默 ≠ 无用：记忆可能塑造了行为却没有字面痕迹；
3. 账本只回答「召回结果有没有被下游使用」，不回答「角色是否因此更聪明」；
4. 首批数据来自单一桌面环境，不能外推。

---

## 3.5 E-01 执行结果（2026-12-03）

只读探针：

```text
python experiments/memory_audit_probe.py --memory out/personality_memory.jsonl --json
```

当前 `out/personality_memory.jsonl`：

```text
raw_lines                  123
active_rows                 39
deleted_or_superseded       84
sessions                    30
active_sessions             26
missing_memory_id           13
duplicate_memory_id          0
duplicate_plaintext_rows    12（4 组）
encrypted_text_rows        123 / 123
consolidated_rows            1
lineage_present              3
lineage_missing              0
lineage_inactive             0
```

结论：

```text
加密覆盖完整
记忆 ID 不完整：13 条 active 行没有 memory_id
有 12 条重复明文（4 组）
现有 consolidation 血缘未断
```

这验证了预研里的两个缺口：**尚无内容完整性字段**、**尚无统一 ID 约定**。E-01 只读，不改库。

## 3.6 E-02 字段冻结建议

为了不破坏已有引用，建议采用**惰性迁移**，不重写旧行：

```text
新行：
  memory_id     "ep_" + sha256(session_id | turn | text)[:24]
  text_hash     sha256(解密后明文)
  payload_mac   HMAC-SHA256(key, memory_id | turn | ts | text_hash)
  ref           可选；consolidation 指向源行，导入指向外部源

旧行：
  保留原 uuid memory_id
  首次访问/校验时补 text_hash、payload_mac
  打 legacy=true，不参与内容寻址去重
```

审计账本：

```text
out/memory_audit.jsonl
  append-only
  { seq, ts, kind, memory_id, turn, text_hash, payload_mac, prev_hash, entry_hash }
  不存明文
```

迁移规则：

```text
1. 不重算旧 memory_id，避免 user_model / audit / 报告引用断裂
2. 账本从实施日开始追加；对旧行可写一条 baseline 事件
3. verify 失败 fail-open，只 WARN/ALARM
4. E-03 只做 content hash + verify，不碰 activation.py
5. E-05 账本只存 query_hash / memory_id，不存 query 原文
```

E-03 起需要修改 `chubbyfish/memory/store.py`，按预研文档要求**逐项授权**后实施。


## 3.7 E-03 最小实现结果（2026-12-03）

已实现：

```text
新行：
  memory_id     ep_ + sha256(session|turn|text)[:24]
  text_hash     sha256(明文)
  payload_mac   HMAC-SHA256(key, memory_id|turn|ts|text_hash)

旧行：
  memory verify --backfill
  → 补 text_hash / payload_mac
  → 保留原 memory_id
  → 缺失 ID 的旧行补 ep_ ID

命令：
  python -m chubbyfish.cli memory verify --path out/personality_memory.jsonl
  python -m chubbyfish.cli memory verify --path out/personality_memory.jsonl --backfill
```

实际回填：

```text
total          123
checked        123
legacy           0
content_changed  0
mac_invalid      0
ok             true
```

备份：

```text
out/personality_memory.jsonl.bak-e03-20261203-175208
```

边界：

```text
不重写旧 memory_id
不改 activation.py
不引入审计链（E-04）
verify 失败只报告，不阻断主循环
```


## 3.8 E-04 审计链结果（2026-12-03）

已实现：

```text
chubbyfish/memory/audit.py
  MemoryAuditLedger
  append(append|delete|consolidate|baseline)
  verify()
```

账本只存：

```text
seq / ts / kind / memory_id / turn /
text_hash / payload_mac / prev_hash / entry_hash
```

不存明文。

命令：

```powershell
python -m chubbyfish.cli memory audit --path out/personality_memory.jsonl --baseline
python -m chubbyfish.cli memory audit --path out/personality_memory.jsonl
```

当前账本：

```text
rows     123
checked  123
broken     0
ok      true
```

说明：

```text
out/memory_audit.jsonl 原先是旧格式审计文件
已备份为 out/memory_audit.jsonl.pre-e04-20261203-180002
新的 E-04 账本从 baseline 开始
```

边界：

```text
append-only
删改任意历史行会导致 verify 失败
不修改记忆正文
不改变召回数学
```


## 3.9 E-05 最小实现结果（2026-12-03）

已实现：

```text
chubbyfish/memory/efficacy.py
  MemoryEfficacyLedger
  RECALL_ISSUED
  USAGE_SIGNAL
```

事件只存：

```text
recall_id / session_id / turn / query_hash /
memory_id / activation / probability / level /
token_hashes
```

不存 query 原文，也不存记忆原文。

判定：

```text
召回后 K=4 turn 内
下一轮用户文本的 token 哈希与记忆 token 哈希的 Jaccard >= 0.15
  → adopted
否则
  → silent
```

命令：

```powershell
python -m chubbyfish.cli memory efficacy --path out/personality_memory.jsonl
```

诚实边界：

```text
这是输入侧弱信号
不是 assistant 最终输出文本
adopted != memory 真的有用
silent != memory 真的无用
```

`chubbyfish/engine.py` 在 recall 前调用 `record_usage`，`PersonalityMemory.recall` 与 `recall_activated` 在返回前记录 `RECALL_ISSUED`。

E-06 仍需积累真实运行数据后再做校准；不自动改 τ / scale。

## 4. 预研计划表

投入单位按「有空搞一搞」节奏计：0.5d ≈ 一个下午。

| ID | 优先级 | 预研项 | 内容 | 产出 | 验收标准 | 预计投入 | 依赖 |
|---|---|---|---|---|---|---|---|
| E-01 | P0 | 现状盘点探针 | 只读脚本扫描现有 `out/personality_memory.jsonl`：重复文本、血缘断链、无 id 行、加密覆盖率统计 | 探针报告（`experiments/` 下独立文件） | 重复率/断链数/加密覆盖率三个数字可复现 | 0.5d | 无 |
| E-02 | P0 | Schema 设计冻结 | 定稿 §2.2 字段与账本格式、HMAC key 管理、惰性迁移规则 | 本文档补一节「已冻结」+ 字段表 | 字段无二义；旧行兼容规则明确 | 0.5d | E-01 |
| E-03 | P1 | 方案 A 最小实现 | content id + text_hash + `verify` 子命令（走 `chubbyfish.cli` 或独立脚本，**须另行授权**） | 可运行的 verify | 对手工篡改样本 100% 报 WARN；正常库零误报 | 1d | E-02 |
| E-04 | P1 | 方案 A 审计链 | `memory_audit.jsonl` 哈希链 + 断链检测 + 历史回放工具 | 审计链实现 | 删改任意历史行必断链被捕获 | 1d | E-03 |
| E-05 | P2 | 方案 B 最小实现 | RECALL_ISSUED / USAGE_SIGNAL 记账 + 周报脚本 | 账本 + 报告 | 一周真实运行后 funnel 四级数字齐全 | 1.5d | E-02 |
| E-06 | P2 | 校准实验 | 桌面运行期积累 ≥2 周账本 → P(recall)-采纳率校准曲线 → 调参建议报告 | 校准报告 | 给出 τ/scale/semantic_weight 的数据驱动建议值；不自动改 | 1d（含等待） | E-05 |
| E-07 | P3 | 验收与冻结评估 | 两方案合入评估：性能开销、误报率、对引擎主循环影响 | 合入/放弃决定 | verify 全量 < 100ms（5000 行）；主循环零阻塞 | 0.5d | E-04, E-06 |
| E-08 | P2 | Sensory 外部身份绑定 | 把 `sensory_person_id` 写入 `person_identities.identifiers` 前，必须经过显式确认；不自动合并 `Sensory person` 与 `Chubbyfish person` | 绑定 API + consent 记录 | 未确认不绑定；可撤销；绑定后按 person 过滤召回；审计可回放 | 1.5d | E-02, P-13 |
| E-09 | P2 | 多人物归属与隐私门 | 决定“当前说话人是谁 / 谁是 owner / 陌生人是否算 present”；多人场景只允许已确认 person 进入身份与记忆 | 归属策略 + 隐私门 | 陌生人不自动建档；多人不串记忆；每次归属有 confidence/source/consent | 2d | E-08, P-10, P-13 |

总计约 9.5d 有效投入（不计 E-06 的自然等待时间）。

### E-08 / E-09 的两步边界（算法调研见 [52](52_identity_attribution_algorithms.md)）

```text
E-08 只解决“外部标识怎么安全地挂到已知 person”
E-09 才解决“多人同时出现时，当前说话人是谁”
```

E-08 的硬约束：

```text
Sensory person_id != Chubbyfish person_id
默认不自动合并
必须有显式确认和 consent
绑定可撤销
face / voice 标识加密存储
```

E-09 的硬约束：

```text
陌生人默认不建档
未知人不进入用户的 person memory
多人同时说话时不得把第三方的记忆串给主人
present_person 与 owner 分开
归属结果必须带 confidence / source / consent
TTL 到期或撤回后不再参与归属
```

这两步都不改 ACT-R 数学；只改身份归属和记忆边界。

### E-08 / E-09 方案摘要（暂缓实施）

当前决定：

```text
E-08 / E-09 暂不实施
不纳入本轮开发
直到单用户身份层稳定、consent/撤销 UI 明确、评估集可用
```

Phase A：显式绑定

```text
face/voice verification
+ quality gate
+ open-set rejection
+ score calibration
+ manual confirmation
+ consent

不做：
  自动建档
  自动合并
  最高相似度直接认人
```

Phase B：多人物归属

```text
diarization
+ active speaker detection
+ tracking
+ temporal smoothing
+ owner / present 状态机
+ per-person memory namespace

不做：
  把第三方记忆串给主人
  把 tracking ID 当 person_id
  把陌生人自动加入人物库
```

Phase C：模板保护

```text
cancelable biometrics / template protection
本地加密
可撤销模板
按人删除
TTL
```

暂缓原因：

```text
当前是单用户桌面场景
Sensory 只有显式 capture
没有固定评测集与 open-set 校准
没有 consent/撤销 UI
多人归属会显著改变记忆边界与隐私责任
```

重新启动条件：

```text
1. 单用户 person identity 连续运行稳定
2. 有明确的 consent / 撤销交互
3. 有固定评测集和 FAR/FRR/ECE 指标
4. 明确 owner / present / unknown 的产品语义
```

算法调研见 [52_identity_attribution_algorithms.md](52_identity_attribution_algorithms.md)。

---

## 5. 风险与边界

1. **不做向量、不改激活公式**：本预研是工程纪律层，不是检索算法层；任何「顺便优化 ACT-R」的冲动都应拒绝；
2. **实现时机**：代码冻结期只完成 E-01/E-02（只读与设计）；E-03 起涉及项目代码，需逐项授权后实施；
3. **性能**：sha256/HMAC 单行微秒级，全量 5000 行 < 100ms，主循环内只做抽样校验；
4. **隐私**：审计账本与 efficacy 账本只存哈希，不存原文；密钥沿用 crypto.py，不新增攻击面；
5. **预期管理**：证据链防的是「意外损坏与静默篡改」，不防持有密钥的主动攻击者；自评估回答的是「有没有被用上」，不回答「有没有用对」。

---

## 6. 参考资料

- Rolling-Memory 源码：`D:\Rolling-Memory`
  - 内容寻址与血缘：`internal/episodicunit/episodicunit.go`（`ep_` + sha256[:24]）、`rm_episodic_lineage`（content_digest + HMAC `payload_mac`）
  - 有效性账本：`internal/efficacy/ledger.go`（append-only LedgerEvent）、`internal/efficacy/efficacy.go`（FunnelBreakdown / HarnessEfficacy）
  - 诚实边界范例：`docs/zh-CN/README.zh-CN.md` §4.3、§5
- 本仓库：`docs/memory_activation.md`（激活数学）、`docs/39_pre_research_plan.md`（表格式先例）、`chubbyfish/activation.py`、`chubbyfish/memory/store.py`、`chubbyfish/memory/consolidation.py`
