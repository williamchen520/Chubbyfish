# 预研计划表

状态：计划  
日期：2026-12-02  
代码冻结：Chubbyfish `b52700b` · Sensory `141dd49` · Mao `r6`

> 这份表只记录**尚未实现**或**只完成弱版本**的事项。  
> 预研不等于承诺，也不等于已经接入实验。

---

## 1. 当前已具备

```text
核心
  Observation / PluginManifest 契约
  进程内 plugin host
  进程外 observation host
  Supervisor / 熔断 / 版本审计
  插件进程管理 + Job Object containment
  /v1/decide 自动 drain observations

Sensory
  InsightFace 人脸
  Resemblyzer 声纹
  MediaPipe blendshapes
  prosody / text / expression late fusion
  per-person baseline
  faster-whisper tiny
  本地 HTTP 插件
  显式 capture
  consent 面板 / pause / delete
  弱 blink liveness
  本地评测 harness
```

---

## 2. 预研计划表

| ID | 优先级 | 预研项 | 现状 | 依赖 | 验收标准 | 风险 / 边界 |
|---|---|---|---|---|---|---|
| P-01 | P0 | 标准评测集与阈值标定 | 有 `sensory.evaluate`，没有固定标注集 | 授权数据、标注规范 | 固定集上 FAR/FRR/ECE 可复现；阈值有版本号 | 小样本偏差；不能拿单次结果当结论 |
| P-02 | P0 | Liveness 作为采集门 | 有 blink 弱证据，未接入 capture/identity | liveness + capture | 未通过活体不进入人脸身份确认；可回退 | blink 不是安全级 anti-spoof |
| P-03 | P0 | 系统级可见状态与一键暂停 | 有浏览器面板，无桌面级指示器 | 桌面 UI / tray / 快捷键 | 全局可见“正在看/听”；一键暂停；审计 | 不能只靠网页；要防误以为未采集 |
| P-04 | P0 | 观察保留、删除、加密 | 有单条删除，无完整保留策略 | 存储、密钥管理 | 按人/会话/TTL 删除；生物特征加密；导出 | 生物特征属于敏感数据 |
| P-05 | P1 | ASR base/small 与流式 | tiny 文件模式可用 | faster-whisper | 流式首字延迟、WER、CPU 占用达标 | CPU 延迟；tiny 中文误识别明显 |
| P-06 | P1 | 说话人分离 | 无 | pyannote / 专用模型 | 多人对话 DER；说话人时间段稳定 | 依赖重；多人隐私 |
| P-07 | P1 | 文本语义与反讽 | 小型中文词典 | 本地文本模型 | 标注集 accuracy/校准；反讽子集单独报告 | 词典覆盖有限；模型置信度可能虚高 |
| P-08 | P1 | 头部姿态、视线、AU | MediaPipe blendshapes | MediaPipe / AU 模型 | 姿态/视线误差；AU 与人工标注一致性 | 不能推断人格、诚信、健康 |
| P-09 | P1 | 模型/阈值注册表 | 无 | plugin manifest | 每次观察记录 model/hash/threshold/calibration | 版本漂移会让实验不可归因 |
| P-10 | P1 | 多人物跟踪 | 单帧最大人脸 | tracking / ReID | 多人 ID 稳定；未知人不误认 | 复杂度与隐私显著上升 |
| P-11 | P2 | 安全级 anti-spoof | 只有 blink 挑战 | 专用活体模型 | 回放/面具攻击集通过率达标 | 不能把 blink 当安全边界 |
| P-12 | P2 | 观察聚合与趋势 | 单次 fusion | 时间窗、会话状态 | 趋势只作弱证据；不直接写 core | 误判会累积 |
| P-13 | P2 | Sensory person → core user 映射 | 明确不自动映射 | 显式 consent、身份图 | 人工确认后映射；可撤销；审计 | 绝不能自动合并身份 |
| P-16 | P2 | 外部身份绑定（E-08） | 只有本地 person API，未接 Sensory | E-08、显式 consent | 未确认不绑定；可撤销；按 person 过滤召回 | 见 `50_memory_audit_and_efficacy_pre_research.md` §4 |
| P-17 | P2 | 多人物归属与隐私门（E-09） | 未做 | E-08、P-10、P-13 | 陌生人不建档；多人不串记忆；present/owner 分离 | 见 `50_memory_audit_and_efficacy_pre_research.md` §4 |

### P-16 / P-17 当前决定

```text
暂缓实施
不进入本轮开发
先保持单用户 person identity
```

重新启动条件：

```text
单用户身份层稳定
consent / 撤销交互明确
固定评测集与 FAR/FRR/ECE 可用
owner / present / unknown 的产品语义确定
```

详细方案见：

- `docs/50_memory_audit_and_efficacy_pre_research.md` §4
- `docs/52_identity_attribution_algorithms.md`
| P-14 | P2 | 30 天感知实验 | 未开始 | 伦理、预注册、基线 | 预注册指标；与 Mao r6 实验隔离 | 不能污染当前 30 天实验 |
| P-15 | P2 | 观察数据导出与回放 | 无 | 存储格式 | 可导出、可回放、可删除 | 回放不得重新上传云端 |

---

## 3. 预研顺序

```text
第一组（可信度）
  P-01 标准评测集
  P-02 liveness gate
  P-03 系统级可见状态
  P-04 保留/删除/加密

第二组（可用性）
  P-05 ASR base/small/流式
  P-06 说话人分离
  P-07 文本语义/反讽

第三组（精细感知）
  P-08 头部姿态/视线/AU
  P-09 模型注册表
  P-10 多人物跟踪

第四组（实验）
  P-11 安全级 anti-spoof
  P-12 趋势聚合
  P-13 身份映射
  P-16 外部身份绑定
  P-17 多人物归属与隐私门
  P-14 30 天感知实验
  P-15 导出/回放
```

---

## 4. 明确不做

```text
always-on 摄像头
always-on 麦克风
云端上传原始音视频
用表情推断人格/诚信/健康
把弱情绪证据写成事实
让感知直接改 trait / affect / memory
自动把 Sensory person_id 映射 user_id
把 blink liveness 当安全级认证
```

---

## 5. 当前实验边界

```text
Mao 8766：r6 冻结，不启用感知回路
开发 8765：启用 observation-host 自动 drain
Sensory 8770：显式 capture / 显式 observe
Observation Host 8767：TTL 队列
```

任何 P-14 感知实验都必须：

```text
新冻结 tag
新数据目录
新端口/配置
预注册指标
```

不能直接复用 Mao r6 的实验数据。
