"""怪物猎人猜怪（类 Pokédle 猜属性玩法）。

玩法：发送「猜怪猎」开始一局，然后直接发怪物名字猜测（或「猜怪猎 怪物名」）。
每次猜测返回一张图片反馈表：

    猜测 | 种类 | 自身属性 | 主弱点 | 状态异常 | 首次登场 | 标签

- 绿色：完全一致；黄色：有交集 / 数值接近；红色：不对
- 色盲友好：每个彩色格子右上角有形状标记（○=绿 △=黄 ×=红）
- 首次登场列附带 ↑（答案更晚）/ ↓（答案更早）

数据：newbot/assets/monster_hunter/data.json（279 只怪物，含大型怪物与全部小怪，跨作品合并；简单只出龙种 165 只，普通龙 + 其他大型 204 只，困难全部 279 只）。
群里全群共用一局（大家轮流猜同一只怪），私聊则每人独立一局。
"""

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
MH_DIR = os.path.join(_BASE_DIR, "assets", "monster_hunter")
DATA_PATH = os.path.join(MH_DIR, "data.json")

MAX_GUESSES = 15
YEAR_CLOSE_DIFF = 4  # 首次登场年份相差 <= 4 年算「接近」

# 指令名
PRIMARY_NAMES = ["猜怪猎", "猜怪物", "怪物猜猜", "猜龙"]

HELP_TEXT = (
    "🐉 怪物猎人猜怪\n"
    "发送「猜怪猎」开始一局，然后直接发怪物名字猜测\n"
    "（也可以「猜怪猎 火龙」这样带名字猜）\n"
    "每次猜测会返回一张反馈表：\n"
    "  绿=完全一致　黄=有交集/接近　红=不对\n"
    "  色盲友好：格子右上角 ○=绿 △=黄 ×=红\n"
    "  首次登场列带 ↑ 表示答案更晚、↓ 表示答案更早\n"
    "列：种类 / 自身属性 / 主弱点 / 状态异常 / 首次登场 / 标签\n"
    "例：猜「火龙」，反馈里「种类=飞龙种」绿，「首次登场=MH1 2004」会带 ↑ 说明答案更晚\n"
    "难度选择：\n"
    "  猜怪猎 简单 —— 只出龙（大型龙种，165 只，默认）\n"
    "  猜怪猎 普通 —— 龙 + 其他大型（不含小怪，165 + 39 = 204 只）\n"
    "  猜怪猎 困难 —— 所有怪物（龙种 165 + 其他大型 39 + 小怪 75：草食种/鸟龙种/牙兽种/甲虫种/翼龙种等，共 279 只）\n"
    "子指令：\n"
    "  猜怪猎 教学 —— 查看玩法教学\n"
    "  猜怪猎 提示 —— 逐步给提示\n"
    "  猜怪猎 结束 —— 放弃并公布答案（也可以直接用统一指令「结束猜测」）\n"
    "  猜怪猎 换一题 —— 重新开一局（可接难度：猜怪猎 换一题 困难）\n"
    "每局最多猜 15 次；群里全群共用一局（大家轮流猜），私聊每人独立一局\n"
    "支持官方中文名、英文名、日文名和常见别名/简称\n"
    "不知道有哪些猜谜游戏？发送「猜xx提示」查看所有猜谜玩法与操作"
)

# ==================== 数据加载与查名 ====================

_PUNCT_RE = re.compile(r"[\s'’\-·.。()（）\[\]【】]")
_MEASURE_DRAW = ImageDraw.Draw(Image.new("RGB", (1, 1)))
_CACHE = {}
_CACHE_LOCK = threading.Lock()


def norm(text: str) -> str:
    """归一化名字：全角转半角、小写、去掉空格与标点"""
    s = unicodedata.normalize("NFKC", text or "").lower()
    s = _PUNCT_RE.sub("", s)
    return s


def _load_monsters():
    with _CACHE_LOCK:
        hit = _CACHE.get("monsters")
        if hit:
            return hit
    with open(DATA_PATH, encoding="utf-8") as f:
        monsters = json.load(f)["monsters"]
    with _CACHE_LOCK:
        _CACHE["monsters"] = monsters
    return monsters


def _build_index(monsters):
    """返回 (canonical_index, alias_index, substring_index)"""
    canonical = {}
    alias = {}
    for m in monsters:
        keys = {norm(m["name"]), norm(m.get("name_en", "")), norm(m.get("name_ja", "")), norm(m["id"])}
        for k in keys:
            if k:
                canonical.setdefault(k, m)
        for a in m.get("aliases", []):
            k = norm(a)
            if k:
                alias.setdefault(k, m)
    return canonical, alias


def lookup_monster(query: str):
    """解析玩家输入 → (monster, candidates)。

    - 唯一命中：返回 (monster, [])
    - 匹配多个：返回 (None, candidates)
    - 找不到：返回 (None, [])
    """
    monsters = _load_monsters()
    canonical, alias = _build_index(monsters)
    q = norm(query)
    if not q:
        return None, []
    # 1) 官方名 / 英文名 / 日文名 / id 精确
    if q in canonical:
        return canonical[q], []
    # 2) 别名精确
    if q in alias:
        return alias[q], []
    # 3) 子串模糊：玩家输入是名字/别名的一部分，或名字包含玩家输入
    matched = []
    for m in monsters:
        names = [m["name"], m.get("name_en", ""), m.get("name_ja", "")] + m.get("aliases", [])
        for n in names:
            nn = norm(n)
            if not nn:
                continue
            if q in nn or (len(nn) >= 2 and nn in q):
                if m not in matched:
                    matched.append(m)
                break
    if len(matched) == 1:
        return matched[0], []
    return None, matched[:8]


# ==================== 反馈计算 ====================

def _set_color(guess_vals, answer_vals) -> str:
    g, a = set(guess_vals), set(answer_vals)
    if g == a:
        return "green"
    if g & a:
        return "yellow"
    return "red"


def _join(vals, empty="无") -> str:
    vals = list(vals)
    if not vals:
        return empty
    if len(vals) >= 4:
        return "全属性"
    return "/".join(vals)


def compute_feedback(guess: dict, answer: dict) -> dict:
    """按列计算颜色与展示文本。

    返回：{"species": {color,text}, "elements": {...}, "weaknesses": {...},
           "ailments": {...}, "first_game": {color, text, year, arrow}, "tags": {...}}
    缺失值：不隐藏猜测值，灰色格内显示猜测值并画 ×、不带箭头。
    """
    def cross(text):
        return {"color": "gray", "text": text if text else "不详", "arrow": "", "cross": True}

    gs, as_ = guess.get("species"), answer.get("species")
    if not gs or not as_:
        species_fb = cross(gs)
    else:
        species_fb = {"color": "green" if gs == as_ else "red", "text": gs}

    set_fbs = {}
    for key, empty in (("elements", "无属性"), ("weaknesses", "无弱点"),
                       ("ailments", "无异常"), ("tags", "无")):
        gv, av = guess.get(key) or [], answer.get(key) or []
        if not gv or not av:
            set_fbs[key] = cross("" if not gv else (_join(gv) if empty != "无" else "/".join(gv)))
        else:
            set_fbs[key] = {
                "color": _set_color(gv, av),
                "text": _join(gv) if empty != "无" else "/".join(gv),
            }

    gfg, afg = guess.get("first_game"), answer.get("first_game")
    gy, ay = guess.get("debut_year"), answer.get("debut_year")
    if not gfg or not afg or gy is None or ay is None:
        first_fb = cross(gfg)
        first_fb["year"] = gy
    else:
        year_diff = ay - gy
        if year_diff == 0:
            first_color = "green"
        elif abs(year_diff) <= YEAR_CLOSE_DIFF:
            first_color = "yellow"
        else:
            first_color = "red"
        first_fb = {
            "color": first_color,
            "text": gfg,
            "year": gy,
            "arrow": "↑" if year_diff > 0 else ("↓" if year_diff < 0 else ""),
        }

    result = {
        "species": species_fb,
        "first_game": first_fb,
        "tags": set_fbs["tags"],
    }
    for key in ("elements", "weaknesses", "ailments"):
        result[key] = set_fbs[key]
    return result


# ==================== 图片渲染 ====================

HEADERS = ["猜测", "种类", "自身属性", "主弱点", "状态异常", "首次登场", "标签"]
COL_WIDTHS = [172, 86, 112, 104, 200, 138, 136]
COL_KEYS = [None, "species", "elements", "weaknesses", "ailments", "first_game", "tags"]

COLORS = {
    "green": ((178, 224, 184), (38, 52, 40)),
    "yellow": ((251, 226, 178), (66, 50, 22)),
    "red": ((247, 196, 192), (74, 34, 34)),
}
NAME_BG = (242, 243, 246)
NAME_FG = (34, 38, 46)
HEADER_BG = (52, 58, 70)
HEADER_FG = (255, 255, 255)
BOARD_BG = (248, 249, 251)
GAP = 6
PAD = 16
HEADER_H = 46
ROW_H = 58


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
    cx, cy = x1 - 14, y0 + 14
    r = 4.5
    # 先铺一块和格子同色的小底，避免压到文字
    draw.rounded_rectangle((cx - 8, cy - 8, cx + 8, cy + 8), radius=5, fill=bg)
    if color == "green":
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=fg, width=2)
    elif color == "yellow":
        pts = [(cx, cy - r - 1), (cx - r - 1, cy + r - 1), (cx + r + 1, cy + r - 1)]
        draw.line(pts + [pts[0]], fill=fg, width=2, joint="curve")
    else:
        draw.line((cx - r, cy - r, cx + r, cy + r), fill=fg, width=2)
        draw.line((cx - r, cy + r, cx + r, cy - r), fill=fg, width=2)


def render_board(records, path: str) -> str:
    """把本局所有猜测记录画成图片。records: [{"guess": monster, "feedback": {...}}]"""
    width = PAD * 2 + sum(COL_WIDTHS) + GAP * (len(COL_WIDTHS) - 1)
    height = PAD * 2 + HEADER_H + GAP + len(records) * (ROW_H + GAP) - GAP
    image = Image.new("RGB", (width, height), BOARD_BG)
    draw = ImageDraw.Draw(image)
    header_font = _font(19, bold=True)
    body_font = _font(16)
    name_font = _font(17, bold=True)
    small_font = _font(15)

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
        # 猜测名称列：纯白/浅灰，不着色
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
            draw.rounded_rectangle((x, y, x + col_w, y + ROW_H), radius=10, fill=bg)
            if key == "first_game":
                line1 = cell["text"]
                if cell.get("cross"):
                    line1 = f"{line1} ×"
                    lines = _wrap(line1, body_font, col_w - 12)
                    _draw_lines(draw, (x, y, x + col_w, y + ROW_H), lines,
                                [body_font] * len(lines), fg)
                else:
                    line2 = f"{cell['year']} {cell['arrow']}".strip()
                    _draw_lines(draw, (x, y, x + col_w, y + ROW_H), [line1, line2],
                                [body_font, small_font], fg)
            else:
                text = cell["text"]
                if cell.get("cross"):
                    text = f"{text} ×"
                lines = _wrap(text, body_font, col_w - 12)
                if len(lines) > 2:
                    # 超过两行时自动缩小字号
                    tiny = _font(13)
                    lines = _wrap(text, tiny, col_w - 10)[:3]
                    _draw_lines(draw, (x, y, x + col_w, y + ROW_H), lines, [tiny] * len(lines), fg)
                else:
                    _draw_lines(draw, (x, y, x + col_w, y + ROW_H), lines,
                                [body_font] * len(lines), fg)
            if cell.get("cross"):
                _draw_marker(draw, (x, y, x + col_w, y + ROW_H), bg, (178, 54, 54), "red")
            else:
                _draw_marker(draw, (x, y, x + col_w, y + ROW_H), bg, fg, cell["color"])
            x += col_w + GAP
        y += ROW_H + GAP

    os.makedirs(os.path.dirname(path), exist_ok=True)
    image.save(path)
    return path


# ==================== 插件主体 ====================

class MonsterHunterGuessPlugin:
    """怪物猎人猜怪：群聊里全群共用一局，私聊里每人独立一局"""

    _SUB_ALIASES = {
        "帮助": "help", "help": "help", "玩法": "help",
        "教学": "help", "教程": "help", "tutorial": "help", "怎么玩": "help",
        "提示": "hint", "hint": "hint",
        "结束": "giveup", "放弃": "giveup", "公布答案": "giveup", "giveup": "giveup",
        "换一题": "restart", "换题": "restart", "重开": "restart", "restart": "restart",
        "开始": "start", "start": "start", "再来": "start", "再来一局": "start",
    }
    _DIFFICULTY_ALIASES = {
        "简单": "easy", "简单难度": "easy", "simple": "easy", "只出龙": "easy",
        "普通": "normal", "普通难度": "normal", "normal": "normal", "大型": "normal", "只出大型": "normal",
        "困难": "hard", "困难难度": "hard", "hard": "hard", "全部": "hard", "所有": "hard", "全怪物": "hard",
    }
    _DIFFICULTY_LABELS = {
        "easy": "简单（只出龙）",
        "normal": "普通（龙 + 其他大型）",
        "hard": "困难（所有怪物，含小怪）",
    }

    def __init__(self, sender: MessageSender):
        self._sender = sender
        self._sessions = {}  # ("g", 群号) 或 ("p", QQ号) -> session
        self._lock = threading.Lock()
        _load_monsters()

    # ==================== 注册与入口 ====================

    def register(self, router: CommandRouter) -> None:
        router.register(
            PRIMARY_NAMES,
            self.cmd_entry,
            description="怪物猎人猜怪（子指令：教学/提示/结束/换一题）",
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
        diff = self._DIFFICULTY_ALIASES.get(args.strip().lower())
        if diff:
            self._start_round(ctx, difficulty=diff)
            return
        if action == "start":
            if rest:
                if rest.lower() not in self._DIFFICULTY_ALIASES:
                    self._sender.reply(ctx, f"看不懂难度「{rest}」，可选：简单（只出龙）/ 普通（龙 + 其他大型）/ 困难（所有怪物）")
                    return
                self._start_round(ctx, difficulty=self._DIFFICULTY_ALIASES[rest.lower()])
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
            d = None
            if rest:
                if rest.lower() not in self._DIFFICULTY_ALIASES:
                    self._sender.reply(ctx, f"看不懂难度「{rest}」，可选：简单（只出龙）/ 普通（龙 + 其他大型）/ 困难（所有怪物）")
                    return
                d = self._DIFFICULTY_ALIASES[rest.lower()]
            self._start_round(ctx, announce_prefix="🔄 已换一题！", difficulty=d)
            return

        # 其余都当作猜测：支持「猜怪猎 猜 火龙」写法
        name = args
        if name.startswith("猜"):
            name = name[1:].strip()
        self._do_guess(ctx, name)

    # ==================== 消息钩子：直接输入怪物名 ====================

    def handle_message(self, ctx: CommandContext) -> bool:
        """主循环在指令路由前调用：有进行中的对局时，直接把怪物名消息当作猜测。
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
        monster, candidates = lookup_monster(text)
        if monster is None:
            return False  # 不是唯一怪物名，放行走正常聊天
        self._apply_guess(ctx, monster)
        return True

    # ==================== 子指令实现 ====================

    def cmd_start(self, ctx: CommandContext) -> None:
        key = self._session_key(ctx)
        with self._lock:
            existing = self._sessions.get(key)
            records = list(existing["guesses"]) if existing else None
        if existing:
            who = "本群" if ctx.is_group else "你"
            diff_label = self._DIFFICULTY_LABELS.get(existing.get("difficulty", "easy"), "简单（只出龙）")
            self._sender.reply(
                ctx,
                f"{who}还有一局进行中（已猜 {len(existing['guesses'])} 次，难度：{diff_label}）。\n"
                "直接发怪物名继续猜；发送「猜怪猎 提示」看提示，"
                "「猜怪猎 结束」或「结束猜测」放弃，「猜怪猎 换一题」重开；"
                "可发「猜怪猎 简单 / 普通 / 困难」切换难度重开。",
            )
            if records:
                self._send_board(ctx, key, records)
            return
        self._start_round(ctx)

    @staticmethod
    def _difficulty_pool(monsters, difficulty: str):
        if difficulty == "hard":
            return list(monsters)
        non_small = [m for m in monsters if "小怪" not in (m.get("tags") or [])]
        if difficulty == "normal":
            return non_small or list(monsters)
        dragons = [m for m in non_small if str(m.get("species", "")).endswith("龙种")]
        return dragons or list(monsters)

    def _start_round(self, ctx: CommandContext, announce_prefix: str = "🎯 新的一局开始！",
                     difficulty=None):
        monsters = _load_monsters()
        key = self._session_key(ctx)
        with self._lock:
            existing = self._sessions.get(key)
            last_id = (existing or {}).get("answer", {}).get("id")
            if difficulty is None:
                difficulty = (existing or {}).get("difficulty") or "easy"
        base_pool = self._difficulty_pool(monsters, difficulty)
        pool = [m for m in base_pool if m["id"] != last_id] or base_pool
        answer = random.choice(pool)
        with self._lock:
            self._sessions[key] = {
                "answer": answer,
                "guesses": [],
                "hint_level": 0,
                "difficulty": difficulty,
                "starter_id": ctx.user_id,
                "starter_name": ctx.sender_nickname or "",
                "started": time.time(),
            }
        who = "本群成员都可以一起猜" if ctx.is_group else "请猜一只怪物猎人怪物"
        diff_label = self._DIFFICULTY_LABELS.get(difficulty, "简单（只出龙）")
        self._sender.reply(
            ctx,
            f"{announce_prefix}{who}。\n"
            f"难度：{diff_label}（候选 {len(base_pool)} 只）\n"
            "直接发送怪物名字即可（中文/英文/日文/常见别名都行）；\n"
            "例：火龙、轰龙、迅龙、野猪王 …\n"
            "发送「猜怪猎 提示」获取提示，「猜怪猎 教学」查看玩法；「结束猜测」可随时终止本局。",
        )

    def cmd_hint(self, ctx: CommandContext) -> None:
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.get(key)
            if not session:
                msg = ("本群还没有开始对局" if ctx.is_group else "你还没有开始对局") + \
                      "，发送「猜怪猎」开始一局。"
            else:
                ans = session["answer"]
                level = session["hint_level"]
                session["hint_level"] = level + 1
                msg = None
        if msg:
            self._sender.reply(ctx, msg)
            return
        if level == 0:
            self._sender.reply(
                ctx,
                f"💡 提示 1/3：种类是【{ans['species']}】，"
                f"首次登场是【{ans['first_game']}（{ans['debut_year']} 年）】，"
                f"名字共 {len(ans['name'])} 个字。",
            )
        elif level == 1:
            elems = "、".join(ans["elements"]) or "无"
            ails = "、".join(ans["ailments"]) or "无"
            self._sender.reply(
                ctx,
                f"💡 提示 2/3：自身属性【{elems}】，"
                f"主弱点【{'、'.join(ans['weaknesses'])}】，"
                f"状态异常【{ails}】。",
            )
        elif level == 2:
            self._sender.reply(
                ctx,
                f"💡 提示 3/3：标签包含【{'、'.join(ans['tags'])}】，"
                f"名字以「{ans['name'][0]}」开头。",
            )
        else:
            self._sender.reply(ctx, "没有更多提示了，发送「猜怪猎 结束」可以直接看答案。")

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
            f"🏳️ 已结束本局，答案是【{ans['name']}】（{ans['species']}，"
            f"首次登场 {ans['first_game']} {ans['debut_year']}）。{extra}\n"
            "发送「猜怪猎」再来一局。",
        )
        return True

    def cmd_giveup(self, ctx: CommandContext) -> None:
        if not self.end_session(ctx):
            self._sender.reply(ctx, "本群现在没有进行中的对局。" if ctx.is_group else "你现在没有进行中的对局。")

    # ==================== 猜测处理 ====================

    def _do_guess(self, ctx: CommandContext, query: str) -> None:
        query = (query or "").strip()
        if not query:
            self._sender.reply(ctx, "请在指令后面加上怪物名字，例如「猜怪猎 火龙」。")
            return
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.get(key)
        if not session:
            self._sender.reply(
                ctx,
                "本群还没有开始对局，发送「猜怪猎」开始一局。" if ctx.is_group
                else "你还没有开始对局，发送「猜怪猎」开始一局。",
            )
            return
        monster, candidates = lookup_monster(query)
        if monster is None:
            if candidates:
                names = "\n".join(f"  · {m['name']}" for m in candidates[:6])
                self._sender.reply(ctx, f"「{query}」匹配到多只怪物，请写得更具体：\n{names}")
            else:
                self._sender.reply(
                    ctx,
                    f"没有找到叫「{query}」的怪物……\n"
                    "可以试试官方中文名、英文名、日文名或常见别名（如 火龙 / 雄火龙 / Rathalos）。",
                )
            return
        self._apply_guess(ctx, monster)

    def _apply_guess(self, ctx: CommandContext, monster: dict) -> None:
        key = self._session_key(ctx)
        with self._lock:
            session = self._sessions.get(key)
            if not session:
                return
            answer = session["answer"]
            if any(r["guess"]["id"] == monster["id"] for r in session["guesses"]):
                who = "本群" if ctx.is_group else "你这一局"
                dup_msg = f"{who}已经猜过【{monster['name']}】了，换一只试试。"
                session_snapshot = None
            else:
                feedback = compute_feedback(monster, answer)
                session["guesses"].append({
                    "guess": monster,
                    "feedback": feedback,
                    "user_id": ctx.user_id,
                    "user_name": ctx.sender_nickname or "",
                })
                won = monster["id"] == answer["id"]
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
                f"{prefix}答案就是【{ans['name']}】（{ans['species']}，"
                f"首次登场 {ans['first_game']} {ans['debut_year']}）！\n"
                f"共用了 {count} 次猜测。发送「猜怪猎」再来一局。",
            )
        elif out_of_tries:
            self._sender.reply(
                ctx,
                f"❌ 已经猜了 {MAX_GUESSES} 次还没猜中，答案是【{ans['name']}】"
                f"（{ans['species']}，首次登场 {ans['first_game']} {ans['debut_year']}）。\n"
                "发送「猜怪猎」再来一局。",
            )

    def _send_board(self, ctx: CommandContext, key, records) -> bool:
        target = Target.from_data(ctx.raw_data)
        path = os.path.join(MH_DIR, f"guess_{key[0]}_{key[1]}.png")
        try:
            render_board(records, path)
            self._sender.send_image(target, path)
            return True
        except Exception as exc:
            print(f"[MonsterHunterGuess] render failed: {exc}")
            self._sender.reply(ctx, "反馈图生成失败，请稍后再试。")
            return False
