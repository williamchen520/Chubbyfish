"""Generate the README architecture and routing/decision SVGs.

Run:
    python scripts/make_readme_diagrams.py

The diagrams are intentionally plain SVG (no Graphviz / browser dependency), so
they render on GitHub and in the local docs viewer.
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parents[1] / "docs" / "assets"
BG = "#0b1020"
PANEL = "#121a2e"
INK = "#e8eefc"
MUTED = "#9fb0d0"
CYAN = "#79c0ff"
LIME = "#7ee787"
GOLD = "#f2cc60"
VIOLET = "#d2a8ff"
FONT = "Microsoft YaHei, Noto Sans CJK SC, Segoe UI, sans-serif"

STYLE = (
    "<style>text{font-family:" + FONT + ";fill:" + INK + "}"
    ".t{font-size:15px;font-weight:700}"
    ".s{font-size:11px;fill:" + MUTED + "}"
    ".m{font-size:12px}"
    "</style>"
)


def svg(width: int, height: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" '
        'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{MUTED}"/></marker>'
        '<filter id="shadow" x="-20%" y="-20%" width="140%" height="140%">'
        '<feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="#000" '
        'flood-opacity="0.35"/></filter></defs>'
        f'<rect width="100%" height="100%" fill="{BG}"/>' + STYLE + body + "</svg>"
    )


def box(x: int, y: int, w: int, h: int, title: str, lines: list[str],
        color: str = CYAN, fs: int = 13) -> str:
    out = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{PANEL}" '
        f'stroke="{color}" stroke-width="1.4" filter="url(#shadow)"/>',
        f'<text x="{x + 14}" y="{y + 24}" font-size="{fs}" font-weight="700" '
        f'fill="{color}">{escape(title)}</text>',
    ]
    yy = y + 44
    for line in lines:
        out.append(f'<text x="{x + 14}" y="{yy}" class="s">{escape(line)}</text>')
        yy += 16
    return "".join(out)


def arrow(x1: int, y1: int, x2: int, y2: int) -> str:
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{MUTED}" '
            'stroke-width="1.4" marker-end="url(#arrow)"/>')


def label(x: int, y: int, text: str, color: str = MUTED,
          size: int = 11, weight: str = "400") -> str:
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'font-weight="{weight}">{escape(text)}</text>')


def architecture() -> str:
    b: list[str] = []
    b.append(label(40, 42, "Chubbyfish 架构 · 2026-12-04", INK, 22, "700"))
    b.append(label(40, 66, "ACT-R 是人格内核；神经网络与记忆生命周期只做可开关的调制器", MUTED, 12))

    b.append(box(40, 92, 280, 94, "① 输入 / 宿主",
                 ["DSH 桌面 / Web GUI", "HTTP /v1/* · bearer 可选"], CYAN))
    b.append(box(340, 92, 280, 94, "① 感知 / 观察",
                 ["Sensory 8770 · face/voice/prosody", "Observation Host 8767 · TTL 契约"], VIOLET))
    b.append(box(640, 92, 280, 94, "① 外部插件",
                 ["B站 / QQ / 屏幕 / 自玩 / 任务", "只产出 observation，不直接写状态"], VIOLET))
    b.append(box(940, 92, 280, 94, "① 读出 / 观测",
                 ["prompt · Live2D · chat_directive", "/v1/health · /v1/audit · /v1/telemetry"], GOLD))

    b.append(box(40, 214, 360, 110, "② 路由与宿主状态",
                 ["ScenarioRouter → scenario / confidence",
                  "self · user · intentions · body",
                  "development · future · emotion objects"], CYAN))
    b.append(box(430, 214, 360, 110, "② 记忆召回",
                 ["ACT-R 基级激活 + 扩散激活",
                  "P(recall)=sigmoid((A-τ)/s)",
                  "噪声 σ=0.25 · 概率裁决"], LIME))
    b.append(box(820, 214, 400, 110, "② 情绪 / 关系",
                 ["fast affect：OU + 噪声 + 软饱和",
                  "slow mood：6h 泄漏积分 I-02",
                  "echo · episode · DAM/LSM 仅离线"], GOLD))

    b.append(box(40, 350, 360, 430, "③ 记忆生命周期（全部可开关）", [
        "T-01 SHY        sleep_offset += log(k)",
        "T-02 FTT         verbatim → gist reconstructed",
        "T-03 再巩固      labile_until + affect_tag 漂移",
        "T-04 标记捕获    tag → 高唤醒 importance+1",
        "T-05 开放回路    promise_contract → loop_boost",
        "T-06 语境         hour/channel/topic cos 加成",
        "T-07 提取遗忘    同主题竞争者 rif_penalty",
        "N-04 gist        摘要 + 情绪签名 + 血缘",
        "E-03/04/05       text_hash · audit chain · 账本",
    ], LIME, 12))
    b.append(box(430, 350, 360, 430, "③ 神经调制器（默认关闭 / 可拆）", [
        "N-01 embedding 语义边权",
        "N-02 Hopfield 模式补全（原型）",
        "N-03 FoK τ 调制（数据不足，未训练）",
        "N-04 语义 gist（已在巩固链路）",
        "",
        "总红线：",
        "不改 B = ln(Σ age^-d)",
        "不改 P(recall) 公式",
        "不改噪声 / 遗忘 / 情绪染色",
        "关闭即逐位回退纯 ACT-R",
    ], CYAN, 12))
    b.append(box(820, 350, 400, 430, "③ 写入与证据", [
        "memory.add → 内容哈希 / MAC",
        "admission：promise / boundary / preference",
        "person_id：已知人隔离，旧行兼容",
        "consolidate：gist + source_turns 血缘",
        "reconsolidate：只改 affect_tag",
        "audit：append-only 哈希链",
        "efficacy：RECALL_ISSUED / USAGE_SIGNAL",
        "",
        "FTT 的 reconstructed 只存在于返回副本",
        "不写回 verbatim 字段",
    ], GOLD, 12))

    b.append(box(40, 810, 600, 120, "④ 决策", [
        "features（traits / affect / relationship / mood / loop / context）",
        "conditional logit → EBA mask → softmax → sample",
        "guards：安全覆盖 · sequence · chat_directive",
    ], CYAN, 13))
    b.append(box(670, 810, 550, 120, "⑤ 输出 / 回写", [
        "prompting.render_* → LLM（语言由 LLM 负责）",
        "behavior / visual / style / morality",
        "session state + audit + memory admit",
    ], GOLD, 13))

    for x1, y1, x2, y2 in [
        (180, 186, 180, 214), (480, 186, 480, 214),
        (780, 186, 780, 214), (1080, 186, 1080, 214),
        (220, 324, 220, 350), (610, 324, 610, 350), (1020, 324, 1020, 350),
        (220, 780, 220, 810), (610, 780, 610, 810), (1000, 780, 1000, 810),
    ]:
        b.append(arrow(x1, y1, x2, y2))
    b.append(label(200, 333, "状态进入召回"))
    b.append(label(630, 333, "情绪进入特征"))
    b.append(label(1040, 333, "证据写入"))
    b.append(label(40, 965, "原则：ACT-R = 海马体，神经层 = 新皮层；一切新增项都是调制器，不是替代者。"))
    return svg(1280, 1000, "\n".join(b))


def routing() -> str:
    b: list[str] = []
    b.append(label(40, 42, "Chubbyfish 路由与决策流 · 2026-12-04", INK, 22, "700"))
    b.append(label(40, 66, "/v1/decide 是唯一主决策入口；其余接口只读写状态或证据", MUTED, 12))

    b.append(box(40, 92, 360, 78, "HTTP 入口", [
        "POST /v1/decide",
        "session_id / personality / text|scenario / events",
    ], CYAN))
    b.append(box(440, 92, 360, 78, "鉴权 / 校验", [
        "本地 bearer 可选；127.0.0.1 默认",
        "payload / scenario / schema 校验",
    ], VIOLET))
    b.append(box(840, 92, 400, 78, "装载宿主状态", [
        "sessions + self + user + intentions + body",
        "development + future + emotion_objects",
    ], CYAN))

    b.append(box(40, 210, 360, 90, "ScenarioRouter", [
        "文本 / scenario → 路由置信度",
        "fallback: deliberate",
    ], CYAN))
    b.append(box(440, 210, 360, 90, "记忆候选", [
        "加载 session 行 → FTT 视图 T-02",
        "ACT-R：B + 语义边 + 语境 + SHY",
        "loop_boost + context − rif_penalty",
    ], LIME))
    b.append(box(840, 210, 400, 90, "情绪环境", [
        "body / future / episode / echo / rumination",
        "fast affect + slow mood（I-02）",
    ], GOLD))

    b.append(box(40, 340, 360, 220, "召回裁决", [
        "A = B + mood + sleep_offset + loop_boost",
        "    + context_boost − rif_suppression",
        "P(recall) = sigmoid((A − τ)/s)",
        "加噪声 σ=0.25（遗忘是人格）",
        "概率命中，不是 top-k 硬取",
        "",
        "命中后：echo / knot relief ×0.92",
        "T-03 写 labile_until（不立刻漂移）",
    ], LIME, 12))
    b.append(box(440, 340, 360, 220, "情绪推进", [
        "ambient 注入（body/future/episode）",
        "apply_events → fast affect",
        "slow mood：m ← m·0.5^(dt/360)+impulse·w",
        "T-04 高唤醒 → capture 弱记忆",
        "T-01 睡眠 → sleep_offset += log(k)",
        "",
        "边界：不改 trait，不改 ACT-R 公式",
    ], GOLD, 12))
    b.append(box(840, 340, 400, 220, "评价 / 目标 / 适应", [
        "OCC appraisal → 离散情绪 + 倾向",
        "goals：任务 / 关系 / 面子",
        "adaptive：relationship_tie / mode",
        "emotion episode merge",
        "repair / closure 在采样前关闭 unresolved",
        "",
        "DAM / LSM 仅在离线探针中",
    ], VIOLET, 12))

    b.append(box(40, 600, 600, 190, "行为决策", [
        "features：traits + affect + mood + relationship + scenario",
        "conditional logit  (table / MLP 共用契约)",
        "EBA mask → softmax → sample 一个行为",
        "guards：安全覆盖 · sequence · chat_directive",
        "",
        "输出：behavior / sequence / style / visual",
    ], CYAN, 13))
    b.append(box(670, 600, 570, 190, "事后写回", [
        "morality：pride / guilt / shame → affect",
        "action_cost：读出，不写回 body",
        "T-03 窗口内再次召回 → affect_tag 小步漂移",
        "memory admit：内容哈希 + person_id + context",
        "FTT：verbatim_until / gist reconstructed",
        "audit + efficacy ledger",
    ], GOLD, 13))

    b.append(box(40, 830, 360, 120, "旁路 A：记忆 API", [
        "POST /v1/memory/recall",
        "POST /v1/memory/admit / delete / correct",
        "不触发主决策；仍走 FTT + 审计",
    ], VIOLET, 12))
    b.append(box(440, 830, 360, 120, "旁路 B：人物 / 身体", [
        "GET/POST /v1/person",
        "GET/POST /v1/body  (sleep 触发 SHY)",
        "显式绑定，不自动合并陌生人",
    ], VIOLET, 12))
    b.append(box(840, 830, 400, 120, "旁路 C：观测", [
        "GET /v1/health · /v1/audit · /v1/telemetry",
        "GET/POST /v1/perception",
        "只读回放 / 观测，不改行为",
    ], GOLD, 12))

    for x1, y1, x2, y2 in [
        (220, 170, 220, 210), (610, 170, 610, 210), (1020, 170, 1020, 210),
        (220, 300, 220, 340), (610, 300, 610, 340), (1020, 300, 1020, 340),
        (610, 560, 610, 600), (220, 560, 220, 600), (1020, 560, 1020, 600),
    ]:
        b.append(arrow(x1, y1, x2, y2))
    b.append(label(40, 985, "关键边界：recall 在事件之前；morality 在采样之后；repair 在采样之前。", MUTED, 11))
    return svg(1280, 1020, "\n".join(b))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "architecture-2026-12-04.svg").write_text(architecture(), encoding="utf-8")
    (OUT / "routing-decision-2026-12-04.svg").write_text(routing(), encoding="utf-8")
    print("wrote", OUT / "architecture-2026-12-04.svg")
    print("wrote", OUT / "routing-decision-2026-12-04.svg")


if __name__ == "__main__":
    main()
