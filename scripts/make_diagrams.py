"""Generate README diagrams with Pillow (no graphviz dependency)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets"
FONT = "C:/Windows/Fonts/msyh.ttc"
FONT_BOLD = "C:/Windows/Fonts/msyhbd.ttc"

INK = "#1f2937"
MUTED = "#4b5563"
LINE = "#94a3b8"
CLIENT = "#dbeafe"
SIDECAR = "#f8fafc"
ENGINE = "#dcfce7"
MEMORY = "#f3e8ff"
AUDIT = "#fee2e2"
STORE = "#ffedd5"
LLM = "#fef9c3"
WHITE = "#ffffff"


def font(size: int, bold: bool = False):
    return ImageFont.truetype(FONT_BOLD if bold else FONT, size)


def box(draw, x, y, w, h, title, lines=(), fill=WHITE, outline=LINE, title_size=24, body_size=19):
    draw.rounded_rectangle([x, y, x + w, y + h], radius=14, fill=fill, outline=outline, width=2)
    draw.text((x + 18, y + 12), title, font=font(title_size, True), fill=INK)
    yy = y + 50
    for line in lines:
        draw.text((x + 18, yy), line, font=font(body_size), fill=MUTED)
        yy += body_size + 7


def arrow(draw, start, end, label="", color=LINE, label_pos=None):
    draw.line([start, end], fill=color, width=4)
    x1, y1 = start
    x2, y2 = end
    dx, dy = x2 - x1, y2 - y1
    length = max(1, (dx * dx + dy * dy) ** 0.5)
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    tip = (x2, y2)
    left = (x2 - ux * 16 + px * 7, y2 - uy * 16 + py * 7)
    right = (x2 - ux * 16 - px * 7, y2 - uy * 16 - py * 7)
    draw.polygon([tip, left, right], fill=color)
    if label:
        lx, ly = label_pos or ((x1 + x2) / 2 + 6, (y1 + y2) / 2 - 22)
        draw.text((lx, ly), label, font=font(17), fill=MUTED)


def architecture():
    img = Image.new("RGB", (1800, 1350), "#f1f5f9")
    draw = ImageDraw.Draw(img)
    draw.text((50, 30), "Chubbyfish 架构（v0.14.x）", font=font(40, True), fill=INK)
    draw.text((52, 88), "外置人格 + 记忆锚：模型只负责语言实现，策略、状态与记忆在 sidecar 内计算并审计", font=font(21), fill=MUTED)

    # clients
    box(draw, 60, 160, 300, 220, "消费方", [
        "DSH 插件（工具模式）",
        "聊天桌宠 / 桌宠桥",
        "CLI / 测试",
        "所有调用走 HTTP/JSON",
    ], fill=CLIENT)
    arrow(draw, (360, 270), (430, 270), "token", color="#2563eb", label_pos=(370, 240))

    # sidecar shell
    draw.rounded_rectangle([420, 130, 1210, 1240], radius=20, fill=SIDECAR, outline="#64748b", width=3)
    draw.text((444, 145), "sidecar · 127.0.0.1:8765", font=font(28, True), fill=INK)
    box(draw, 450, 195, 730, 95, "HTTP API", [
        "Bearer token / 轮换 · 限流 60/会话/分 · 64KB body · 500 脱敏 · fail-open",
    ], fill=WHITE)
    box(draw, 450, 320, 730, 85, "ChubbyService", [
        "会话状态 · SQLite 存储 · 审计写入 · 记忆读写 · 人格配置缓存",
    ], fill=WHITE)
    arrow(draw, (815, 290), (815, 320), "")
    arrow(draw, (815, 405), (815, 435), "")

    # engine
    draw.rounded_rectangle([450, 435, 1180, 1200], radius=16, fill=ENGINE, outline="#16a34a", width=3)
    draw.text((470, 450), "PersonalityEngine.step()", font=font(26, True), fill=INK)
    modules = [
        (470, 495, "ScenarioRouter", "规则路由 + confidence"),
        (815, 495, "Traits θ + bounds", "5 维基线 / 硬边界"),
        (470, 610, "Affect e", "OU 快变量"),
        (815, 610, "Adaptive s", "6 状态 / 4 模式 / 软后验/粒子"),
        (470, 725, "Appraisal + Goals", "OCC + task/relationship/face"),
        (815, 725, "Uncertainty", "软模式后验 / 熵 / 粒子"),
        (470, 840, "Policy + EBA", "utility → mask → softmax"),
        (815, 840, "Soft mix (observe)", "mode_probs 加权 / 仅审计"),
        (470, 955, "Salience admission", "硬契约 / sigmoid 概率入库"),
        (815, 955, "Memory ACT-R", "激活 / 召回 / 扩散 / 巩固"),
        (470, 1070, "Audit + Explain", "utilities / uncertainty / admission"),
        (815, 1070, "Anchor + Directive", "人格锚 / 状态锚 / 记忆锚"),
    ]
    for x, y, title, body in modules:
        box(draw, x, y, 320, 90, title, [body], fill=WHITE, title_size=21, body_size=17)

    # right side
    box(draw, 1290, 160, 450, 135, "LLM · 语言实现层", [
        "只读 directive / chat_directive",
        "不改人格、不重新选姿态",
        "DeepSeek API（可选）",
    ], fill=LLM)
    box(draw, 1290, 330, 450, 110, "contracts/*.json", [
        "行为池 / 场景 / 权重 / 人格",
        "唯一事实源；改后重启",
    ], fill=STORE)
    box(draw, 1290, 475, 450, 110, "SQLite sessions", [
        "会话状态 / schema 版本",
        "前向迁移",
    ], fill=STORE)
    box(draw, 1290, 620, 450, 135, "audit.jsonl", [
        "每步 utilities / states / memory",
        "Fernet 加密字段 + hash chain",
        "10MB × 3 代 / 180 天",
    ], fill=AUDIT)
    box(draw, 1290, 790, 450, 150, "personality_memory.jsonl", [
        "只存边界/承诺/冲突/偏好",
        "ACT-R 激活 + access_turns",
        "Fernet 加密；密钥 0600",
    ], fill=MEMORY)
    box(draw, 1290, 965, 450, 125, "Live2D · visual intent", [
        "expression / motion / gaze / queue",
        "只读 StepOutput.visual；fail-open",
        "前端白名单映射，未知回 neutral",
    ], fill=LLM)

    arrow(draw, (1180, 245), (1290, 245), "directive", color="#ca8a04", label_pos=(1188, 215))
    arrow(draw, (1180, 380), (1290, 380), "config", color="#c2410c", label_pos=(1190, 345))
    arrow(draw, (1180, 520), (1290, 520), "state", color="#c2410c", label_pos=(1190, 485))
    arrow(draw, (1180, 660), (1290, 660), "audit", color="#b91c1c", label_pos=(1190, 625))
    arrow(draw, (1180, 800), (1290, 800), "memory", color="#7e22ce", label_pos=(1188, 765))
    arrow(draw, (1180, 1080), (1290, 1025), "visual", color="#ca8a04", label_pos=(1188, 1045))

    draw.text((60, 1285), "失败开放：sidecar 不可用时主对话继续；127.0.0.1 绑定；人格与记忆两条回路解耦。", font=font(20), fill=MUTED)
    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / "architecture.png")


def routing():
    img = Image.new("RGB", (1800, 1400), "#f1f5f9")
    draw = ImageDraw.Draw(img)
    draw.text((50, 25), "Chubbyfish 路由与决策流", font=font(40, True), fill=INK)
    draw.text((52, 82), "文本 → 场景 → 评价/目标/不确定性 → utility → EBA → 采样 → 姿态 → salience 入库/ACT-R 召回 → directive → LLM", font=font(21), fill=MUTED)

    box(draw, 650, 125, 500, 95, "输入", [
        "text / scenario · events · feedback(explicit/task/text) · tool_available",
    ], fill=CLIENT, title_size=23, body_size=17)
    arrow(draw, (900, 220), (900, 255))

    box(draw, 620, 255, 560, 90, "ScenarioRouter", [
        "规则 cue + confidence；tool_result 可强制覆盖；低置信回退",
    ], fill=WHITE)
    arrow(draw, (900, 345), (900, 385))

    # scenario chips
    scenarios = ["casual_chat", "task_request", "user_distress", "user_hostility",
                 "user_praise", "ambiguous", "closing", "tool_result"]
    for i, name in enumerate(scenarios):
        x = 45 + i * 216
        draw.rounded_rectangle([x, 390, x + 200, 452], radius=12, fill="#e0f2fe", outline="#38bdf8", width=2)
        draw.text((x + 14, 405), name, font=font(18), fill=INK)
    arrow(draw, (900, 385), (900, 390), "")

    # feedback side
    box(draw, 60, 500, 420, 145, "反馈与事件", [
        "explicit / task / text 三通道",
        "OCC: 目标一致性 / 归因 / 可控性",
        "规范违背 / 不确定性",
    ], fill=WHITE, title_size=22, body_size=17)
    arrow(draw, (480, 570), (620, 570), "observe", color="#2563eb", label_pos=(490, 535))

    box(draw, 620, 500, 560, 145, "Appraisal + Goals + Adaptive", [
        "joy / anger / sadness / anxiety / fatigue（跨轮 momentum）",
        "goals: task / relationship / face（平滑）",
        "6 状态 + 4 模式 + 软后验/粒子（观测）",
    ], fill=ENGINE, title_size=22, body_size=17)
    arrow(draw, (900, 645), (900, 690))

    box(draw, 620, 690, 560, 105, "Utility", [
        "base(scenario) + W(θ+δ) + W_state(s−s*) + V·e + mode + bias",
    ], fill=WHITE, title_size=23, body_size=17)
    arrow(draw, (900, 795), (900, 840))

    box(draw, 620, 840, 560, 90, "EBA mask", [
        "tool → safety → scenario；记录 eliminated_by / steps",
    ], fill=WHITE, title_size=23, body_size=17)
    arrow(draw, (900, 930), (900, 975))

    box(draw, 620, 975, 560, 95, "softmax + sample", [
        "temperature τ（仅观测 suggested）；prob_floor；sample a_t",
    ], fill=WHITE, title_size=23, body_size=17)
    arrow(draw, (900, 1070), (900, 1110))

    box(draw, 620, 1110, 560, 75, "姿态 + 两段式", [
        "behavior / sequence / style",
    ], fill=ENGINE, title_size=23, body_size=18)
    arrow(draw, (900, 1185), (900, 1210))
    box(draw, 620, 1210, 560, 90, "Salience admission", [
        "硬契约 forced；软证据 sigmoid 抽一次 roll",
        "STORE / SKIP",
    ], fill=WHITE, title_size=23, body_size=17)
    arrow(draw, (1180, 1255), (1290, 1255), "STORE", color="#7e22ce", label_pos=(1188, 1220))

    # memory side
    box(draw, 60, 760, 420, 210, "Memory recall", [
        "ACT-R 激活：B + semantic + importance + noise",
        "P(recall)=sigmoid((A−τ)/scale)",
        "2-hop beam 扩散；睡眠巩固（离线）",
    ], fill=MEMORY, title_size=22, body_size=17)
    arrow(draw, (270, 970), (270, 1010), "memories", color="#7e22ce", label_pos=(285, 975))

    box(draw, 60, 1010, 420, 150, "Anchor / Directive", [
        "人格锚 + 状态锚 + 记忆锚",
        "两段式写入 directive",
        "visual：expression / motion / queue",
    ], fill=WHITE, title_size=22, body_size=17)
    arrow(draw, (480, 1070), (620, 1145), "directive", color="#7e22ce", label_pos=(520, 1035))

    # audit side
    box(draw, 1290, 500, 450, 160, "Audit / Explain", [
        "utilities / probs / sampled / alerts",
        "appraisal / uncertainty / soft_mix",
        "memory_admission / activation / hash chain",
    ], fill=AUDIT, title_size=23, body_size=17)
    arrow(draw, (1180, 570), (1290, 570), "step", color="#b91c1c", label_pos=(1188, 535))

    box(draw, 1290, 760, 450, 145, "LLM", [
        "只实现 behavior/sequence",
        "不改人格、不改记忆事实",
        "失败时回退原文/模板",
    ], fill=LLM, title_size=23, body_size=17)
    arrow(draw, (1180, 1145), (1290, 900), "directive", color="#ca8a04", label_pos=(1190, 980))

    box(draw, 1320, 930, 420, 145, "Uncertainty (observe)", [
        "soft mode 后验 / 熵 / 粒子 ESS",
        "temperature_suggested（观测）",
        "soft_mix：审计；A/B 未开",
    ], fill=WHITE, title_size=21, body_size=16)

    box(draw, 1290, 1210, 450, 100, "personality_memory.jsonl", [
        "admission 元数据 + 加密文本",
        "access_turns 驱动 ACT-R",
    ], fill=MEMORY, title_size=21, body_size=17)

    draw.text((60, 1340), "人格回路与记忆回路分开：召回只改变“知道什么”，不改 θ / bounds / adaptive state。", font=font(20), fill=MUTED)
    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / "routing.png")


if __name__ == "__main__":
    architecture()
    routing()
    print("wrote", OUT / "architecture.png", OUT / "routing.png")
