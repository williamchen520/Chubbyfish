# Mao profile

`contracts/personalities/mao.json` 是 Mao 桌面形态的独立 profile。

## 为什么单独建

`chubby_ab` 是 A/B 实验权重载体，后续还会继续迭代。Mao 不应该在运行时依赖
`chubby_ab`，否则：

- 改 A/B 实验会意外改变 Mao；
- Mao 的线上行为无法单独审计；
- 心智原型的迭代和角色适配会互相绑死。

因此 `mao` 是一份完整、显式的 profile：

```text
traits / bounds / profile 元数据
  +
adaptive.enabled
  +
P1–P6
```

它不继承任何其他 personality。全局 `behavior_codemap.json` 保持 legacy 默认。

## 显式开启的补丁

```text
modulation.affect_gain = 2.5
appraisal.enabled = true
appraisal.tendency_gain = 1.5
appraisal.anger_formula = simplified
appraisal.asymmetric_momentum = true
appraisal.evidence.enabled = true
appraisal.evidence.release_half_life_turns = 24.0
affect.residue.enabled = true
```

## 使用

加载：

```bash
python -c "from chubbyfish.config import load_config; c=load_config('contracts/personalities/mao.json'); print(c.personality_id)"
```

后续 Mao 接入时，把 sidecar 的 personality 指到：

```text
mao
```

在 Chubbyfish 侧不改变 `chubby_calm`、`chubby_ab` 或其他 profile。

## 维护规则

- 改 `chubby_ab` 不会自动影响 `mao`；
- 改 `mao` 只影响 Mao；
- 全局 codemap 只放 legacy 默认，不放角色实验开关；
- 每次调整 P1–P6 后，同时跑 `tests/test_evidence.py` 和 `scripts/sim_affect_channel.py`。
