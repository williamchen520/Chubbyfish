# 身份归属与多人物隐私：算法调研

日期：2026-12-03  
状态：调研，不是实现承诺  
对应：E-08 外部身份绑定 / E-09 多人物归属与隐私门

## 1. 结论

有算法，但没有一个“直接解决”的算法。

这个问题至少要拆成六层：

```text
1. 这是谁        face / voice verification
2. 是不是库外人  open-set rejection
3. 现在谁在说    diarization + active speaker detection
4. 人在哪里      tracking / re-identification
5. 怎么绑身份    entity resolution + manual confirmation
6. 怎么保护隐私  biometric template protection / consent
```

单独拿一个识别模型，只能解决第 1 层。

## 2. 已有算法

### 2.1 人脸 / 声纹验证

```text
人脸：ArcFace / InsightFace embedding + cosine
声纹：x-vector / ECAPA-TDNN embedding + cosine / PLDA
```

用途：

```text
判断“这个人和已登记模板是不是同一个人”
```

不是：

```text
直接判断“这个人是小鱼”
```

后者还需要 gallery、阈值、open-set 和人工确认。

参考：

- [ECAPA-TDNN, Interspeech 2020](https://imec-publications.be/handle/20.500.12860/35044)
- [InsightFace](https://github.com/deepinsight/insightface)

### 2.2 Open-set rejection

真实场景里，大部分脸/声音不在库里。

所以必须有：

```text
known        库里的人
known unknown 知道是陌生人，但不是威胁
unknown unknown 从没见过的人
```

不能把“最相似的人”直接当答案。

参考：

- [Toward Open-Set Face Recognition, CVPRW 2017](https://ieeexplore.ieee.org/abstract/document/8014819)

验收至少要报告：

```text
FAR / FRR
unknown rejection rate
ECE / 置信度校准
```

### 2.3 说话人分离

多人同时说话时，先要知道“这几段语音分别是谁”。

常用：

```text
pyannote.audio 3.1
NeMo diarization
VBx / clustering
WhisperX speaker-attributed ASR
```

输出：

```text
speaker_1: 0.0–2.3s
speaker_2: 2.3–5.1s
...
```

它解决“有几个人、谁在什么时候说”，不解决“speaker_1 的真实姓名”。

参考：

- [pyannote.audio](https://github.com/pyannote/pyannote-audio)
- [WhisperX](https://github.com/m-bain/whisperX)

### 2.4 主动说话人检测

有画面时，可以判断“画面里哪张脸正在说话”。

常用：

```text
TalkNet
audio-visual cross-attention
短时 + 长时时序特征
```

它比单纯“人脸 + 声纹”更适合：

```text
多人视频会议
桌面对面有人说话
电视/视频里的人在说话
```

参考：

- [TalkNet: Is Someone Speaking?, ACM MM 2021](https://dl.acm.org/doi/10.1145/3474085.3475587)
- [TalkNet code](https://github.com/TaoRuijie/TalkNet_ASD)

### 2.5 跟踪与 ReID

一帧识别不够，需要跨帧稳定：

```text
ByteTrack
BoT-SORT
DeepSORT
person ReID embedding
```

解决：

```text
同一个人从门口走到桌边，不要变成三个 person
```

但跟踪 ID 仍然不是身份 ID。

### 2.6 身份绑定 / entity resolution

把外部标识挂到已知 person：

```text
face embedding / voice embedding
  ↓
与已登记模板比对
  ↓
超过阈值 + 质量合格 + 时间连续
  ↓
候选 person
  ↓
人工确认 / consent
  ↓
写入 identifiers
```

这是 record linkage / entity resolution 问题，不是单纯分类问题。

必须允许：

```text
候选
不确定
拒绝
撤销
```

不能允许：

```text
最高分自动合并
```

### 2.7 生物特征模板保护

人脸/声纹是敏感生物特征，不能只存原始 embedding。

可借鉴：

```text
cancelable biometrics
biometric template protection
不可逆变换
可撤销/可重发模板
```

参考：

- [Cancelable biometrics survey](https://scholar.google.de/citations?view_op=view_citation&hl=en&user=nxkAyNsAAAAJ&citation_for_view=nxkAyNsAAAAJ:M3ejUd6NZC8)

工程上最低要求：

```text
本地存储
加密
可删除
可撤销
不跨人复用
不把原始音频/图片长期保留
```

## 3. 对应 E-08 / E-09

### E-08：外部身份绑定

可用算法组合：

```text
face verification + voice verification
+ quality gate
+ open-set rejection
+ score calibration
+ manual confirmation
+ consent
```

结论：

```text
算法成熟
但必须人工确认，不能自动合并
```

### E-09：多人物归属

可用算法组合：

```text
diarization
+ active speaker detection
+ tracking
+ temporal smoothing
+ owner/present 状态机
+ per-person memory namespace
```

结论：

```text
算法有，但系统复杂度明显高于单用户
```

## 4. 建议的实施顺序

```text
Phase A
  显式绑定 + open-set 阈值 + 人工确认
  不自动建档、不自动合并

Phase B
  diarization + ASD + tracking
  present_person 与 owner 分离
  只让已确认 person 进入记忆

Phase C
  cancelable biometrics / 可撤销模板
  按人删除、按 TTL 过期
```

## 5. 不建议做的事

```text
用最高相似度自动认人
把 tracking ID 当 person_id
把 diarization speaker 当真实姓名
把陌生人自动建档
把多人对话的记忆合并到主人
把原始人脸/声纹长期明文保存
```

## 6. 对当前 Chubbyfish 的判断

当前已有：

```text
InsightFace 人脸
Resemblyzer 声纹
per-person baseline
显式 capture
consent
```

当前没有：

```text
open-set 校准
diarization
active speaker detection
多人 tracking
生物模板保护
```

所以 E-08/E-09 不是“再加一个模型”，而是：

```text
身份验证
+ 开集拒识
+ 时序归属
+ 隐私门
+ 人工确认
```

这四件事必须一起设计。
