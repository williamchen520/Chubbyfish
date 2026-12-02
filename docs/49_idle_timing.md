# 闲聊触发时间策略

日期：2026-12-02

## 1. 研究依据

真人闲聊不是固定周期触发的：

```text
接话间隔       约 0–200ms
短停顿         0.2–2s
话题切换       约 5–10s 窗口
主动发起       分钟到更久，重尾分布
长时间安静     小时级
```

参考：

- [Stivers et al., 2009, PNAS](https://www.pnas.org/doi/full/10.1073/pnas.0903616106)
- [Heldner & Edlund, 2010](https://scholar.google.com.hk/citations?view_op=view_citation&hl=ja&user=boaWIN8AAAAJ&citation_for_view=boaWIN8AAAAJ:W7OEmFMy1HYC)
- [Koudenburg et al., 2011](https://hal.science/hal-00956609/document)
- [Pauses in doctor–patient conversation](https://www.sciencedirect.com/science/article/abs/pii/S1071581909001232)

## 2. 旧策略

```json
{
  "intervalSec": 30,
  "probability": 0.5,
  "cooldownSec": 45
}
```

结果：

```text
每 30 秒检查一次
每次都有一半概率开口
冷却只有 45 秒
```

更像定时器，不像人。

## 3. 新策略

```json
{
  "intervalSec": 5,
  "cooldownSec": 240,
  "startSec": 20,
  "peakSec": 120,
  "maxSilenceSec": 600,
  "peakChance": 0.04,
  "offPeakChance": 0.01
}
```

每 5 秒采样一次，但真正的概率由**沉默时长**决定：

```text
0–20s        0        不插话
20–120s      1% → 4%  话题收尾后的低频试探
120–600s     4% 衰减   主动搭话窗口
>600s        1%        不追着说
```

冷却：

```text
两次主动搭话之间至少 240 秒
```

同时读取 `memory.json` 最后一条消息时间：

```text
用户刚说话
助手刚回复
主动搭话刚结束
```

都会把沉默计时重置。

## 4. 实现

修改安装的桌宠 runtime：

```text
~/.dsh/profiles/desktop/node_modules/dsh-chatting-pet/runtime/electron-helper/voice-module.js
```

新增：

```text
lastPetMessageAt()
idleChance()
```

`idleTick()` 从固定概率改为：

```text
cooldown 检查
→ 最近消息时间
→ idleChance(沉默秒数)
→ 随机命中
```

备份：

```text
voice-module.js.bak-idle-timing-20261202-195620
```

## 5. 边界

```text
说话中不触发
生成中不触发
冷却中不触发
没有记忆/屏幕素材时仍会跳过
```

这次没有改：

```text
记忆写入
TTS
模型选择
Chubbyfish core
```
