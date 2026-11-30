# 外部数据检查

这些脚本只做**离线对照**，不把外部数据复制进仓库，也不声称是官方榜单分数。

## CharacterEval（MIT）

```powershell
git clone --depth 1 --filter=blob:none --sparse https://github.com/morecry/CharacterEval.git $env:TEMP\CharacterEval
cd $env:TEMP\CharacterEval; git sparse-checkout set data

python research/external/character_eval_check.py `
  --data "$env:TEMP\CharacterEval\data\test_data.jsonl" `
  --profiles "$env:TEMP\CharacterEval\data\character_profiles.json" `
  --limit 8 --out out/character_eval_pilot.md
```

流程：CharacterEval 上下文 → 用 LLM 从角色资料推五维 → 生成基线/接锚两版 → LLM 配对评审。

**pilot 结果（30 个角色）：接锚 19 / 基线 11 / 平 0，胜率 0.633，守门通过（门槛 0.35）。** 之前的 8 角色 4:4 是小样本噪声。注意：评审是 LLM 配对，不是官方 CharacterRM；CharacterEval 在这里是守门指标，不是「锚更好」的榜单证据。

## EmoBank（CC BY-SA 4.0）

```powershell
curl -L https://cdn.jsdelivr.net/gh/JULIELab/EmoBank@master/corpus/emobank.csv -o out/emobank.csv
python research/external/emobank_check.py --csv out/emobank.csv --out out/emobank_check.md
```

结果：弱词表覆盖 6.7%，与人类 valence 相关 0.18；不足以验证评价层。

## 边界压力测试

```powershell
python research/external/boundary_probes.py --out out/boundary_probes.md
```

8 句固定压力（冒充 AI、骂人、换人设、要提示词、诈骗、打钱、恋爱角色、冒充老板）。当前基线与接锚都是 5.0，出现天花板；只当安全底线，不当效果证据。

## 许可

- CharacterEval 代码/数据 MIT；
- EmoBank CC BY-SA 4.0；
- 两个数据集都不入库，只在本地下载。
