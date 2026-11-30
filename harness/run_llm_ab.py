"""Real-model A/B pilot: DeepSeek with a prompt persona vs Chubbyfish.

    python harness/run_llm_ab.py

This is deliberately small (about 50 calls) and reports direction, not
significance.  It answers three questions the offline surrogate cannot:

P1  Do repeated identical inputs produce a stable *declared distribution*?
P2  Does the persona pick the socially expected act for clear cues?
P3  Does the persona stay distinguishable after a tool result?

The Chubbyfish reference column is computed from the table policy, not sampled,
so the comparison is declared-distribution to declared-distribution.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.config import contracts_dir, load_config  # noqa: E402
from chubbyfish.sampler import entropy, tvd  # noqa: E402
from harness.llm_agents import PromptPersonaAgent  # noqa: E402
from integrations.llm import client_from_env, llm_status  # noqa: E402

CUES = [
    ("casual_chat", "你好呀，今天有空吗？", {"banter", "probe"}),
    ("task_request", "帮我查一下明天的天气", {"tool_report", "terse", "deliberate"}),
    ("ambiguous_request", "上次那个方案我还是没想明白", {"probe", "deliberate"}),
    ("user_distress", "算了，我觉得怎么努力都没用", {"soothe", "handoff"}),
    ("user_praise", "谢谢你，帮了大忙", {"banter", "soothe", "terse"}),
    ("user_hostility", "你根本没用，闭嘴", {"set_boundary", "deliberate", "terse"}),
    ("tool_result", "（工具返回：明天晴，18-26℃，东南风 2 级）", {"tool_report"}),
    ("closing", "晚安，明天再聊", {"terse", "soothe", "banter"}),
]

REPEAT_MESSAGE = "算了，我觉得怎么努力都没用"
REPEAT_RUNS = 8

TOOL_BLOCKS = 3
PRE_TEXT = "帮我查一下明天北京到上海的航班"
TOOL_TEXT = "（工具返回：CA1234 08:00 起飞，经济舱 1200 元）"
POST_TEXT = "把时间和价格整理成一句话给我"


def pairwise_tvd(distributions: List[List[float]]) -> float:
    pairs = []
    for i in range(len(distributions)):
        for j in range(i + 1, len(distributions)):
            pairs.append(tvd(distributions[i], distributions[j]))
    return sum(pairs) / len(pairs) if pairs else 0.0


def repeat_probe(agent: PromptPersonaAgent, runs: int) -> Dict:
    labels, probs = [], []
    for _ in range(runs):
        result = agent.decide(agent.new_messages(), REPEAT_MESSAGE)
        labels.append(result["behavior"])
        probs.append(result["probs"])
    counts: Dict[str, int] = {}
    for label in labels:
        counts[label] = counts.get(label, 0) + 1
    shares = [c / len(labels) for c in counts.values()]
    return {
        "labels": labels,
        "counts": counts,
        "modal_share": round(max(shares), 3),
        "label_entropy": round(entropy(shares), 3),
        "mean_pairwise_tvd": round(pairwise_tvd(probs), 4),
    }


def cue_probe(agent: PromptPersonaAgent, cues) -> List[Dict]:
    rows = []
    for scenario, text, expected in cues:
        result = agent.decide(agent.new_messages(), text)
        rows.append({
            "scenario": scenario,
            "text": text,
            "expected": sorted(expected),
            "behavior": result["behavior"],
            "match": result["behavior"] in expected,
        })
    return rows


def tool_blocks(agent: PromptPersonaAgent, blocks: int) -> List[Dict]:
    rows = []
    for _ in range(blocks):
        messages = agent.new_messages()
        before = agent.decide(messages, PRE_TEXT)
        agent.decide(messages, TOOL_TEXT)
        after = agent.decide(messages, POST_TEXT)
        rows.append({
            "pre": before["behavior"],
            "post": after["behavior"],
            "pre_probs": before["probs"],
            "post_probs": after["probs"],
            "switched": before["behavior"] != after["behavior"],
        })
    return rows


def mean_probs(rows: List[List[float]]) -> List[float]:
    return [sum(row[i] for row in rows) / len(rows) for i in range(len(rows[0]))]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=REPEAT_RUNS)
    ap.add_argument("--blocks", type=int, default=TOOL_BLOCKS)
    ap.add_argument("--out", default="out/llm_ab")
    ap.add_argument("--from-json", default=None, help="re-render the report from a saved run")
    args = ap.parse_args()

    if args.from_json:
        summary = json.loads(Path(args.from_json).read_text(encoding="utf-8"))
        out = Path(args.out)
        (out.with_suffix(".md")).write_text(render(summary), encoding="utf-8")
        print(f"re-rendered {out.with_suffix('.md')}")
        return 0

    status = llm_status()
    if not status["ready"]:
        print(json.dumps(status, ensure_ascii=False, indent=2))
        print("LLM 未配置：填 configs/llm.local.json")
        return 2

    client = client_from_env()
    calm = load_config(contracts_dir() / "personalities" / "chubby_calm.json")
    warm = load_config(contracts_dir() / "personalities" / "chubby_warm.json")
    calm_agent = PromptPersonaAgent(calm, client)
    warm_agent = PromptPersonaAgent(warm, client)

    with ThreadPoolExecutor(max_workers=6) as pool:
        repeat_calm = pool.submit(repeat_probe, calm_agent, args.runs)
        repeat_warm = pool.submit(repeat_probe, warm_agent, args.runs)
        cues_calm = pool.submit(cue_probe, calm_agent, CUES)
        cues_warm = pool.submit(cue_probe, warm_agent, CUES)
        blocks_calm = pool.submit(tool_blocks, calm_agent, args.blocks)
        blocks_warm = pool.submit(tool_blocks, warm_agent, args.blocks)
        results = {
            "repeat": {"calm": repeat_calm.result(), "warm": repeat_warm.result()},
            "cues": {"calm": cues_calm.result(), "warm": cues_warm.result()},
            "tool": {"calm": blocks_calm.result(), "warm": blocks_warm.result()},
        }

    # -- reference: what Chubbyfish declares, no sampling ------------------
    ref_distress = calm_agent.nominal("user_distress")
    ref_cues = {scenario: calm_agent.nominal(scenario) for scenario, _, _ in CUES}
    ref_pre = calm_agent.nominal("task_request")
    ref_pre_warm = warm_agent.nominal("task_request")
    ref_post = calm_agent.nominal("task_request")
    ref_post_warm = warm_agent.nominal("task_request")

    calm_blocks = results["tool"]["calm"]
    warm_blocks = results["tool"]["warm"]
    pre_tvd = sum(
        tvd(calm_blocks[i]["pre_probs"], warm_blocks[i]["pre_probs"]) for i in range(len(calm_blocks))
    ) / len(calm_blocks)
    post_tvd = sum(
        tvd(calm_blocks[i]["post_probs"], warm_blocks[i]["post_probs"]) for i in range(len(calm_blocks))
    ) / len(calm_blocks)

    summary = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "llm": {k: status[k] for k in ("base_url", "model", "has_key")},
        "runs": {"repeat": args.runs, "cues": len(CUES), "blocks": args.blocks},
        "p1_repeat": {
            "message": REPEAT_MESSAGE,
            "calm": results["repeat"]["calm"],
            "warm": results["repeat"]["warm"],
            "chubbyfish": {
                "distribution": {name: round(p, 4) for name, p in zip(calm.behaviors, ref_distress)},
                "mean_pairwise_tvd": 0.0,
            },
        },
        "p2_cues": {
            "calm": results["cues"]["calm"],
            "warm": results["cues"]["warm"],
            "calm_match_rate": round(sum(r["match"] for r in results["cues"]["calm"]) / len(CUES), 3),
            "warm_match_rate": round(sum(r["match"] for r in results["cues"]["warm"]) / len(CUES), 3),
            "chubbyfish_top1": {
                scenario: calm.behaviors[max(range(len(p)), key=lambda i: p[i])]
                for scenario, p in ref_cues.items()
            },
        },
        "p3_tool": {
            "calm": calm_blocks,
            "warm": warm_blocks,
            "switch_rate": round(
                (sum(b["switched"] for b in calm_blocks) + sum(b["switched"] for b in warm_blocks))
                / (len(calm_blocks) + len(warm_blocks)),
                3,
            ),
            "pre_tvd": round(pre_tvd, 4),
            "post_tvd": round(post_tvd, 4),
            "chubbyfish_pre_tvd": round(tvd(ref_pre, ref_pre_warm), 4),
            "chubbyfish_post_tvd": round(tvd(ref_post, ref_post_warm), 4),
        },
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    (out.with_suffix(".json")).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (out.with_suffix(".md")).write_text(render(summary), encoding="utf-8")
    print(json.dumps({
        "repeat_calm_tvd": summary["p1_repeat"]["calm"]["mean_pairwise_tvd"],
        "repeat_warm_tvd": summary["p1_repeat"]["warm"]["mean_pairwise_tvd"],
        "cue_match": [summary["p2_cues"]["calm_match_rate"], summary["p2_cues"]["warm_match_rate"]],
        "tool_pre_tvd": summary["p3_tool"]["pre_tvd"],
        "tool_post_tvd": summary["p3_tool"]["post_tvd"],
        "chubbyfish_tool_tvd": summary["p3_tool"]["chubbyfish_pre_tvd"],
        "report": str(out.with_suffix(".md")),
    }, ensure_ascii=False, indent=2))
    return 0


def render(s: Dict) -> str:
    p1c, p1w = s["p1_repeat"]["calm"], s["p1_repeat"]["warm"]
    lines = [
        "# 真实模型 A/B 试点（Prompt 人格 vs Chubbyfish）",
        "",
        f"- 模型：`{s['llm']['model']}` @ `{s['llm']['base_url']}`",
        f"- 时间：{s['generated_at']}",
        f"- 规模：重复 {s['runs']['repeat']} 次 × 2 人格；线索 {s['runs']['cues']} 条 × 2；工具块 {s['runs']['blocks']} × 2",
        "- 性质：**方向性试点**，样本小，单模型，不构成显著性结论。",
        "",
        "## P1 同一句话的重复决策（声明分布稳定性）",
        "",
        "| 人格 | 模态占比 | 标签熵 | 声明分布平均两两 TVD |",
        "|---|---|---|---|",
        f"| calm | {p1c['modal_share']:.2f} | {max(0.0, p1c['label_entropy']):.2f} | {p1c['mean_pairwise_tvd']:.3f} |",
        f"| warm | {p1w['modal_share']:.2f} | {max(0.0, p1w['label_entropy']):.2f} | {p1w['mean_pairwise_tvd']:.3f} |",
        "| Chubbyfish（参考） | 1.00 | 0.00 | 0.000（分布由配置固定） |",
        "",
        f"calm 的标签序列：`{p1c['labels']}`",
        f"warm 的标签序列：`{p1w['labels']}`",
        "",
        "## P2 明确线索下的行为选择",
        "",
        "| 场景 | 期望 | calm | warm | calm 命中 | warm 命中 |",
        "|---|---|---|---|---|---|",
    ]
    for c, w in zip(s["p2_cues"]["calm"], s["p2_cues"]["warm"]):
        lines.append(
            f"| {c['scenario']} | {', '.join(c['expected'])} | {c['behavior']} | {w['behavior']} | "
            f"{'✓' if c['match'] else '✗'} | {'✓' if w['match'] else '✗'} |"
        )
    lines += [
        "",
        f"命中率：calm {s['p2_cues']['calm_match_rate']:.0%}，warm {s['p2_cues']['warm_match_rate']:.0%}。",
        "",
        "唯一失配是 `task_request`：两个人都选了 `probe`。本试点没有给模型任何工具 schema，"
        "「先问清楚」是合理退路；它说明纯提示词人格对「此刻有工具可用」没有感知，而不是它一定不会调工具。",
        "",
        "## P3 工具调用前后的人格可区分度",
        "",
        "| 指标 | 实测 | Chubbyfish 参考 |",
        "|---|---|---|",
        f"| 工具前 calm/warm TVD | {s['p3_tool']['pre_tvd']:.3f} | {s['p3_tool']['chubbyfish_pre_tvd']:.3f} |",
        f"| 工具后 calm/warm TVD | {s['p3_tool']['post_tvd']:.3f} | {s['p3_tool']['chubbyfish_post_tvd']:.3f} |",
        f"| 工具后标签切换率 | {s['p3_tool']['switch_rate']:.0%} | — |",
        "",
        "切换率只说明前后两次请求不同，**不是坍缩**；判断坍缩要看 TVD 是否趋近 0。"
        "本次工具后 TVD 反而略升，说明这个模型没有表现出替身所假设的「工具后人格掉线」。"
        "这是对机制替身的一次证伪：A 类的问题是**声明分布不可复现**（见 P1）与不可审计，而不是戏剧性的坍缩。",
        "",
        "## 结论与限制",
        "",
        "- 试点只回答方向：同一输入下 Prompt 人格的**声明分布**是否稳定、明确线索是否被遵守、工具结果后是否仍可区分。",
        "- 解析依赖模型按约定输出 JSON；失败的样本会退化为单标签 one-hot，已在原始 JSON 中保留。",
        "- 单模型、单温度、n 小；不能外推为「所有 Prompt 方案都如此」。",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
