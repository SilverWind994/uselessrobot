"""猜游戏作品（类 GameDle 猜属性玩法）。

玩法：发送「猜游戏」开始一局，然后直接发游戏名字猜测（或「猜游戏 游戏名」）。
每次猜测返回一张图片反馈表：

    猜测 | 平台 | 类型 | 题材 | 年份 | 销量(百万) | Steam好评率 | MC评分 | 开发商 | 发行商

- 绿色：完全一致；黄色：有交集 / 数值接近；红色：不对；灰色：该作无此数据
- 色盲友好：每个彩色格子右上角有形状标记（○=绿 △=黄 ×=红）
- 年份 / 销量 / 好评率 / MC评分 列附带 ↑（答案更大/更晚）/ ↓（答案更小/更早）
- 同一作品的各平台版本、重制版合并为一条；平台归并为 PC / PlayStation / Xbox / 任天堂 / 手机·掌机 / 其他主机
- 题材/主题：科幻/奇幻/历史/战争/末日/恐怖/赛博朋克/蒸汽朋克/机甲/犯罪悬疑/超级英雄/恋爱/生存
- MC评分 = Metacritic 媒体均分；开发商 / 发行商最多显示 2 家

数据：newbot/assets/game_guess/data.json（约 6100 条，其中约 2800 款知名度较高的作品会出题，含 Steam 热门独立游戏，缺数据的列显示灰色/未知）。
群里全群共用一局（大家轮流猜同一款游戏），私聊则每人独立一局。
"""

import difflib
import json
import os
import random
import re
import threading
import time
import unicodedata

from PIL import Image, ImageDraw, ImageFont

from core.command_router import CommandContext, CommandRouter
from core.message_sender import MessageSender, Target

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # newbot/
GG_DIR = os.path.join(_BASE_DIR, "assets", "game_guess")
DATA_PATH = os.path.join(GG_DIR, "data.json")

MAX_GUESSES = 15
YEAR_CLOSE_DIFF = 3        # 发行年份相差 <= 3 年算「接近」
SALES_CLOSE_RATIO = 0.25   # 销量相差 <= 25% 算「接近」
STEAM_CLOSE_DIFF = 5       # Steam 好评率相差 <= 5 个百分点算「接近」
MC_CLOSE_DIFF = 5          # Metacritic 评分相差 <= 5 分算「接近」

# 指令名
PRIMARY_NAMES = ["猜游戏", "猜作品", "猜游戏名", "游戏猜猜"]

HELP_TEXT = (
    "🎮 猜游戏作品\n"
    "发送「猜游戏」开始一局，然后直接发游戏名字猜测\n"
    "（也可以「猜游戏 巫师3」这样带名字猜）\n"
    "每次猜测会返回一张反馈表：\n"
    "  绿=完全一致　黄=有交集/接近　红=不对　灰=该作没有这项数据\n"
    "  色盲友好：格子右上角 ○=绿 △=黄 ×=红\n"
    "  年份/销量/好评率/MC评分列带 ↑ 表示答案更大更晚、↓ 表示答案更小更早\n"
    "列：平台 / 类型 / 题材 / 年份 / 销量（百万份）/ Steam好评率 / MC评分 / 开发商 / 发行商\n"
    "  题材：科幻/奇幻/历史/战争/末日/恐怖/赛博朋克/蒸汽朋克/机甲/犯罪悬疑/超级英雄/恋爱/生存\n"
    "  MC评分 = Metacritic 媒体均分（满分100）\n"
    "例：猜「赛博朋克2077」→ 类型「动作/角色扮演」绿，平台有 PC 但没有 Xbox 和任天堂，\n"
    "    发行年份 2020 带 ↓ 表示答案更早。\n"
    "难度四档：\n"
    "  猜游戏 简单 —— 只出 TGA / VGA / 金摇杆奖提名过的游戏（含获奖，约 1100 款）\n"
    "  猜游戏 普通 —— 简单 + 销量>300万 或 Steam评测数≥10000 的游戏（约 1500 款）\n"
    "  猜游戏 困难 —— 当前默认出题池（约 2800 款知名度较高的作品，默认）\n"
    "  猜游戏 超难 —— 全部游戏都出（约 6100 款，含 Steam 热门独立游戏）\n"
    "年份限定（可与难度组合）：\n"
    "  猜游戏 2012-2026 —— 只出该年份区间内的游戏（含两端；也支持 2012- / -2012 / 2015 单年）\n"
    "  也可组合：猜游戏 简单 2012-2026 / 猜游戏 困难 2015 / 猜游戏 2012-2026 普通\n"
    "其他子指令：\n"
    "  猜游戏 教学 —— 查看玩法教学\n"
    "  猜游戏 提示 —— 逐步给提示\n"
    "  猜游戏 结束 —— 放弃并公布答案（也可以直接用统一指令「结束猜测」）\n"
    "  猜游戏 换一题 —— 按当前难度/年份重新开一局\n"
    "  猜游戏 换一题 简单 2012-2026 —— 换一题并切换难度或年份\n"
    "  猜游戏 开始 普通 —— 重新开一局并指定难度/年份\n"
    "每局最多猜 15 次；群里全群共用一局（大家轮流猜），私聊每人独立一局\n"
    "题库约 6100 款（跨平台合并版本，含 Steam 热门独立游戏），缺数据时显示猜测值并画 ×（不隐藏、不带箭头）；未进答案池的作品也可以猜，用来缩小范围\n"
    "支持中文名、英文名、常见简称/别名；记不全、错别字、英文单词首字母缩写（如 mhw）也能模糊匹配\n"
    "输入系列名或相近名（如 塞尔达传说 / 战神）会列出候选，直接回复序号即可选择\n"
    "世代数字写法互通：巫师3/巫师三、文明5/文明V、最终幻想8/VIII、如龙7/人中之龙7\n"
    "不知道有哪些猜谜游戏？发送「猜xx提示」查看所有猜谜玩法与操作"
)

# ==================== 数据加载与查名 ====================

_PUNCT_RE = re.compile(r"[\s'’\-–—−‐‑‒―·.。:：()（）\[\]【】,，!！?？]")
_MEASURE_DRAW = ImageDraw.Draw(Image.new("RGB", (1, 1)))
_CACHE = {}
_CACHE_LOCK = threading.Lock()


def norm(text: str) -> str:
    """归一化名字：全角转半角、小写、去掉所有标点/符号/空白（少打、错打、多打标点都不影响）"""
    s = unicodedata.normalize("NFKC", text or "").lower()
    out = []
    for ch in s:
        cat = unicodedata.category(ch)
        if cat[0] in ("P", "S", "Z") or cat == "Cf":
            continue
        out.append(ch)
    return "".join(out)


_YEAR_RANGE_RE = re.compile(r"^(\d{4})\s*(?:[-–—−~～到至])\s*(\d{4})?$")
_YEAR_BEFORE_RE = re.compile(r"^[-–—−~～到至]\s*(\d{4})$")
_YEAR_ONLY_RE = re.compile(r"^(\d{4})\s*年?$")
_YEAR_MIN, _YEAR_MAX = 1970, 2035


def parse_year_range(text: str):
    """解析年份限定：2012-2026 / 2012- / -2012 / 2015 → (lo, hi)，失败返回 None"""
    s = (text or "").strip()
    if not s:
        return None
    m = _YEAR_RANGE_RE.match(s)
    if m:
        lo = int(m.group(1))
        hi = int(m.group(2)) if m.group(2) else _YEAR_MAX
    else:
        m = _YEAR_BEFORE_RE.match(s)
        if m:
            lo, hi = _YEAR_MIN, int(m.group(1))
        else:
            m = _YEAR_ONLY_RE.match(s)
            if not m:
                return None
            lo = hi = int(m.group(1))
    if lo > hi:
        lo, hi = hi, lo
    if hi < _YEAR_MIN or lo > _YEAR_MAX:
        return None
    return max(lo, _YEAR_MIN), min(hi, _YEAR_MAX)


def _year_range_label(yr) -> str:
    lo, hi = yr
    if lo == hi:
        return f"{lo} 年"
    if lo <= _YEAR_MIN:
        return f"{hi} 年及以前"
    if hi >= _YEAR_MAX:
        return f"{lo} 年及以后"
    return f"{lo}-{hi} 年"


_DIFFICULTY_ALIASES = {
    "简单": "easy", "简单难度": "easy", "easy": "easy",
    "普通": "normal", "普通难度": "normal", "normal": "normal",
    "困难": "hard", "困难难度": "hard", "hard": "hard",
    "超难": "insane", "超难难度": "insane", "insane": "insane", "地狱": "insane",
}
_DIFFICULTY_LABELS = {
    "easy": "简单（TGA/VGA/金摇杆奖提名）",
    "normal": "普通（简单+销量>300万或Steam评测≥10000）",
    "hard": "困难（当前出题池）",
    "insane": "超难（全部游戏）",
}
DEFAULT_DIFFICULTY = "hard"


def _parse_options(text: str):
    """解析难度与年份组合，返回 (difficulty, year_range, unknown_tokens)"""
    toks = [t for t in re.split(r"[\s,，]+", (text or "").strip()) if t]
    diff = None
    yr = None
    unknown = []
    for t in toks:
        low = t.lower()
        if low in _DIFFICULTY_ALIASES:
            diff = _DIFFICULTY_ALIASES[low]
            continue
        y = parse_year_range(t)
        if y is not None:
            yr = y
            continue
        unknown.append(t)
    return diff, yr, unknown


def _difficulty_pool(games, difficulty: str):
    """按难度筛选候选池：简单=奖项提名；普通=简单+销量>300万或Steam评测≥10000；困难=当前池；超难=全部"""
    if difficulty == "easy":
        pool = [g for g in games if g.get("award_nominee")]
    elif difficulty == "normal":
        pool = [g for g in games
                if g.get("award_nominee")
                or (g.get("sales") or 0) > 3
                or (g.get("steam_reviews") or 0) >= 10000]
    elif difficulty == "insane":
        pool = list(games)
    else:
        pool = [g for g in games if g.get("answer")]
    return pool or list(games)


def _load_games():
    try:
        mtime = os.stat(DATA_PATH).st_mtime_ns
    except OSError:
        mtime = None
    with _CACHE_LOCK:
        hit = _CACHE.get("games")
        if hit and _CACHE.get("data_mtime_ns") == mtime:
            return hit
    with open(DATA_PATH, encoding="utf-8") as f:
        games = json.load(f)["games"]
    with _CACHE_LOCK:
        _CACHE["games"] = games
        _CACHE["data_mtime_ns"] = mtime
        indexed = _build_index(games)
        _CACHE["index"] = indexed
        _CACHE.pop("pinyin", None)
        _CACHE.pop("gens", None)
    return games


def _build_index(games):
    """返回 (canonical_index, alias_index)：归一化名字 -> 游戏"""
    canonical = {}
    alias = {}
    for g in games:
        keys = {norm(g["name"]), norm(g.get("name_en", "")), norm(g["id"])}
        for k in keys:
            if k:
                canonical.setdefault(k, g)
        for a in g.get("aliases", []):
            k = norm(a)
            if k:
                alias.setdefault(k, g)
    return canonical, alias


def _get_index():
    with _CACHE_LOCK:
        hit = _CACHE.get("index")
    if hit:
        return hit
    _load_games()
    with _CACHE_LOCK:
        return _CACHE["index"]


_ROMAN_NUM = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7",
              "viii": "8", "ix": "9", "x": "10", "xi": "11", "xii": "12"}
_ACRO_SKIP = {"the", "a", "an"}
_CN_DIGIT_VAL = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_ROMAN_BY_INT = {int(v): k for k, v in _ROMAN_NUM.items()}
_NUM_CN_RE = re.compile(r"^(.*?)([一二三四五六七八九十]{1,3})([^一二三四五六七八九十]*)$")


def _cn_num_to_int(s: str):
    if not s:
        return None
    if s == "十":
        return 10
    if "十" in s:
        a, b = s.split("十", 1)
        if len(a) > 1 or len(b) > 1:
            return None
        tens = _CN_DIGIT_VAL.get(a, 1) if a else 1
        unit = _CN_DIGIT_VAL.get(b, 0) if b else 0
        return tens * 10 + unit
    if len(s) == 1:
        return _CN_DIGIT_VAL.get(s)
    return None


def _int_to_roman_ascii(n: int) -> str:
    vals = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
            (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]
    out = []
    for v, sym in vals:
        while n >= v:
            out.append(sym)
            n -= v
    return "".join(out)


def spelling_variants(raw: str) -> set:
    """生成同一名字的数字写法变体（归一化后）：罗马数字↔阿拉伯数字、中文数字→阿拉伯数字。
    如 文明V → 文明5；最终幻想8 → 最终幻想viii；巫师三 → 巫师3；Final Fantasy VIII → final fantasy 8"""
    s = unicodedata.normalize("NFKC", raw or "").strip()
    if not s:
        return set()
    variants = {s}
    # 中文数字后缀 → 阿拉伯数字
    m = _NUM_CN_RE.match(s)
    if m and re.search(r"[\u4e00-\u9fff]", m.group(1)):
        v = _cn_num_to_int(m.group(2))
        if v:
            variants.add(m.group(1) + str(v) + m.group(3))
    for v in list(variants):
        # 汉字后紧跟的罗马数字（可带副标题），如 文明V / 最终幻想VII：重制版 / 战神III
        r = re.match(r"^(.*?[\u4e00-\u9fff])([IVXivx]{1,4})([^A-Za-z]*.*)$", v)
        if r and r.group(2).lower() in _ROMAN_NUM:
            variants.add(r.group(1) + _ROMAN_NUM[r.group(2).lower()] + r.group(3))
        # 英文词里的独立罗马数字词
        def _rm(mo):
            w = mo.group(0)
            core = w.lower()
            if core in _ROMAN_NUM and (len(core) > 1 or w.isupper()):
                return _ROMAN_NUM[core]
            return w
        variants.add(re.sub(r"[A-Za-z]+", _rm, v))
    # 阿拉伯数字 → 罗马数字（汉字后缀 / 英文独立数字词）
    for v in list(variants):
        r = re.match(r"^(.*?[\u4e00-\u9fff])(\d{1,2})([^\d]*)$", v)
        if r and 1 <= int(r.group(2)) <= 20:
            variants.add(r.group(1) + _int_to_roman_ascii(int(r.group(2))) + r.group(3))

        def _dr(mo):
            n = int(mo.group(0))
            return _int_to_roman_ascii(n) if 1 <= n <= 20 else mo.group(0)
        variants.add(re.sub(r"(?<!\d)\d{1,2}(?!\d)", _dr, v))
    out = set()
    for v in variants:
        k = norm(v)
        if k:
            out.add(k)
    return out


def _trailing_num(k: str):
    m = re.search(r"(\d{1,2})$", k or "")
    return int(m.group(1)) if m else None


def _name_gens(names) -> set:
    gens = set()
    for n in names:
        for k in spelling_variants(n):
            num = _trailing_num(k)
            if num is not None:
                gens.add(num)
    return gens


def _is_subsequence(short: str, long: str) -> bool:
    """short 的每个字符按顺序出现在 long 中（允许漏字）"""
    it = iter(long)
    return all(ch in it for ch in short)


try:
    from pypinyin import lazy_pinyin as _lazy_pinyin
except Exception:  # 没装 pypinyin 时退化为纯字形匹配
    _lazy_pinyin = None

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def _to_pinyin(s: str) -> str:
    """转无声调拼音（带缓存），用于同音错别字容错；没装 pypinyin 时返回空串"""
    if _lazy_pinyin is None:
        return ""
    cache = _CACHE.get("pinyin")
    if cache is None:
        with _CACHE_LOCK:
            cache = _CACHE.setdefault("pinyin", {})
    hit = cache.get(s)
    if hit is not None:
        return hit
    py = "".join(_lazy_pinyin(s))
    with _CACHE_LOCK:
        cache[s] = py
    return py


def _pinyin_ratio(q: str, nn: str) -> float:
    """输入与名字的拼音相似度（如 巫思3→巫师3、赛博朋客→赛博朋克）"""
    if not _CJK_RE.search(q) or not _CJK_RE.search(nn):
        return 0.0
    pq, pn = _to_pinyin(q), _to_pinyin(nn)
    if not pq or not pn:
        return 0.0
    return difflib.SequenceMatcher(None, pq, pn).ratio()


def _acronym_match(raw_name: str, q: str) -> bool:
    """英文名各单词首字母缩写，如 mhw -> Monster Hunter: World、ff7 -> Final Fantasy VII"""
    tokens = [re.sub(r"[^0-9a-z]", "", t) for t in (raw_name or "").lower().split()]
    tokens = [t for t in tokens if t and t not in _ACRO_SKIP] or \
             [re.sub(r"[^0-9a-z]", "", t) for t in (raw_name or "").lower().split()]
    tokens = [t for t in tokens if t]
    if len(tokens) < 2:
        return False
    acro = []
    for t in tokens:
        acro.append(t if t.isdigit() else _ROMAN_NUM.get(t, t[0]))
    acronym = "".join(acro)
    return bool(acronym) and acronym == q


def _fuzzy_score(q: str, raw_name: str) -> float:
    """对单个名字做模糊匹配打分（0 表示不匹配，越高越像）"""
    nn = norm(raw_name)
    if not q or not nn:
        return 0.0
    # 1) 英文首字母缩写（mhw / ff7 / codmw2）
    if _acronym_match(raw_name, q):
        return 0.93
    # 2) 漏字/漏词：输入是名字的有序子序列，如「塞尔达王国之泪」→「塞尔达传说王国之泪」
    if 3 <= len(q) < len(nn) and len(q) / len(nn) >= 0.5 and _is_subsequence(q, nn):
        return 0.76 + 0.06 * (len(q) / len(nn))
    # 3) 错别字/拼错/同音字：取字形相似度与拼音相似度的较大值
    if len(q) >= 3 and abs(len(q) - len(nn)) <= max(2, len(nn) // 2):
        ratio = difflib.SequenceMatcher(None, q, nn).ratio()
        pr = _pinyin_ratio(q, nn)
        if ratio >= 0.75:
            return max(ratio, min(0.96, pr)) if pr >= 0.9 else ratio
        # 字形只差一点但拼音几乎一致（同音/近音错别字，如 巫思3→巫师3）
        if pr >= 0.88 and ratio >= 0.4:
            return min(0.92, 0.76 + 0.16 * pr)
    return 0.0


def _game_gens(g) -> set:
    """该游戏名字里带有的世代数字集合（如 文明V → {5}），带缓存"""
    cache = _CACHE.get("gens")
    if cache is None:
        with _CACHE_LOCK:
            cache = _CACHE.setdefault("gens", {})
    gid = g.get("id") or g["name"]
    hit = cache.get(gid)
    if hit is None:
        names = [g["name"], g.get("name_en", "")] + g.get("aliases", [])
        hit = _name_gens(names)
        cache[gid] = hit
    return hit


def _fuzzy_candidates(games, q: str, q_gens=None):
    """返回 [(score, game), ...]"""
    out = []
    for g in games:
        if q_gens and not (_game_gens(g) & q_gens):
            continue
        names = [g["name"], g.get("name_en", "")] + g.get("aliases", [])
        best = 0.0
        for n in names:
            s = _fuzzy_score(q, n)
            if s > best:
                best = s
                if best >= 0.93:
                    break
        if best > 0:
            out.append((best, g))
    return out


def _prefix_match(nn: str, p: str) -> bool:
    """名字/系列前缀匹配；避免 最终幻想VII 误匹配到 最终幻想VIII。"""
    if not nn.startswith(p):
        return False
    if len(nn) > len(p) and p[-1] in "ivxlcdm0123456789" and nn[len(p)].isascii() and nn[len(p)].isalnum():
        return False
    return True


def _is_series_root(games, qkeys) -> bool:
    """输入是否命中某个系列名/系列前缀（如 塞尔达 → 塞尔达传说、战神）。"""
    prefixes = {k for k in qkeys if len(k) >= 2}
    if not prefixes:
        return False
    for g in games:
        s = norm(g.get("series") or "")
        if s and any(_prefix_match(s, p) for p in prefixes):
            return True
    return False


def _series_related_games(games, q: str, qkeys):
    """找出与输入同系列 / 名称前缀相近的游戏（如 塞尔达传说、战神、最终幻想）。"""
    prefixes = {k for k in qkeys if len(k) >= 2}
    if not prefixes:
        return []
    related = []
    for g in games:
        s = norm(g.get("series") or "")
        hit = bool(s and any(_prefix_match(s, p) for p in prefixes))
        if not hit:
            # 只匹配官方中文名/英文名，不匹配通用简称别名，避免把 cod 匹配成代号等
            for n in (g.get("name", ""), g.get("name_en", "")):
                nn = norm(n)
                if nn and any(_prefix_match(nn, p) for p in prefixes):
                    hit = True
                    break
        if hit:
            related.append(g)
    return related


def _sort_related_games(related, exact_game=None):
    """同系列候选排序：精确命中优先，其次较知名/较新作品，最后按名字长度。"""
    def key(g):
        is_exact = exact_game is not None and g.get("id") == exact_game.get("id")
        hot = (bool(g.get("answer")) or bool(g.get("award_nominee"))
               or (g.get("steam_reviews") or 0) >= 10000 or (g.get("sales") or 0) >= 3)
        year = g.get("year") if isinstance(g.get("year"), int) else 0
        return (0 if is_exact else 1, 0 if hot else 1, -year, len(norm(g.get("name", ""))), g.get("name", ""))
    return sorted(related, key=key)


def lookup_game(query: str):
    """解析玩家输入 → (game, candidates)。

    - 唯一命中：返回 (game, [])
    - 匹配多个 / 输入系列名或系列简称：返回 (None, candidates)
    - 找不到：返回 (None, [])
    """
    games = _load_games()
    canonical, alias = _get_index()
    q = norm(query)
    if not q:
        return None, []
    # 0) 数字写法变体：文明5 ↔ 文明V、最终幻想8 ↔ 最终幻想VIII、巫师三 ↔ 巫师3
    qkeys = spelling_variants(query)
    qkeys.add(q)
    # 1) 官方名 / 英文名 / id 精确（含数字写法变体）
    exact_game = None
    for k in qkeys:
        if k in canonical:
            exact_game = canonical[k]
            break
    # 2) 别名精确（含数字写法变体）
    if exact_game is None:
        for k in qkeys:
            if k in alias:
                exact_game = alias[k]
                break
    # 2.5) 系列根词检查：输入是系列名/简称时，直接把同系列作品列给玩家
    #      例：战神 → 战神/战神II/战神III/战神（2018）/诸神黄昏；塞尔达 → 塞尔达传说全系列候选
    if exact_game is not None:
        if _is_series_root(games, qkeys):
            related = _series_related_games(games, q, qkeys)
            if len(related) >= 2:
                return None, _sort_related_games(related, exact_game)[:8]
        return exact_game, []
    q_gens = {_trailing_num(k) for k in qkeys if _trailing_num(k) is not None}
    # 3) 子串：玩家输入是名字/别名的一部分，或名字包含玩家输入
    #    命中多款时只保留「与输入长度最接近」的那一款（如 persona5roya → persona5royal 优先于 persona5；
    #    eldenrin → eldenring 优先于 eldenringnightreign）
    matched = []
    for g in games:
        if q_gens and not (_game_gens(g) & q_gens):
            continue  # 输入带世代数字时，不能落到没有该世代的游戏（最终幻想8 不应匹配初代最终幻想）
        names = [g["name"], g.get("name_en", "")] + g.get("aliases", [])
        best_diff = None
        best_ov = 0
        for n in names:
            nn = norm(n)
            if not nn:
                continue
            ov = 0
            for qk in qkeys:
                if qk and qk in nn:
                    ov = max(ov, len(qk))
                elif len(nn) >= 4 and nn in qk:
                    ov = max(ov, len(nn))
            if not ov:
                continue
            d = abs(len(nn) - len(q))
            if best_diff is None or d < best_diff:
                best_diff = d
                best_ov = ov
            elif d == best_diff:
                best_ov = max(best_ov, ov)
        if best_diff is not None:
            matched.append((best_diff, -best_ov, g))
    if matched:
        matched.sort(key=lambda x: (x[0], x[1]))
        min_diff = matched[0][0]
        uniq = []
        for d, _, g in matched:
            if d > min_diff:
                break
            if g not in uniq:
                uniq.append(g)
        if len(uniq) == 1:
            return uniq[0], []
        # 同名多版本并列时，优先显示名更短的（如 战神 优先于 战神（2005））
        lens = sorted({len(norm(u["name"])) for u in uniq})
        if len(lens) > 1:
            shorter = [u for u in uniq if len(norm(u["name"])) == lens[0]]
            if len(shorter) == 1:
                return shorter[0], []
        return None, uniq[:8]
    # 4) 模糊匹配：漏字、错别字、同音字、英文首字母缩写（如 mhw）
    scored = _fuzzy_candidates(games, q, q_gens)
    if not scored:
        return None, []
    # 同分时优先名字更短的（通常是正作/初代，如 生化危机4 优先于 生化危机4 重制版）
    scored.sort(key=lambda x: (-x[0], len(norm(x[1]["name"]))))
    best_score, best_game = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0.0
    if best_score >= 0.75:
        tied = [g for sc, g in scored if sc >= best_score - 1e-9]
        if len(tied) > 1:
            lens = sorted({len(norm(g["name"])) for g in tied})
            if lens and len(norm(tied[0]["name"])) == lens[0] and (len(lens) == 1 or lens[0] < lens[1]):
                shorter = [g for g in tied if len(norm(g["name"])) == lens[0]]
                if len(shorter) == 1:
                    return shorter[0], []
        if best_score - second >= 0.025:
            return best_game, []
    cands = []
    for sc, g in scored:
        if sc < max(0.75, best_score - 0.12):
            break
        if g not in cands:
            cands.append(g)
    return None, cands[:8]


def find_similar_games(query: str, limit: int = 6, min_score: float = 0.62):
    """查不到精确结果时，找出名称/别名相近的游戏供玩家选择。"""
    games = _load_games()
    q = norm(query)
    if len(q) < 2:
        return []
    best = {}
    for sc, g in _fuzzy_candidates(games, q):
        if sc >= min_score:
            best[g["id"]] = (sc, g)
    # 补充包含关系（如 塞尔达传 → 塞尔达传说 系列）
    for g in games:
        if g["id"] in best:
            continue
        for n in [g["name"], g.get("name_en", "")] + g.get("aliases", []):
            nn = norm(n)
            if not nn:
                continue
            if q in nn or (len(nn) >= 2 and nn in q):
                best[g["id"]] = (0.7, g)
                break
    scored = list(best.values())
    scored.sort(key=lambda x: (-x[0], len(norm(x[1]["name"])), x[1]["name"]))
    return [g for _, g in scored[:limit]]


# ==================== 反馈计算 ====================

def _set_color(guess_vals, answer_vals) -> str:
    g, a = set(guess_vals), set(answer_vals)
    if g == a:
        return "green"
    if g & a:
        return "yellow"
    return "red"


def _fmt_num(x: float) -> str:
    if x >= 100:
        return str(int(round(x)))
    if x >= 10:
        s = f"{x:.1f}"
        return s[:-2] if s.endswith(".0") else s
    s = f"{x:.2f}"
    s = s.rstrip("0").rstrip(".")
    return s or "0"


def compute_feedback(guess: dict, answer: dict) -> dict:
    """按列计算颜色与展示文本。

    返回每列：{"color": green/yellow/red/gray, "text": str, "arrow": "↑"/"↓"/""}
    """
    fb = {}

    # 平台
    fb["platforms"] = {
        "color": _set_color(guess["platforms"], answer["platforms"]),
        "text": "/".join(guess["platforms"]),
        "arrow": "",
    }
    # 类型
    fb["genres"] = {
        "color": _set_color(guess["genres"], answer["genres"]),
        "text": "/".join(guess["genres"]),
        "arrow": "",
    }
    # 题材 / 主题
    gt, at = guess.get("themes") or [], answer.get("themes") or []
    if not gt or not at:
        fb["themes"] = {"color": "gray", "text": "/".join(gt) if gt else "不详", "arrow": "", "cross": True}
    else:
        fb["themes"] = {
            "color": _set_color(gt, at),
            "text": "/".join(gt),
            "arrow": "",
        }

    # 发行年份（数值越大越晚）
    gy, ay = guess["year"], answer["year"]
    if gy == ay:
        yc = "green"
    elif abs(ay - gy) <= YEAR_CLOSE_DIFF:
        yc = "yellow"
    else:
        yc = "red"
    fb["year"] = {
        "color": yc,
        "text": str(gy),
        "arrow": "↑" if ay > gy else ("↓" if ay < gy else ""),
    }

    # 销量（百万份）
    gs, as_ = guess.get("sales"), answer.get("sales")
    if gs is None or as_ is None:
        fb["sales"] = {"color": "gray", "text": _fmt_num(gs) if gs is not None else "不详",
                       "arrow": "", "cross": True}
    else:
        if abs(as_ - gs) < 1e-9:
            sc = "green"
        elif abs(as_ - gs) <= SALES_CLOSE_RATIO * max(as_, gs, 1e-9):
            sc = "yellow"
        else:
            sc = "red"
        fb["sales"] = {
            "color": sc,
            "text": _fmt_num(gs),
            "arrow": "↑" if as_ > gs else ("↓" if as_ < gs else ""),
        }

    # Steam 好评率
    gp, ap = guess.get("steam_pct"), answer.get("steam_pct")
    if gp is None or ap is None:
        fb["steam_pct"] = {"color": "gray", "text": f"{gp}%" if gp is not None else "不详",
                           "arrow": "", "cross": True}
    else:
        if gp == ap:
            pc = "green"
        elif abs(ap - gp) <= STEAM_CLOSE_DIFF:
            pc = "yellow"
        else:
            pc = "red"
        fb["steam_pct"] = {
            "color": pc,
            "text": f"{gp}%",
            "arrow": "↑" if ap > gp else ("↓" if ap < gp else ""),
        }

    # Metacritic 评分（满分 100）
    gm, am = guess.get("metacritic"), answer.get("metacritic")
    if gm is None or am is None:
        fb["metacritic"] = {"color": "gray", "text": str(gm) if gm is not None else "不详",
                            "arrow": "", "cross": True}
    else:
        if gm == am:
            mc = "green"
        elif abs(am - gm) <= MC_CLOSE_DIFF:
            mc = "yellow"
        else:
            mc = "red"
        fb["metacritic"] = {
            "color": mc,
            "text": str(gm),
            "arrow": "↑" if am > gm else ("↓" if am < gm else ""),
        }

    # 开发商 / 发行商（集合比较；有 QID 时优先按 QID 比较，避免译名/大小写差异）
    for key, id_key in (("developers", "developer_ids"), ("publishers", "publisher_ids")):
        gv = guess.get(key) or []
        av = answer.get(key) or []
        if not gv or not av:
            fb[key] = {"color": "gray", "text": "/".join(gv) if gv else "不详",
                       "arrow": "", "cross": True}
        else:
            gi = guess.get(id_key) or []
            ai = answer.get(id_key) or []
            if gi and ai and len(gi) == len(gv) and len(ai) == len(av):
                color = _set_color(gi, ai)
            else:
                color = _set_color([v.strip().lower() for v in gv],
                                   [v.strip().lower() for v in av])
            fb[key] = {"color": color, "text": "/".join(gv), "arrow": ""}
    return fb


# ==================== 图片渲染 ====================

HEADERS = ["猜测", "平台", "类型", "题材", "年份", "销量(百万)", "Steam好评率", "Metacritic", "开发商", "发行商"]
COL_WIDTHS = [160, 128, 104, 104, 80, 84, 94, 88, 142, 142]
COL_KEYS = [None, "platforms", "genres", "themes", "year", "sales", "steam_pct", "metacritic",
            "developers", "publishers"]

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
    """把本局所有猜测记录画成图片。records: [{"guess": game, "feedback": {...}}]"""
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
    name = ans["name"]
    if level == 0:
        year = ans["year"]
        lo, hi = max(1970, year - 8), year + 8
        return (
            f"💡 提示 1/4：类型包含【{'、'.join(ans['genres'])}】，"
            f"首发于【{lo}～{hi} 年之间】（名字共 {len(name)} 个字）。"
        )
    if level == 1:
        sales = ans.get("sales")
        if sales:
            lo = sales * 0.5
            hi = sales * 1.5
            if lo < 0.1:
                lo = 0.1
            sales_hint = f"累计销量在【{_fmt_num(lo)}～{_fmt_num(hi)} 百万份】之间"
        else:
            sales_hint = "销量数据未收录"
        return f"💡 提示 2/4：{sales_hint}，类型共 {len(ans['genres'])} 种。"
    if level == 2:
        pct = ans.get("steam_pct")
        pct_hint = f"Steam 好评率在【{max(0, pct - 10)}%～{min(100, pct + 10)}%】之间" if pct is not None else "没有 Steam 评分数据"
        return f"💡 提示 3/4：{pct_hint}，平台共 {len(ans['platforms'])} 个。"
    series = ans.get("series")
    en = ans.get("name_en") or ""
    first_letter = en[:1].upper() if en else name[:1]
    if series:
        s_hint = f"属于【{series}】系列"
    else:
        s_hint = "不属于某个知名系列"
    return f"💡 提示 4/4：{s_hint}，英文名首字母是【{first_letter}】。"


# ==================== 插件主体 ====================

class GameGuessPlugin:
    """猜游戏作品：群聊里全群共用一局，私聊里每人独立一局"""

    _SUB_ALIASES = {
        "帮助": "help", "help": "help", "玩法": "help",
        "教学": "help", "教程": "help", "tutorial": "help", "怎么玩": "help",
        "提示": "hint", "hint": "hint",
        "结束": "giveup", "放弃": "giveup", "公布答案": "giveup", "giveup": "giveup",
        "换一题": "restart", "换题": "restart", "重开": "restart", "restart": "restart",
        "开始": "start", "start": "start", "再来": "start", "再来一局": "start",
    }

    def __init__(self, sender: MessageSender):
        self._sender = sender
        self._sessions = {}  # ("g", 群号) 或 ("p", QQ号) -> session
        self._lock = threading.Lock()
        _load_games()

    # ==================== 注册与入口 ====================

    def register(self, router: CommandRouter) -> None:
        router.register(
            PRIMARY_NAMES,
            self.cmd_entry,
            description="猜游戏作品（子指令：教学/提示/结束/换一题）",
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
                diff, yr, unknown = _parse_options(rest)
                if unknown or (diff is None and yr is None):
                    self._sender.reply(
                        ctx,
                        f"看不懂「{rest}」，可选难度：简单/普通/困难/超难，"
                        "年份示例：2012-2026。如：猜游戏 开始 简单 2012-2026",
                    )
                    return
                self._start_round(ctx, year_range=yr, difficulty=diff)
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
            diff = None
            yr = None
            if rest:
                diff, yr, unknown = _parse_options(rest)
                if unknown or (diff is None and yr is None):
                    self._sender.reply(
                        ctx,
                        f"看不懂「{rest}」，可选难度：简单/普通/困难/超难，"
                        "年份示例：2012-2026。如：猜游戏 换一题 简单 2012-2026",
                    )
                    return
            if diff is None or yr is None:
                key = self._session_key(ctx)
                with self._lock:
                    existing = self._sessions.get(key)
                if existing:
                    if diff is None:
                        diff = existing.get("difficulty")
                    if yr is None and existing.get("year_range"):
                        yr = tuple(existing["year_range"])
            self._start_round(ctx, announce_prefix="🔄 已换一题！", year_range=yr, difficulty=diff)
            return

        # 难度 / 年份限定开局：猜游戏 简单 / 猜游戏 2012-2026 / 猜游戏 简单 2012-2026
        diff, yr, unknown = _parse_options(args)
        if (diff or yr) and not unknown:
            self._start_round(ctx, year_range=yr, difficulty=diff)
            return

        # 其余都当作猜测：支持「猜游戏 猜 巫师3」写法
        name = args
        if name.startswith("猜"):
            name = name[1:].strip()
        self._do_guess(ctx, name)

    # ==================== 消息钩子：直接输入游戏名 ====================

    def _send_options(self, ctx: CommandContext, key, query: str, candidates) -> None:
        """把模糊/同系列候选列给玩家，并记住序号供下一条消息选择。"""
        shown = list(candidates)[:8]
        lines = []
        for i, g in enumerate(shown, 1):
            year = g.get("year")
            suffix = ""
            if isinstance(year, int) and f"（{year}）" not in g["name"]:
                suffix = f"（{year}）"
            lines.append(f"{i}. {g['name']}{suffix}")
        with self._lock:
            sess = self._sessions.get(key)
            if sess is not None:
                sess["pending_candidates"] = [g["id"] for g in shown]
        self._sender.reply(
            ctx,
            f"🔍「{query}」匹配到多款相似/同系列游戏：\n"
            + "\n".join(lines)
            + "\n请发送更完整的名字，或直接回复序号选择。",
        )

    def _select_pending(self, ctx: CommandContext, key, idx: int) -> bool:
        """尝试把序号解释为上一次候选列表中的选择；有 pending 就消费消息。"""
        with self._lock:
            session = self._sessions.get(key)
            pending = list((session or {}).get("pending_candidates") or [])
        if not pending:
            return False
        if idx < 1 or idx > len(pending):
            self._sender.reply(ctx, f"序号需在 1~{len(pending)} 之间，或直接发送更完整的游戏名。")
            return True
        target_id = pending[idx - 1]
        game = next((g for g in _load_games() if g.get("id") == target_id), None)
        if game is None:
            self._sender.reply(ctx, "候选结果已失效，请重新输入游戏名。")
            return True
        self._apply_guess(ctx, game)
        return True

    def handle_message(self, ctx: CommandContext) -> bool:
        """主循环在指令路由前调用：有进行中的对局时，直接把游戏名消息当作猜测。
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
        # 先处理「上一条候选」的数字选择
        if re.fullmatch(r"\d{1,2}", text):
            if self._select_pending(ctx, key, int(text)):
                return True
        game, candidates = lookup_game(text)
        if game is not None:
            self._apply_guess(ctx, game)
            return True
        if not candidates and len(norm(text)) >= 3:
            candidates = find_similar_games(text)
        if candidates:
            self._send_options(ctx, key, text, candidates)
            return True
        return False  # 不是游戏名/相近名，放行走正常聊天

    # ==================== 子指令实现 ====================

    def cmd_start(self, ctx: CommandContext) -> None:
        key = self._session_key(ctx)
        with self._lock:
            existing = self._sessions.get(key)
            records = list(existing["guesses"]) if existing else None
        if existing:
            who = "本群" if ctx.is_group else "你"
            diff_label = _DIFFICULTY_LABELS.get(existing.get("difficulty") or DEFAULT_DIFFICULTY)
            range_note = f"，年份限定：{_year_range_label(existing['year_range'])}" if existing.get("year_range") else ""
            self._sender.reply(
                ctx,
                f"{who}还有一局进行中（已猜 {len(existing['guesses'])} 次，难度：{diff_label}{range_note}）。\n"
                "直接发游戏名继续猜；发送「猜游戏 提示」看提示，"
                "「猜游戏 结束」或「结束猜测」放弃，「猜游戏 换一题」重开；"
                "可发「猜游戏 简单 / 普通 / 困难 / 超难」切换难度重开。",
            )
            if records:
                self._send_board(ctx, key, records)
            return
        self._start_round(ctx)

    def _start_round(self, ctx: CommandContext, announce_prefix: str = "🎯 新的一局开始！",
                     year_range=None, difficulty=None):
        games = _load_games()
        key = self._session_key(ctx)
        with self._lock:
            last_id = (self._sessions.get(key) or {}).get("answer", {}).get("id")
        if difficulty is None:
            difficulty = DEFAULT_DIFFICULTY
        base_pool = _difficulty_pool(games, difficulty)
        pool = base_pool
        if year_range:
            lo, hi = year_range
            pool = [g for g in base_pool if isinstance(g.get("year"), int) and lo <= g["year"] <= hi]
            if not pool:
                years = [g["year"] for g in base_pool if isinstance(g.get("year"), int)]
                span = f"{min(years)}-{max(years)}" if years else ""
                self._sender.reply(
                    ctx,
                    f"❌ 难度「{_DIFFICULTY_LABELS.get(difficulty, difficulty)}」下"
                    f"年份 {_year_range_label(year_range)} 内没有会出题的游戏"
                    f"（该难度可出题年份范围：{span}），请换个难度或范围。",
                )
                return
        candidates = [g for g in pool if g["id"] != last_id] or pool
        answer = random.choice(candidates)
        with self._lock:
            self._sessions[key] = {
                "answer": answer,
                "guesses": [],
                "hint_level": 0,
                "difficulty": difficulty,
                "year_range": tuple(year_range) if year_range else None,
                "starter_id": ctx.user_id,
                "starter_name": ctx.sender_nickname or "",
                "started": time.time(),
            }
        who = "本群成员都可以一起猜" if ctx.is_group else "请猜一款电子游戏"
        diff_label = _DIFFICULTY_LABELS.get(difficulty, difficulty)
        range_part = f"，年份限定 {_year_range_label(year_range)}" if year_range else ""
        self._sender.reply(
            ctx,
            f"{announce_prefix}{who}。\n"
            f"难度：{diff_label}{range_part}（候选 {len(pool)} 款）\n"
            "直接发送游戏名字即可（中文名/英文名/常见简称都行）；\n"
            "例：巫师3、我的世界、Minecraft、荒野大镖客2 …\n"
            "发送「猜游戏 提示」获取提示，「猜游戏 教学」查看玩法；「结束猜测」可随时终止本局。",
        )

    def cmd_hint(self, ctx: CommandContext) -> None:
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.get(key)
            if not session:
                msg = ("本群还没有开始对局" if ctx.is_group else "你还没有开始对局") + \
                      "，发送「猜游戏」开始一局。"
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
            self._sender.reply(ctx, "没有更多提示了，发送「猜游戏 结束」可以直接看答案。")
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
            f"{ans['year']} 年，{'/'.join(ans['platforms'])}）。{extra}\n"
            "发送「猜游戏」再来一局。",
        )
        return True

    def cmd_giveup(self, ctx: CommandContext) -> None:
        if not self.end_session(ctx):
            self._sender.reply(ctx, "本群现在没有进行中的对局。" if ctx.is_group else "你现在没有进行中的对局。")

    # ==================== 猜测处理 ====================

    def _do_guess(self, ctx: CommandContext, query: str) -> None:
        query = (query or "").strip()
        if not query:
            self._sender.reply(ctx, "请在指令后面加上游戏名字，例如「猜游戏 巫师3」。")
            return
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.get(key)
        if not session:
            self._sender.reply(
                ctx,
                "本群还没有开始对局，发送「猜游戏」开始一局。" if ctx.is_group
                else "你还没有开始对局，发送「猜游戏」开始一局。",
            )
            return
        if re.fullmatch(r"\d{1,2}", query):
            if self._select_pending(ctx, key, int(query)):
                return
        game, candidates = lookup_game(query)
        if game is None:
            if not candidates:
                candidates = find_similar_games(query)
            if candidates:
                self._send_options(ctx, key, query, candidates)
            else:
                self._sender.reply(
                    ctx,
                    f"没有找到叫「{query}」的游戏……\n"
                    "可以试试官方中文名、英文名或常见简称（如 巫师3 / The Witcher 3 / 我的世界 / Minecraft）。",
                )
            return
        self._apply_guess(ctx, game)

    def _apply_guess(self, ctx: CommandContext, guess: dict) -> None:
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.get(key)
            if not session:
                return
            answer = session["answer"]
            session.pop("pending_candidates", None)
            if any(r["guess"]["id"] == guess["id"] for r in session["guesses"]):
                who = "本群" if ctx.is_group else "你这一局"
                dup_msg = f"{who}已经猜过【{guess['name']}】了，换一款试试。"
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
        if won:
            prefix = f"🎉 {guesser} 猜中了！" if ctx.is_group else "🎉 猜中了！"
            self._sender.reply(
                ctx,
                f"{prefix}答案就是【{ans['name']}】（{ans.get('name_en', '')}，"
                f"{ans['year']} 年，{'/'.join(ans['platforms'])}）！\n"
                f"共用了 {count} 次猜测。发送「猜游戏」再来一局。",
            )
        elif out_of_tries:
            self._sender.reply(
                ctx,
                f"❌ 已经猜了 {MAX_GUESSES} 次还没猜中，答案是【{ans['name']}】"
                f"（{ans.get('name_en', '')}，{ans['year']} 年，{'/'.join(ans['platforms'])}）。\n"
                "发送「猜游戏」再来一局。",
            )

    def _send_board(self, ctx: CommandContext, key, records) -> bool:
        target = Target.from_data(ctx.raw_data)
        path = os.path.join(GG_DIR, f"guess_{key[0]}_{key[1]}.png")
        try:
            render_board(records, path)
            self._sender.send_image(target, path)
            return True
        except Exception as exc:
            print(f"[GameGuess] render failed: {exc}")
            self._sender.reply(ctx, "反馈图生成失败，请稍后再试。")
            return False
