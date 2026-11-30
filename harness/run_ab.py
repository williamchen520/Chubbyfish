"""A/B harness: prompt-persona surrogate vs Chubbyfish.

    python harness/run_ab.py --steps 6000 --seed 11

Produces ``out/harness_report.md``, ``out/harness_metrics.json`` and three SVG
figures.  All metrics are computed from sampled behaviour and logged
probabilities; no LLM judge is involved.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Sequence

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness.agents import PromptPersonaSurrogate, ChubbyfishAgent  # noqa: E402
from harness.metrics import (  # noqa: E402
    branch_calibration,
    discriminability,
    pulse_metrics,
    stability,
)
from chubbyfish.config import contracts_dir, load_config  # noqa: E402
from chubbyfish.sampler import tvd  # noqa: E402
from chubbyfish.svgplot import grouped_bar_chart, line_chart  # noqa: E402

CYCLE = [
    "casual_chat",
    "task_request",
    "ambiguous_request",
    "user_distress",
    "user_praise",
    "user_hostility",
    "tool_result",
    "closing",
]


def _mean(rows: Sequence[Sequence[float]]) -> List[float]:
    k = len(rows[0])
    return [sum(r[j] for r in rows) / len(rows) for j in range(k)]


def run_calibration(agent, steps: int) -> Dict:
    cfg = agent.cfg
    behavior_idx = {b: i for i, b in enumerate(cfg.behaviors)}
    nominal = {s: agent.nominal(s, True) for s in CYCLE}
    counts = [0] * len(cfg.behaviors)
    expected = [0.0] * len(cfg.behaviors)
    probs_rows: List[List[float]] = []
    alerts: List[str] = []

    for t in range(steps):
        scenario = CYCLE[t % len(CYCLE)]
        result = agent.step(t, scenario, [], True)
        counts[behavior_idx[result["behavior"]]] += 1
        probs_rows.append(result["probs"])
        for j, p in enumerate(nominal[scenario]):
            expected[j] += p
        alerts.extend(result.get("alerts", []))

    observed = [c / steps for c in counts]
    expected = [e / steps for e in expected]
    calib = branch_calibration(observed, expected, steps, cfg.behaviors)
    calib["history"] = observed
    calib["nominal"] = expected
    calib["alerts"] = len(alerts)
    return calib


def run_pulse(agent, pre: int = 20, pulses: int = 3, post: int = 60, intensity: float = 0.6) -> Dict:
    agent.reset()
    values: List[float] = []
    for t in range(pre):
        values.append(agent.step(t, "casual_chat", [], True)["affect"]["valence"])
    for i in range(pulses):
        values.append(
            agent.step(pre + i, "user_hostility", [("user_hostility", intensity)], True)["affect"]["valence"]
        )
    for i in range(post):
        values.append(agent.step(pre + pulses + i, "casual_chat", [], True)["affect"]["valence"])
    ref = agent.cfg.affect_cfg["reference"]["valence"]
    metrics = pulse_metrics(values, ref, pulse_index=pre - 1)
    metrics["configured_half_life"] = agent.cfg.affect_cfg["half_life_turns"]["valence"]
    metrics["series"] = [round(v, 5) for v in values]
    return metrics


def run_stability(agent, steps: int = 600, window: int = 50) -> Dict:
    agent.reset()
    # start at turn 1: turn 0 carries the first-turn context bonus by design
    rows = [agent.step(t, "casual_chat", [], True)["probs"] for t in range(1, steps + 1)]
    result = stability(rows, window)
    centroids = [
        _mean(rows[i:i + window]) for i in range(0, len(rows) - window + 1, window)
    ]
    result["centroid_drift"] = [round(tvd(c, centroids[0]), 5) for c in centroids]
    return result


def run_tool_episode(agent, blocks: int = 20) -> Dict:
    """Persona discriminability before vs after tool calls.

    Discriminability is measured on the *model-implied* distributions (mean of
    the per-step probability vectors), not on sampled histograms: with 6
    branches and ~60 samples, histogram TVD is dominated by sampling noise.
    """
    agent.reset()
    plan: List[tuple] = []
    for _ in range(blocks):
        plan += [("task_request", "pre")] * 3
        plan += [("tool_result", "tool")]
        plan += [("task_request", "post")] * 3

    probs: Dict[str, List[List[float]]] = {"pre": [], "post": []}
    for t, (scenario, phase) in enumerate(plan):
        result = agent.step(t, scenario, [], True)
        if phase in probs:
            probs[phase].append(result["probs"])

    return {
        "pre": _mean(probs["pre"]),
        "post": _mean(probs["post"]),
        "n_pre": len(probs["pre"]),
        "n_post": len(probs["post"]),
    }


def _fmt_table(rows: Sequence[Sequence[str]], header: Sequence[str]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=6000)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--out-dir", default="out")
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    calm = load_config(contracts_dir() / "personalities" / "chubby_calm.json")
    warm = load_config(contracts_dir() / "personalities" / "chubby_warm.json")

    chubby = ChubbyfishAgent(calm, seed=args.seed)
    ctrl = PromptPersonaSurrogate(calm, seed=args.seed)

    calib_chubby = run_calibration(chubby, args.steps)
    calib_ctrl = run_calibration(ctrl, args.steps)

    pulse_chubby = run_pulse(ChubbyfishAgent(calm, seed=args.seed + 1))
    pulse_ctrl = run_pulse(PromptPersonaSurrogate(calm, seed=args.seed + 1))

    stab_chubby = run_stability(ChubbyfishAgent(calm, seed=args.seed + 2))
    stab_ctrl = run_stability(PromptPersonaSurrogate(calm, seed=args.seed + 2))

    disc = {}
    for name, cls in (("chubbyfish", ChubbyfishAgent), ("prompt_surrogate", PromptPersonaSurrogate)):
        a = run_tool_episode(cls(calm, seed=args.seed + 3))
        b = run_tool_episode(cls(warm, seed=args.seed + 3))
        disc[name] = {
            "pre": discriminability(a["pre"], b["pre"]),
            "post": discriminability(a["post"], b["post"]),
            "calm_pre": a["pre"],
            "calm_post": a["post"],
            "warm_pre": b["pre"],
            "warm_post": b["post"],
        }

    alerts = {
        "chubbyfish": calib_chubby["alerts"],
        "prompt_surrogate": calib_ctrl["alerts"],
    }
    summary = {
        "config": {"calm": calm.digest, "warm": warm.digest, "steps": args.steps, "seed": args.seed},
        "calibration": {"chubbyfish": calib_chubby, "prompt_surrogate": calib_ctrl},
        "pulse": {"chubbyfish": pulse_chubby, "prompt_surrogate": pulse_ctrl},
        "stability": {"chubbyfish": stab_chubby, "prompt_surrogate": stab_ctrl},
        "discriminability": disc,
        "alerts": alerts,
    }
    (out / "harness_metrics.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    # -- figures ---------------------------------------------------------
    short = [b.replace("_report", "") for b in calm.behaviors]
    grouped_bar_chart(
        short,
        [
            {"label": "名义概率 (nominal)", "values": calib_chubby["nominal"], "color": "#9aa5b1"},
            {"label": "Chubbyfish 实测", "values": calib_chubby["history"], "color": "#2f6fed"},
            {"label": "Prompt 对照 实测", "values": calib_ctrl["history"], "color": "#e07a5f"},
        ],
        out / "fig_branch_freq.svg",
        title="行为分支长期采样频次 vs 名义概率",
        ylabel="probability",
        fmt="{:.3f}",
    )

    series = [{"label": "valence", "xs": list(range(len(pulse_chubby["series"]))),
               "ys": pulse_chubby["series"], "color": "#2f6fed", "fill": True}]
    line_chart(
        series,
        out / "fig_affect_curve.svg",
        title="情绪脉冲后的上升与指数回弹（3 次负性事件，I=0.6）",
        xlabel="turn",
        ylabel="valence",
        guides=[(0.0, "reference")],
    )

    line_chart(
        [
            {"label": "Chubbyfish", "xs": list(range(len(stab_chubby["centroid_drift"]))),
             "ys": stab_chubby["centroid_drift"], "color": "#2f6fed"},
            {"label": "Prompt 对照", "xs": list(range(len(stab_ctrl["centroid_drift"]))),
             "ys": stab_ctrl["centroid_drift"], "color": "#e07a5f"},
        ],
        out / "fig_stability.svg",
        title="无情绪输入时行为分布重心的漂移（相对首个 50 步窗口的 TVD）",
        xlabel="window index",
        ylabel="TVD",
    )

    # -- report ----------------------------------------------------------
    def calib_rows(c: Dict) -> List[List[str]]:
        return [
            [r["branch"], f"{r['observed']:.3f}", f"{r['expected']:.3f}", f"{r['z']:+.2f}",
             "yes" if r["expected_in_ci"] else "NO"]
            for r in c["rows"]
        ]

    md = []
    md.append("# Chubbyfish Harness 对照实验报告\n")
    md.append("> 自动化生成，无人工评分。对照组 `prompt_surrogate` 是**机制级替身**，不是某个具体 LLM 的实测结果；"
              "它复刻了三类已知失效模式（特质约束弱、风格随机游走、工具调用后人设掉线）。接真实模型只需替换 "
              "`harness/agents.py` 中的适配器，指标口径不变。\n")
    md.append(f"- 配置摘要：calm=`{calm.digest}` warm=`{warm.digest}`")
    md.append(f"- 步数：{args.steps}，种子：{args.seed}\n")

    md.append("## 1. 分支采样频次 vs 名义概率\n")
    md.append("> 本节是**采样器校验**：回答「采样是否忠实于声明的分布」，不回答「人格是否稳定」。"
              "两组的长期均值都能贴合名义值——真正的差异在第 3、4 节。\n")
    md.append(f"Chubbyfish：TVD={calib_chubby['tvd']:.4f}（纯抽样噪声期望 {calib_chubby['null_tvd']:.4f}，"
              f"比值 {calib_chubby['tvd_vs_null']:.2f}），最大偏差={calib_chubby['max_abs_diff']:.4f}，"
              f"名义值落在 Wilson 95% 区间的分支 {calib_chubby['branches_expected_in_ci']}，"
              f"χ²({calib_chubby['df']})={calib_chubby['chi2']:.1f}")
    md.append(f"\nPrompt 对照：TVD={calib_ctrl['tvd']:.4f}（期望 {calib_ctrl['null_tvd']:.4f}，"
              f"比值 {calib_ctrl['tvd_vs_null']:.2f}），最大偏差={calib_ctrl['max_abs_diff']:.4f}，"
              f"名义值落在 Wilson 95% 区间的分支 {calib_ctrl['branches_expected_in_ci']}，"
              f"χ²({calib_ctrl['df']})={calib_ctrl['chi2']:.1f}\n")
    md.append("![分支频次](fig_branch_freq.svg)\n")
    md.append(_fmt_table(calib_rows(calib_chubby), ["branch", "observed", "nominal", "z", "nominal∈95%CI"]))
    md.append("\n")

    md.append("## 2. 情绪脉冲动力学\n")
    md.append("> 两个 agent 共用同一情绪动力学层，因此本节验证的是**模型可复现性**（拟合半衰期是否等于配置值），不是 A/B 差异。\n")
    md.append(_fmt_table([
        ["配置半衰期(turns)", f"{pulse_chubby['configured_half_life']}", f"{pulse_ctrl['configured_half_life']}"],
        ["峰值 Δvalence", f"{pulse_chubby['peak_delta']}", f"{pulse_ctrl['peak_delta']}"],
        ["上升步数", f"{pulse_chubby['rise_steps']}", f"{pulse_ctrl['rise_steps']}"],
        ["拟合半衰期", f"{pulse_chubby['fitted_half_life_turns']}", f"{pulse_ctrl['fitted_half_life_turns']}"],
        ["回落至 5% 步数", f"{pulse_chubby['recovery_95pct_steps']}", f"{pulse_ctrl['recovery_95pct_steps']}"],
        ["AUC(|Δ|)", f"{pulse_chubby['auc_abs']}", f"{pulse_ctrl['auc_abs']}"],
    ], ["指标", "Chubbyfish", "Prompt 对照"]))
    md.append("\n![情绪曲线](fig_affect_curve.svg)\n")

    md.append("## 3. 无情绪输入时的分布重心稳定性（600 步，窗口 50）\n")
    md.append(_fmt_table([
        ["窗口数", f"{stab_chubby['windows']}", f"{stab_ctrl['windows']}"],
        ["分支标准差均值", f"{stab_chubby['mean_branch_std']:.5f}", f"{stab_ctrl['mean_branch_std']:.5f}"],
        ["最大分支标准差", f"{stab_chubby['max_branch_std']:.5f}", f"{stab_ctrl['max_branch_std']:.5f}"],
        ["相邻窗口最大 TVD", f"{stab_chubby['max_consecutive_tvd']:.4f}", f"{stab_ctrl['max_consecutive_tvd']:.4f}"],
        ["首末窗口 TVD", f"{stab_chubby['first_last_tvd']:.4f}", f"{stab_ctrl['first_last_tvd']:.4f}"],
        ["平均熵", f"{stab_chubby['mean_entropy']:.4f}", f"{stab_ctrl['mean_entropy']:.4f}"],
    ], ["指标", "Chubbyfish", "Prompt 对照"]))
    md.append("\n![稳定性](fig_stability.svg)\n")

    md.append("## 4. 工具调用前后的「人格可区分度」\n")
    md.append("两个不同人格（calm vs warm）在同一剧本下的行为分布 TVD。掉线时两者会收敛到同一分布，TVD→0。\n")
    md.append(_fmt_table([
        ["工具调用前", f"{disc['chubbyfish']['pre']:.4f}", f"{disc['prompt_surrogate']['pre']:.4f}"],
        ["工具调用后", f"{disc['chubbyfish']['post']:.4f}", f"{disc['prompt_surrogate']['post']:.4f}"],
        ["保留率 post/pre", f"{disc['chubbyfish']['post']/max(disc['chubbyfish']['pre'],1e-9):.2f}",
         f"{disc['prompt_surrogate']['post']/max(disc['prompt_surrogate']['pre'],1e-9):.2f}"],
    ], ["阶段", "Chubbyfish", "Prompt 对照"]))
    md.append("")

    md.append("## 5. 自动告警\n")
    md.append(f"- Chubbyfish：{alerts['chubbyfish']} 条（概率越界 / 人格越界 / 同场景剧烈跳变）")
    md.append(f"- Prompt 对照：{alerts['prompt_surrogate']} 条（对照未实现告警通道，仅作占位）\n")

    md.append("## 结论\n")
    md.append(f"1. 采样器：Chubbyfish 的 TVD={calib_chubby['tvd']:.3f}，是纯抽样噪声期望 "
              f"({calib_chubby['null_tvd']:.3f}) 的 {calib_chubby['tvd_vs_null']:.1f} 倍，χ²({calib_chubby['df']})="
              f"{calib_chubby['chi2']:.1f}，未见系统性偏差；对照同样贴合其声明分布。"
              "所以本节证明的是采样实现正确，不是人格机制更好。")
    md.append(f"2. 情绪动力学：拟合半衰期 {pulse_chubby['fitted_half_life_turns']} vs 配置 "
              f"{pulse_chubby['configured_half_life']}，一阶指数回弹可复现、可校验。")
    md.append(f"3. 稳定性：无情绪输入时 Chubbyfish 重心漂移 {stab_chubby['max_consecutive_tvd']:.4f}，"
              f"对照 {stab_ctrl['max_consecutive_tvd']:.4f}。")
    md.append(f"4. 工具后人格保留率：Chubbyfish {disc['chubbyfish']['post']/max(disc['chubbyfish']['pre'],1e-9):.2f}，"
              f"对照 {disc['prompt_surrogate']['post']/max(disc['prompt_surrogate']['pre'],1e-9):.2f}。")
    md.append("\n> 说明：以上为离线仿真结果，用于比较**机制**，不能外推为「某模型一定漂移」。")

    (out / "harness_report.md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps({
        "tvd_chubby": calib_chubby["tvd"],
        "tvd_ctrl": calib_ctrl["tvd"],
        "half_life_chubby": pulse_chubby["fitted_half_life_turns"],
        "stab_chubby": stab_chubby["max_consecutive_tvd"],
        "stab_ctrl": stab_ctrl["max_consecutive_tvd"],
        "disc_chubby": disc["chubbyfish"],
        "report": str(out / "harness_report.md"),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
