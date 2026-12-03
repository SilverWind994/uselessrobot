"""生成 Farkle 骰组强度与对弈胜率表，输出 docs/farkle_dice_stats.md。

所有数字均由 plugins/farkle.py 的最优策略 DP 精确计算（非模拟）：
  · 单轮期望 / 爆骰率 / 入账线：Policy.turn_ev / turn_stats / bank_line
  · 两两对弈胜率：RaceModel.win_prob_my_turn(0, 0)，双方均从 0 分开局
用法（仓库根目录）：py -3 -u newbot/_farkle_stats_report.py
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "newbot"))

import plugins.farkle as fk  # noqa: E402

TARGET = 4000
OUT_PATH = os.path.join(ROOT, "docs", "farkle_dice_stats.md")

STRATEGY = {
    "normal6": "标准打法：三张优先于散 1/5，按入账线收手",
    "even6": "只有偶数能计分（2/4/6），没有散 5 可吃，主要靠三张与热骰",
    "loaded1": "灌铅骰 2/3 出 1，散 1 收益很高，不必强求三张",
    "devil1": "万能面只能参与三张 / 顺子，不能单独当 1 或 5；优先凑三张",
    "odd3": "奇数骰多，1/3/5 的散分与三张出现率都更高",
    "grozav5": "大量出 2，优先凑 2 的三张（200 分）",
    "tricky3": "1/5 各 24%，散分收益明显高于普通组",
    "banchou4": "只出 4/5/6，主要靠散 5 和三张",
    "fin6": "2-2-3 组合固定计 223 分，遇到必吃",
    "kaiji1": "开司骰每掷必计入且必须优先锁定，否则整轮爆骰",
    "d20_1": "掷出 20 得 1000 分并热骰，掷出 1 直接爆骰；其余按 (点数%6)+1 计",
    "antioch2": "圣安提固定出 3，凑三张 3 是主要得分手段",
    "adv6": "每颗取两颗中较大，1 极少出现，散分主要靠 5",
    "d4x6": "只出 1~4，靠散 1 / 4 与三张得分",
    "gambler1": "赌怪骰未锁定前禁止入账，务必优先锁它",
    "senbei3": "仙贝按「仙贝数 × 非仙贝数 × 50」加分，尽量多锁非仙贝",
}


def _label(dice) -> str:
    return fk._loadout_summary(dice)


def _turn_metrics(dice) -> dict:
    pol = fk._bot_policy(dice, TARGET)
    bank, bust = pol.turn_stats()
    ev = pol.turn_ev
    bust_p = sum(bust.values())
    return {
        "ev": ev,
        "bust": bust_p,
        "p1000": sum(v for s, v in bank.items() if s >= 1000),
        "p2000": sum(v for s, v in bank.items() if s >= 2000),
        "avg_bank": (ev / (1 - bust_p)) if bust_p < 1 else 0.0,
        "turns": (TARGET / ev) if ev > 0 else float("inf"),
    }


# 单轮得分分档（左闭右开）：最优打法下几乎不会在 250 分以下入账，低分段合并展示
BUCKETS = [
    ("0（爆骰）", 0, 1),
    ("250–499", 250, 500),
    ("500–749", 500, 750),
    ("750–999", 750, 1000),
    ("1000–1499", 1000, 1500),
    ("1500–1999", 1500, 2000),
    ("2000–2999", 2000, 3000),
    ("≥3000", 3000, 10 ** 9),
]


def _score_dist(dice) -> dict:
    """单轮得分分布：{分数: 概率}，爆骰记 0 分"""
    pol = fk._bot_policy(dice, TARGET)
    bank, bust = pol.turn_stats()
    dist = {}
    for x, p in bank.items():
        dist[x] = dist.get(x, 0.0) + p
    p0 = sum(bust.values())
    if p0:
        dist[0] = dist.get(0, 0.0) + p0
    return dist


def _bucket_probs(dist: dict) -> list:
    out = []
    for _, lo, hi in BUCKETS:
        out.append(sum(p for x, p in dist.items() if lo <= x < hi))
    return out


def _win(a, b) -> float:
    """a 先手、双方都还差 TARGET 分时，a 的胜率"""
    return fk._bot_race(a, b, TARGET).win_prob_my_turn(TARGET, TARGET)


def main() -> None:
    start = time.time()
    items = list(fk.DICE_LOADOUTS.items())
    metrics = {}
    dists = {}
    for key, dice in items:
        metrics[key] = _turn_metrics(dice)
        dists[key] = _score_dist(dice)
        print(f"[metric] {key} {metrics[key]['ev']:.2f} {time.time() - start:.1f}s", flush=True)

    n = len(items)
    win = {}
    for i, (ka, da) in enumerate(items):
        for j, (kb, db) in enumerate(items):
            win[(ka, kb)] = _win(da, db)
        print(f"[race] row {i + 1}/{n} {time.time() - start:.1f}s", flush=True)

    # 综合强度：先手与后手各算一半
    strength = {}
    for ka, _ in items:
        vals = []
        for kb, _ in items:
            if ka == kb:
                continue
            vals.append(win[(ka, kb)])
            vals.append(1 - win[(kb, ka)])
        strength[ka] = sum(vals) / len(vals)

    order = sorted([k for k, _ in items], key=lambda k: -strength[k])
    base_ev = metrics["normal6"]["ev"]

    lines = [
        "# Farkle 骰组单轮分布与对弈胜率表",
        "",
        f"- 目标分：**{TARGET}**，双方均使用胜率最优策略（DP 精确解，非模拟）",
        "- 每轮分数分布：按「达到目标分即入账」的最优打法统计，爆骰记 0 分；"
        "同一骰组的每轮分布与对手无关",
        "- 对弈胜率：**先手方从 0 分开局、后手方也从 0 分开局**，不含先手拍卖的让分；"
        "对角线是同骰组镜像战（自己打自己），反映纯先手优势",
        "- 实际对局里谁拿先手由拍卖决定，先手方会以负分开局，双方会按公允价把骰组差距抹平",
        "",
        "## 一、每轮得分分布",
        "",
        "| 骰组 | " + " | ".join(b[0] for b in BUCKETS) + " | 带 50 尾数 | 最常见的入账单轮分数 |",
        "| --- |" + " ---: |" * len(BUCKETS) + " ---: | --- |",
    ]
    for key in order:
        dist = dists[key]
        probs = _bucket_probs(dist)
        p50 = sum(p for x, p in dist.items() if x and x % 100 == 50)
        top = sorted(((x, p) for x, p in dist.items() if x > 0), key=lambda t: -t[1])[:3]
        top_txt = "、".join(f"{x}（{p * 100:.1f}%）" for x, p in top)
        lines.append(f"| {key} | " + " | ".join(f"{p * 100:.1f}%" for p in probs)
                     + f" | {p50 * 100:.1f}% | {top_txt} |")

    lines += ["", "## 二、单轮期望与风险", "",
        "| 骰组 | 构成 | 单轮期望 | 爆骰率 | 成功入账的平均分 | P(单轮≥1000) | P(单轮≥2000) | 约需回合数 | 相对普通 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for key in order:
        m = metrics[key]
        dice = fk.DICE_LOADOUTS[key]
        lines.append(
            f"| {key} | {_label(dice)} | {m['ev']:.1f} | {m['bust'] * 100:.1f}% | "
            f"{m['avg_bank']:.1f} | {m['p1000'] * 100:.1f}% | {m['p2000'] * 100:.1f}% | "
            f"{m['turns']:.1f} | {(m['ev'] / base_ev - 1) * 100:+.1f}% |")

    lines += ["", "## 三、两两对弈胜率（行先手 vs 列后手）", ""]
    header = "| 先手＼后手 | " + " | ".join(order) + " |"
    lines.append(header)
    lines.append("| --- |" + " ---: |" * len(order))
    for ka in order:
        cells = [f"{win[(ka, kb)] * 100:.1f}%" for kb in order]
        lines.append(f"| **{ka}** | " + " | ".join(cells) + " |")

    lines += ["", "## 四、综合强度排名", "",
              "| 排名 | 骰组 | 综合胜率 | 单轮期望 |", "| ---: | --- | ---: | ---: |"]
    for i, key in enumerate(order):
        lines.append(f"| {i + 1} | {key} | {strength[key] * 100:.2f}% | {metrics[key]['ev']:.1f} |")

    lines += ["", "## 五、各骰组该采用的策略", "",
              "| 骰组 | 骰子效果 | 策略要点 |", "| --- | --- | --- |"]
    for key in order:
        dice = fk.DICE_LOADOUTS[key]
        lines.append(f"| {key} | {_label(dice)} | {STRATEGY.get(key, '按最优策略表走')} |")

    lines += [
        "",
        "## 六、通用策略",
        "",
        "- 锁骰：每掷都从所有可计分子集里选「继续回合期望最高」的那一组，不贪多也不贪少；"
        "开司骰、赌怪骰要先锁，万能面只能进三张 / 顺子。",
        "- 入账：累计分达到该骰型入账线就收手；临近目标分时改用「本回合直接到目标即获胜」的胜率模型，"
        "该收就收。",
        "- 拍卖：按公允价出价（胜率刚好 50% 的那个分数），每次只加最小档 50 分；"
        "对手出价高于自己的公允价就让先手。",
        "- 让分越大的骰组越强：先手位的价值 = 公允价，强度差会被拍卖自动抵消。",
        "",
        f"> 生成时间：{time.strftime('%Y-%m-%d %H:%M')}，脚本：newbot/_farkle_stats_report.py",
    ]

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"written: {OUT_PATH} ({time.time() - start:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
