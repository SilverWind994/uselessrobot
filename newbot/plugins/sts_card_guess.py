"""杀戮尖塔猜卡牌（类 Pokédle 猜属性玩法）。

玩法：发送「猜尖塔」开始一局，然后直接发卡牌名字猜测（或「猜尖塔 痛击」）。
每次猜测返回一张图片反馈表：

    猜测 | 版本 | 角色 | 稀有度 | 类型 | 费用 | 目标 | 伤害 | 格挡 | 特性

- 绿色：完全一致；黄色：有交集 / 数值接近；红色：不对；灰色：无此项数据
- 色盲友好：每个彩色格子右上角有形状标记（○=绿 △=黄 ×=红）
- 版本：一代 / 二代 / 两代都有（两代效果完全一样的同名同职业卡已合并成一张）；
  「两代都有」与一代或二代比对算黄；两代有差异的卡（如 亮剑）会分成 一代/二代 两张
- 稀有度按 基础<普通<罕见<稀有<先古 排序，旁边一格算黄并带 ↑↓
- 费用旁边一格算黄（杀戮尖塔2 储君的星费显示为「能量+星★」，如 1+2★）；伤害 / 格挡相差 25% 以内算黄；
  数值列带 ↑（答案更高）/ ↓（答案更低）
- 特性：消耗 / 虚无 / 固有 / 保留 / 抽牌 / 能量 / 易伤 / 虚弱 / 脆弱 / 中毒 /
  力量 / 敏捷 / 治疗 / 弃牌 / 充能球 / 集中 / 姿态 / 小刀 / 射击 / 瞄准 / 拉伸 / 悲伤 / 喜悦 /
  旋律 / 扎穿 / 松脱 / 塔罗牌 / 荆棘 / 活力 / 奇巧 / 永恒 / 召唤 / 奥斯提 / 灾厄 /
  灵魂 / 铸造 / 星费 / 覆甲 / 重放

数据：newbot/assets/sts_cards/data.json（910 张卡：杀戮尖塔1 + 杀戮尖塔2 合并后共 910 张，
两代完全一样的同名同职业卡合并为「两代都有」91 张；角色：铁甲战士/静默猎手/故障机器人/无色/诅咒
（两代共用）、观者（一代）、储君/亡灵契约师/愚者（二代）），全部 910 张都会出题（含诅咒/状态牌）。
同名卡（打击/防御、两代有差异的卡等）必须带上角色或世代再猜，如 铁甲战士打击、观者防御、
亮剑（无色·二代）/ 亮剑二代。
群里全群共用一局（大家轮流猜同一张牌），私聊则每人独立一局。
统一终止指令「结束猜测」（也可用「猜尖塔 结束」）。
"""

import difflib
import json
import os
import random
import re
import threading
import time
import unicodedata

try:
    from pypinyin import lazy_pinyin as _lazy_pinyin
except Exception:  # 没装 pypinyin 时退化为纯字形匹配
    _lazy_pinyin = None

from PIL import Image, ImageDraw, ImageFont

from core.command_router import CommandContext, CommandRouter
from core.message_sender import MessageSender, Target

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # newbot/
SC_DIR = os.path.join(_BASE_DIR, "assets", "sts_cards")
DATA_PATH = os.path.join(SC_DIR, "data.json")

MAX_GUESSES = 15
NUM_CLOSE_RATIO = 0.25  # 伤害 / 格挡相差 <= 25% 算「接近」
# 目标列里互相算「接近」的组合
_TARGET_CLOSE_PAIRS = ({"单体敌人", "全体敌人"}, {"友方单体", "全体友方"})
# 世代选择：一代/二代，两代都有的卡两边都会出
_GEN_ALIASES = {
    "一代": "s1", "1代": "s1", "一代版": "s1", "杀戮尖塔1": "s1", "尖塔1": "s1", "s1": "s1",
    "二代": "s2", "2代": "s2", "二代版": "s2", "杀戮尖塔2": "s2", "尖塔2": "s2", "s2": "s2",
}
_GEN_LABELS = {"s1": "一代（含两代都有）", "s2": "二代（含两代都有）"}
_GEN_VERSIONS = {"s1": ("一代", "两代都有"), "s2": ("二代", "两代都有")}

# 指令名
PRIMARY_NAMES = ["猜尖塔", "猜尖塔卡牌", "猜杀戮尖塔", "尖塔猜卡"]

HELP_TEXT = (
    "🗡️ 杀戮尖塔猜卡牌\n"
    "发送「猜尖塔」开始一局，然后直接发卡牌名字猜测\n"
    "（也可以「猜尖塔 痛击」这样带名字猜）\n"
    "每次猜测会返回一张反馈表：\n"
    "  绿=完全一致　黄=有交集/接近　红=不对　灰=该牌没有这项数据\n"
    "  色盲友好：格子右上角 ○=绿 △=黄 ×=红\n"
    "列：版本 / 角色 / 稀有度 / 类型 / 费用 / 目标 / 伤害 / 格挡 / 特性\n"
    "  版本：一代 / 二代 / 两代都有（两代完全一样的卡已合并成一张）；「两代都有」和一代/二代比对算黄\n"
    "        两代同名但有差异的卡会分成两张，如 亮剑（铁甲战士·一代）/ 亮剑（铁甲战士·二代）\n"
    "  稀有度：基础<普通<罕见<稀有<先古，相邻算黄；特殊/诅咒只能全对才绿\n"
    "  费用：数字相邻（差1）算黄；X / 不可打出 要完全相同；星费显示为「能量+星★」（如 1+2★）\n"
    "  目标：单体敌人和全体敌人互相算黄（友方单体/全体友方同理）\n"
    "  伤害/格挡：相差 25% 以内算黄；带 ↑ 答案数值更高，↓ 答案数值更低\n"
    "  特性：消耗/虚无/固有/保留/抽牌/能量/易伤/虚弱/脆弱/中毒/力量/敏捷/治疗/弃牌/充能球/集中/姿态/小刀\n"
    "        射击/瞄准/拉伸/悲伤/喜悦/旋律/扎穿/松脱/塔罗牌/荆棘/活力\n"
    "        奇巧/永恒/召唤/奥斯提/灾厄/灵魂/铸造/星费/覆甲/重放\n"
    "例：猜「铁甲战士痛击」→ 角色「铁甲战士」绿，类型「攻击」绿，费用 2。\n"
    "世代选择（可与换一题/开始组合）：\n"
    "  猜尖塔 一代 —— 只出杀戮尖塔1代的卡（含两代都有，候选 359 张）\n"
    "  猜尖塔 二代 —— 只出杀戮尖塔2代的卡（含两代都有，候选 642 张）\n"
    "  猜尖塔 —— 不加世代则两代全出（910 张）\n"
    "  ｜ 也可以：猜尖塔 换一题 一代 / 猜尖塔 换一题 二代 / 猜尖塔 开始 一代\n"
    "子指令：\n"
    "  猜尖塔 教学 —— 查看玩法教学\n"
    "  猜尖塔 提示 —— 逐步给提示\n"
    "  猜尖塔 结束 —— 放弃并公布答案（也可以直接用统一指令「结束猜测」）\n"
    "  猜尖塔 换一题 —— 按当前世代重新开一局（可接：猜尖塔 换一题 一代）\n"
    "  猜尖塔 开始 二代 —— 重新开一局并指定世代\n"
    "每局最多猜 15 次；群里全群共用一局（大家轮流猜），私聊每人独立一局\n"
    "题库 910 张（两代合并后）：一代 268 / 二代 551 / 两代都有 91，全部都会出题（含诅咒/状态牌）\n"
    "角色：铁甲战士/静默猎手/故障机器人/无色/诅咒（两代共用）、观者（一代）、储君/亡灵契约师/愚者（二代）\n"
    "同名卡要带上角色或世代再猜，如：铁甲战士打击、观者防御、亮剑二代\n"
    "支持中文名、英文名；记不全、错别字也能模糊匹配\n"
    "不知道有哪些猜谜游戏？发送「猜xx提示」查看所有猜谜玩法与操作"
)

# ==================== 数据加载与查名 ====================

_PUNCT_RE = re.compile(r"[\s'’\-·.。:：()（）\[\]【】,，!！?？]")
_MEASURE_DRAW = ImageDraw.Draw(Image.new("RGB", (1, 1)))
_CACHE = {}
_CACHE_LOCK = threading.Lock()


def norm(text: str) -> str:
    """归一化名字：全角转半角、小写、去掉空格与标点"""
    s = unicodedata.normalize("NFKC", text or "").lower()
    s = _PUNCT_RE.sub("", s)
    return s


def _load_cards():
    with _CACHE_LOCK:
        hit = _CACHE.get("cards")
        if hit:
            return hit
    with open(DATA_PATH, encoding="utf-8") as f:
        cards = json.load(f)["cards"]
    with _CACHE_LOCK:
        _CACHE["cards"] = cards
        _CACHE["index"] = _build_index(cards)
    return cards


def _build_index(cards):
    """返回 (canonical_index, alias_index, base_map)；前两项的值为列表（同名卡可能多张）"""
    canonical = {}
    alias = {}
    base_map = {}
    for c in cards:
        keys = {norm(c["name"]), norm(c.get("name_en", "")), norm(c["id"])}
        for k in keys:
            if k:
                lst = canonical.setdefault(k, [])
                if c not in lst:
                    lst.append(c)
        for a in c.get("aliases", []):
            k = norm(a)
            if k:
                lst = alias.setdefault(k, [])
                if c not in lst:
                    lst.append(c)
        base = c.get("base_name") or c["name"]
        if base != c["name"]:
            base_map.setdefault(norm(base), []).append(c)
    return canonical, alias, base_map


def _get_index():
    with _CACHE_LOCK:
        hit = _CACHE.get("index")
    if hit:
        return hit
    _load_cards()
    with _CACHE_LOCK:
        return _CACHE["index"]


def _is_subsequence(short: str, long: str) -> bool:
    """short 的每个字符按顺序出现在 long 中（允许漏字）"""
    it = iter(long)
    return all(ch in it for ch in short)


_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_PY_CACHE = {}


def _to_pinyin(s: str) -> str:
    """转无声调拼音（带缓存）；没装 pypinyin 时返回空串"""
    if _lazy_pinyin is None:
        return ""
    with _CACHE_LOCK:
        hit = _PY_CACHE.get(s)
    if hit is not None:
        return hit
    py = "".join(_lazy_pinyin(s))
    with _CACHE_LOCK:
        _PY_CACHE[s] = py
    return py


def _pinyin_ratio(q: str, nn: str) -> float:
    """输入与卡名的拼音相似度（错别字/同音字容错，如 腐花→腐化、剑饼打击→剑柄打击）"""
    if not _CJK_RE.search(q) or not _CJK_RE.search(nn):
        return 0.0
    pq, pn = _to_pinyin(q), _to_pinyin(nn)
    if not pq or not pn:
        return 0.0
    return difflib.SequenceMatcher(None, pq, pn).ratio()


def _fuzzy_score(q: str, raw_name: str) -> float:
    """对单个名字做模糊匹配打分（0 表示不匹配，越高越像）"""
    nn = norm(raw_name)
    if not q or not nn:
        return 0.0
    # 1) 漏字：输入是名字的有序子序列，如「旋斩」→「旋风斩」
    if 2 <= len(q) < len(nn) and len(q) / len(nn) >= 0.6 and _is_subsequence(q, nn):
        return 0.82 + 0.10 * (len(q) / len(nn))
    # 2) 错别字 / 同音字：取字形相似度和拼音相似度的较大值
    if len(q) >= 2 and abs(len(q) - len(nn)) <= max(1, len(nn) // 2):
        ratio = difflib.SequenceMatcher(None, q, nn).ratio()
        pr = _pinyin_ratio(q, nn)
        best = max(ratio, pr)
        if len(q) == len(nn) == 2:
            if pr >= 0.99 and ratio >= 0.5:
                return 0.95  # 同音字两字名（腐花→腐化）直接算命中
            if ratio >= 0.5:
                return ratio * 0.6  # 只差一个字：仅作为候选提示
        elif len(q) == len(nn):
            # 三字以上的卡名错一个字就基本能命中
            if best >= 0.6 and (ratio >= 0.5 or pr >= 0.9):
                return min(0.99, 0.72 + 0.27 * best)
        elif ratio >= 0.75 or (pr >= 0.9 and ratio >= 0.45):
            return min(0.99, 0.72 + 0.27 * best)
    return 0.0


def _strict_typo_score(q: str, nn: str) -> float:
    """群聊直接发名字时用的保守容错：只认同长度错字/同音字、三字以上漏字，避免日常词误触发"""
    if not q or not nn:
        return 0.0
    if len(q) == len(nn) >= 2:
        ratio = difflib.SequenceMatcher(None, q, nn).ratio()
        pr = _pinyin_ratio(q, nn)
        if pr >= 0.99 and ratio >= 0.5:
            return 0.95
        if len(q) >= 3 and ratio >= 0.6:
            return min(0.99, 0.72 + 0.27 * max(ratio, pr))
        return 0.0
    if 3 <= len(q) < len(nn) and len(q) / len(nn) >= 0.6 and _is_subsequence(q, nn):
        return 0.82 + 0.10 * (len(q) / len(nn))
    return 0.0


def _fuzzy_candidates(cards, q: str):
    out = []
    for c in cards:
        # 只用卡名本身（不含「（角色）」后缀）/英文名做模糊匹配，避免角色后缀或前缀别名干扰
        names = [c.get("base_name") or c["name"], c.get("name_en", "")]
        best = 0.0
        for n in names:
            s = _fuzzy_score(q, n)
            if s > best:
                best = s
        if best > 0:
            out.append((best, c))
    return out


def lookup_card(query: str, strict: bool = False):
    """解析玩家输入 → (card, candidates)。

    - 唯一命中：返回 (card, [])
    - 匹配多个：返回 (None, candidates)
    - 找不到：返回 (None, [])
    strict=True 时匹配官方名/英文名/id/别名/同名基础牌，外加高置信度的错别字/同音字/漏字；
    不做子串匹配（用于群聊里直接发名字，避免「你好」这类日常词被当成卡牌猜测）。
    """
    cards = _load_cards()
    canonical, alias, base_map = _get_index()
    raw = (query or "").strip()
    variants = [raw]
    parts = raw.split()
    if len(parts) == 2:
        variants.append(parts[1] + parts[0])  # 支持「打击 铁甲战士」这种角色写后面的格式
    qs = []
    for v in variants:
        qv = norm(v)
        if qv and qv not in qs:
            qs.append(qv)
    q = qs[0] if qs else ""
    if not q:
        return None, []
    # 1) 官方名 / 英文名 / id 精确；2) 别名精确（如 铁甲打击）；3) 同名卡（打击/防御等）→ 返回候选要求带上角色
    for qv in qs:
        for idx in (canonical, alias, base_map):
            hit = idx.get(qv)
            if hit:
                if len(hit) == 1:
                    return hit[0], []
                return None, list(hit)
    if strict:
        # 群聊直接发卡名：只接受高置信度的错别字/同音字/漏字，避免闲聊被误当成猜卡
        scored = []
        for c in cards:
            best = 0.0
            for n in (c.get("base_name") or c["name"], c.get("name_en", "")):
                nn = norm(n)
                if not nn:
                    continue
                s = _strict_typo_score(q, nn)
                if s > best:
                    best = s
            if best > 0:
                scored.append((best, c))
        if not scored:
            return None, []
        scored.sort(key=lambda x: -x[0])
        best_score, best_card = scored[0]
        second = scored[1][0] if len(scored) > 1 else 0.0
        if best_score >= 0.88 and best_score - second >= 0.08:
            return best_card, []
        if best_score >= 0.88:
            cands = []
            for sc, c in scored:
                if sc < best_score - 0.08:
                    break
                if c not in cands:
                    cands.append(c)
            if len(cands) > 1:
                return None, cands[:8]
        return None, []
    # 4) 子串：玩家输入是名字/别名的一部分
    matched = []
    for c in cards:
        names = [c["name"], c.get("base_name", ""), c.get("name_en", "")] + c.get("aliases", [])
        for n in names:
            nn = norm(n)
            if not nn:
                continue
            if q in nn:
                if c not in matched:
                    matched.append(c)
                break
    if len(matched) == 1:
        return matched[0], []
    if len(matched) > 1:
        return None, matched[:8]
    # 5) 模糊匹配：漏字、错别字
    scored = _fuzzy_candidates(cards, q)
    if not scored:
        return None, []
    scored.sort(key=lambda x: -x[0])
    best_score, best_card = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0.0
    if best_score >= 0.75 and best_score - second >= 0.05:
        return best_card, []
    cands = []
    for sc, c in scored:
        if sc < max(0.3, best_score - 0.15):
            break
        if c not in cands:
            cands.append(c)
    return None, cands[:8]


# ==================== 反馈计算 ====================

def _set_color(guess_vals, answer_vals) -> str:
    g, a = set(guess_vals), set(answer_vals)
    if g == a:
        return "green"
    if g & a:
        return "yellow"
    return "red"


def _num_close(g: float, a: float) -> bool:
    if g == a:
        return True
    return abs(a - g) <= max(2, NUM_CLOSE_RATIO * max(g, a))


def compute_feedback(guess: dict, answer: dict) -> dict:
    """按列计算颜色与展示文本。

    返回每列：{"color": green/yellow/red/gray, "text": str, "arrow": "↑"/"↓"/""}
    """
    fb = {}

    # 版本：一代 / 二代 / 两代都有（按集合语义：「两代都有」={一代,二代}，与任意一代有交集算黄）
    def _ver_set(v):
        return {"一代", "二代"} if v == "两代都有" else {v}
    gv, av = _ver_set(guess.get("version", "一代")), _ver_set(answer.get("version", "一代"))
    if gv == av:
        vc = "green"
    elif gv & av:
        vc = "yellow"
    else:
        vc = "red"
    fb["version"] = {"color": vc, "text": guess.get("version", "一代"), "arrow": ""}

    # 角色（职业 / 无色 / 诅咒）
    fb["color"] = {
        "color": "green" if guess["color"] == answer["color"] else "red",
        "text": guess["color"],
        "arrow": "",
    }

    # 稀有度：基础<普通<罕见<稀有 有顺序，其余（特殊/诅咒）只能精确匹配
    gn, an = guess.get("rarity_num"), answer.get("rarity_num")
    if gn is not None and an is not None:
        if gn == an:
            rc = "green"
        elif abs(an - gn) <= 1:
            rc = "yellow"
        else:
            rc = "red"
        arrow = "↑" if an > gn else ("↓" if an < gn else "")
    else:
        rc = "green" if guess["rarity"] == answer["rarity"] else "red"
        arrow = ""
    fb["rarity"] = {"color": rc, "text": guess["rarity"], "arrow": arrow}

    # 类型
    fb["type"] = {
        "color": "green" if guess["type"] == answer["type"] else "red",
        "text": guess["type"],
        "arrow": "",
    }

    # 费用：数字差 1 算黄；X / 不可打出 只能精确匹配
    gc, ac = guess.get("cost_num"), answer.get("cost_num")
    if gc is not None and ac is not None:
        if gc == ac:
            cc = "green"
        elif abs(ac - gc) <= 1:
            cc = "yellow"
        else:
            cc = "red"
        arrow = "↑" if ac > gc else ("↓" if ac < gc else "")
    else:
        cc = "green" if guess["cost_text"] == answer["cost_text"] else "red"
        arrow = ""
    fb["cost"] = {"color": cc, "text": guess["cost_text"], "arrow": arrow}

    # 目标：单体敌人 <-> 全体敌人 互相算黄（友方单体 <-> 全体友方 同理）
    if guess["target"] == answer["target"]:
        tc = "green"
    elif {guess["target"], answer["target"]} in _TARGET_CLOSE_PAIRS:
        tc = "yellow"
    else:
        tc = "red"
    fb["target"] = {"color": tc, "text": guess["target"], "arrow": ""}

    # 伤害 / 格挡
    for key in ("damage", "block"):
        gv, av = guess.get(key), answer.get(key)
        if gv is None or av is None:
            fb[key] = {
                "color": "gray",
                "text": "不详" if gv is None else str(gv),
                "arrow": "",
                "cross": True,
            }
        else:
            if gv == av:
                nc = "green"
            elif _num_close(gv, av):
                nc = "yellow"
            else:
                nc = "red"
            fb[key] = {
                "color": nc,
                "text": str(gv),
                "arrow": "↑" if av > gv else ("↓" if av < gv else ""),
            }

    # 特性 / 机制标签（集合比较）
    gt, at = guess.get("traits") or [], answer.get("traits") or []
    fb["traits"] = {
        "color": _set_color(gt, at),
        "text": "/".join(gt) if gt else "无",
        "arrow": "",
    }
    return fb


# ==================== 图片渲染 ====================

HEADERS = ["猜测", "版本", "角色", "稀有度", "类型", "费用", "目标", "伤害", "格挡", "特性"]
COL_WIDTHS = [160, 86, 112, 76, 64, 82, 88, 70, 70, 196]
COL_KEYS = [None, "version", "color", "rarity", "type", "cost", "target", "damage", "block", "traits"]

COLORS = {
    "green": ((178, 224, 184), (38, 52, 40)),
    "yellow": ((251, 226, 178), (66, 50, 22)),
    "red": ((247, 196, 192), (74, 34, 34)),
    "gray": ((232, 234, 238), (112, 117, 126)),
}
NAME_BG = (242, 243, 246)
NAME_FG = (34, 38, 46)
HEADER_BG = (52, 58, 70)
HEADER_FG = (255, 255, 255)
BOARD_BG = (248, 249, 251)
GAP = 6
PAD = 16
HEADER_H = 46
ROW_H = 66


def _font(size: int, bold: bool = False):
    candidates = []
    if bold:
        candidates += [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc"]
    candidates += [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf",
                   r"C:\Windows\Fonts\simsun.ttc"]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _text_size(text: str, font):
    box = _MEASURE_DRAW.textbbox((0, 0), str(text), font=font)
    return box[2] - box[0], box[3] - box[1]


def _wrap(text: str, font, max_width: int):
    """按 / 和字符宽度折行，返回行列表"""
    text = str(text)
    if not text:
        return [""]
    if _text_size(text, font)[0] <= max_width:
        return [text]
    tokens = re.split(r"(/)", text)
    lines, cur = [], ""
    for tok in tokens:
        if tok == "/" and not cur:
            continue
        trial = cur + tok
        if _text_size(trial, font)[0] <= max_width or not cur:
            if _text_size(trial, font)[0] <= max_width:
                cur = trial
                continue
            # 单个 token 本身超宽，逐字符断
            for ch in trial:
                if _text_size(cur + ch, font)[0] > max_width and cur:
                    lines.append(cur.rstrip("/"))
                    cur = ch
                else:
                    cur += ch
            continue
        lines.append(cur.rstrip("/"))
        cur = tok.lstrip("/")
    if cur:
        lines.append(cur.rstrip("/"))
    return lines or [text]


def _draw_lines(draw, box, lines, fonts, fills):
    """在 box 内垂直居中绘制多行文本"""
    x0, y0, x1, y1 = box
    metrics = []
    for line, font in zip(lines, fonts):
        box_t = draw.textbbox((0, 0), line, font=font)
        metrics.append((line, font, box_t[2] - box_t[0], box_t[3] - box_t[1], box_t[0], box_t[1]))
    total_h = sum(m[3] for m in metrics) + 4 * (len(metrics) - 1)
    cy = y0 + (y1 - y0 - total_h) / 2
    for line, font, tw, th, bx, by in metrics:
        x = x0 + (x1 - x0 - tw) / 2 - bx
        y = cy - by
        draw.text((x, y), line, font=font, fill=fills)
        cy += th + 4


def _draw_marker(draw, box, bg, fg, color):
    """色盲友好的右上角标记：绿=○ 黄=△ 红=×（灰/未知不画）"""
    if color not in ("green", "yellow", "red"):
        return
    x0, y0, x1, y1 = box
    cx, cy = x1 - 12, y0 + 12
    r = 4.5
    # 先铺一块和格子同色的小底，避免压到文字
    draw.rounded_rectangle((cx - 7, cy - 7, cx + 7, cy + 7), radius=4, fill=bg)
    if color == "green":
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=fg, width=2)
    elif color == "yellow":
        pts = [(cx, cy - r - 1), (cx - r - 1, cy + r - 1), (cx + r + 1, cy + r - 1)]
        draw.line(pts + [pts[0]], fill=fg, width=2, joint="curve")
    else:
        draw.line((cx - r, cy - r, cx + r, cy + r), fill=fg, width=2)
        draw.line((cx - r, cy + r, cx + r, cy - r), fill=fg, width=2)


def render_board(records, path: str) -> str:
    """把本局所有猜测记录画成图片。records: [{"guess": card, "feedback": {...}}]"""
    width = PAD * 2 + sum(COL_WIDTHS) + GAP * (len(COL_WIDTHS) - 1)
    height = PAD * 2 + HEADER_H + GAP + len(records) * (ROW_H + GAP) - GAP
    image = Image.new("RGB", (width, height), BOARD_BG)
    draw = ImageDraw.Draw(image)
    header_font = _font(15, bold=True)
    body_font = _font(14)
    name_font = _font(15, bold=True)
    small_font = _font(12)

    # 表头
    x = PAD
    for header, col_w in zip(HEADERS, COL_WIDTHS):
        draw.rounded_rectangle((x, PAD, x + col_w, PAD + HEADER_H), radius=10, fill=HEADER_BG)
        _draw_lines(draw, (x, PAD, x + col_w, PAD + HEADER_H), [header], [header_font], HEADER_FG)
        x += col_w + GAP

    # 数据行
    y = PAD + HEADER_H + GAP
    for rec in records:
        guess = rec["guess"]
        fb = rec["feedback"]
        x = PAD
        # 猜测名称列：纯浅灰，不着色
        draw.rounded_rectangle((x, y, x + COL_WIDTHS[0], y + ROW_H), radius=10, fill=NAME_BG)
        name_lines = _wrap(guess["name"], name_font, COL_WIDTHS[0] - 14)
        _draw_lines(draw, (x, y, x + COL_WIDTHS[0], y + ROW_H), name_lines[:2],
                    [name_font] * min(len(name_lines), 2), NAME_FG)
        x += COL_WIDTHS[0] + GAP
        for idx in range(1, len(HEADERS)):
            key = COL_KEYS[idx]
            col_w = COL_WIDTHS[idx]
            cell = fb[key]
            bg, fg = COLORS[cell["color"]]
            cell_box = (x, y, x + col_w, y + ROW_H)
            draw.rounded_rectangle(cell_box, radius=10, fill=bg)
            text = cell["text"]
            arrow = cell.get("arrow") or ""
            if cell.get("cross"):
                text = f"{text} ×"
            elif arrow:
                text = f"{text} {arrow}"
            # 彩色格右上角要画色盲标记，文字区域右侧留出一点空间，避免压字
            has_marker = cell["color"] in ("green", "yellow", "red") or bool(cell.get("cross"))
            text_right = x + col_w - 14 if has_marker else x + col_w
            text_box = (x, y, text_right, y + ROW_H)
            max_w = text_right - x - 12
            lines = _wrap(text, body_font, max_w)
            if len(lines) > 2:
                # 超过两行时自动缩小字号
                lines = _wrap(text, small_font, max_w - 2)[:3]
                _draw_lines(draw, text_box, lines, [small_font] * len(lines), fg)
            else:
                _draw_lines(draw, text_box, lines, [body_font] * len(lines), fg)
            if cell.get("cross"):
                _draw_marker(draw, cell_box, bg, (178, 54, 54), "red")
            else:
                _draw_marker(draw, cell_box, bg, fg, cell["color"])
            x += col_w + GAP
        y += ROW_H + GAP

    os.makedirs(os.path.dirname(path), exist_ok=True)
    image.save(path)
    return path


# ==================== 提示生成 ====================

def _hint_text(ans: dict, level: int) -> str:
    name = ans.get("base_name") or ans["name"]
    if level == 0:
        return (
            f"💡 提示 1/4：属于【{ans['color']}】角色，是一张【{ans['type']}】牌"
            f"（中文名共 {len(name)} 个字）。"
        )
    if level == 1:
        return f"💡 提示 2/4：稀有度是【{ans['rarity']}】，费用为【{ans['cost_text']}】。"
    if level == 2:
        parts = []
        if ans.get("damage") is not None:
            parts.append(f"基础伤害 {ans['damage']}")
        if ans.get("block") is not None:
            parts.append(f"基础格挡 {ans['block']}")
        val_hint = "，".join(parts) if parts else "没有基础伤害和格挡"
        return f"💡 提示 3/4：目标是【{ans['target']}】，{val_hint}。"
    traits = ans.get("traits") or []
    trait_hint = f"带有特性【{'、'.join(traits)}】（共 {len(traits)} 个）" if traits else "没有额外特性"
    en = ans.get("name_en") or ""
    first_letter = en[:1].upper() if en else ""
    return (
        f"💡 提示 4/4：{trait_hint}，中文名首字是【{name[:1]}】"
        f"，英文名首字母是【{first_letter}】。"
    )


# ==================== 插件主体 ====================

class StsCardGuessPlugin:
    """杀戮尖塔猜卡牌：群聊里全群共用一局，私聊里每人独立一局"""

    _SUB_ALIASES = {
        "帮助": "help", "help": "help", "玩法": "help",
        "教学": "help", "教程": "help", "tutorial": "help", "怎么玩": "help",
        "提示": "hint", "hint": "hint",
        "结束": "giveup", "放弃": "giveup", "公布答案": "giveup", "giveup": "giveup",
        "换一题": "restart", "换题": "restart", "重开": "restart", "restart": "restart",
        "开始": "start", "开局": "start", "start": "start", "再来": "start", "再来一局": "start",
    }

    def __init__(self, sender: MessageSender):
        self._sender = sender
        self._sessions = {}  # ("g", 群号) 或 ("p", QQ号) -> session
        self._lock = threading.Lock()
        _load_cards()

    # ==================== 注册与入口 ====================

    def register(self, router: CommandRouter) -> None:
        router.register(
            PRIMARY_NAMES,
            self.cmd_entry,
            description="杀戮尖塔猜卡牌（子指令：教学/提示/结束/换一题）",
        )

    @staticmethod
    def _session_key(ctx: CommandContext):
        # 群聊：全群共用一局；私聊：每人独立一局
        if ctx.is_group:
            return ("g", ctx.group_id)
        return ("p", ctx.user_id)

    def _is_command_name(self, text: str) -> bool:
        head = text.strip().split(" ", 1)[0].lower()
        return head in {n.lower() for n in PRIMARY_NAMES}

    def cmd_entry(self, ctx: CommandContext) -> None:
        args = ctx.get_args().strip()
        parts = args.split(None, 1)
        sub = parts[0].lower() if parts else ""
        rest = parts[1].strip() if len(parts) > 1 else ""
        action = self._SUB_ALIASES.get(sub)

        if not args:
            self.cmd_start(ctx)
            return
        if action == "help":
            self._sender.reply(ctx, HELP_TEXT)
            return
        if action == "start":
            if rest:
                gen = _GEN_ALIASES.get(rest.lower())
                if gen is None:
                    self._sender.reply(ctx, f"看不懂「{rest}」，可选世代：一代 / 二代，如：猜尖塔 开始 一代")
                    return
                self._start_round(ctx, generation=gen)
                return
            self.cmd_start(ctx)
            return
        if action == "hint":
            self.cmd_hint(ctx)
            return
        if action == "giveup":
            self.cmd_giveup(ctx)
            return
        if action == "restart":
            gen = None
            if rest:
                gen = _GEN_ALIASES.get(rest.lower())
                if gen is None:
                    self._sender.reply(ctx, f"看不懂「{rest}」，可选世代：一代 / 二代，如：猜尖塔 换一题 一代")
                    return
            if gen is None:
                key = self._session_key(ctx)
                with self._lock:
                    existing = self._sessions.get(key)
                if existing:
                    gen = existing.get("generation")
            self._start_round(ctx, announce_prefix="🔄 已换一题！", generation=gen)
            return

        # 世代限定开局：猜尖塔 一代 / 猜尖塔 二代
        gen = _GEN_ALIASES.get(args.lower())
        if gen is not None:
            self._start_round(ctx, generation=gen)
            return

        # 其余都当作猜测：支持「猜尖塔 猜 痛击」写法
        name = args
        if name.startswith("猜"):
            name = name[1:].strip()
        self._do_guess(ctx, name)

    # ==================== 消息钩子：直接输入卡牌名 ====================

    def handle_message(self, ctx: CommandContext) -> bool:
        """主循环在指令路由前调用：有进行中的对局时，直接把卡牌名消息当作猜测。
        返回 True 表示消息已消费。"""
        text = ctx.command_text.strip()
        if not text or "[CQ:" in text:
            return False
        if self._is_command_name(text):
            return False  # 指令本身交给 router
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.get(key)
        if not session:
            return False
        card, candidates = lookup_card(text, strict=True)
        if card is None:
            # 同名基础牌（打击/防御）：提示玩家写清楚职业
            if candidates:
                self._reply_candidates(ctx, text, candidates)
                return True
            return False  # 不是卡牌名，放行走正常聊天
        self._apply_guess(ctx, card)
        return True

    # ==================== 子指令实现 ====================

    def _reply_candidates(self, ctx: CommandContext, query: str, candidates) -> None:
        cands = candidates[:12]
        names = "\n".join(f"  · {c['name']}" for c in cands)
        base_set = {c.get("base_name") or c["name"] for c in cands}
        if len(base_set) == 1 and len(cands) > 1:
            # 同名卡（打击/防御等）：要求玩家标注角色/版本
            examples = []
            for c in cands:
                al = c.get("aliases") or []
                examples.append(al[0] if al else c["name"])
            ex = " / ".join(examples[:3])
            self._sender.reply(
                ctx,
                f"「{query}」有多张同名卡牌，请带上角色（或加上一代/二代）再猜，例如：{ex}\n{names}",
            )
        else:
            self._sender.reply(
                ctx, f"没有完全匹配「{query}」，你是不是想猜：\n{names}\n请写得更具体"
            )

    def cmd_start(self, ctx: CommandContext) -> None:
        key = self._session_key(ctx)
        with self._lock:
            existing = self._sessions.get(key)
            records = list(existing["guesses"]) if existing else None
        if existing:
            who = "本群" if ctx.is_group else "你"
            gen_note = f"，限定：{_GEN_LABELS.get(existing.get('generation'), '两代全出')}"
            self._sender.reply(
                ctx,
                f"{who}还有一局进行中（已猜 {len(existing['guesses'])} 次{gen_note}）。\n"
                "直接发卡牌名字继续猜；发送「猜尖塔 提示」看提示，"
                "「猜尖塔 结束」或「结束猜测」放弃，「猜尖塔 换一题」重开；"
                "可发「猜尖塔 一代 / 二代」切换世代重开。",
            )
            if records:
                self._send_board(ctx, key, records)
            return
        self._start_round(ctx)

    def _start_round(self, ctx: CommandContext, announce_prefix: str = "🎯 新的一局开始！",
                     generation=None):
        cards = _load_cards()
        pool = [c for c in cards if c.get("answer")]
        if generation in _GEN_VERSIONS:
            versions = _GEN_VERSIONS[generation]
            pool = [c for c in pool if c.get("version") in versions] or pool
        key = self._session_key(ctx)
        with self._lock:
            last_id = (self._sessions.get(key) or {}).get("answer", {}).get("id")
        candidates = [c for c in pool if c["id"] != last_id] or pool
        answer = random.choice(candidates)
        with self._lock:
            self._sessions[key] = {
                "answer": answer,
                "guesses": [],
                "hint_level": 0,
                "generation": generation if generation in _GEN_LABELS else None,
                "starter_id": ctx.user_id,
                "starter_name": ctx.sender_nickname or "",
                "started": time.time(),
            }
        who = "本群成员都可以一起猜" if ctx.is_group else "请猜一张《杀戮尖塔》卡牌"
        gen_label = _GEN_LABELS.get(generation, "两代全出")
        self._sender.reply(
            ctx,
            f"{announce_prefix}{who}。\n"
            f"难度/世代：{gen_label}（候选 {len(pool)} 张）\n"
            "直接发送卡牌名字即可（中文名/英文名都行）；\n"
            "例：痛击、旋风斩、腐化、Bash、Corruption …\n"
            "发送「猜尖塔 提示」获取提示，「猜尖塔 教学」查看玩法；「结束猜测」可随时终止本局。",
        )

    def cmd_hint(self, ctx: CommandContext) -> None:
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.get(key)
            if not session:
                msg = ("本群还没有开始对局" if ctx.is_group else "你还没有开始对局") + \
                      "，发送「猜尖塔」开始一局。"
                ans, level = None, 0
            else:
                ans = session["answer"]
                level = session["hint_level"]
                session["hint_level"] = level + 1
                msg = None
        if msg:
            self._sender.reply(ctx, msg)
            return
        if level >= 4:
            self._sender.reply(ctx, "没有更多提示了，发送「猜尖塔 结束」可以直接看答案。")
            return
        self._sender.reply(ctx, _hint_text(ans, level))

    def end_session(self, ctx: CommandContext) -> bool:
        """结束当前会话里进行中的对局并公布答案；返回是否有对局被结束（统一终止指令用）"""
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.pop(key, None)
        if not session:
            return False
        ans = session["answer"]
        extra = f"共猜了 {len(session['guesses'])} 次。" if session["guesses"] else ""
        self._sender.reply(
            ctx,
            f"🏳️ 已结束本局，答案是【{ans['name']}】（{ans.get('name_en', '')}，"
            f"{ans['color']} / {ans['rarity']} / {ans['type']} / 费用 {ans['cost_text']}）。{extra}\n"
            "发送「猜尖塔」再来一局。",
        )
        return True

    def cmd_giveup(self, ctx: CommandContext) -> None:
        if not self.end_session(ctx):
            self._sender.reply(ctx, "本群现在没有进行中的对局。" if ctx.is_group else "你现在没有进行中的对局。")

    # ==================== 猜测处理 ====================

    def _do_guess(self, ctx: CommandContext, query: str) -> None:
        query = (query or "").strip()
        if not query:
            self._sender.reply(ctx, "请在指令后面加上卡牌名字，例如「猜尖塔 痛击」。")
            return
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.get(key)
        if not session:
            self._sender.reply(
                ctx,
                "本群还没有开始对局，发送「猜尖塔」开始一局。" if ctx.is_group
                else "你还没有开始对局，发送「猜尖塔」开始一局。",
            )
            return
        card, candidates = lookup_card(query)
        if card is None:
            if candidates:
                self._reply_candidates(ctx, query, candidates)
            else:
                self._sender.reply(
                    ctx,
                    f"没有找到叫「{query}」的卡牌……\n"
                    "可以试试官方中文名或英文名（如 痛击 / Bash / 腐化 / Corruption）。",
                )
            return
        self._apply_guess(ctx, card)

    def _apply_guess(self, ctx: CommandContext, guess: dict) -> None:
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.get(key)
            if not session:
                return
            answer = session["answer"]
            if any(r["guess"]["id"] == guess["id"] for r in session["guesses"]):
                who = "本群" if ctx.is_group else "你这一局"
                dup_msg = f"{who}已经猜过【{guess['name']}】了，换一张试试。"
                session_snapshot = None
            else:
                feedback = compute_feedback(guess, answer)
                session["guesses"].append({
                    "guess": guess,
                    "feedback": feedback,
                    "user_id": ctx.user_id,
                    "user_name": ctx.sender_nickname or "",
                })
                won = guess["id"] == answer["id"]
                out_of_tries = len(session["guesses"]) >= MAX_GUESSES
                records = list(session["guesses"])
                session_snapshot = (records, won, out_of_tries, len(records))
                dup_msg = None
                if won or out_of_tries:
                    self._sessions.pop(key, None)

        if dup_msg:
            self._sender.reply(ctx, dup_msg)
            return

        records, won, out_of_tries, count = session_snapshot
        self._send_board(ctx, key, records)

        ans = answer
        guesser = ctx.sender_nickname or "群友"
        ans_desc = f"{ans['name']}（{ans.get('name_en', '')}，{ans['color']} / {ans['rarity']} / {ans['type']} / 费用 {ans['cost_text']}）"
        if won:
            prefix = f"🎉 {guesser} 猜中了！" if ctx.is_group else "🎉 猜中了！"
            self._sender.reply(
                ctx,
                f"{prefix}答案就是【{ans_desc}】！\n"
                f"共用了 {count} 次猜测。发送「猜尖塔」再来一局。",
            )
        elif out_of_tries:
            self._sender.reply(
                ctx,
                f"❌ 已经猜了 {MAX_GUESSES} 次还没猜中，答案是【{ans_desc}】。\n"
                "发送「猜尖塔」再来一局。",
            )

    def _send_board(self, ctx: CommandContext, key, records) -> bool:
        target = Target.from_data(ctx.raw_data)
        path = os.path.join(SC_DIR, f"guess_{key[0]}_{key[1]}.png")
        try:
            render_board(records, path)
            self._sender.send_image(target, path)
            return True
        except Exception as exc:
            print(f"[StsCardGuess] render failed: {exc}")
            self._sender.reply(ctx, "反馈图生成失败，请稍后再试。")
            return False
