"""Generate the current Chubbyfish architecture and routing diagrams.

The diagrams are intentionally high-level: they show where state is owned, which
signals feed affect, and where the decision is actually sampled.  They are not a
substitute for docs/24_core_loop.md and docs/26_emotion_arc_closure.md.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets"
FONT = "C:/Windows/Fonts/msyh.ttc"
FONT_BOLD = "C:/Windows/Fonts/msyhbd.ttc"

INK = "#1f2937"
MUTED = "#475569"
LINE = "#94a3b8"
CLIENT = "#dbeafe"
SIDECAR = "#f8fafc"
ENGINE = "#dcfce7"
MEMORY = "#f3e8ff"
AUDIT = "#fee2e2"
STORE = "#ffedd5"
LLM = "#fef9c3"
EMOTION = "#fce7f3"
RELATION = "#e0f2fe"
WHITE = "#ffffff"


def font(size: int, bold: bool = False):
    return ImageFont.truetype(FONT_BOLD if bold else FONT, size)


def box(draw, x, y, w, h, title, lines=(), fill=WHITE,
        outline=LINE, title_size=24, body_size=17, body_gap=6):
    draw.rounded_rectangle(
        [x, y, x + w, y + h], radius=12, fill=fill, outline=outline, width=2
    )
    draw.text((x + 14, y + 9), title, font=font(title_size, True), fill=INK)
    yy = y + 40
    for line in lines:
        draw.text((x + 14, yy), line, font=font(body_size), fill=MUTED)
        yy += body_size + body_gap


def arrow(draw, start, end, label="", color=LINE, label_pos=None):
    draw.line([start, end], fill=color, width=3)
    x1, y1 = start
    x2, y2 = end
    dx, dy = x2 - x1, y2 - y1
    length = max(1, (dx * dx + dy * dy) ** 0.5)
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    tip = (x2, y2)
    left = (x2 - ux * 14 + px * 6, y2 - uy * 14 + py * 6)
    right = (x2 - ux * 14 - px * 6, y2 - uy * 14 - py * 6)
    draw.polygon([tip, left, right], fill=color)
    if label:
        lx, ly = label_pos or ((x1 + x2) / 2 + 4, (y1 + y2) / 2 - 20)
        draw.text((lx, ly), label, font=font(16), fill=MUTED)


def title(draw, text, subtitle):
    draw.text((46, 26), text, font=font(38, True), fill=INK)
    draw.text((48, 78), subtitle, font=font(20), fill=MUTED)


def architecture():
    img = Image.new("RGB", (2000, 1480), "#f1f5f9")
    draw = ImageDraw.Draw(img)
    title(
        draw,
        "Chubbyfish 架构（v0.14.x · schema 9）",
        "外置人格 + 记忆锚 + 情绪弧 + 感知插件：状态/情绪/记忆在 sidecar 内计算；B站/QQ/屏幕/任务/系统音频先 observe；LLM 只负责语言实现",
    )

    # client
    box(draw, 40, 145, 280, 210, "消费方", [
        "DSH 插件（工具模式）",
        "聊天桌宠 / Live2D 桥",
        "B站 / QQ / 屏幕 / 任务",
        "observation gateway",
        "所有调用走 HTTP/JSON",
    ], fill=CLIENT, title_size=22, body_size=15, body_gap=4)
    arrow(draw, (320, 245), (380, 245), "token", color="#2563eb", label_pos=(326, 215))

    # perception / plugin lane
    box(draw, 40, 370, 280, 195, "感知 / 插件世界", [
        "Sensory World（独立仓库）",
        "face / voice / prosody",
        "HTTP plugin · 8770",
        "capture / consent / liveness",
        "system audio · loopback",
        "Observation v1",
    ], fill=RELATION, title_size=21, body_size=14, body_gap=3)
    box(draw, 40, 580, 280, 150, "Observation Host · 8767", [
        "TTL 队列",
        "manifest registry",
        "fail-open",
    ], fill=STORE, title_size=20, body_size=15, body_gap=5)
    box(draw, 40, 760, 280, 180, "Daemon + Supervisor", [
        "start / restart",
        "health / timeout",
        "circuit breaker",
        "version audit",
        "Job Object containment",
    ], fill=AUDIT, title_size=19, body_size=14, body_gap=4)
    arrow(draw, (180, 340), (180, 370), "explicit", color="#7c3aed", label_pos=(190, 345))
    arrow(draw, (180, 550), (180, 580), "POST", color="#7c3aed", label_pos=(190, 555))
    arrow(draw, (320, 655), (370, 655), "drain", color="#7c3aed", label_pos=(326, 625))
    arrow(draw, (180, 760), (180, 730), "supervise", color="#b91c1c", label_pos=(190, 735))

    # sidecar shell
    draw.rounded_rectangle([370, 120, 1600, 1380], radius=18, fill=SIDECAR,
                           outline="#64748b", width=3)
    draw.text((394, 134), "sidecar · 127.0.0.1:8765", font=font(26, True), fill=INK)
    box(draw, 400, 178, 820, 82, "HTTP API", [
        "Bearer / 限流 · 64KB body · 500 脱敏 · fail-open · /v1/decide 与状态接口",
    ], fill=WHITE, title_size=21, body_size=16)
    box(draw, 400, 285, 820, 82, "ChubbyService", [
        "会话状态 · SQLite · 记忆读写 · 审计 · 人格缓存 · 状态装配与持久化",
    ], fill=WHITE, title_size=21, body_size=16)
    arrow(draw, (810, 260), (810, 285))
    arrow(draw, (810, 367), (810, 400))

    # engine
    draw.rounded_rectangle([390, 400, 1580, 1350], radius=16, fill=ENGINE,
                           outline="#16a34a", width=3)
    draw.text((410, 414), "PersonalityEngine.step()", font=font(24, True), fill=INK)

    # row 1: host state
    box(draw, 410, 460, 270, 138, "宿主状态", [
        "SelfModel",
        "UserModel / ToM",
        "Intentions",
        "Emotion objects",
    ], fill=RELATION, title_size=20, body_size=16, body_gap=4)
    box(draw, 700, 460, 270, 138, "身体与时间", [
        "BodyState",
        "Development",
        "Future / anticipation",
        "circadian + elapsed",
    ], fill=RELATION, title_size=20, body_size=16, body_gap=4)
    box(draw, 990, 460, 270, 138, "记忆入口", [
        "ScenarioRouter",
        "ACT-R recall",
        "mood-congruent bias",
        "emotion_knot recall",
    ], fill=MEMORY, title_size=20, body_size=16, body_gap=4)
    box(draw, 1280, 460, 275, 138, "注意与调节", [
        "Attention focus",
        "inner_thought",
        "EmotionRegulation",
        "repair detection",
    ], fill=EMOTION, title_size=20, body_size=16, body_gap=4)

    # row 2: affect dynamics
    box(draw, 410, 635, 550, 150, "Affect 动力学", [
        "OU 快变量：valence / arousal",
        "impulses: event · body · future",
        "         episode · echo · rumination",
        "morality 在采样后回灌",
    ], fill=WHITE, title_size=21, body_size=16, body_gap=5)
    box(draw, 980, 635, 575, 150, "Appraisal / Goals / Adaptive", [
        "OCC: 目标一致性 / 归因 / 可控性",
        "goals: task / relationship / face",
        "adaptive: trust / rapport / safety …",
        "relationship_tie ← unresolved knots",
    ], fill=WHITE, title_size=21, body_size=16, body_gap=5)

    # row 3: emotion arc
    box(draw, 410, 815, 550, 150, "情绪 episode 弧", [
        "emotion.merge / rumination",
        "跨轮：session emotion_episodes",
        "跨 session：emotion_objects（48h 半衰）",
        "emotion_knot memory <-> memory_id",
    ], fill=EMOTION, title_size=21, body_size=16, body_gap=5)
    box(draw, 980, 815, 575, 150, "修复与关系", [
        "repair: rate 0.8 / close 0.15",
        "relieve: recall 后 ×0.92",
        "user_model.emotional_stance",
        "relationship soft caps",
    ], fill=EMOTION, title_size=21, body_size=16, body_gap=5)

    # row 4: decision
    box(draw, 410, 995, 550, 145, "决策：policy → sample", [
        "utility: base + trait + affect + adaptive",
        "EBA mask；softmax；prob_floor",
        "sample a_t；two-act sequence",
    ], fill=WHITE, title_size=21, body_size=16, body_gap=5)
    box(draw, 980, 995, 575, 145, "行为后处理", [
        "morality: pride / guilt / shame",
        "visual: expression / intensity",
        "style + directive / chat_directive",
    ], fill=WHITE, title_size=21, body_size=16, body_gap=5)

    # row 5: persistence
    box(draw, 410, 1170, 550, 130, "记忆与审计", [
        "salience admission；ACT-R access_times",
        "echo / reconsolidation / affect_tag",
        "audit.jsonl：全链路 + hash chain",
    ], fill=AUDIT, title_size=21, body_size=16, body_gap=5)
    box(draw, 980, 1170, 575, 130, "写回", [
        "session state + SQLite schema 9",
        "body: action / regulation cost",
        "emotion_objects + user stance + tie",
    ], fill=STORE, title_size=21, body_size=16, body_gap=5)

    # arrows in engine
    arrow(draw, (810, 598), (810, 635))
    arrow(draw, (1150, 598), (1150, 635))
    arrow(draw, (810, 785), (810, 815))
    arrow(draw, (1150, 785), (1150, 815))
    arrow(draw, (810, 965), (810, 995))
    arrow(draw, (1150, 965), (1150, 995))
    arrow(draw, (810, 1140), (810, 1170))
    arrow(draw, (1150, 1140), (1150, 1170))

    # right side
    box(draw, 1635, 155, 325, 150, "LLM · 语言层", [
        "只读 directive",
        "不改人格/姿态/事实",
        "可接 DeepSeek",
    ], fill=LLM, title_size=21, body_size=16)
    box(draw, 1635, 335, 325, 135, "contracts/*.json", [
        "行为 / 场景 / 权重",
        "人格配置",
        "唯一事实源",
    ], fill=STORE, title_size=21, body_size=16)
    box(draw, 1635, 500, 325, 190, "SQLite · schema 9", [
        "sessions",
        "self_models / user_models",
        "intentions / body_states",
        "development / anticipations",
        "emotion_objects",
        "screen_percepts",
    ], fill=STORE, title_size=21, body_size=15, body_gap=4)
    box(draw, 1635, 720, 325, 145, "audit + memory", [
        "audit.jsonl",
        "personality_memory.jsonl",
        "Fernet 字段加密",
    ], fill=AUDIT, title_size=21, body_size=16)
    box(draw, 1635, 895, 325, 135, "Live2D", [
        "expression / motion / gaze",
        "intensity（受 regulation）",
        "fail-open 白名单",
    ], fill=LLM, title_size=21, body_size=16)
    box(draw, 1635, 1060, 325, 150, "输出契约", [
        "behavior / sequence",
        "style / visual",
        "chat_directive",
        "observations / perception_loop",
        "emotion_relief / repair",
    ], fill=WHITE, title_size=21, body_size=16)

    arrow(draw, (1580, 230), (1635, 230), "directive", color="#ca8a04", label_pos=(1490, 202))
    arrow(draw, (1580, 400), (1635, 400), "config", color="#c2410c", label_pos=(1505, 372))
    arrow(draw, (1580, 595), (1635, 595), "state", color="#c2410c", label_pos=(1510, 567))
    arrow(draw, (1580, 785), (1635, 785), "audit", color="#b91c1c", label_pos=(1510, 757))
    arrow(draw, (1580, 960), (1635, 960), "visual", color="#ca8a04", label_pos=(1505, 932))

    draw.text((40, 1425),
              "边界：M1–M9 主要影响表达/观察；M10 及后续情绪弧进入 affect 动力学；所有影响有上限并审计。",
              font=font(19), fill=MUTED)

    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / "architecture.png")


def routing():
    img = Image.new("RGB", (2000, 1680), "#f1f5f9")
    draw = ImageDraw.Draw(img)
    title(
        draw,
        "Chubbyfish 路由与决策流",
        "外部信息先 observe；文本/事件 + observation → 路由 → 宿主状态 → 记忆/情绪 → affect → 采样 → 行为 → 修复/持久化 → directive",
    )

    # input
    box(draw, 700, 120, 600, 88, "输入", [
        "text / scenario · events · feedback · tool_available · local_hour",
    ], fill=CLIENT, title_size=22, body_size=16)
    arrow(draw, (1000, 208), (1000, 245))

    box(draw, 700, 245, 600, 82, "ScenarioRouter", [
        "规则 cue + confidence；低置信兜底；可显式 scenario",
    ], fill=WHITE, title_size=22, body_size=16)
    arrow(draw, (1000, 327), (1000, 365))

    # host state
    box(draw, 620, 365, 760, 105, "装载宿主状态", [
        "self_model · user_model · intentions · body_state",
        "development · future · long-term emotion_objects（跨 session 衰减）",
    ], fill=RELATION, title_size=22, body_size=16)
    arrow(draw, (1000, 470), (1000, 508))

    # recall / echo
    box(draw, 620, 508, 760, 105, "记忆召回与情绪回响", [
        "ACT-R: base + semantic + importance + mood bias",
        "echo：affect_tag × 非对称半衰；relieve：recalled knot ×0.92",
    ], fill=MEMORY, title_size=22, body_size=16)
    arrow(draw, (1000, 613), (1000, 650))

    # ambient
    box(draw, 620, 650, 760, 105, "环境/持续情绪 → affect 驱动", [
        "body / future / episode carryover / rumination",
        "repair 在采样前关闭 unresolved；morality 采样后回灌",
    ], fill=EMOTION, title_size=22, body_size=16)
    arrow(draw, (1000, 755), (1000, 792))

    # affect
    box(draw, 620, 792, 760, 92, "事件 + affect 动力学", [
        "apply_events + echo / ambient；OU 回弹；bounds / max_abs_delta",
    ], fill=ENGINE, title_size=22, body_size=16)
    arrow(draw, (1000, 884), (1000, 922))

    # appraisal
    box(draw, 620, 922, 760, 102, "Appraisal + Goals + Adaptive", [
        "OCC：joy/anger/sadness/anxiety/fatigue；task/relationship/face",
        "6 关系状态；relationship_tie 由 unresolved knots 设软上限",
    ], fill=ENGINE, title_size=22, body_size=16)
    arrow(draw, (1000, 1024), (1000, 1062))

    # utility
    box(draw, 620, 1062, 760, 90, "Utility → EBA → sample", [
        "base + trait + affect + adaptive + mode；mask；softmax；sample a_t",
    ], fill=WHITE, title_size=22, body_size=16)
    arrow(draw, (1000, 1152), (1000, 1190))

    # behavior
    box(draw, 620, 1190, 760, 100, "行为与后处理", [
        "sequence / visual / style / directive",
        "morality → affect；action/regulation cost → body",
    ], fill=ENGINE, title_size=22, body_size=16)
    arrow(draw, (1000, 1290), (1000, 1328))

    # persistence
    box(draw, 620, 1328, 760, 110, "持久化与审计", [
        "emotion_episodes；emotion_objects；emotion_knot memory",
        "user_model.emotional_stance；session state；audit.jsonl",
    ], fill=AUDIT, title_size=22, body_size=16)
    arrow(draw, (1000, 1438), (1000, 1476))

    # output
    box(draw, 700, 1476, 600, 82, "输出", [
        "behavior / style / visual / chat_directive / repair / relief",
    ], fill=LLM, title_size=22, body_size=16)

    # perception path
    box(draw, 70, 120, 500, 110, "Sensory plugin · 8770", [
        "face / voice / prosody / expression",
        "capture / liveness / consent",
        "→ chubbyfish.observation.v1",
    ], fill=RELATION, title_size=21, body_size=16)
    box(draw, 70, 260, 500, 125, "Observation Host · 8767", [
        "B站 / QQ / screen / self-play / task",
        "system audio · TTL queue · manifest",
        "drain by session_id → StepInput.observations",
    ], fill=STORE, title_size=20, body_size=15, body_gap=3)
    arrow(draw, (320, 230), (320, 260), "POST", color="#7c3aed", label_pos=(330, 235))
    arrow(draw, (570, 325), (700, 285), "observations", color="#7c3aed", label_pos=(575, 285))

    # side memory
    box(draw, 70, 500, 450, 175, "Memory store", [
        "ACT-R access_times",
        "salience admission",
        "affect_tag / emotion_knot",
        "Fernet 加密文本",
    ], fill=MEMORY, title_size=21, body_size=16, body_gap=4)
    arrow(draw, (520, 585), (620, 555), "recall", color="#7e22ce", label_pos=(530, 530))
    arrow(draw, (620, 560), (520, 640), "admit", color="#7e22ce", label_pos=(540, 640))

    # side emotion
    box(draw, 70, 730, 450, 170, "Emotion ledger", [
        "session episodes",
        "cross-session objects",
        "unresolved knots",
        "48h / 6-turn decay",
    ], fill=EMOTION, title_size=21, body_size=16, body_gap=4)
    arrow(draw, (520, 810), (620, 700), "episode", color="#db2777", label_pos=(530, 760))

    # side audit
    box(draw, 1470, 730, 440, 170, "Audit / Explain", [
        "utilities / probs / sampled",
        "affect_drivers / echo / relief",
        "repair / tie / memory admission",
    ], fill=AUDIT, title_size=21, body_size=16, body_gap=4)
    arrow(draw, (1380, 815), (1470, 815), "step", color="#b91c1c", label_pos=(1390, 780))

    # side LLM
    box(draw, 1470, 980, 440, 150, "LLM · language layer", [
        "只实现 behavior / sequence",
        "不改人格 / 姿态 / 记忆事实",
        "失败时回退原文/模板",
    ], fill=LLM, title_size=21, body_size=16, body_gap=4)
    arrow(draw, (1380, 1240), (1470, 1055), "directive", color="#ca8a04", label_pos=(1280, 1080))

    # side state
    box(draw, 1470, 1220, 440, 150, "SQLite schema 9", [
        "sessions + self/user/body",
        "intentions / development",
        "anticipations / emotion_objects",
    ], fill=STORE, title_size=21, body_size=16, body_gap=4)

    draw.text((70, 1600),
              "关键顺序：observation 先从 host drain；recall 在事件前发生；echo 与 episode/body/future 一起进入 affect；repair 在采样前关闭 unresolved；morality 在采样后回灌。",
              font=font(18), fill=MUTED)

    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / "routing.png")


if __name__ == "__main__":
    architecture()
    routing()
    print("wrote", OUT / "architecture.png", OUT / "routing.png")
