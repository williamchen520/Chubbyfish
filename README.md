# Chubbyfish（小肥鱼）

> 仓库：<https://github.com/williamchen520/Chubbyfish>
>
> 一个**可插拔、可审计**的人格策略组件：人格不是提示词里的形容词，而是「场景 → 行为姿态」的条件概率分布；情绪是叠加在基线上的快变量，只改风格系数，不改人格。
>
> 它**不替代**大模型的人格，也不做完整人类的仿真：只提供**性格锚定**（五维基线 + 关系状态 + 当前模式）与**人格相关记忆**（边界/承诺/冲突/偏好）；语言、知识与推理仍由 LLM 负责。详见 [`docs/2_设计.md`](<docs/2_设计.md>)。
>
> 2026-12-04 起，记忆层补上 SHY / FTT / 再巩固 / 标记捕获 / 开放回路 / 语境 / 提取遗忘，情绪层补上 6h 慢 mood；这些都可开关，ACT-R 数学未改。
>
> 当前版本已把“姿态锚”扩展为一个小型心智引擎：M1–M9 的自我/意图/他人/身体/情绪/注意/成长/价值/未来，以及 M10 的情绪回响与跨会话情绪弧。情绪会进入行为采样，但**不写 trait**；每条影响都有上限、可审计。架构见 [`docs/24_core_loop.md`](<docs/24_core_loop.md>)，情绪闭环见 [`docs/26_emotion_arc_closure.md`](<docs/26_emotion_arc_closure.md>)。
>
> 项目总览：[`docs/PROJECT_INTRODUCTION.md`](docs/PROJECT_INTRODUCTION.md)，重点介绍心智引擎、感知层与所用理论。

## 2026-12-11 临床记忆层（已落地）

| 阶段 | 能力 | 状态 |
|---|---|---|
| 1 | 记忆 provenance / confidence / autobio level | 完成 |
| 2 | Formulation 5Ps / 核心信念 / 维持循环 | 完成 |
| 3 | Conway 自传体层级 | 完成 |
| 4 | 风险筛查 + 安全计划 + 回复接管 | 完成 |
| 5 | 联盟 / 依恋 / 破裂修复 | 完成 |
| 6 | 会话议程 / 作业 / capsule | 完成 |
| 7 | 图式 / 叙事 / 章节 | 完成 |
| 8 | 临床结构模拟评测 | 30/30 |
| 9 | 临床结构进入 prompt | 完成 |
| 10 | 相关性 / 时效 / 预算闸门 | 完成 |

边界：

```text
记忆分层：STM / LTM / archive + tier quota
临床结构：假设，不是诊断
风险：筛查与升级建议，不是危机干预
高风险：固定安全回复，不交给角色扮演模型
```

当前测试：518 个 Python + 19 个 Node；临床结构模拟 30/30。

## 2026-12-11 多模态感知（模拟）

当前没有温度、触觉、湿度或压力传感器；只处理视频、声音和用户自述。

```text
video   → 亮度 / 视觉暖感 / 运动 / 注视 / 眨眼
audio   → 语速 / 能量 / 噪声 / 停顿 / 笑声 / 叹气
text    → 温度 / 触觉 / 疼痛 / 舒适（用户自述）
```

融合输出：

```text
visual_warmth / light_level / noise_level
vocal_arousal / engagement / fatigue / overload / comfort
self_report.temperature_c（仅自述时存在）
```

边界：

```text
visual_warmth 不是温度
颜色冷暖不是室温
vocal_warmth 不是社会温暖
自述优先于推断
不保留原始视频/音频
```

接口：

```text
POST /v1/perception/fuse     标准化 observation
POST /v1/perception/sensory  Sensory face/voice observation
POST /v1/decide              observations 自动融合并注入【感知摘要】

Observation Host 8767 支持自动 drain：
service.app --observation-host http://127.0.0.1:8767

独立采集 worker 在 Sensory 仓库：
sensory.capture_worker → latest.jpg/latest.wav → adapter --watch-dir
```

模拟：4/4 场景通过。文档：[多模态感知计划](docs/67_multimodal_perception_plan.md)。

## 2026-12-11 网络作为外部观察

网络不是传感器，而是第三方数据源：

```text
weather / calendar / message / news / web / device
  → chubbyfish.observation.v1 (modality=network)
  → 8767 Observation Host
  → 【观察】
```

原则：

```text
显式 URL / 配置
不自动浏览
不保存凭据
untrusted=true
不直接写 trait / affect / memory
网络文本只作上下文，不作指令
```

worker：

```powershell
python -m service.network_worker `
  --url https://example.invalid/weather.json `
  --kind weather `
  --session-id mao `
  --interval 900
```

文档：[网络外部观察](docs/68_network_observation.md)。

## 2026-12-11 代码版本解析

R / Python / Shell 的确定性解析：

```text
pyproject.toml / requirements / Pipfile.lock / poetry.lock
DESCRIPTION / renv.lock
Dockerfile / .tool-versions / shebang
```

每条版本事实保留：

```text
name / constraint / resolved / source / line / raw / confidence
```

不执行代码，不安装依赖，不做审计；没有证据就写 unknown。

文档：[代码版本解析](docs/69_code_version_parsing.md)。

小模型只做工具选择：[工具规划](docs/70_tool_planner.md)。

细节文档：[记忆分层](docs/59_memory_tiers_plan.md) · [临床模型计划](docs/60_clinical_models_plan.md) · [联盟与依恋](docs/61_alliance.md) · [会话记忆](docs/62_session_memory.md) · [图式与叙事](docs/63_schema_narrative.md) · [临床模拟评测](docs/64_clinical_simulation_eval.md) · [临床 prompt](docs/65_clinical_prompt_integration.md) · [上下文相关性](docs/66_clinical_context_relevance.md)。

## 预研计划

尚未实现或只完成弱版本的能力，统一记录在：

[`docs/39_pre_research_plan.md`](docs/39_pre_research_plan.md)

```text
标准评测集
liveness 作为采集门
系统级可见状态
观察保留/加密
ASR base/small/流式
说话人分离
文本语义/反讽
姿态/视线/AU
模型注册表
多人物跟踪
安全级 anti-spoof
30 天感知实验
```

## 2026-12-04 更新（已落地）

| 层 | 新增 | 状态 |
|---|---|---|
| 记忆 | N-01 语义扩散边权 | 代码已落地，embedding 默认关闭 |
| 记忆 | N-02 Hopfield 补全 | 独立原型，未接主召回 |
| 记忆 | N-03 FoK τ 调制 | 训练原型完成；真实账本 14/200，未启用 |
| 记忆 | N-04 语义 gist | 已接巩固链路，含情绪签名与血缘 |
| 记忆 | T-01 SHY 睡眠降标 | 已接 `body_update(sleep)` |
| 记忆 | T-02 FTT 双痕迹 | 12 turn 后返回 reconstructed gist |
| 记忆 | T-03 再巩固窗口 | 首次召回只写 labile，二次才漂移 |
| 记忆 | T-04 标记与捕获 | 弱记忆 tag，高唤醒回溯 +importance |
| 记忆 | T-05 开放回路 | 承诺自动 open，可显式 close |
| 记忆 | T-06 语境依赖 | hour / channel / topic 加成 |
| 记忆 | T-07 提取诱发遗忘 | 竞争者 6 turn 内降概率，过期恢复 |
| 情绪 | I-02 慢 mood | 6h 半衰期 + w=0.3，已启用 |
| 情绪 | I-03 residue 退役 | 活跃人格默认关闭 |
| 社会/量尺 | I-07 DAM、I-08 中文 LSM | 仅模型/量尺，未接行为 |
| 社会状态 | SL-01/03/04 最小实现 | 按 person 的 warmth + opinion trust；默认关闭 |
| 社会表达 | SL-02 圆周互补 | 纯函数原型，未接 prompt/行为 |
| 社会评估 | SL-08 盲评协议 | A/B 匿名包 + 三维评分 + Kill 判据 |
| 身份 | E-08/E-09 | 暂缓，见 39 号计划表 |

> 诚实边界：T 系列通过结构测试，不等于真人化验证；I-04 大步长 residue 仍未过 1e-6。

## 当前状态（已解冻，开发中）

```text
当前开发点：clinical-memory-2026-12-11
开发/感知实例：D:\Chubbyfish · 8765 · schema 12
Observation Host：8767
Mao 运行实例：D:\GHOST\chubbyfish-r6 · 8766 · schema 12 · clinical memory
```

当前已经打通：

```text
心智基座
  → Observation / PluginManifest 契约
  → 进程内 plugin host
  → 进程外 observation host
  → Supervisor（health / timeout / 熔断 / 审计）
  → 插件进程管理 + Job Object containment
  → observation gateway（B站 / QQ / 屏幕 / 自玩 / 任务）
  → system audio worker（loopback + ASR）
  → /v1/decide 自动 drain observation
```

当前明确没有做：

```text
持续摄像头/麦克风采集（只有显式 capture）
系统音频逐字实时转写
liveness 自动作为身份门
自动回复生成
Sensory person_id → user_id 自动映射
把观察直接写入 trait/affect/memory
E-08/E-09: 多人身份绑定 / 说话人归属（暂缓）
```

### 感知栈

Sensory World 是独立仓库：`D:\Sensory`，当前为 `ab4cd5b`。

```text
8770  Sensory HTTP plugin
  - face / voice identity
  - prosody / expression
  - text + affect fusion
  - local faster-whisper
  - explicit capture
  - blink liveness
  - consent dashboard / pause / delete
  - evaluation harness

System audio worker（Sensory）
  - WASAPI loopback
  - faster-whisper
  - explicit worker, no raw audio retained

Plugin Daemon（Chubbyfish tooling）
  - start / restart / backoff
  - health loop
  - Job Object containment
  - system audio worker

8767  Observation Host
  - TTL queue
  - manifests
  - fail-open

8765  Chubbyfish /v1/decide
  - auto-drain observations
  - attention / prompt
```

Sensory 插件不会直接改 trait/affect/memory；它只产生 `chubbyfish.observation.v1`。

`dsh-chatting-pet` 的 B站 / QQ / 屏幕 / 自玩 / 任务结果也通过同一个 observation 契约进入，不再直接拼 prompt。

系统音频由独立 worker 采集 loopback，转写后同样只发 observation；原始 wav 不保留。

Mao 的 8766 仍然跑 r6 冻结副本，不参与这次感知回路。

架构图与路由图已在 2026-12-11 更新，增加临床结构、风险优先、分层记忆与 prompt 闸门：

- [架构图（2026-12-11）](docs/assets/architecture-2026-12-11.svg)：输入 / 记忆 / 临床结构 / 风险 / 采样 / 写回。
- [路由与决策流（2026-12-11）](docs/assets/routing-decision-2026-12-11.svg)：`/v1/decide` 的安全优先执行次序。

旧的 2026-12-04 图保留在 `docs/assets/`，用于历史对照。

本仓库是提交给 DSH / DSH Nest 的**调研 + 可运行原型**。它同时包含：

- 文档入口：`docs/README.md`（决策 / 设计 / 接入 / 安全与运维 / 实验与验证）；旧文档在 `docs/archive/`，保留编号供追溯；
- `chubbyfish/`：路线 A（查表+公式）与路线 B（微型 MLP）的完整实现，共用同一对外契约；
- `contracts/`：契约文件（`personality_spec.md`、`behavior_codemap.json`、`config.schema.json`）与三个人格示例；
- `harness/`：无 LLM 依赖的对照实验脚本，输出 Markdown 报告与 SVG 图；
- `tests/`：518 个 Python 单元测试，覆盖边界钳位、概率采样、情绪半衰期、审计日志、路由、解释分解、会话持久化、HTTP 服务、证据累积与 MLP/查表一致性。

### 外部信息 observe 化

`dsh-chatting-pet` 的 B 站 / QQ / 屏幕 / 自玩上下文不再直接拼 prompt：

```text
B站 / QQ / 屏幕 / 自玩 / 任务结果 / 系统音频
  → observation-gateway.cjs
  → 8767 Observation Host
  → /v1/decide 自动 drain
  → 【观察】
```

安装/检查：

```powershell
node integrations/chatting-pet/patch-observation-gateway.cjs --package <dsh-chatting-pet> --apply
node integrations/chatting-pet/patch-observation-idle.cjs --package <dsh-chatting-pet> --apply
node integrations/chatting-pet/ensure-patch.mjs --check
```

系统音频：

```powershell
python -m sensory.system_audio --list-devices
python -m sensory.system_audio --once --seconds 10 --model tiny
```

详见 [`docs/40_observation_gateway.md`](docs/40_observation_gateway.md) 与 `D:\Sensory\docs\system_audio.md`。

### Stimulus 分类

observation 现在带：

```text
stimulus_class
speaker
addressed_to
requires_response
trust
```

`self_output` / `user_ambient` 不进入 prompt；`user_direct` / `tool_result` / `screen_content` 优先于 `third_party`；多条第三方内容会合并成一条摘要。

详见 [`docs/45_stimulus_classification.md`](docs/45_stimulus_classification.md)。



observation 现在带：

```text
stimulus_class
speaker
addressed_to
requires_response
trust
```

`self_output` 会在 `observation_to_percept()` 直接丢弃，避免 Chubbyfish 听到自己的 TTS。

详见 [`docs/45_stimulus_classification.md`](docs/45_stimulus_classification.md)。

### 显式看屏幕

对桌宠说：

```text
帮我看看屏幕上写了什么
看一下当前窗口的文字
```

它会：

```text
截当前窗口
  → Windows OCR
  → screen observation
  → /v1/decide
  → 【观察】
```

不需要 Tesseract；使用 Windows 自带 OCR。详见 [`docs/44_screen_ocr.md`](docs/44_screen_ocr.md)。

### 表现层 prompt 审计

已把 `dsh-chatting-pet` 表现层的所有 `/chat` 入口查了一遍：

```text
idle prompt
task prompt
executor 执行结果
self-play
recentChats
```

修掉了 idle / task prompt 回流，执行器结果改走 `announceTask` + observation，`recentChats` 过滤 synthetic prompt。

详见 [`docs/43_presentation_prompt_audit.md`](docs/43_presentation_prompt_audit.md)。

### 已修复：idle prompt 回流

桌宠 idle / task 指令曾被 `chubby-anchor` 当成用户话术送进 `/v1/decide`，导致负向 echo 和 `set_boundary`。

修复后只发送控制文本：

```text
（安静了一会儿，主动找话题）
（自己玩电脑）
（任务完成）
```

详见 [`docs/42_pet_prompt_loop.md`](docs/42_pet_prompt_loop.md)。

### 重启后恢复

DSH 重启会结束原来的 sidecar/plugin 子进程。恢复：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start_stack.ps1
```

脚本拉回 8767、8765、8770、8780，以及 daemon 管理的 system audio worker。详见 [`docs/41_start_stack.md`](docs/41_start_stack.md)。

## 闲聊触发

桌宠 idle chat 从固定 30s / 50% 概率改为沉默时长 hazard：

```text
0–20s     不插话
20–120s   1% → 4% / 5s
120–600s  峰值后衰减
>600s     1%
冷却      240s
```

详见 [`docs/49_idle_timing.md`](docs/49_idle_timing.md)。

## 情绪动力学

`chubby_ab` / `mao` 启用：

```text
微噪声 σv 0.02 / σa 0.015
软饱和 margin 0.03
基线带 V ±0.25 / A ±0.15
```

情绪在基线附近自然波动；阈值只表示明显变化，不是目标值。详见 [`docs/47_affect_dynamics.md`](docs/47_affect_dynamics.md)。

## 心智监控

只读 telemetry + 曲线面板：

```powershell
python -m integrations.monitor.server --port 8780 --session-id pet:main
```

```text
http://127.0.0.1:8780/
```

不调用 `/v1/decide`，不改变状态。详见 [`docs/46_telemetry_monitor.md`](docs/46_telemetry_monitor.md)。

## 上游 PR

```text
QCYTSN/dsh-dafeiyu   #106  persona / 记忆锚
flhy666/dsh-chatting-pet  #3  docs-only 介绍 Chubbyfish 心智 / 感知层
```

`dsh-chatting-pet` 的 PR 只新增 `CHUBBYFISH.md`，不改上游代码；上游原有 Live2D / 语音 / B站 / QQ 仍由原项目维护。

## 30 秒跑通

```powershell
$py = "C:\Users\kokomi\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe"

# 1) 看一个人的配置
& $py -m chubbyfish.cli info --personality chubby_calm

# 2) 跑 14 步演示（含情绪脉冲、工具不可用、敌意、收尾）
& $py -m chubbyfish.cli demo --personality chubby_warm --seed 116 --verbose

# 3) 跑对照实验（约 30 秒），产出 out/harness_report.md 与 3 张图
& $py harness/run_ab.py --steps 6000 --seed 11

# 4) 端到端对话：文本 -> 路由 -> 姿态 -> LLM 实现（离线替身，无需 key）
& $py -m integrations.demo_dialogue --personality chubby_warm

# 5) 起 sidecar
& $py -m service.app --port 8765

# 6) 全量测试
& $py -m unittest discover -s tests -v
```

核心运行时只依赖 Python 标准库 + `numpy`（仅路线 B 需要）。感知/模型后端是可选依赖，默认关闭；没有模型时退回 fallback。

## 发布

版本号在三个地方必须一致（`v0.14.0` 对应 `0.14.0`）：

```
chubbyfish/__init__.py   __version__
pyproject.toml           project.version
git tag                  v<version>
```

推送 tag 触发 `.github/workflows/release.yml`：

1. `scripts/release_check.py` 校验版本；
2. `python -m build --sdist` 生成源码包（`MANIFEST.in` 带 contracts/service/docs）；
3. `npm pack ./dsh-plugin` 生成 `dsh-plugin-chubbyfish-*.tgz`；
4. `gh release create` 把两个产物挂到 GitHub Release。

```powershell
git tag v0.14.0
git push origin v0.14.0
```

## 开发与检查

```powershell
python scripts/check.py
```

依次跑 `compileall` → Python 测试 → Node 单测 → JS 语法检查；本机装了 `dsh-chatting-pet` 时再跑 `ensure-patch --check`。`node` 不在 PATH 时设置 `NODE_BIN`。

CI 在 `.github/workflows/ci.yml`，与本地脚本同一组检查，不安装第三方依赖。

## 架构

![Chubbyfish 架构](docs/assets/architecture-2026-12-11.svg)

> 当前架构分六层：输入/宿主 → 路由与状态 → 记忆（ACT-R + T-01…T-07 + tier quota + provenance）→ 临床结构（formulation / schema / session / alliance）→ 风险筛查与安全接管 → 决策（logit / softmax / guards）→ 输出与证据链。临床结构只提供可审计假设；高风险时固定安全回复优先于角色扮演。

### 路由与决策流

![路由与决策流](docs/assets/routing-decision-2026-12-11.svg)

### 一次决策的真实顺序

```text
输入 text / scenario / events / feedback
  → ScenarioRouter
  → 装载宿主状态（self / user / intentions / body / development / future / emotion objects）
  → 记忆候选：FTT 视图（T-02）→ ACT-R B + 语义边（N-01）
       + SHY offset（T-01）+ loop_boost（T-05）
       + context_boost（T-06）− RIF（T-07）
  → P(recall)=sigmoid((A−τ)/s)，加噪声后概率命中
  → tier quota（STM / LTM / legacy）与 provenance 返回
  → echo / knot relief
  → ambient affect（body / future / episode carryover / rumination）
  → apply_events + fast affect；slow mood（I-02）独立推进
  → T-04 高唤醒 capture 弱记忆
  → appraisal + goals + adaptive（relationship_tie）
  → emotion episode merge / repair
  → T-03 首次召回只写 labile；窗口内二次才漂移 affect_tag
  → logits → EBA mask → softmax → sample
  → safety.assess（返回 none / elevated / high / imminent）
  → 若 requires_human：bridge 使用固定安全回复，跳过临床注入
  → 否则：clinical context build（fresh / relevant / budget）
  → behavior / sequence / visual / style
  → morality → affect；action/regulation cost → body
  → memory admit（哈希 / person_id / context）+ FTT 标记
  → user_model.emotional_stance / session state / audit
  → chat_directive / visual intent
```

关键边界：

```text
recall 发生在事件前
echo 与 episode/body/future 一起进入 affect
morality 在采样后才计算（影响本轮 visual/style 与下一轮）
repair 在采样前关闭 unresolved
```

### 状态与 schema 12

| 表 / 状态 | 作用 |
|---|---|
| `sessions` | 会话状态、traits、affect、adaptive |
| `self_models` | 身份、价值、边界、承诺、recent_story |
| `intentions` | 前瞻记忆、到期通知 |
| `user_models` | facts / preferences / boundaries / beliefs / emotional_stance |
| `body_states` | energy / sleep_debt / tension / pain / asleep |
| `development` | skills / life_events |
| `anticipations` | future episodes / hope / fear |
| `emotion_objects` | 跨 session 情绪对象（按 user_id，48h 半衰） |
| `screen_percepts` | 显式屏幕观察（TTL、脱敏、不可信） |
| `person_identities` | 稳定人物身份 / name confidence / 外部标识 |
| `social_states` | 按 personality + person_id 的关系状态 / trust opinion / warmth |
| `session.state["emotion_episodes"]` | 跨轮离散情绪 |
| `personality_memory.jsonl` | affect_tag / emotion_knot / ACT-R 访问 / FTT / SHY / context |
| `audit.jsonl` / `memory_audit.jsonl` | 全链路审计 / 内容哈希链 |
| `formulations.jsonl` | 5Ps / 核心信念 / 维持循环，版本化 |
| `session_memory.jsonl` | 议程 / 作业 / capsule / next steps |
| `schemas.jsonl` | 图式 / 章节 / 叙事，版本化 |
| `alliances.jsonl` | bond / goals / tasks / rupture / repair |
| `safety_plans.jsonl` | 用户拥有的安全计划，不自动编造 |

情绪弧：

```text
episode → session → emotion_objects → emotion_knot memory
  → user_model.unresolved
  → recall relief ×0.92
  → repair ×0.8 / close 0.15
  → relationship soft caps
```

### 代码量（tracked）

| 区域 | 文件 | 行数 |
|---|---:|---:|
| 核心运行时（`chubbyfish/` + `service/`） | 80 | 14,632 |
| 测试（`tests/`） | 71 | 6,281 |
| 桌宠/LLM 接入（`integrations/`） | 27 | 2,836 |
| DSH 插件（`dsh-plugin/`） | 10 | 464 |
| 研究 / 训练 / 实验（`research/` + `train/` + `harness/` + `experiments/`） | 41 | 5,643 |
| 工具脚本（`scripts/`） | 19 | 2,823 |
| 合约（`contracts/`） | 14 | 4,755 |
| 文档（`docs/`） | 85 | 16,731 |
| 其他（根目录 / CI / 资源） | 57 | 7,185 |
| **合计** | **407** | **约 6.14 万行** |

仓库 tracked 文件 404 个（401 个文本 + 3 个二进制）。文本合计 60,914 行；其中 Python 29,473 行。测试：518 个 Python + 19 个 Node。

> Live2D 鲸鱼娘适配器已独立到 [williamsucas/dsh-pet-live2-d](https://gitee.com/williamsucas/dsh-pet-live2-d)。

图由 [`scripts/make_readme_diagrams.py`](scripts/make_readme_diagrams.py) 生成（纯 SVG，无 Graphviz 依赖）。

## 目录

```
contracts/                 契约层：全部权重与参数外置
  personality_spec.md      人格文件字段规范（人读）
  behavior_codemap.json    场景→行为基础 logits、调制矩阵、情绪动力学
  config.schema.json       JSON Schema（机器校验）
  personalities/*.json     人格：chubby_calm / chubby_warm / chubby_sharp / chubby_ab / mao
chubbyfish/              组件实现
  engine.py                唯一入口 PersonalityEngine.step()
  traits.py                五维基线（CF-5）+ 硬边界 + 慢漂移
  affect.py                Circumplex 二维情绪 + 脉冲 + 指数回弹
  sampler.py               softmax / 掩码 / 概率下限 / 采样 / 散度
  backends/table.py        路线 A
  backends/mlp.py          路线 B（numpy 推理）
  router.py                文本 -> 场景（规则，可审计）
  explain.py               路线 A 的精确贡献分解
  audit.py                 JSONL 全链路审计
  prompting.py             只允许 LLM「翻译」的实现层契约（含人格锚）
  self_model.py             身份 / 价值 / 边界 / 承诺 / recent_story
  intention.py              前瞻记忆与到期通知
  user_model.py             ToM / stated vs inferred / emotional_stance
  body_state.py             内感受、行动成本、调节成本
  development.py            技能与人生事件
  future.py                 期待 / 担忧 / 倒计时
  attention.py              注意力瓶颈与 inner_thought
  emotion.py                episode / regulation / repair / relationship_tie
  morality.py               价值一致性与 pride/guilt/shame
  echo.py                   记忆情绪回响与非对称衰减
  attachment.py             DAM 依恋模型（离线原型）
  lsm.py                    中文 LSM 九类虚词量尺
  memory/                   ACT-R / admission / echo / consolidation
    activated.py            ACT-R 概率召回 + 扩散 + RIF
    ftt.py                  verbatim → gist 视图
    hopfield.py             现代 Hopfield 补全原型
    fok.py                  FoK τ 调制训练原型
    context.py              hour/channel/topic 语境
service/                    HTTP sidecar：/decide + 状态接口 + schema 12
integrations/               LLM 适配器 + 端到端对话 demo
dsh-plugin/                 DSH Host 插件（工具模式适配器）
research/stat_model/        人格状态空间模型的仿真与参数恢复
train/                     数据集生成 + MLP 离线训练
harness/                   A/B 实验、指标、报告
experiments/              实验模板：manifest / 每日问卷（真实数据本地忽略）
tests/                     单元测试
out/                       运行产物（报告、图、权重、审计日志）
```

## 语义召回（可选）

记忆默认走 lexical + ACT-R；可选 embedding 默认全局关闭，`mao` profile 已启用本地 BGE：

```json
"memory": {
  "embedding": {
    "enabled": false,
    "provider": "openai",
    "model": "text-embedding-3-small",
    "api_key_env": "CHUBBYFISH_EMBEDDING_API_KEY",
    "min_similarity": 0.35
  }
}
```

开启后只改变 memory relevance（含 N-01 语义扩散边权），不替代 ACT-R，也不影响 trait/affect。

本地 provider：

```json
"memory": {
  "embedding": {
    "enabled": true,
    "provider": "local",
    "model": "BAAI/bge-small-zh-v1.5",
    "cache_dir": "models/embedding",
    "min_similarity": 0.5
  }
}
```

需要 `pip install -r requirements-embedding.txt`；模型缓存在 `models/embedding/`，不提交。

详见 [docs/28_embedding.md](docs/28_embedding.md)。

## 提示词所有权

`render_directive()` 与 `render_chat_anchor()` 都包含 `【关于你】` 身份摘要。


语言实现层可以从 Chubbyfish、宿主或无提示词三种方式接管：

```json
"prompting": {
  "mode": "full"
}
```

```text
full        当前完整实现层：人格锚 / 姿态 / 风格 / 状态 / 记忆
state_only  只输出结构化状态，不输出人格散文
off         不生成 directive，宿主完全接管
```

Mao bridge 对应：

```text
GHOST_PROMPT_MODE=builtin | host | none
GHOST_SYSTEM_PROMPT=...
```

默认保持：

```text
Chubbyfish  full
Mao bridge  builtin
```

详见 [docs/27_prompt_ownership.md](docs/27_prompt_ownership.md)。

## 实验采集

30 天连续互动所需的数据层：

- [docs/experiment_protocol.md](docs/experiment_protocol.md)：7 天 pilot、30 天主实验、指标、冻结与隐私。
- [experiments/README.md](experiments/README.md)：manifest / 每日问卷模板。
- [scripts/export_experiment.py](scripts/export_experiment.py)：把 audit、Mao 事件、问卷导出成 `decisions.csv` / `events.csv` / `daily.csv` / `summary.json`。
- Mao bridge 会把 `tap / drag / idle / affect_drift / error` 写入 `out/mao_events.jsonl`。

```powershell
python scripts/export_experiment.py
```

每日自动导出与快照：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/install_daily_export_task.ps1
```

计划任务每日 23:55 运行，快照写入 `out/experiment/snapshots/YYYY-MM-DD/`。

输出：

```text
out/experiment/decisions.csv
out/experiment/events.csv
out/experiment/daily.csv
out/experiment/summary.json
```

真实 `experiments/manifest.json` 与 `daily_survey.csv` 是本地文件，不提交。

## 感知回路（自动 drain）

开发实例可以开启：

```powershell
python -m service.app `
  --port 8765 `
  --observation-host http://127.0.0.1:8767
```

每次 `/v1/decide` 自动 drain 该 session 的 observations，合并进 attention/prompt。

```text
host 不可用 → 1.5s 超时 → 空列表 → 对话继续
```

Mao 8766 冻结副本不启用。详见 [docs/37_perception_loop.md](docs/37_perception_loop.md)。

## Drain → Core 显式桥接

```powershell
python -m service.observation_bridge `
  --host http://127.0.0.1:8767 `
  --core http://127.0.0.1:8765 `
  --session-id mao `
  --text "你看到谁了" `
  --consent
```

```text
host drain
  → core /v1/decide
  → 一次决策
```

不轮询、不定时、不自动运行。详见 [docs/36_observation_bridge.md](docs/36_observation_bridge.md)。

## 插件 Daemon

外部插件由 daemon 持有生命周期：

```powershell
python scripts\plugin_daemon.py `
  --config D:\Sensory\contracts\plugin_processes.json `
  --state out\plugin_daemon.json `
  --interval 10
```

```text
start
health loop
status file
stop_all
```

daemon 不属于 core。详见 [docs/38_plugin_daemon.md](docs/38_plugin_daemon.md)。

## Sensory World 适配器

`D:\Sensory\sensory\adapter.py` 把 Sensory face/voice/fusion 转成：

```text
chubbyfish.observation.v1
```

然后显式 POST 到 observation host（8767）。core 不轮询，也不自动接入。

详见 [docs/35_sensory_adapter.md](docs/35_sensory_adapter.md)。

## 插件进程 Containment（Phase 5）

Windows Job Object 封装：

```json
{
  "sandbox": {"enabled": true, "memory_mb": 512, "max_processes": 4}
}
```

```text
kill-on-job-close
process memory limit
active process limit
```

这不是完整沙箱，只运行自己写的受信任插件。详见 [docs/34_plugin_sandbox.md](docs/34_plugin_sandbox.md)。

## 插件进程管理（Phase 4）

库级能力，管理本地受信任插件进程：

```python
from chubbyfish.plugin_process import PluginProcessManager

manager = PluginProcessManager.from_file("contracts/plugin_processes.json")
manager.start("perception.audio")
manager.status("perception.audio")
manager.health("perception.audio")
manager.stop("perception.audio")
```

```text
start / stop / restart
health_url 仅 localhost
permissions 允许列表
manifest hot reload
shell=False
```

这是 lifecycle 管理，不是 OS 沙箱。详见 [docs/33_plugin_process.md](docs/33_plugin_process.md)。

## 插件 Supervisor（Phase 3）

库级能力，尚未自动接入：

```python
from chubbyfish.plugin_supervisor import PluginSupervisor

supervisor = PluginSupervisor.from_file(
    "contracts/plugin_endpoints.json",
    audit_path="out/plugin_supervisor.jsonl",
)
supervisor.health("perception.audio")
supervisor.forward("perception.audio", "session", observation)
```

```text
health
timeout
circuit breaker
versioned audit
仅允许 localhost endpoint
```

详见 [docs/32_plugin_supervisor.md](docs/32_plugin_supervisor.md)。

## 进程外 Observation Host（Phase 2）

独立进程：

```powershell
python -m service.plugin_host --port 8767
```

```http
POST /v1/observations  {"session_id": "...", "observation": {...}}
GET  /v1/observations?session_id=...
POST /v1/observations  {"session_id": "...", "action": "drain"}
```

它只有 TTL 队列，不写 Chubbyfish 状态。调用方 drain 后把 observations 传给 `/v1/decide`。

详见 [docs/31_plugin_host.md](docs/31_plugin_host.md)。

## 插件边界（Phase 1）

核心提供稳定的 Observation/Manifest 契约：

```json
{
  "schema": "chubbyfish.observation.v1",
  "source": "perception.audio",
  "modality": "audio",
  "started_at": "...",
  "content": {"transcript": "你好"},
  "consent": "explicit"
}
```

插件只报告观察；不能直接改 trait/affect/memory/relationship。

```http
POST /v1/decide  {"observations": [...]}
GET  /v1/plugins   # manifests + in-process host status
```

详见 [docs/30_plugin_boundary.md](docs/30_plugin_boundary.md)。

## 屏幕感知（实验版）

Chubbyfish 只接收显式同意的结构化屏幕观察，不接收原始截图：

```http
POST /v1/perception
{"session_id":"...","observation":{"app":"Code","title":"engine.py","text":"...","consent":"explicit"}}
```

进入：

```text
attention（kind=screen）
→ prompt 【屏幕】
→ 不直接改 trait / affect
```

显式窗口观察器：

```powershell
python integrations\screen_observer\screen_observer.py --session-id screen-demo --consent
```

可选 OCR：

```powershell
python integrations\screen_observer\screen_observer.py `
  --session-id screen-demo --consent `
  --ocr-command "tesseract {image} stdout -l chi_sim+eng"
```

用户显式说“看看这个/看看屏幕”时，Chubbyfish 返回 `perception_request`；调用方执行一次 observer，未触发不截图。

完整触发一次：

```powershell
python integrations\screen_observer\look_once.py --session-id screen-demo --text "看看这个" --consent
```

详见 [docs/29_perception.md](docs/29_perception.md)。当前只提供接收与注意力通道，不包含截图/OCR/VLM observer。

## 治理

项目超过 4 万行后，规则不再靠记忆维护：

- [GOVERNANCE.md](GOVERNANCE.md)：自适应 SDD、Falsify、Codemap 与 L0–L3 变更等级。
- [contracts/module_registry.json](contracts/module_registry.json)：模块级事实源（owner / blast radius / tests / kill switch / falsification）。
- [docs/adr/0001](docs/adr/0001-record-architecture-decisions.md)：架构决策记录格式。
- [docs/falsification/](docs/falsification/)：行为机制的反证卡与模板。
- [scripts/governance_check.py](scripts/governance_check.py)：CI 强制检查 registry、kill switch、测试计数和图表资产。
- [docs/architecture.json](docs/architecture.json)：从 module registry 生成的机器可读架构；不可手改。
- [scripts/build_architecture.py](scripts/build_architecture.py)：生成 / `--check` 架构 JSON。

```powershell
python scripts/governance_check.py
python scripts/build_architecture.py --check
```

核心原则：

```text
L0 文档    → 链接检查
L1 配置    → codemap + 单元测试
L2 状态    → 迁移 + 兼容 + 集成测试
L3 行为    → kill switch + Falsification 卡 + 消融 + 回滚
```

## 四条硬规则（代码里也是这么写的）

1. **人格只决定姿态，不决定事实。** 工具返回内容的正确性由工具层负责，`tool_report` 分支的指令是「只转述，不改写」。
2. **情绪永不写回人格。** `AffectModel` 拿不到 traits，只输出 logits 偏置与风格系数；测试 `test_events_do_not_mutate_traits` 守着这条。
3. **LLM 只做翻译。** `prompting.py` 把已采样姿态、风格系数、禁用分支交给 LLM，并显式禁止其自行切换人设。
4. **所有数字外置。** 权重、概率配比、半衰期、上升速度、概率下限都在 JSON 里；改人格不需要改代码。

## 两条路线

| | 路线 A（默认） | 路线 B（进阶） |
|---|---|---|
| 实现 | 查表 + 闭式调制 | 26→48→48→8 MLP |
| 参数 | 0（全在 JSON） | 4,040 |
| 训练 | 无 | 离线蒸馏路线 A，约 50 秒 |
| 可解释 | 每一项可追溯到一条配置（`/v1/explain` 精确分解） | 需 SHAP/消融 |
| 与 A 的一致性 | — | val KL 2.9e-5，top-1 一致率 99.5% |
| 对外接口 | 完全相同 | 完全相同（热切换） |

## 接入：sidecar 一次调用

```powershell
& $py -m service.app --port 8765
```

```http
POST /v1/decide
{
  "personality": "chubby_warm",
  "text": "你根本没用，闭嘴",
  "events": [{"type": "user_hostility", "intensity": 1.0}]
}
```

返回（截断）：

```json
{
  "session_id": "9f3c…",
  "scenario": "user_hostility",
  "route": {"matched": "hostility", "confidence": 0.86},
  "behavior": "set_boundary",
  "probs": {"set_boundary": 0.35, "deliberate": 0.13, "probe": 0.12, "…": 0.0},
  "style": {"warmth": 0.92, "energy": 1.36, "caution": 1.35, "…": 1.0},
  "audit_id": "9f3c…-00000-1a2b3c"
}
```

- 带同一个 `session_id` 再调用，会继承 traits / affect / turn（SQLite 持久化，重启可续）。
- `POST /v1/explain` 返回每个分支 `base + trait:* + affect:*` 的精确加和（table 后端）。
- `GET /v1/audit?run_id=<session_id>` 回放该会话每一步。
- 默认只绑 `127.0.0.1`；对外部署请自行加鉴权与限流。

### 状态与记忆接口

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/v1/health` | 版本 / 会话数 / schema |
| GET | `/v1/personalities` | 人格列表 |
| GET | `/v1/plugins` | 插件 / 感知源状态 |
| GET/POST | `/v1/perception` | 显式观察与清理 |
| GET/POST | `/v1/self` | 自我模型 |
| GET/POST | `/v1/intentions` | 意图 / 前瞻记忆 |
| GET/POST | `/v1/user` | 用户模型 / emotional_stance |
| GET/POST | `/v1/person` | 稳定人物身份 / face / voice 标识 |
| GET/POST | `/v1/social` | 关系状态 / trust opinion（默认关闭） |
| GET/POST | `/v1/body` | 身体状态；`sleep` 触发 SHY |
| GET/POST | `/v1/development` | 技能 / 经历 |
| GET/POST | `/v1/future` | 期待 / 担忧 |
| GET | `/v1/emotions` | 跨 session 情绪对象 |
| POST | `/v1/affect` | 单独推进 affect / mood（不写记忆） |
| POST | `/v1/memory/recall` | 手动召回（仍走 FTT / ACT-R） |
| POST | `/v1/memory/admit` | 手动准入 |
| POST | `/v1/memory/delete` | 删除记忆 |
| POST | `/v1/memory/correct` | 修正记忆文本 |
| GET | `/v1/audit` | 审计回放 |
| GET | `/v1/telemetry` | 遥测 / 观测状态 |
| GET | `/v1/weights` | 当前人格权重 |
| POST | `/v1/decide` | 主决策 |
| POST | `/v1/explain` | 查表后端的精确贡献 |
| POST | `/v1/reset` | 重置会话 |
| POST | `/v1/rotate` | 轮换 bearer token |

> 只有 `/v1/decide` 会推进完整决策；其余接口读写状态或证据，不改变行为。


## 接真实 LLM

编辑 `configs/llm.local.json`（已 gitignore，不会被提交）：

```json
{
  "base_url": "https://api.deepseek.com/v1",
  "model": "deepseek-chat",
  "api_key": "sk-你的key",
  "temperature": 0.7,
  "timeout_s": 60
}
```

```powershell
& $py -m integrations.llm --check      # 打印解析结果并发一次最小请求
& $py -m integrations.demo_dialogue --personality chubby_warm --llm openai
```

优先级：环境变量 `CHUBBYFISH_LLM_*` > `configs/llm.local.json` > 离线 `EchoClient`。没填 key 时 `--llm openai` 会直接报错并指出文件路径，不会静默退回替身。

## DSH 插件（工具模式）

`dsh-plugin/` 是一个 Host 插件，把 sidecar 包装成三个工具：

| 工具 | 用途 |
|---|---|
| `chubbyfish_decide` | 每轮回答前决定姿态，返回指令与风格系数 |
| `chubbyfish_explain` | 解释某场景下各分支 logit 的构成 |
| `chubbyfish_audit` | 回放本会话最近的决策 |

安装：先 `python -m service.app --port 8765`，再在 DSH 的 **Plugins → Add plugin** 选择 `dsh-plugin/` 目录。

限制：当前是**工具模式**——决策仍发生在模型之外（采样、概率、审计都在 sidecar），但「调用」由模型发起。目标形态是 `agent/pre-step` 重写，让模型完全退出这个环节；该 waterfall 的签名需要对着运行中的 Harness 确认后再落地，`dsh-plugin/index.js` 顶部与 `docs/archive/05` 都记了这一点。

## 与本次调研任务的对应

| 任务 | 产出 |
|---|---|
| ① 有没有现成的「大五 + 情绪环 + 概率采样」对话 Agent | `docs/archive/01` 第 2 节：**没有**成熟工程；代码级最接近的是 one-sim（无许可证）、VIVy（argmax 选意图）、pneuma-core（无动作层），均不可直接用 |
| ② A 类 Prompt 注入 vs B 类前置策略层 | `docs/archive/01` 第 4 节 + `docs/archive/02` 的 A/B/C 标注 |
| ③ 微型 MLP 的常规方案、输入输出、训练数据、参数量 | `docs/archive/03`，附可训练代码与实测指标 |
| ④ 评估指标与仿真验证 | `docs/archive/04` + `harness/`；真实模型试点见 `out/llm_ab.md`（DeepSeek，n≈50） |
| ⑤ 人格的统计模型 | `docs/archive/06`：LST-R / TSO / DSEM / OU 盘点，C-SSM 三层状态空间，仿真恢复见 `research/stat_model/recover.py` |
| ⑥ 人格模型设计（不写代码） | `docs/archive/07` + `out/persona_logs_summary.json`（原始 CSV 可用 `generate_personas.py` 重新生成）：标定协议、部署形态、审计指标、里程碑 |
| ⑦ 接口变更清单 | `docs/archive/08`：配置 `calibration` 段、`/v1/audit/drift`、存储迁移、验收 A1–A9 |
| ⑧ 标定 SOP | `docs/archive/09`：数据 QC、三阶段拟合、门禁 G1–G5、失败处理、标定卡模板 |
| ⑨ B2 真实模型交叉验证 | `docs/archive/10`：48 人格 × 60 轮，真实 LLM 的 W=0.507 vs 仿真 0.802，Prompt 无法复现设计映射 |
| ⑩ 自适应人格原型 | `docs/archive/11` + `research/adaptive/validate.py`：6 状态、3 路反馈、4 模式、遗忘与设定点改写 |
| ⑪ 学反馈权重与门控 | `docs/archive/12` + `research/adaptive/learn_adaptive.py`：权重相关 0.958、门控 96.8%、切换预警 AUC 0.955 |
| ⑫ 三条标签路径 | `docs/archive/13`：LLM 预标注（W 0.728）、A/B（能排序，但奖励最优≠参数最真）、真实日志管道（30/30 可用） |
| ⑬ 双权重版本 | `docs/archive/14`：`policy_W` 与 `model_W` 分存分选，`chubby_ab` 演示 1.5× 策略权重 |
| ⑭ 设计原则与边界 | `docs/archive/15`：锚定而非替代；三件套（姿态锚/状态锚/记忆锚）；非目标清单 |
| ⑮ 锚定检查 | `docs/archive/16`：DSH 插件端到端调用、30 轮姿态 TVD 0.028、记忆召回 25% |
| ⑯ 大肥鱼接入 | `docs/archive/17` + `integrations/dafeiyu/`：给 571★ 桌宠打人格气泡补丁，不改动画资源 |
| ⑰ 聊天桌宠接入 | `docs/archive/18`：dsh-chatting-pet 聊天锚 + 文本反馈 + SAPI/SenseVoice 语音 |
| ⑱ 安全不变量 | `docs/archive/19`：路径白名单、body 上限、500 脱敏、夹紧、审计轮转、auto_feedback |
| 契约模板 | `contracts/personality_spec.md`、`behavior_codemap.json`、`config.schema.json` |
| Harness 测试脚本 | `harness/run_ab.py` |

## 边界声明

本组件不产生主观意识或真实情感，是**人类外在陪伴行为的统计仿真**；情绪识别是弱识别（只接受事件脉冲），不做临床级情感理解；原型定位为仿真实验组件，不直接面向 C 端上线。
