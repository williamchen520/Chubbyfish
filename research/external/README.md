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

**pilot 结果（8 个角色）：接锚 4 / 基线 4 / 平 0。** 锚没有提升角色保真，部分角色被压平成 `banter`。结论：我们的锚是**姿态层**，不是角色扮演器；CharacterEval 适合当「别把角色演坏」的守门指标，不适合当「接锚更好」的证据。

## EmoBank（CC BY-SA 4.0）

```powershell
curl -L https://cdn.jsdelivr.net/gh/JULIELab/EmoBank@master/corpus/emobank.csv -o out/emobank.csv
python research/external/emobank_check.py --csv out/emobank.csv --out out/emobank_check.md
```

结果：弱词表覆盖 6.7%，与人类 valence 相关 0.18；不足以验证评价层。

## 许可

- CharacterEval 代码/数据 MIT；
- EmoBank CC BY-SA 4.0；
- 两个数据集都不入库，只在本地下载。
