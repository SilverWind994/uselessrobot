"""猜三国人物（类 Pokédle 猜属性玩法，分游戏版 / 历史版）。

玩法：发送「猜三国」开始一局，然后直接发人物名猜测（或「猜三国 曹操」）。
支持两种版本：
  历史版（默认）：势力 / 身份 / 性别 / 籍贯 / 氏族 / 生年 / 卒年 / 活跃时期 / 结局 /
                 参与著名事件
  游戏版：历史维度 + 统率 / 武力 / 智力 / 政治 / 魅力（五维，猜三国 游戏）
随机禁用列：指令后加数字可随机禁用 n 列（反馈表与提示中都不显示），如 猜三国 3
难度四档（按知名度分池）：
  简单（150 人）/ 普通（300 人，默认）/ 困难（500 人）/ 超难（全部 999 人）

反馈规则：
  绿=一致　黄=有交集/接近　红=不对　灰=不详（格内直接写猜测值并画 ×，不带箭头）
  籍贯：完全相同绿色；同属一个州（徐州/豫州/冀州/幽州/并州/司隶/兖州/青州/
        荆州/扬州/益州/凉州/交州等）黄色
  事件：集合比较，完全相同绿色，有重复/交集黄色，无交集红色
  生年/卒年：差 ≤3 年为黄；五维：差 ≤5 为黄；数值带 ↑（答案更大）/↓（答案更小）
群里全群共用一局，私聊每人独立一局；每局最多猜 15 次。
统一终止指令「结束猜测」（也可用「猜三国 结束」）。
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

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SG_DIR = os.path.join(_BASE_DIR, "assets", "sanguo_guess")
DATA_PATH = os.path.join(SG_DIR, "data_cleaned.json")

MAX_GUESSES = 15
YEAR_CLOSE_DIFF = 3
STAT_CLOSE_DIFF = 5

PRIMARY_NAMES = ["猜三国", "猜三国人物", "猜三国武将", "三国猜猜"]

VERSION_ALIASES = {
    "游戏": "game", "游戏版": "game", "游戏版本": "game", "五维": "game", "game": "game",
    "历史": "history", "历史版": "history", "历史版本": "history", "history": "history",
}
VERSION_LABELS = {"game": "游戏版（含五维）", "history": "历史版（不含五维）"}
DIFF_ALIASES = {
    "简单": "easy", "简单版": "easy", "easy": "easy",
    "普通": "normal", "普通版": "normal", "normal": "normal",
    "困难": "hard", "困难版": "hard", "hard": "hard",
    "超难": "insane", "超难版": "insane", "地狱": "insane", "insane": "insane",
}
DIFF_LABELS = {"easy": "简单", "normal": "普通", "hard": "困难", "insane": "超难"}
DIFF_LIMIT = {"easy": 150, "normal": 300, "hard": 500, "insane": 999}

HELP_TEXT = (
    "🀄 猜三国人物\n"
    "发送「猜三国」开始一局，然后直接发人物名猜测（也可以「猜三国 曹操」）\n"
    "每次猜测返回一张反馈表：绿=一致 黄=有交集/接近 红=不对 灰=不详\n"
    "  · 不详：不隐藏猜测值，直接在格内写上并画 ×，不带箭头\n"
    "版本二选一：\n"
    "  历史版（默认）：势力 / 身份 / 性别 / 籍贯 / 氏族 / 亲属关系 / 生年 / 卒年 /\n"
    "                 活跃时期 / 结局 / 参与著名事件\n"
    "  游戏版：猜三国 游戏 —— 历史维度 + 统率 / 武力 / 智力 / 政治 / 魅力（五维）\n"
    "难度四档（按知名度分池，共 999 人）：\n"
    "  猜三国 简单 —— 最知名 150 人\n"
    "  猜三国 普通 —— 前 300 人（默认）\n"
    "  猜三国 困难 —— 前 500 人\n"
    "  猜三国 超难 —— 全部 999 人\n"
    "  可组合：猜三国 困难 / 猜三国 游戏 简单\n"
    "随机禁用列（提高难度）：\n"
    "  指令后加数字 n 即随机禁用 n 列，如 猜三国 3 / 猜三国 困难 2 / 猜三国 游戏 5\n"
    "  会优先隐藏答案人物没有资料的列（避免整列都是不详），不够再从有资料的列随机补足\n"
    "  被禁用的列不会出现在反馈表里，提示也不会透露；历史版最多 11 列，游戏版最多 16 列，0=不禁用\n"
    "规则：\n"
    "  势力（集合）：主要效力过的地方都算；完全相同绿色，有交集黄色，无交集红色\n"
    "    不再使用笼统的「群雄」，原群雄人物标具体主公（袁绍/刘表/吕布/刘璋/张鲁/马腾/公孙瓒等）\n"
    "  身份/性别/氏族/活跃时期/结局：完全一致绿色，否则红色\n"
    "  籍贯：完全相同绿色；同属一个州（徐州/豫州/冀州/幽州/并州/司隶/兖州/青州/荆州/扬州/益州/凉州/交州等）黄色\n"
    "  生年/卒年：差 ≤3 年为黄，带 ↑答案更晚/↓答案更早\n"
    "  五维（仅游戏版）：差 ≤5 为黄，带 ↑答案更高/↓答案更低\n"
    "  参与著名事件（集合）：完全相同绿色，有交集黄色，无交集红色\n"
    "  亲属关系（集合）：列出可考的父/母/夫/妻/兄弟姐妹/子女等；有共同亲属或互为亲属黄色，完全相同绿色\n"
    "操作：\n"
    "  猜三国 —— 开局（默认历史版、普通、不禁用列）\n"
    "  猜三国 简单 / 普通 / 困难 / 超难 —— 指定难度开新局\n"
    "  猜三国 游戏 —— 切换为游戏版开新局（默认历史版，可加难度，如 猜三国 游戏 困难）\n"
    "  猜三国 3 —— 随机禁用 3 列，可与版本/难度组合：猜三国 历史 困难 3\n"
    "  直接发人物名 —— 猜测（字、号、常见别名也行，如 孔明 / 云长 / 孟德）\n"
    "  猜三国 提示 —— 逐步给提示（共 4 条，被禁用列不透露）\n"
    "  猜三国 换一题 [历史/游戏] [难度] [数字] —— 重开并设置新一局（未写则沿用当前设置，数字 0 可取消禁用）\n"
    "  注意：对局进行中直接发 猜三国 / 猜三国 困难 / 猜三国 游戏 等开局指令不会顶掉当前局；只有「换一题 / 重开」才会重开\n"
    "  猜三国 结束 / 结束猜测 —— 放弃并公布答案\n"
    "每局最多猜 15 次；群里全群共用一局，私聊每人独立一局\n"
)

# ==================== 数据加载 ====================

_CACHE = {"mtime": None, "data": None}

def _load_data():
    try:
        mtime = os.stat(DATA_PATH).st_mtime_ns
    except OSError:
        return []
    if _CACHE["data"] is None or _CACHE["mtime"] != mtime:
        raw = json.load(open(DATA_PATH, encoding="utf-8"))
        _CACHE["data"] = raw.get("characters", raw) if isinstance(raw, dict) else raw
        _CACHE["mtime"] = mtime
    return _CACHE["data"]

def _norm(text: str) -> str:
    s = unicodedata.normalize("NFKC", str(text or "")).lower()
    return "".join(ch for ch in s if unicodedata.category(ch)[0] not in ("P", "S", "Z") and unicodedata.category(ch) != "Cf")

_UNKNOWN_QUERIES = {"不详", "不祥", "未知", "无", "没有", "没", "不知道", "不清楚", "未知数"}

def _match_keys(c):
    """人物可用于匹配的名字：本名 + 去掉垃圾值的别名（至少 2 个有效字符）"""
    keys = []
    for n in [c.get("name")] + list(c.get("aliases") or []):
        s = str(n or "").strip()
        if not s or "不详" in s or "不祥" in s or "?" in s or "？" in s:
            continue
        nn = _norm(s)
        if len(nn) >= 2 and nn not in keys:
            keys.append(nn)
    return keys

def lookup_character(query: str):
    """解析玩家输入 → (character, candidates)"""
    chars = _load_data()
    q = _norm(query)
    if not q or q in _UNKNOWN_QUERIES:
        return None, []
    # 1) 名称精确
    for c in chars:
        if _norm(c["name"]) == q:
            return c, []
    # 2) 别名精确
    exact = []
    for c in chars:
        for a in c.get("aliases") or []:
            if _norm(a) == q and q in _match_keys(c):
                exact.append(c)
                break
    if len(exact) == 1:
        return exact[0], []
    if len(exact) > 1:
        return None, exact[:8]
    # 3) 包含匹配（只对有效名字/别名做包含，避免单字造成误判）
    sub = []
    for c in chars:
        if any((len(q) >= 2 and q in key) or (len(key) >= 2 and key in q) for key in _match_keys(c)):
            sub.append(c)
    if len(sub) == 1:
        return sub[0], []
    if len(sub) > 1:
        # 优先名字长度接近的
        sub.sort(key=lambda c: (abs(len(_norm(c["name"])) - len(q)), len(_norm(c["name"]))))
        return None, sub[:8]
    # 4) 模糊匹配
    if len(q) < 2:
        return None, []
    scored = []
    for c in chars:
        best = 0.0
        for key in _match_keys(c):
            r = difflib.SequenceMatcher(None, q, key).ratio()
            if r > best:
                best = r
        if best >= 0.72:
            scored.append((best, c))
    scored.sort(key=lambda x: (-x[0], len(_norm(x[1]["name"])), x[1]["name"]))
    if scored:
        top = scored[0][0]
        if len(scored) == 1 or top - scored[1][0] >= 0.08:
            return scored[0][1], []
        return None, [x[1] for x in scored[:8]]
    return None, []

# ==================== 反馈计算 ====================

def _cross_cell(guess_value):
    text = guess_value if guess_value not in (None, "", [], "不详") else "不详"
    if isinstance(text, list):
        text = "、".join(text) if text else "不详"
    return {"color": "gray", "text": str(text), "arrow": "", "cross": True}

def _is_unknown(v):
    return v is None or v == "" or v == "不详" or v == [] or v == ()

def _factions(c):
    fs = c.get("factions")
    if isinstance(fs, (list, tuple)):
        return [x for x in fs if x and x != "不详"]
    f = c.get("faction")
    return [f] if f and f != "不详" else []

def _faction_text(c):
    fs = _factions(c)
    return "、".join(fs) if fs else "不详"

def _home_key(s):
    """籍贯比较键：忽略 郡/国/县 后缀及常见异体字，陈留 == 陈留郡"""
    t = str(s or "").replace("琅邪", "琅琊").replace("丹杨", "丹阳")
    for ch in ("郡", "国", "县"):
        t = t.replace(ch, "")
    return _norm(t)

def _relation_names(c):
    out = []
    for r in c.get("relations") or []:
        s = str(r)
        name = s.split("：", 1)[-1].split(":", 1)[-1].strip()
        if name and name not in out:
            out.append(name)
    return out

def _year_text(rec, key, unknown="不详"):
    v = rec.get(key)
    if _is_unknown(v):
        return unknown
    return f"约{v}" if rec.get(f"{key}_approx") else str(v)

def _num_feedback(gv, av, close_diff, display_text=None):
    if _is_unknown(av) or _is_unknown(gv):
        return _cross_cell(display_text if display_text is not None else gv)
    gv, av = int(gv), int(av)
    if gv == av:
        color = "green"
    elif abs(gv - av) <= close_diff:
        color = "yellow"
    else:
        color = "red"
    arrow = "↑" if av > gv else ("↓" if av < gv else "")
    return {"color": color, "text": display_text if display_text is not None else str(gv), "arrow": arrow, "cross": False}

def compute_feedback(guess: dict, answer: dict, version: str = "history") -> dict:
    fb = {}
    # 势力（集合）：完全相同绿，有交集黄，无交集红；缺失画叉
    gf, af = _factions(guess), _factions(answer)
    if not gf or not af:
        fb["faction"] = _cross_cell("、".join(gf) if gf else "不详")
    else:
        gs_set, as_set = set(gf), set(af)
        if gs_set == as_set:
            color = "green"
        elif gs_set & as_set:
            color = "yellow"
        else:
            color = "red"
        fb["faction"] = {"color": color, "text": "、".join(gf), "arrow": "", "cross": False}
    # 单值类别字段
    for key in ("identity", "gender", "clan", "active_period", "ending"):
        gv, av = guess.get(key), answer.get(key)
        if _is_unknown(gv) or _is_unknown(av):
            fb[key] = _cross_cell(gv)
        else:
            fb[key] = {"color": "green" if gv == av else "red", "text": str(gv), "arrow": "", "cross": False}
    # 籍贯：完全相同绿；同州黄（如 沛国谯县属豫州、河东解县属司隶）
    gv, av = guess.get("hometown"), answer.get("hometown")
    gs, as_ = guess.get("hometown_state") or "", answer.get("hometown_state") or ""
    def _home_text(h, st):
        if _is_unknown(h):
            return "不详"
        return f"{h}（{st}）" if st and st not in str(h) else str(h)
    if _is_unknown(gv) or _is_unknown(av) or not gs or not as_:
        fb["hometown"] = _cross_cell(_home_text(gv, gs) if not _is_unknown(gv) else "不详")
    else:
        if _home_key(gv) == _home_key(av):
            color = "green"
        elif gs == as_:
            color = "yellow"
        else:
            color = "red"
        fb["hometown"] = {"color": color, "text": _home_text(gv, gs), "arrow": "", "cross": False}
    # 生年 / 卒年
    # 生年 / 卒年（保留纯整数比较，推定年份展示为“约XXX”）
    fb["birth"] = _num_feedback(guess.get("birth"), answer.get("birth"), YEAR_CLOSE_DIFF, _year_text(guess, "birth"))
    fb["death"] = _num_feedback(guess.get("death"), answer.get("death"), YEAR_CLOSE_DIFF, _year_text(guess, "death"))
    # 参与著名事件（集合）
    gt = guess.get("events") or []
    at = answer.get("events") or []
    if not gt or not at:
        fb["events"] = _cross_cell("、".join(gt) if gt else "不详")
    else:
        gs, as_ = set(gt), set(at)
        if gs == as_:
            color = "green"
        elif gs & as_:
            color = "yellow"
        else:
            color = "red"
        fb["events"] = {"color": color, "text": "、".join(gt), "arrow": "", "cross": False}
    # 亲属关系（集合）：共同亲属或互为亲属为黄
    gr = guess.get("relations") or []
    ar = answer.get("relations") or []
    if not gr or not ar:
        fb["relations"] = _cross_cell("、".join(gr) if gr else "不详")
    else:
        gn, an = set(_relation_names(guess)), set(_relation_names(answer))
        related = bool(gn & an) or answer.get("name") in gn or guess.get("name") in an
        if gn == an:
            color = "green"
        elif related:
            color = "yellow"
        else:
            color = "red"
        fb["relations"] = {"color": color, "text": "、".join(gr), "arrow": "", "cross": False}
    # 五维
    if version == "game":
        for key in ("leadership", "war", "intellect", "politics", "charm"):
            fb[key] = _num_feedback(guess.get(key), answer.get(key), STAT_CLOSE_DIFF)
    return fb

# ==================== 图片渲染 ====================

HISTORY_COLS = [
    ("势力", "faction", 62), ("身份", "identity", 62), ("性别", "gender", 50),
    ("籍贯", "hometown", 148), ("氏族", "clan", 78), ("亲属关系", "relations", 176),
    ("生年", "birth", 62), ("卒年", "death", 62), ("活跃时期", "active_period", 80),
    ("结局", "ending", 76), ("参与著名事件", "events", 252),
]
GAME_EXTRA_COLS = [
    ("统率", "leadership", 56), ("武力", "war", 56), ("智力", "intellect", 56),
    ("政治", "politics", 56), ("魅力", "charm", 56),
]
NAME_W = 112

def _cols_for_version(version):
    return list(HISTORY_COLS) + (list(GAME_EXTRA_COLS) if version == "game" else [])

def _missing_column_keys(rec):
    """该人物在这些列上没有资料（反馈会是灰色不详/画叉）"""
    miss = set()
    if not _factions(rec):
        miss.add("faction")
    for key in ("identity", "gender", "clan", "active_period", "ending"):
        if _is_unknown(rec.get(key)):
            miss.add(key)
    if _is_unknown(rec.get("hometown")) or _is_unknown(rec.get("hometown_state")):
        miss.add("hometown")
    for key in ("birth", "death"):
        if _is_unknown(rec.get(key)):
            miss.add(key)
    if not (rec.get("events") or []):
        miss.add("events")
    if not (rec.get("relations") or []):
        miss.add("relations")
    for key in ("leadership", "war", "intellect", "politics", "charm"):
        if _is_unknown(rec.get(key)):
            miss.add(key)
    return miss

def _pick_hidden_cols(version, count, answer=None):
    cols = _cols_for_version(version)
    if count <= 0:
        return []
    count = min(count, len(cols))
    keys = [c[1] for c in cols]
    if answer is None:
        picked = set(random.sample(keys, count))
    else:
        missing = _missing_column_keys(answer)
        miss_keys = [k for k in keys if k in missing]
        info_keys = [k for k in keys if k not in missing]
        picked = set(random.sample(miss_keys, min(count, len(miss_keys))))
        remain = count - len(picked)
        if remain > 0:
            picked.update(random.sample(info_keys, remain))
    return [k for k in keys if k in picked]

def _hidden_labels(hidden_cols, version):
    labels = {c[1]: c[0] for c in _cols_for_version(version)}
    return "、".join(labels[k] for k in hidden_cols if k in labels)

COLORS = {
    "green": ((178, 224, 184), (38, 52, 40)),
    "yellow": ((251, 226, 178), (66, 50, 22)),
    "red": ((247, 196, 192), (74, 34, 34)),
    "gray": ((232, 234, 238), (100, 105, 115)),
}
NAME_BG = (242, 243, 246)
NAME_FG = (34, 38, 46)
HEADER_BG = (52, 58, 70)
HEADER_FG = (255, 255, 255)
BOARD_BG = (248, 249, 251)
GAP = 5
PAD = 14
HEADER_H = 44
ROW_H = 82

_MEASURE_DRAW = ImageDraw.Draw(Image.new("RGB", (8, 8)))

def _font(size, bold=False):
    candidates = []
    if bold:
        candidates += [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc"]
    candidates += [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\simsun.ttc"]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()

def _wrap(text, font, max_width):
    text = str(text)
    if not text:
        return [""]
    if _MEASURE_DRAW.textbbox((0, 0), text, font=font)[2] <= max_width:
        return [text]
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if _MEASURE_DRAW.textbbox((0, 0), cur + ch, font=font)[2] > max_width and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines or [text]

def _wrap_events(text, font, max_width):
    """事件按「、」整项换行，保证所有事件都能完整显示。"""
    text = str(text)
    if not text:
        return [""]
    chunks = text.split("、")
    lines, cur = [], ""
    for i, part in enumerate(chunks):
        piece = part + ("、" if i < len(chunks) - 1 else "")
        if _MEASURE_DRAW.textbbox((0, 0), piece, font=font)[2] > max_width:
            sub = _wrap(piece, font, max_width)
            if cur:
                lines.append(cur)
                cur = ""
            lines.extend(sub[:-1])
            cur = sub[-1]
        elif _MEASURE_DRAW.textbbox((0, 0), cur + piece, font=font)[2] <= max_width:
            cur += piece
        else:
            if cur:
                lines.append(cur)
            cur = piece
    if cur:
        lines.append(cur)
    return lines or [text]

def _draw_lines(draw, box, lines, font, fill):
    x0, y0, x1, y1 = box
    metrics = []
    for line in lines:
        b = draw.textbbox((0, 0), line, font=font)
        metrics.append((line, b[2] - b[0], b[3] - b[1], b[0], b[1]))
    total_h = sum(m[2] for m in metrics) + 3 * (len(metrics) - 1)
    cy = y0 + (y1 - y0 - total_h) / 2
    for line, tw, th, bx, by in metrics:
        x = x0 + (x1 - x0 - tw) / 2 - bx
        draw.text((x, cy - by), line, font=font, fill=fill)
        cy += th + 3

def _draw_marker(draw, box, bg, fg, color):
    if color not in ("green", "yellow", "red"):
        return
    x0, y0, x1, y1 = box
    cx, cy, r = x1 - 11, y0 + 11, 4.2
    draw.rounded_rectangle((cx - 6, cy - 6, cx + 6, cy + 6), radius=4, fill=bg)
    if color == "green":
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=fg, width=2)
    elif color == "yellow":
        pts = [(cx, cy - r - 1), (cx - r - 1, cy + r - 1), (cx + r + 1, cy + r - 1)]
        draw.line(pts + [pts[0]], fill=fg, width=2)
    else:
        draw.line((cx - r, cy - r, cx + r, cy + r), fill=fg, width=2)
        draw.line((cx - r, cy + r, cx + r, cy - r), fill=fg, width=2)

def render_board(records, path, version="history", hidden_cols=None):
    hidden = set(hidden_cols or [])
    cols = [c for c in _cols_for_version(version) if c[1] not in hidden]
    headers = ["猜测"] + [c[0] for c in cols]
    widths = [NAME_W] + [c[2] for c in cols]
    keys = [None] + [c[1] for c in cols]
    width = PAD * 2 + sum(widths) + GAP * (len(widths) - 1)
    header_font = _font(13, True)
    body_font = _font(13)
    small_font = _font(11)
    name_font = _font(15, True)

    # 预先计算每格换行和行高（事件列不截断，全部显示）
    prepared = []
    for rec in records:
        fb = rec["feedback"]
        cells = []
        max_lines_h = ROW_H
        for idx in range(1, len(headers)):
            key = keys[idx]
            col_w = widths[idx]
            cell = fb[key]
            text = cell["text"]
            if cell.get("cross"):
                text = f"{text} ×"
            elif cell.get("arrow"):
                text = f"{text} {cell['arrow']}"
            is_cross = bool(cell.get("cross"))
            max_w = col_w - (24 if is_cross else 12)
            if key in ("events", "relations"):
                lines = _wrap_events(text, body_font, max_w)
                font, line_h = body_font, 17
                if len(lines) > 4:
                    lines = _wrap_events(text, small_font, max_w)
                    font, line_h = small_font, 15
            else:
                lines = _wrap(text, body_font, max_w)
                font, line_h = body_font, 17
                if len(lines) > 3:
                    lines = _wrap(text, small_font, max_w)
                    font, line_h = small_font, 15
            cells.append((lines, font, line_h, is_cross))
            max_lines_h = max(max_lines_h, len(lines) * line_h + 20)
        prepared.append((rec, cells, max_lines_h))

    height = PAD * 2 + HEADER_H + GAP + sum(rh for _, _, rh in prepared) + GAP * len(prepared)
    image = Image.new("RGB", (width, height), BOARD_BG)
    draw = ImageDraw.Draw(image)

    x = PAD
    for header, col_w in zip(headers, widths):
        draw.rounded_rectangle((x, PAD, x + col_w, PAD + HEADER_H), radius=9, fill=HEADER_BG)
        _draw_lines(draw, (x, PAD, x + col_w, PAD + HEADER_H), [header], header_font, HEADER_FG)
        x += col_w + GAP
    y = PAD + HEADER_H + GAP
    for rec, cells, row_h in prepared:
        guess, fb = rec["guess"], rec["feedback"]
        x = PAD
        draw.rounded_rectangle((x, y, x + widths[0], y + row_h), radius=9, fill=NAME_BG)
        lines = _wrap(guess["name"], name_font, widths[0] - 12)[:2]
        _draw_lines(draw, (x, y, x + widths[0], y + row_h), lines, name_font, NAME_FG)
        x += widths[0] + GAP
        for idx in range(1, len(headers)):
            col_w = widths[idx]
            cell = fb[keys[idx]]
            bg, fg = COLORS[cell["color"]]
            box = (x, y, x + col_w, y + row_h)
            draw.rounded_rectangle(box, radius=9, fill=bg)
            lines, font, _, is_cross = cells[idx - 1]
            text_box = (x, y, x + col_w - (14 if is_cross else 0), y + row_h)
            _draw_lines(draw, text_box, lines, font, fg)
            if is_cross:
                _draw_marker(draw, box, bg, (178, 54, 54), "red")
            else:
                _draw_marker(draw, box, bg, fg, cell["color"])
            x += col_w + GAP
        y += row_h + GAP
    os.makedirs(os.path.dirname(path), exist_ok=True)
    image.save(path)
    return path

# ==================== 提示 ====================

def _hint_text(ans, level, version="history", hidden_cols=None):
    hidden = set(hidden_cols or [])
    if level == 0:
        parts = []
        if "faction" not in hidden:
            parts.append(f"势力【{_faction_text(ans)}】")
        if "identity" not in hidden:
            parts.append(f"身份【{ans['identity']}】")
        if "gender" not in hidden:
            parts.append(f"性别【{ans['gender']}】")
        if not parts:
            return "💡 提示 1/4：本局势力、身份、性别均被随机隐藏，没有可透露的信息。"
        return "💡 提示 1/4：" + "，".join(parts) + "。"
    if level == 1:
        parts = []
        if "active_period" not in hidden:
            parts.append(f"活跃时期【{ans['active_period']}】")
        if "birth" not in hidden or "death" not in hidden:
            seg = []
            if "birth" not in hidden:
                seg.append(f"生年 {_year_text(ans, 'birth')}")
            if "death" not in hidden:
                seg.append(f"卒年 {_year_text(ans, 'death')}")
            parts.append("，".join(seg))
        if not parts:
            return "💡 提示 2/4：本局活跃时期、生年、卒年均被随机隐藏，没有可透露的信息。"
        return "💡 提示 2/4：" + "；".join(parts) + "。"
    if level == 2:
        parts = []
        if "hometown" not in hidden:
            ht = ans.get("hometown") or "不详"
            st = ans.get("hometown_state") or "不详"
            parts.append(f"籍贯【{ht}】（所属州：{st}）")
        if "clan" not in hidden:
            parts.append(f"氏族【{ans['clan']}】")
        if not parts:
            return "💡 提示 3/4：本局籍贯、氏族均被随机隐藏，没有可透露的信息。"
        return "💡 提示 3/4：" + "，".join(parts) + "。"
    parts = []
    if "ending" not in hidden:
        parts.append(f"结局【{ans['ending']}】")
    if "events" not in hidden:
        evs = ans.get("events") or []
        ev_txt = f"参与过 {len(evs)} 个著名事件（如 {evs[0]}）" if evs else "没有记录著名事件"
        parts.append(ev_txt)
    parts.append(f"名字共 {len(ans['name'])} 个字，首字为【{ans['name'][0]}】")
    return "💡 提示 4/4：" + "，".join(parts) + "。"

def _answer_brief(ans):
    b, d = _year_text(ans, "birth", "?"), _year_text(ans, "death", "?")
    span = f"{b}—{d}"
    return (f"{ans['name']}（{_faction_text(ans)} / {ans['identity']} / {ans['gender']}，{span}，"
            f"{ans.get('hometown', '不详')}，结局：{ans.get('ending', '不详')}）")

# ==================== 插件主体 ====================

class SanguoGuessPlugin:
    """猜三国人物：群聊全群共用一局，私聊每人独立一局"""

    _SUB_ALIASES = {
        "帮助": "help", "help": "help", "玩法": "help", "教学": "help", "教程": "help", "怎么玩": "help",
        "提示": "hint", "hint": "hint",
        "结束": "giveup", "放弃": "giveup", "公布答案": "giveup", "giveup": "giveup",
        "换一题": "restart", "换题": "restart", "重开": "restart", "restart": "restart",
        "开始": "start", "开局": "start", "start": "start", "再来": "start", "再来一局": "start",
    }

    def __init__(self, sender: MessageSender):
        self._sender = sender
        self._sessions = {}
        self._lock = threading.Lock()
        _load_data()

    def register(self, router: CommandRouter) -> None:
        router.register(
            PRIMARY_NAMES,
            self.cmd_entry,
            description="猜三国人物（历史版默认/游戏版，可加数字随机禁用列，子指令：教学/提示/结束/换一题）",
        )

    @staticmethod
    def _session_key(ctx: CommandContext):
        if ctx.is_group:
            return ("g", ctx.group_id)
        return ("p", ctx.user_id)

    def _is_command_name(self, text: str) -> bool:
        head = text.strip().split(" ", 1)[0].lower()
        return head in {n.lower() for n in PRIMARY_NAMES}

    @staticmethod
    def _parse_config(tokens):
        """解析版本/难度/禁用列数 token，返回 (version, difficulty, ban_count, unrecognized)"""
        version = None
        difficulty = None
        ban_count = None
        unknown = []
        for tok in tokens:
            t = unicodedata.normalize("NFKC", tok).strip().lower()
            if not t:
                continue
            if t in VERSION_ALIASES:
                version = VERSION_ALIASES[t]
            elif t in DIFF_ALIASES:
                difficulty = DIFF_ALIASES[t]
            elif re.fullmatch(r"\d+(?:列|个)?", t):
                ban_count = int(re.match(r"\d+", t).group(0))
            else:
                unknown.append(tok)
        return version, difficulty, ban_count, unknown

    def cmd_entry(self, ctx: CommandContext) -> None:
        args = ctx.get_args().strip()
        if not args:
            self.cmd_start(ctx)
            return
        parts = args.split()
        first = parts[0].lower()
        action = self._SUB_ALIASES.get(first)
        if action == "help":
            self._sender.reply(ctx, HELP_TEXT)
            return
        if action == "hint":
            self.cmd_hint(ctx)
            return
        if action == "giveup":
            self.cmd_giveup(ctx)
            return
        if action in ("start", "restart"):
            version, diff, ban, unknown = self._parse_config(parts[1:])
            if unknown:
                self._sender.reply(ctx, f"看不懂「{' '.join(unknown)}」，可用：历史 / 游戏，简单 / 普通 / 困难 / 超难，或加数字禁用列（如 3）。")
                return
            key = self._session_key(ctx)
            with self._lock:
                cur = self._sessions.get(key) or {}
                has_session = key in self._sessions
            if action == "start" and has_session:
                # 对局进行中：普通开局指令不能顶掉当前局，必须用 换一题 / 重开
                self.cmd_start(ctx)
                return
            version = version or cur.get("version") or "history"
            diff = diff or cur.get("difficulty") or "normal"
            ban_count = ban if ban is not None else cur.get("ban_count", 0)
            max_ban = len(_cols_for_version(version))
            if ban_count > max_ban:
                self._sender.reply(ctx, f"本局最多只能随机禁用 {max_ban} 列（数字范围 0~{max_ban}）。")
                return
            prefix = "🔄 已换一题！" if action == "restart" else "🎯 新的一局开始！"
            self._start_round(ctx, version=version, difficulty=diff, ban_count=ban_count, announce_prefix=prefix)
            return
        # 纯配置参数：如 猜三国 困难 / 猜三国 游戏 / 猜三国 困难 3
        version, diff, ban, unknown = self._parse_config(parts)
        if (version or diff or ban is not None):
            if unknown:
                self._sender.reply(ctx, f"看不懂「{' '.join(unknown)}」，可用：历史 / 游戏，简单 / 普通 / 困难 / 超难，或加数字禁用列（如 3）。")
                return
            key = self._session_key(ctx)
            with self._lock:
                cur = self._sessions.get(key) or {}
                has_session = key in self._sessions
            if has_session:
                # 对局进行中不允许用配置指令直接顶掉，只能 换一题 / 重开
                self.cmd_start(ctx)
                return
            version = version or cur.get("version") or "history"
            diff = diff or cur.get("difficulty") or "normal"
            ban_count = ban if ban is not None else cur.get("ban_count", 0)
            max_ban = len(_cols_for_version(version))
            if ban_count > max_ban:
                self._sender.reply(ctx, f"本局最多只能随机禁用 {max_ban} 列（数字范围 0~{max_ban}）。")
                return
            self._start_round(ctx, version=version, difficulty=diff, ban_count=ban_count)
            return
        # 其余当猜测；兼容「猜三国 猜 曹操」
        name = args
        if name.startswith("猜"):
            name = name[1:].strip()
        self._do_guess(ctx, name)

    # ==================== 消息钩子 ====================

    def handle_message(self, ctx: CommandContext) -> bool:
        text = ctx.command_text.strip()
        if not text or "[CQ:" in text:
            return False
        if self._is_command_name(text):
            return False
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.get(key)
        if not session:
            return False
        char, candidates = lookup_character(text)
        if char is None:
            if candidates:
                self._reply_candidates(ctx, text, candidates)
                return True
            return False
        self._apply_guess(ctx, char)
        return True

    def _reply_candidates(self, ctx, query, candidates):
        names = "\n".join(f"  {i}. {c['name']}" + (f"（{_faction_text(c)}）" if _factions(c) else "")
                          for i, c in enumerate(candidates[:8], 1))
        self._sender.reply(ctx, f"「{query}」匹配到多个人物，请写得更具体：\n{names}")

    # ==================== 子指令 ====================

    def cmd_start(self, ctx: CommandContext) -> None:
        key = self._session_key(ctx)
        with self._lock:
            existing = self._sessions.get(key)
            records = list(existing["guesses"]) if existing else None
            existing_version = existing.get("version", "history") if existing else "history"
            existing_diff = existing.get("difficulty", "normal") if existing else "normal"
            existing_hidden = list(existing.get("hidden_cols", [])) if existing else []
            existing_ban = existing.get("ban_count", 0) if existing else 0
            guess_count = len(existing["guesses"]) if existing else 0
        if existing:
            who = "本群" if ctx.is_group else "你"
            ver = VERSION_LABELS.get(existing_version, "历史版")
            diff = DIFF_LABELS.get(existing_diff, "普通")
            ban_txt = ""
            if existing_hidden:
                ban_txt = f"，随机禁用 {existing_ban} 列：{_hidden_labels(existing_hidden, existing_version)}"
            self._sender.reply(
                ctx,
                f"{who}还有一局进行中（已猜 {guess_count} 次，{ver} / {diff}{ban_txt}）。\n"
                "对局进行中不能用开局指令重新开局；直接发人物名继续猜。\n"
                "「猜三国 提示」看提示，「猜三国 结束」放弃；"
                "要重开请用「猜三国 换一题」，或「猜三国 换一题 游戏 困难 3」切换版本/难度/禁用列并重开。",
            )
            if records:
                self._send_board(ctx, key, records, existing_version, existing_hidden)
            return
        self._start_round(ctx)

    def _start_round(self, ctx: CommandContext, version="history", difficulty="normal",
                     ban_count=0, announce_prefix="🎯 新的一局开始！"):
        chars = _load_data()
        limit = DIFF_LIMIT.get(difficulty, 300)
        pool = [c for c in chars if c.get("rank", 9999) <= limit]
        if not pool:
            pool = chars
        version = version if version in VERSION_LABELS else "history"
        max_ban = len(_cols_for_version(version))
        try:
            ban_count = int(ban_count)
        except (TypeError, ValueError):
            ban_count = 0
        ban_count = max(0, min(ban_count, max_ban))
        key = self._session_key(ctx)
        with self._lock:
            last_id = (self._sessions.get(key) or {}).get("answer", {}).get("id")
        candidates = [c for c in pool if c["id"] != last_id] or pool
        answer = random.choice(candidates)
        hidden_cols = _pick_hidden_cols(version, ban_count, answer)
        with self._lock:
            self._sessions[key] = {
                "answer": answer,
                "guesses": [],
                "hint_level": 0,
                "version": version,
                "difficulty": difficulty,
                "ban_count": len(hidden_cols),
                "hidden_cols": hidden_cols,
                "starter_id": ctx.user_id,
                "starter_name": ctx.sender_nickname or "",
                "started": time.time(),
            }
        who = "本群成员都可以一起猜" if ctx.is_group else "请猜一位三国人物"
        if hidden_cols:
            hidden_line = f"本局随机禁用 {len(hidden_cols)} 列（优先隐藏该人物无资料的列；反馈表和提示中都不显示）：{_hidden_labels(hidden_cols, version)}\n"
        else:
            hidden_line = "本局未禁用列（加数字可随机禁用若干列，如「猜三国 3」）\n"
        self._sender.reply(
            ctx,
            f"{announce_prefix}{who}。\n"
            f"版本：{VERSION_LABELS.get(version, version)}　难度：{DIFF_LABELS.get(difficulty, difficulty)}（候选 {len(pool)} 人）\n"
            f"{hidden_line}"
            "直接发送人物名即可（姓名/字/常见别名都行，如 曹操 / 孔明 / 云长 / 孟德）；\n"
            "发「猜三国 提示」拿提示，「猜三国 教学」看玩法；「结束猜测」可随时终止；\n"
            "切换版本/难度/禁用列：猜三国 游戏 / 历史 / 简单 / 普通 / 困难 / 超难 / 数字（如 猜三国 3）。",
        )

    def cmd_hint(self, ctx: CommandContext) -> None:
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.get(key)
            if not session:
                msg = ("本群还没有开始对局" if ctx.is_group else "你还没有开始对局") + "，发送「猜三国」开始一局。"
                ans, level, version, hidden = None, 0, "history", []
            else:
                ans = session["answer"]
                level = session["hint_level"]
                version = session.get("version", "history")
                hidden = list(session.get("hidden_cols", []))
                session["hint_level"] = level + 1
                msg = None
        if msg:
            self._sender.reply(ctx, msg)
            return
        if level >= 4:
            self._sender.reply(ctx, "没有更多提示了，发送「猜三国 结束」可以直接看答案。")
            return
        self._sender.reply(ctx, _hint_text(ans, level, version, hidden))

    def end_session(self, ctx: CommandContext) -> bool:
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.pop(key, None)
        if not session:
            return False
        ans = session["answer"]
        extra = f"共猜了 {len(session['guesses'])} 次。" if session["guesses"] else ""
        self._sender.reply(ctx, f"🏳️ 已结束本局，答案是【{_answer_brief(ans)}】。{extra}\n发送「猜三国」再来一局。")
        return True

    def cmd_giveup(self, ctx: CommandContext) -> None:
        if not self.end_session(ctx):
            self._sender.reply(ctx, "本群现在没有进行中的对局。" if ctx.is_group else "你现在没有进行中的对局。")

    # ==================== 猜测处理 ====================

    def _do_guess(self, ctx: CommandContext, query: str) -> None:
        query = (query or "").strip()
        if not query:
            self._sender.reply(ctx, "请在指令后面加上人物名，例如「猜三国 曹操」。")
            return
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.get(key)
        if not session:
            self._sender.reply(ctx, "本群还没有开始对局，发送「猜三国」开始一局。" if ctx.is_group
                               else "你还没有开始对局，发送「猜三国」开始一局。")
            return
        char, candidates = lookup_character(query)
        if char is None:
            if candidates:
                self._reply_candidates(ctx, query, candidates)
            else:
                self._sender.reply(ctx, f"没有找到叫「{query}」的三国人物……\n可以试试姓名、字或常见别名（如 诸葛亮 / 孔明 / 曹操 / 孟德）。")
            return
        self._apply_guess(ctx, char)

    def _apply_guess(self, ctx: CommandContext, guess: dict) -> None:
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.get(key)
            if not session:
                return
            answer = session["answer"]
            version = session.get("version", "history")
            hidden_cols = list(session.get("hidden_cols", []))
            if any(r["guess"]["id"] == guess["id"] for r in session["guesses"]):
                who = "本群" if ctx.is_group else "你这一局"
                dup_msg = f"{who}已经猜过【{guess['name']}】了，换一个试试。"
                snapshot = None
            else:
                feedback = compute_feedback(guess, answer, version)
                session["guesses"].append({
                    "guess": guess, "feedback": feedback,
                    "user_id": ctx.user_id, "user_name": ctx.sender_nickname or "",
                })
                won = guess["id"] == answer["id"]
                out_of_tries = len(session["guesses"]) >= MAX_GUESSES
                records = list(session["guesses"])
                snapshot = (records, won, out_of_tries, len(records), answer, hidden_cols)
                dup_msg = None
                if won or out_of_tries:
                    self._sessions.pop(key, None)
        if dup_msg:
            self._sender.reply(ctx, dup_msg)
            return
        records, won, out_of_tries, count, ans, hidden_cols = snapshot
        self._send_board(ctx, key, records, version, hidden_cols)
        guesser = ctx.sender_nickname or "群友"
        if won:
            prefix = f"🎉 {guesser} 猜中了！" if ctx.is_group else "🎉 猜中了！"
            self._sender.reply(ctx, f"{prefix}答案就是【{_answer_brief(ans)}】！\n共用了 {count} 次猜测。发送「猜三国」再来一局。")
        elif out_of_tries:
            self._sender.reply(ctx, f"❌ 已经猜了 {MAX_GUESSES} 次还没猜中，答案是【{_answer_brief(ans)}】。\n发送「猜三国」再来一局。")

    def _send_board(self, ctx: CommandContext, key, records, version="history", hidden_cols=None) -> bool:
        target = Target.from_data(ctx.raw_data)
        path = os.path.join(SG_DIR, f"guess_{key[0]}_{key[1]}.png")
        hidden = set(hidden_cols or [])
        try:
            render_board(records, path, version, hidden_cols=hidden_cols)
            self._sender.send_image(target, path)
            return True
        except Exception as exc:
            print(f"[sanguo_guess] 渲染失败: {exc}")
            labels = {c[1]: c[0] for c in _cols_for_version(version)}
            lines = []
            for rec in records:
                g, fb = rec["guess"], rec["feedback"]
                parts = []
                for k, cell in fb.items():
                    if k in hidden:
                        continue
                    parts.append(f"{labels.get(k, k)}={cell['text']}{cell.get('arrow','') or ''}{'×' if cell.get('cross') else ''}")
                lines.append(f"{g['name']}: " + " | ".join(parts))
            self._sender.reply(ctx, "\n".join(lines))
            return False
