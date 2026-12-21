# 文档入口

- [项目介绍](PROJECT_INTRODUCTION.md)：心智引擎、感知层与理论来源的一页总览。
- [Stimulus 分类](45_stimulus_classification.md)：user_direct / third_party / self_output / tool_result 等。
- [显式看屏幕 OCR](44_screen_ocr.md)：说“帮我看看屏幕上写了什么”。
- [表现层 prompt 路径审计](43_presentation_prompt_audit.md)：idle / task / executor 是否绕过心智引擎。
- [桌宠 prompt 回流修复](42_pet_prompt_loop.md)：idle 指令不再被当成用户记忆。
- [心智引擎监控面板](46_telemetry_monitor.md)：/v1/telemetry、曲线与阈值。
- [一键启动开发栈](41_start_stack.md)：DSH 重启后恢复 8765 / 8767 / 8770 与音频 worker。
- [Observation Gateway](40_observation_gateway.md)：B站 / QQ / 屏幕 / 任务 / 系统音频先进入观察，再进入心智引擎。
- [预研计划表](39_pre_research_plan.md)：未实现/弱实现项、优先级、验收标准、明确不做。


> 这里只保留五个入口。旧文档已移入 [`archive/`](archive/)，保留编号与原始细节，供追溯；新读者从下面五篇开始即可。

| 入口 | 回答什么问题 | 适合谁 |
|---|---|---|
| [1 · 决策](1_决策.md) | 为什么做成现在这样，哪些是硬约束 | 产品 / 评审 |
| [2 · 设计](2_设计.md) | 人格、状态、模式、双权重、记忆锚怎么算 | 工程师 |
| [3 · 接入](3_接入.md) | sidecar、DSH 插件、桌宠、语音怎么接 | 集成方 |
| [4 · 安全与运维](4_安全与运维.md) | token、限流、审计、保留期、脱敏、迁移 | 运维 / 安全 |
| [5 · 实验与验证](5_实验与验证.md) | 哪些结论有数据，哪些还没有 | 研究 / 评审 |

## 代码地图

```
chubbyfish/          核心：traits / affect / emotion / adaptive / engine / memory / prompting
service/             HTTP sidecar：app / store（schema 12）/ 审计与会话
contracts/           行为池、场景、人格、配置 schema（唯一事实源）
integrations/        桌宠桥（chatting-pet / dafeiyu）
dsh-plugin/          DSH Host 插件（工具模式）
harness/ research/   仿真、LLM A/B、标定脚本
tests/               542 个 Python 测试 + 19 个 Node 测试
```

## 快速开始

```powershell
python -m service.app --port 8765
python -m chubbyfish.cli decide --text "你好" --personality chubby_calm
python -m unittest discover -s tests
python scripts/check.py      # compile + Python + Node + patch check
```

## 一句话定位

数学模型负责「以什么姿态说」和「记住什么事实」；LLM 负责「具体怎么说」和知识与推理。它不是人类仿真器，而是人格锚 + 记忆索引。

## 延伸阅读

- [别人的算法与借鉴](related_work.md)：CharacterGLM / RoleLLM / InCharacter / CharacterEval / DPC / Personality Sliders / Generative Agents 的代码级拆解，以及借/不借清单。
- [选择理论的算法位置](choice_theory.md)：Thurstone / Bradley–Terry / Luce / McFadden / 前景理论 / DFT / 贝叶斯采样的核对与映射，说明我们的 softmax 是 conditional logit，以及哪些只能借概念。
- [机器可读架构](architecture.json)：从 module_registry 生成，`--check` 防漂移。
- [治理规则](../GOVERNANCE.md)：自适应 SDD、Falsify、Codemap、L0–L3 变更等级。
- [感知回路（自动 drain）](37_perception_loop.md)：`/v1/decide` 自动 drain 8767，fail-open，Mao 不启用。
- [Drain → Core 显式桥接](36_observation_bridge.md)：host 8767 drain 后送 /v1/decide；手动、带 consent。
- [插件 Daemon](38_plugin_daemon.md)：外部插件 start/health/状态文件/stop_all；core 不改。
- [Sensory World 适配器](35_sensory_adapter.md)：Sensory face/voice/fusion → observation host；显式桥接，不自动接入。
- [插件进程 Containment（Phase 5）](34_plugin_sandbox.md)：Windows Job Object、内存/进程数限制、kill-on-close；非完整沙箱。
- [插件进程管理（Phase 4）](33_plugin_process.md)：start/stop/restart、权限允许列表、manifest 热加载；非 OS 沙箱。
- [插件 Supervisor（Phase 3）](32_plugin_supervisor.md)：health、timeout、熔断、版本审计、仅本地 endpoint。
- [进程外 Observation Host（Phase 2）](31_plugin_host.md)：8767、TTL 队列、manifest、drain 到 decide。
- [插件边界（Phase 1）](30_plugin_boundary.md)：Observation/Manifest 契约、注册表、插件只报告不修改。
- [屏幕感知（实验版）](29_perception.md)：显式 consent、TTL、脱敏、attention/prompt；不含截图/OCR/VLM。
- [Embedding（可选语义召回）](28_embedding.md)：默认关闭；只改 relevance，不替代 ACT-R。
- [提示词所有权](27_prompt_ownership.md)：full / state_only / off 与 Mao bridge 的 builtin / host / none。
- [实验协议](experiment_protocol.md)：7 天 pilot、30 天采集、指标、冻结与隐私。
- [情绪闭环收束](26_emotion_arc_closure.md)：回忆削弱、修复关闭、关系软上限。
- [核心环与概念索引](24_core_loop.md)：每个模块挂在 `step()` 的哪一点、状态所有权与五条不变量。
- [M1–M9 之后的设计补充](25_design_supplement.md)：情绪回响与情绪弧、核心环所有权、M10 分片和待决项。
- [心智维度讨论与计划](22_mind_dimensions_plan.md)：当前心智引擎 vs 人类维度、四个关键缺口、M1–M9 建设顺序、验收标准和不做清单。
- [时间设计：事件线与时间线](21_temporal_design.md)：为什么 `dt_turns` 不能同时表示事件、真实时间和调度心跳；两条线如何并行、如何互动，以及状态推进、持久化、测试和迁移方案。
- [记忆激活：忘却不是删除](memory_activation.md)：ACT-R 激活、访问强化、三级激活、概率召回，以及它和人格回路的解耦契约。

- [情绪动力学 P0](47_affect_dynamics.md)：微噪声、软饱和、基线带。

- [记忆污染与名字恢复](48_memory_name_repair.md)：清理旧 idle 记忆，恢复身份优先级。

- [闲聊触发时间策略](49_idle_timing.md)：从固定 30s 改为沉默 hazard。
- [记忆审计与召回有效性预研](50_memory_audit_and_efficacy_pre_research.md)：E-01 探针、E-02 字段冻结建议。

- [Person Identity](51_person_identity.md)：名字/人物身份与事件记忆分层。

- [身份归属与多人物隐私算法调研](52_identity_attribution_algorithms.md)：face/voice、open-set、diarization、ASD、模板保护。

- [CLS 神经记忆混合](53_cls_neural_memory_hybrid.md)：N-01～N-04 原型与落地状态。

- [神经科学记忆理论](54_neuroscience_memory_theories.md)：T-01～T-07 生命周期机制与执行结果。

- [学科层级导航](55_science_layer_navigation.md)：七层地图与现成算法成色。

- [开源实现清单](56_opensource_implementation_inventory.md)：ALMA、I-02～I-08、依赖与许可判定。

- [社会层统计模型](57_social_layer_statistical_models.md)：依恋 / 社会基线 / 关系更新的可计算层。
- [StructMem 事件绑定](58_structmem_event_binding.md)：event_id、双视角抽取、跨事件摘要与不污染引擎的接线点。
- [记忆分层计划](59_memory_tiers_plan.md)：working / STM / LTM / archive 的规则、阶段和验收。
- [临床模型计划](60_clinical_models_plan.md)：provenance、formulation、自传体层级与风险边界。
- [联盟与依恋记忆](61_alliance.md)：bond、目标、任务、破裂与修复。
- [会话记忆](62_session_memory.md)：议程、作业、capsule 与下一步。
- [图式与叙事记忆](63_schema_narrative.md)：触发→信念→情绪→应对→结果，章节与叙事。
- [临床结构模拟评测](64_clinical_simulation_eval.md)：30/30 结构往返检查。
- [临床结构进入 prompt](65_clinical_prompt_integration.md)：紧凑假设段、风险抑制与本地保留。
- [临床上下文相关性](66_clinical_context_relevance.md)：预算、时效与话题筛选。
- [多模态感知计划](67_multimodal_perception_plan.md)：视频/声音/自述的融合、边界与模拟。
- [网络外部观察](68_network_observation.md)：显式 URL、不可信观察与边界。
- [代码版本解析](69_code_version_parsing.md)：R / Python / Shell 的文件识别与版本事实提取。
- [小模型工具规划](70_tool_planner.md)：只选工具，不读代码，带确定性回退。
- [代码巡览器](71_code_curator.md)：GitHub/Zenodo 搜索、下载、解析、入库。
- [巡览器重试与 cursor](72_code_curator_retry.md)：429 退避、旧条目跳过、三天循环。
- [三天计划任务](73_code_curator_scheduler.md)：Windows 计划任务安装脚本（未执行）。
- [巡览质量评估](74_code_curator_quality.md)：真实 fixture、live 限额与失败分类。
- [源预算与 Zenodo 兜底](75_source_budget.md)：GitHub 429/403、限速与 406 降级。
- [Token 与任务包装](76_token_and_task_wrapper.md)：token 文件、计划任务包装器。
- [Live 巡览验证](77_live_curator_validation.md)：带 token 的 GitHub/Zenodo 实跑结果。
- [计划任务已注册](78_scheduled_curator_registered.md)：三天任务、手动运行与索引结果。
- [网页搜索 worker](79_web_search.md)：搜索 API、network.search 与不可信边界。
- [搜索意图路由](80_search_intent_routing.md)：“搜一下” → web search → observation → Mao。
- [记忆硬锚点与安全约束](81_memory_anchors.md)：精确锚点、安全红线、L0/L1/L2 视图。
- [记忆 probe 与 L1](82_memory_probe.md)：生产记忆评测、锚点保留、Mao 切换到 L1。
- [记忆锚点回填与安全标记](83_memory_backfill_flag.md)：旧记忆回填、手工 flag API。
- [候选记忆 inbox](84_memory_candidates.md)：候选不直接入长期记忆，人工 promote/dismiss。
- [自动候选 consolidation](85_auto_candidates.md)：自动汇总先进入候选队列。
- [候选冲突预筛](86_candidate_conflicts.md)：候选与 active 记忆的重复/冲突提示。
- [候选记忆 UI](87_candidate_ui.md)：本地候选 inbox 页面。
- [候选编辑与批处理](88_candidate_edit.md)：编辑后再 promote、批量操作。
- [候选安全标记编辑](94_candidate_safety_flag.md)：编辑候选时设置/清除 safety_guard。
- [候选冲突图](89_candidate_conflict_graph.md)：UI 中候选与 active 记忆的冲突边。
- [交互式冲突图](90_interactive_graph.md)：点击节点定位候选/查看 active。
- [候选互相冲突](92_candidate_peer_conflicts.md)：pending 候选之间的冲突边。
- [力导向冲突图](95_force_layout.md)：二列/力导向布局切换。
- [生产记忆审计](96_memory_audit.md)：active/候选/安全/锚点/召回审计。
- [审计安全筛查](97_audit_safety_screen.md)：对 active 记忆运行 safety.assess。
- [内部 FTS5 搜索](98_internal_fts_search.md)：token/锚点哈希索引搜索 API。
- [FTS 可选预筛](99_fts_prefilter.md)：无 embedding 时可启用 FTS 候选过滤。
- [候选导出](91_candidate_export.md)：API/UI 导出 JSONL。
- [候选 Markdown 导出](93_candidate_markdown_export.md)：可读评审稿导出。
- [临床结构模拟评测](64_clinical_simulation_eval.md)：30/30 结构往返检查。
- [临床结构进入 prompt](65_clinical_prompt_integration.md)：紧凑假设段、风险抑制与本地保留。
- [临床上下文相关性](66_clinical_context_relevance.md)：预算、时效与话题筛选。
- [架构图（2026-12-11）](assets/architecture-2026-12-11.svg)：分层记忆、临床结构、风险优先与写回。
- [路由与决策流（2026-12-11）](assets/routing-decision-2026-12-11.svg)：`/v1/decide` 的安全优先执行次序。
- [架构图（2026-12-04，历史）](assets/architecture-2026-12-04.svg)：六层架构与可拆神经调制器。
- [路由与决策流（2026-12-04，历史）](assets/routing-decision-2026-12-04.svg)：旧版执行次序。
- [社会层盲评协议](experiments/social_blind_eval.md)：A/B 匿名化、三维评分与 Kill 判据。
