"""卡牌抽卡（群聊版）。

玩法与网页版卡牌游戏一致：免费卡包、毛线球买包、开包、重复转毛线球、仓库收集。
区别是群聊里不播开包动画，直接把抽到的卡合成一张图发出来。

指令（主指令：卡牌 / 卡包 / 抽卡包）：
    卡牌                     查看状态与提示
    卡牌 帮助                完整玩法
    卡牌 领包 [普通|大|稀有|全部]   领取已刷新的免费卡包（默认全部）
    卡牌 买包 <普通|大|稀有> [数量] 用毛线球买卡包
    卡牌 开包 <普通|大|稀有>  开一个卡包，发结果图
    卡牌 一键全开             把所有卡包合起来开（单图最多 4×5=20 张，超出的卡包保留）
    卡牌 仓库 [稀有度] [页码]  查看已收集卡牌（每页 4×5=20 张）
    卡牌 记录                最近开包记录
"""
import json
import os
import random
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from core.command_router import CommandContext, CommandRouter
from core.message_sender import MessageSender, Target

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # newbot/
_REPO_ROOT = os.path.dirname(_BASE_DIR)
PACK_ROOT = os.path.join(_REPO_ROOT, "web", "static", "pack", "packs")
DATA_DIR = os.path.join(_BASE_DIR, "assets", "cardgame")
# 与网页版共用同一份服务器存档：newbot/assets/cardgame/web_saves/<qq>.json
SAVE_DIR = os.path.join(DATA_DIR, "web_saves")
LEGACY_STATE_PATH = os.path.join(DATA_DIR, "players.json")
OUT_DIR = os.path.join(DATA_DIR, "out")

RARITY_ORDER = ["普通", "稀有", "史诗", "辉煌", "传说", "璀璨"]
RARITY = {
    "普通": {"key": "common", "stars": 1, "weight": 70.0, "yarn": 1, "rgb": (176, 188, 203)},
    "稀有": {"key": "fine", "stars": 2, "weight": 28.889, "yarn": 2, "rgb": (92, 200, 255)},
    "史诗": {"key": "rare", "stars": 3, "weight": 1.0, "yarn": 4, "rgb": (177, 151, 252)},
    "辉煌": {"key": "epic", "stars": 4, "weight": 0.1, "yarn": 8, "rgb": (255, 179, 71)},
    "传说": {"key": "legendary", "stars": 5, "weight": 0.01, "yarn": 16, "rgb": (255, 224, 102)},
    "璀璨": {"key": "mythic", "stars": 6, "weight": 0.001, "yarn": 32, "rgb": (240, 171, 252)},
}
PACK_ORDER = ["normal", "big", "rare"]
PACKS = {
    "normal": {"name": "普通卡包", "count": 1, "price": 120, "free": 5 * 60 * 1000, "min": None},
    "big": {"name": "大卡包", "count": 3, "price": 300, "free": 15 * 60 * 1000, "min": None},
    "rare": {"name": "稀有卡包", "count": 1, "price": 300, "free": 15 * 60 * 1000, "min": "稀有"},
}
FREE_CAP = 3
MAX_CARDS_PER_IMAGE = 20   # 4 列 × 5 行：单张图最多 20 张卡，再大就不清晰了
GRID_COLS = 4

_PACK_ALIASES = {
    "普通": "normal", "普通卡包": "normal", "normal": "normal", "n": "normal",
    "大": "big", "大卡包": "big", "大包": "big", "big": "big", "b": "big",
    "稀有": "rare", "稀有卡包": "rare", "稀有包": "rare", "rare": "rare", "r": "rare",
    "全部": "all", "全": "all", "一键": "all", "全开": "all", "一键全开": "all", "all": "all",
}
_SUB_ALIASES = {
    "帮助": "help", "help": "help", "玩法": "help", "说明": "help", "教学": "help",
    "状态": "status", "我的": "status", "info": "status",
    "领": "claim", "领包": "claim", "领取": "claim", "免费": "claim",
    "买": "buy", "买包": "buy", "购买": "buy",
    "开": "open", "开包": "open",
    "一键全开": "openall", "全开": "openall", "全部开": "openall", "openall": "openall",
    "仓库": "vault", "图鉴": "vault", "收藏": "vault", "我的卡牌": "vault", "vault": "vault",
    "记录": "history", "历史": "history", "history": "history",
}

HELP_TEXT = (
    "【卡牌抽卡 · 群聊版】\n"
    "免费卡包：普通每 5 分钟 1 个，大卡包/稀有卡包每 15 分钟 1 个，每种最多攒 3 个\n"
    "普通卡包：开 1 张卡\n"
    "大卡包：一次开 3 张卡\n"
    "稀有卡包：开 1 张稀有及以上卡牌\n"
    "重复卡牌自动变成毛线球：普通1 / 稀有2 / 史诗4 / 辉煌8 / 传说16 / 璀璨32\n"
    "概率：普通 70% / 稀有 28.889% / 史诗 1% / 辉煌 0.1% / 传说 0.01% / 璀璨 0.001%\n"
    "毛线球买包：普通 120 / 大 300 / 稀有 300\n"
    "指令：\n"
    "  卡牌 —— 查看自己的毛线球、卡包与免费包状态\n"
    "  卡牌 领包 [普通|大|稀有|全部] —— 领取已刷新的免费卡包（默认全部）\n"
    "  卡牌 买包 <普通|大|稀有> [数量] —— 用毛线球买卡包\n"
    "  卡牌 开包 <普通|大|稀有> —— 开一个卡包并发送结果图\n"
    "  卡牌 一键全开 —— 把所有卡包合在一起开；单张图最多 20 张（4×5），超出部分留在背包里\n"
    "  卡牌 仓库 [稀有度] [页码] —— 看已收集的卡牌（每页 20 张，可按稀有度/关键词筛选）\n"
    "  卡牌 记录 —— 最近开包记录\n"
    "示例：卡牌 领包 / 卡牌 开包 普通 / 卡牌 买包 大 2 / 卡牌 仓库 辉煌 1"
)

# ==================== 字体与卡图 ====================

_FONT_CACHE: Dict[Tuple[int, bool], Any] = {}
_SPRITE_CACHE: Dict[str, Image.Image] = {}
_SPRITE_LOCK = threading.Lock()


def _font(size: int, bold: bool = False):
    key = (size, bold)
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    candidates = []
    if bold:
        candidates += [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc"]
    else:
        candidates += [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]
    candidates += [
        r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\simsun.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    ]
    font = None
    for path in candidates:
        if not path or not os.path.exists(path):
            continue
        try:
            font = ImageFont.truetype(path, size)
            break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def _card_art(card: dict, size: int) -> Image.Image:
    """从雪碧图里裁出角色卡面（10×10 网格，每格 80×100，取上半方形）"""
    sprite_path = os.path.join(PACK_ROOT, card["pack"], card["sprite"])
    with _SPRITE_LOCK:
        sprite = _SPRITE_CACHE.get(sprite_path)
        if sprite is None:
            sprite = Image.open(sprite_path).convert("RGB")
            _SPRITE_CACHE[sprite_path] = sprite
    cw = sprite.width // 10
    ch = sprite.height // 10
    x = int(card["col"] * cw)
    y = int(card["row"] * ch)
    crop = sprite.crop((x, y, x + cw, y + cw))
    return crop.resize((size, size), Image.Resampling.LANCZOS)


def _fit_text(draw: ImageDraw.ImageDraw, text: str, font, max_w: float) -> str:
    text = str(text or "")
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text + "…"


# ==================== 图片渲染 ====================

_CELL_BODY_H = 128


def _draw_card_cell(base: Image.Image, draw: ImageDraw.ImageDraw, x: int, y: int,
                    w: int, card: dict, status_text: str = "",
                    status_color: Tuple[int, int, int] = (160, 160, 180)) -> int:
    h = w + _CELL_BODY_H
    meta = RARITY[card["rarity"]]
    color = meta["rgb"]
    draw.rounded_rectangle((x, y, x + w, y + h), radius=12,
                           fill=(26, 24, 42), outline=color, width=2)

    art_size = w - 4
    art = _card_art(card, art_size)
    mask = Image.new("L", (art_size, art_size), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((0, 0, art_size - 1, art_size - 1), radius=10, fill=255)
    md.rectangle((0, art_size // 2, art_size - 1, art_size - 1), fill=255)
    base.paste(art, (x + 2, y + 2), mask)

    # 稀有度角标
    pill = f"{card['rarity']} {'★' * meta['stars']}"
    pf = _font(12, bold=True)
    pw = draw.textlength(pill, font=pf)
    draw.rounded_rectangle((x + 8, y + 8, x + 8 + pw + 14, y + 30), radius=11,
                           fill=(10, 8, 20), outline=color, width=1)
    draw.text((x + 15, y + 11), pill, font=pf, fill=color)

    ty = y + w + 6
    name_f = _font(17, bold=True)
    draw.text((x + 10, ty), _fit_text(draw, card.get("name", ""), name_f, w - 20),
              font=name_f, fill=(245, 245, 250))

    src_f = _font(11)
    total_f = _font(18, bold=True)
    src = f"《{card['source']}》" if card.get("source") else "暂无作品"
    draw.text((x + 10, ty + 24), _fit_text(draw, src, src_f, w - 72),
              font=src_f, fill=(160, 160, 180))
    draw.text((x + w - 10, ty + 20), str(card.get("total", 0)),
              font=total_f, fill=color, anchor="ra")

    if status_text:
        sf = _font(12, bold=True)
        draw.text((x + 10, ty + 48), _fit_text(draw, status_text, sf, w - 20),
                  font=sf, fill=status_color)

    # 六维：两列三行
    stats = card.get("stats") or []
    label_f = _font(11)
    value_f = _font(12, bold=True)
    col_w = (w - 20) / 2
    for i, s in enumerate(stats[:6]):
        row, col = divmod(i, 2)
        sx = x + 10 + col * col_w
        sy = ty + 70 + row * 17
        label = str(s.get("label", ""))
        draw.text((sx, sy), label, font=label_f, fill=(150, 150, 172))
        lw = draw.textlength(label, font=label_f)
        draw.text((sx + lw + 4, sy - 1), str(s.get("value", 0)),
                  font=value_f, fill=(230, 230, 240))
    return h


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_w: float) -> List[str]:
    lines = []
    cur = ""
    for ch in str(text or ""):
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if draw.textlength(cur + ch, font=font) > max_w and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur or not lines:
        lines.append(cur)
    return lines


def render_cards_image(cards_info: List[dict], title: str, subtitle: str,
                       out_path: str) -> str:
    """把若干张卡渲染成一张图（最多 4×5=20 张）。cards_info 元素：
    {"card": card, "status": 文本, "color": (r,g,b)}
    """
    n = max(1, len(cards_info))
    if n == 1:
        card_w = 300
    elif n <= 4:
        card_w = 240
    else:
        card_w = 208
    cols = min(GRID_COLS, n)
    rows = (n + cols - 1) // cols
    gap = 12
    pad = 20
    cell_h = card_w + _CELL_BODY_H

    # 先测量标题/副标题高度
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    title_f = _font(24, bold=True)
    sub_f = _font(13)
    content_w = cols * card_w + (cols - 1) * gap
    width = pad * 2 + content_w
    sub_lines = _wrap_text(probe, subtitle, sub_f, content_w) if subtitle else []
    header_h = 8 + 34 + (len(sub_lines) * 19 + 6 if sub_lines else 0) + 10

    height = pad * 2 + header_h + rows * cell_h + (rows - 1) * gap
    img = Image.new("RGB", (width, height), (18, 16, 28))
    draw = ImageDraw.Draw(img)

    draw.text((pad, pad), _fit_text(draw, title, title_f, content_w),
              font=title_f, fill=(255, 224, 150))
    yy = pad + 8 + 34
    for line in sub_lines:
        draw.text((pad, yy), line, font=sub_f, fill=(190, 190, 208))
        yy += 19
    # 分隔线
    line_y = pad + header_h - 6
    draw.line((pad, line_y, width - pad, line_y), fill=(52, 46, 74), width=1)

    grid_top = pad + header_h
    for i, info in enumerate(cards_info):
        r, c = divmod(i, cols)
        x = pad + c * (card_w + gap)
        y = grid_top + r * (cell_h + gap)
        _draw_card_cell(img, draw, x, y, card_w, info["card"],
                        info.get("status", ""), info.get("color", (160, 160, 180)))

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    img.save(out_path, "JPEG", quality=90, optimize=True)
    return out_path


# ==================== 插件 ====================

class CardGamePlugin:
    def __init__(self, sender: MessageSender):
        self._sender = sender
        self._lock = threading.RLock()
        self._cards: Dict[str, dict] = {}
        self._by_rarity: Dict[str, List[dict]] = {r: [] for r in RARITY_ORDER}
        self._load_pool()
        self._migrate_legacy()

    # ---------- 数据加载 ----------

    def _load_pool(self) -> None:
        if not os.path.isdir(PACK_ROOT):
            print(f"[cardgame] 卡池目录不存在: {PACK_ROOT}")
            return
        for name in sorted(os.listdir(PACK_ROOT)):
            path = os.path.join(PACK_ROOT, name, "cards.json")
            if not os.path.isfile(path):
                continue
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                continue
            pack_id = data.get("pack") or name
            for c in data.get("cards") or []:
                rarity = c.get("rarity")
                if rarity not in RARITY:
                    continue
                im = c.get("image") or {}
                card = {
                    "id": c.get("id", ""),
                    "name": c.get("name", ""),
                    "source": c.get("source", ""),
                    "rarity": rarity,
                    "stats": c.get("stats") or [],
                    "total": c.get("total", 0),
                    "pack": pack_id,
                    "sprite": im.get("sprite") or "sprite-01.webp",
                    "col": int(im.get("col") or 0),
                    "row": int(im.get("row") or 0),
                }
                self._cards[card["id"]] = card
                self._by_rarity[rarity].append(card)

    def _user_path(self, qq: int) -> str:
        return os.path.join(SAVE_DIR, f"{int(qq)}.json")

    def _normalize_state(self, raw: Any, now: Optional[int] = None) -> dict:
        now = now if now is not None else int(time.time() * 1000)
        base = {
            "v": 1,
            "yarn": 0,
            "packs": {t: 0 for t in PACK_ORDER},
            "free": {
                "normal": now - PACKS["normal"]["free"],
                "big": now,
                "rare": now,
            },
            "owned": {},
            "history": [],
            "feedback": [],
        }
        if not isinstance(raw, dict):
            return base
        st = dict(raw)
        st["v"] = 1
        try:
            st["yarn"] = max(0, int(raw.get("yarn", 0) or 0))
        except (TypeError, ValueError):
            st["yarn"] = 0
        packs = raw.get("packs") if isinstance(raw.get("packs"), dict) else {}
        st["packs"] = {}
        for t in PACK_ORDER:
            try:
                st["packs"][t] = max(0, int(packs.get(t, 0) or 0))
            except (TypeError, ValueError):
                st["packs"][t] = 0
        free = raw.get("free") if isinstance(raw.get("free"), dict) else {}
        st["free"] = {}
        for t in PACK_ORDER:
            try:
                v = int(free.get(t) or 0)
            except (TypeError, ValueError):
                v = 0
            st["free"][t] = v if v > 0 else now
        owned = raw.get("owned") if isinstance(raw.get("owned"), dict) else {}
        st["owned"] = {str(k): 1 for k, v in owned.items() if v}
        hist = raw.get("history") if isinstance(raw.get("history"), list) else []
        st["history"] = hist[:20]
        fb = raw.get("feedback") if isinstance(raw.get("feedback"), list) else []
        st["feedback"] = fb[:60]
        return st

    def _write_state_file(self, path: str, st: dict) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"state": st, "updated_at": time.time()}, f, ensure_ascii=False)
        os.replace(tmp, path)

    def _migrate_legacy(self) -> None:
        """把旧版群聊存档 players.json 迁移到与网页共用的 web_saves/<qq>.json"""
        if not os.path.isfile(LEGACY_STATE_PATH):
            return
        try:
            with open(LEGACY_STATE_PATH, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            print(f"[cardgame] 读取旧群聊存档失败: {e}")
            return
        if not isinstance(data, dict):
            return
        migrated = 0
        for key, raw in data.items():
            if not str(key).isdigit():
                continue
            path = self._user_path(int(key))
            if os.path.exists(path):
                continue
            self._write_state_file(path, self._normalize_state(raw))
            migrated += 1
        try:
            os.replace(LEGACY_STATE_PATH, LEGACY_STATE_PATH + ".migrated")
        except OSError:
            pass
        print(f"[cardgame] 已迁移 {migrated} 份群聊旧存档到 web_saves")

    def _user(self, qq: int, now: Optional[int] = None) -> dict:
        """每次从磁盘读最新状态，保证网页版和群聊版看到的是同一份存档"""
        now = now if now is not None else int(time.time() * 1000)
        path = self._user_path(qq)
        raw = None
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    raw = data.get("state") if isinstance(data.get("state"), dict) else data
            except Exception as e:
                print(f"[cardgame] 读取存档失败 {qq}: {e}")
        return self._normalize_state(raw, now)

    def _save_user(self, qq: int, st: dict) -> None:
        self._write_state_file(self._user_path(qq), st)

    # ---------- 抽卡逻辑 ----------

    def _pick_rarity(self, min_label: Optional[str]) -> str:
        start = RARITY_ORDER.index(min_label) if min_label in RARITY_ORDER else 0
        keys = RARITY_ORDER[start:]
        total = sum(RARITY[k]["weight"] for k in keys)
        r = random.random() * total
        for k in keys:
            r -= RARITY[k]["weight"]
            if r <= 0:
                return k
        return keys[0]

    def _draw_card(self, min_label: Optional[str]) -> Optional[dict]:
        label = self._pick_rarity(min_label)
        lst = self._by_rarity.get(label) or []
        if not lst:
            for i in range(RARITY_ORDER.index(label) + 1, len(RARITY_ORDER)):
                nxt = self._by_rarity.get(RARITY_ORDER[i]) or []
                if nxt:
                    lst = nxt
                    break
        if not lst:
            all_cards = list(self._cards.values())
            return random.choice(all_cards) if all_cards else None
        return random.choice(lst)

    def _open_one_pack(self, st: dict, ptype: str, now: int) -> List[dict]:
        p = PACKS[ptype]
        results = []
        for _ in range(p["count"]):
            card = self._draw_card(p["min"])
            if not card:
                continue
            dup = int(st["owned"].get(card["id"], 0) or 0) > 0
            gain = RARITY[card["rarity"]]["yarn"] if dup else 0
            if dup:
                st["yarn"] = int(st.get("yarn", 0) or 0) + gain
            else:
                st["owned"][card["id"]] = 1
            results.append({"card": card, "dup": dup, "gain": gain})
        results.sort(key=lambda r: RARITY_ORDER.index(r["card"]["rarity"]))
        st["history"].insert(0, {
            "t": now,
            "type": ptype,
            "items": [
                {"n": r["card"]["name"], "r": r["card"]["rarity"],
                 "dup": r["dup"], "gain": r["gain"]}
                for r in results
            ],
        })
        if len(st["history"]) > 20:
            del st["history"][20:]
        return results

    @staticmethod
    def _free_available(st: dict, ptype: str, now: int) -> int:
        anchor = int(st["free"].get(ptype) or 0)
        if not anchor or anchor > now:
            return 0
        return min(FREE_CAP, int((now - anchor) // PACKS[ptype]["free"]))

    @staticmethod
    def _consume_free(st: dict, ptype: str, n: int, now: int) -> None:
        iv = PACKS[ptype]["free"]
        if n >= FREE_CAP:
            st["free"][ptype] = now
            return
        anchor = int(st["free"].get(ptype) or now)
        st["free"][ptype] = now - (((now - anchor) % iv + iv) % iv)

    @staticmethod
    def _fmt_left(ms: int) -> str:
        s = max(0, int((ms + 999) // 1000))
        h, m, sec = s // 3600, (s % 3600) // 60, s % 60
        return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"

    def _next_text(self, st: dict, ptype: str, now: int) -> str:
        n = self._free_available(st, ptype, now)
        if n >= FREE_CAP:
            return "已攒满"
        iv = PACKS[ptype]["free"]
        anchor = int(st["free"].get(ptype) or now)
        passed = ((now - anchor) % iv + iv) % iv
        return f"下个 {self._fmt_left(iv - passed)}"

    def _pack_inv_text(self, st: dict) -> str:
        return " · ".join(f"{PACKS[t]['name']}×{st['packs'].get(t, 0)}" for t in PACK_ORDER)

    # ---------- 指令入口 ----------

    def register(self, router: CommandRouter) -> None:
        router.register(
            ["卡牌", "卡包", "抽卡包", "cardgame"],
            self.cmd_entry,
            description="卡牌抽卡（群聊版）：领免费卡包/买包/开包/仓库/记录",
        )

    def cmd_entry(self, ctx: CommandContext) -> None:
        args = ctx.get_args().strip()
        if not args:
            self._cmd_status(ctx)
            return
        parts = args.split(None, 1)
        sub = _SUB_ALIASES.get(parts[0].lower(), "")
        rest = parts[1].strip() if len(parts) > 1 else ""
        if not sub:
            # 直接写「卡牌 普通」「卡牌 大」等，按开包处理
            if _PACK_ALIASES.get(parts[0].lower()) in PACK_ORDER:
                self._cmd_open(ctx, parts[0].lower())
                return
            if _PACK_ALIASES.get(parts[0].lower()) == "all":
                self._cmd_open_all(ctx)
                return
            self._sender.reply(ctx, "看不懂这个子指令喵。\n" + HELP_TEXT)
            return
        if sub == "help":
            self._sender.reply(ctx, HELP_TEXT)
        elif sub == "status":
            self._cmd_status(ctx)
        elif sub == "claim":
            self._cmd_claim(ctx, rest)
        elif sub == "buy":
            self._cmd_buy(ctx, rest)
        elif sub == "open":
            self._cmd_open(ctx, rest)
        elif sub == "openall":
            self._cmd_open_all(ctx)
        elif sub == "vault":
            self._cmd_vault(ctx, rest)
        elif sub == "history":
            self._cmd_history(ctx)

    # ---------- 各子指令 ----------

    def _cmd_status(self, ctx: CommandContext) -> None:
        now = int(time.time() * 1000)
        with self._lock:
            st = self._user(ctx.user_id, now)
            lines = [
                "【卡牌抽卡】",
                f"毛线球：{st['yarn']} · 已收集：{len(st['owned'])}/{len(self._cards)} 张",
                f"卡包：{self._pack_inv_text(st)}",
                "免费可领：",
            ]
            for t in PACK_ORDER:
                n = self._free_available(st, t, now)
                lines.append(f"  {PACKS[t]['name']}：可领 {n} 个（{self._next_text(st, t, now)}）")
            lines.append("发送「卡牌 帮助」查看全部指令")
        self._sender.reply(ctx, "\n".join(lines))

    def _cmd_claim(self, ctx: CommandContext, rest: str) -> None:
        arg = rest.strip().lower()
        kind = _PACK_ALIASES.get(arg) if arg else "all"
        if kind is None:
            self._sender.reply(ctx, "用法：卡牌 领包 [普通|大|稀有|全部]")
            return
        now = int(time.time() * 1000)
        with self._lock:
            st = self._user(ctx.user_id, now)
            types = PACK_ORDER if kind == "all" else [kind]
            got = {}
            for t in types:
                n = self._free_available(st, t, now)
                if n > 0:
                    st["packs"][t] = int(st["packs"].get(t, 0) or 0) + n
                    self._consume_free(st, t, n, now)
                    got[t] = n
            if got:
                self._save_user(ctx.user_id, st)
                got_text = "、".join(f"{PACKS[t]['name']}×{n}" for t, n in got.items())
                lines = [f"领到 {got_text}，去开包吧喵",
                         f"当前卡包：{self._pack_inv_text(st)}"]
                # 剩余可领/下次刷新提示
                for t in PACK_ORDER:
                    n = self._free_available(st, t, now)
                    if n > 0:
                        lines.append(f"{PACKS[t]['name']}还有 {n} 个可以领（发送「卡牌 领包 {t}」）")
                self._sender.reply(ctx, "\n".join(lines))
            else:
                tips = " · ".join(
                    f"{PACKS[t]['name']} {self._next_text(st, t, now)}" for t in PACK_ORDER
                )
                self._sender.reply(ctx, f"还没有可领的免费卡包喵（{tips}）")

    def _cmd_buy(self, ctx: CommandContext, rest: str) -> None:
        toks = rest.split()
        if not toks:
            self._sender.reply(ctx, "用法：卡牌 买包 <普通|大|稀有> [数量]")
            return
        kind = _PACK_ALIASES.get(toks[0].lower())
        if kind not in PACK_ORDER:
            self._sender.reply(ctx, "卡包类型只有：普通 / 大 / 稀有\n例：卡牌 买包 普通 1")
            return
        try:
            qty = int(toks[1]) if len(toks) > 1 else 1
        except ValueError:
            qty = 1
        qty = max(1, min(99, qty))
        p = PACKS[kind]
        cost = p["price"] * qty
        now = int(time.time() * 1000)
        with self._lock:
            st = self._user(ctx.user_id, now)
            yarn = int(st.get("yarn", 0) or 0)
            if yarn < cost:
                self._sender.reply(
                    ctx, f"毛线球不够喵：需要 {cost}，当前 {yarn}，还差 {cost - yarn}")
                return
            st["yarn"] = yarn - cost
            st["packs"][kind] = int(st["packs"].get(kind, 0) or 0) + qty
            self._save_user(ctx.user_id, st)
            self._sender.reply(
                ctx,
                f"买到 {qty} 个{p['name']}，花费 {cost} 毛线球\n"
                f"剩余毛线球：{st['yarn']} · 当前卡包：{self._pack_inv_text(st)}")

    def _cmd_open(self, ctx: CommandContext, rest: str) -> None:
        kind = _PACK_ALIASES.get(rest.strip().lower())
        if kind == "all":
            self._cmd_open_all(ctx)
            return
        if kind not in PACK_ORDER:
            self._sender.reply(ctx, "用法：卡牌 开包 <普通|大|稀有>\n例：卡牌 开包 普通")
            return
        now = int(time.time() * 1000)
        with self._lock:
            st = self._user(ctx.user_id, now)
            if int(st["packs"].get(kind, 0) or 0) <= 0:
                self._sender.reply(
                    ctx, f"没有{PACKS[kind]['name']}了喵。先「卡牌 领包」或「卡牌 买包 {kind}」")
                return
            st["packs"][kind] -= 1
            results = self._open_one_pack(st, kind, now)
            self._save_user(ctx.user_id, st)
            leftover = self._pack_inv_text(st)

        cards_info = []
        new_count = 0
        yarn_gain = 0
        for r in results:
            if r["dup"]:
                yarn_gain += r["gain"]
                cards_info.append({
                    "card": r["card"],
                    "status": f"重复 +{r['gain']} 毛线球",
                    "color": (255, 209, 102),
                })
            else:
                new_count += 1
                cards_info.append({
                    "card": r["card"],
                    "status": "新卡",
                    "color": (126, 231, 135),
                })
        title = f"开包结果 · {PACKS[kind]['name']}"
        subtitle = (f"共 {len(results)} 张 · 新卡 {new_count} 张 · 毛线球 +{yarn_gain}"
                    f" · 剩余卡包：{leftover}")
        out = os.path.join(OUT_DIR, f"open_{ctx.user_id}_{now}.jpg")
        try:
            render_cards_image(cards_info, title, subtitle, out)
        except Exception as e:
            print(f"[cardgame] 渲染开包图失败: {e}")
            lines = [f"开包结果（{PACKS[kind]['name']}）："]
            for r in results:
                tag = f"重复 +{r['gain']} 毛线球" if r["dup"] else "新卡"
                lines.append(f"  [{r['card']['rarity']}] {r['card']['name']}"
                             f"《{r['card']['source']}》总评{r['card']['total']} · {tag}")
            lines.append(f"剩余卡包：{leftover}")
            self._sender.reply(ctx, "\n".join(lines))
            return
        target = Target.from_data(ctx.raw_data)
        self._sender.send_image(target, out)

    def _cmd_open_all(self, ctx: CommandContext) -> None:
        now = int(time.time() * 1000)
        with self._lock:
            st = self._user(ctx.user_id, now)
            total_packs = sum(int(st["packs"].get(t, 0) or 0) for t in PACK_ORDER)
            if total_packs <= 0:
                self._sender.reply(ctx, "没有可以开的卡包了喵。先「卡牌 领包」")
                return
            results = []
            opened_packs = 0
            for t in PACK_ORDER:
                p = PACKS[t]
                while int(st["packs"].get(t, 0) or 0) > 0:
                    if len(results) + p["count"] > MAX_CARDS_PER_IMAGE:
                        break
                    st["packs"][t] -= 1
                    opened_packs += 1
                    results.extend(self._open_one_pack(st, t, now + opened_packs))
                if len(results) + p["count"] > MAX_CARDS_PER_IMAGE:
                    # 当前类型放不下，后面的类型也不开了，避免顺序混乱
                    break
            self._save_user(ctx.user_id, st)
            leftover_packs = sum(int(st["packs"].get(t, 0) or 0) for t in PACK_ORDER)
            leftover_text = self._pack_inv_text(st)

        cards_info = []
        new_count = 0
        yarn_gain = 0
        for r in results:
            if r["dup"]:
                yarn_gain += r["gain"]
                cards_info.append({
                    "card": r["card"],
                    "status": f"重复 +{r['gain']} 毛线球",
                    "color": (255, 209, 102),
                })
            else:
                new_count += 1
                cards_info.append({
                    "card": r["card"],
                    "status": "新卡",
                    "color": (126, 231, 135),
                })
        title = f"一键全开 · 共 {opened_packs} 包"
        subtitle = (f"共 {len(results)} 张 · 新卡 {new_count} 张 · 毛线球 +{yarn_gain}"
                    f" · 剩余卡包：{leftover_text}")
        if leftover_packs > 0:
            subtitle += f"（单图最多 {MAX_CARDS_PER_IMAGE} 张，再发「卡牌 一键全开」继续）"
        out = os.path.join(OUT_DIR, f"openall_{ctx.user_id}_{now}.jpg")
        try:
            render_cards_image(cards_info, title, subtitle, out)
        except Exception as e:
            print(f"[cardgame] 渲染一键全开图失败: {e}")
            lines = [f"一键全开结果（共 {opened_packs} 包 / {len(results)} 张）："]
            for r in results:
                tag = f"重复 +{r['gain']} 毛线球" if r["dup"] else "新卡"
                lines.append(f"  [{r['card']['rarity']}] {r['card']['name']}"
                             f"《{r['card']['source']}》总评{r['card']['total']} · {tag}")
            lines.append(f"剩余卡包：{leftover_text}")
            if leftover_packs > 0:
                lines.append("单图最多显示 20 张，再发「卡牌 一键全开」继续开剩下的")
            self._sender.reply(ctx, "\n".join(lines))
            return
        target = Target.from_data(ctx.raw_data)
        self._sender.send_image(target, out)

    def _cmd_vault(self, ctx: CommandContext, rest: str) -> None:
        rarity = ""
        keyword = ""
        page = 1
        for tok in rest.split():
            if tok in RARITY_ORDER:
                rarity = tok
            elif tok.isdigit():
                page = max(1, int(tok))
            else:
                keyword = tok
        with self._lock:
            st = self._user(ctx.user_id)
            owned_cards = []
            for cid in st["owned"].keys():
                card = self._cards.get(cid)
                if card:
                    owned_cards.append(card)
        total_owned = len(owned_cards)
        if total_owned == 0:
            self._sender.reply(ctx, "仓库还是空的喵。先「卡牌 领包」再「卡牌 开包 普通」吧")
            return
        cards = owned_cards
        if rarity:
            cards = [c for c in cards if c["rarity"] == rarity]
        if keyword:
            kw = keyword.lower()
            cards = [c for c in cards
                     if kw in (c.get("name") or "").lower()
                     or kw in (c.get("source") or "").lower()]
        if not cards:
            self._sender.reply(ctx, "没有符合条件的卡牌喵，换个筛选试试")
            return
        cards.sort(key=lambda c: (-RARITY_ORDER.index(c["rarity"]), -int(c.get("total") or 0)))
        pages = (len(cards) + MAX_CARDS_PER_IMAGE - 1) // MAX_CARDS_PER_IMAGE
        page = min(page, pages)
        start = (page - 1) * MAX_CARDS_PER_IMAGE
        chunk = cards[start:start + MAX_CARDS_PER_IMAGE]
        cards_info = [{"card": c, "status": "", "color": (160, 160, 180)} for c in chunk]
        flt = []
        if rarity:
            flt.append(f"稀有度={rarity}")
        if keyword:
            flt.append(f"关键词={keyword}")
        title = "我的卡牌" + (f" · {' / '.join(flt)}" if flt else "")
        subtitle = (f"已收集 {total_owned}/{len(self._cards)} 张 · 筛选后 {len(cards)} 张"
                    f" · 第 {page}/{pages} 页")
        if pages > 1:
            subtitle += f" · 发送「卡牌 仓库 {page + 1 if page < pages else 1}」翻页"
        now = int(time.time() * 1000)
        out = os.path.join(OUT_DIR, f"vault_{ctx.user_id}_{now}_{page}.jpg")
        try:
            render_cards_image(cards_info, title, subtitle, out)
        except Exception as e:
            print(f"[cardgame] 渲染仓库图失败: {e}")
            lines = [f"我的卡牌（{page}/{pages}）："]
            for c in chunk:
                lines.append(f"  [{c['rarity']}] {c['name']}《{c['source']}》总评{c['total']}")
            self._sender.reply(ctx, "\n".join(lines))
            return
        target = Target.from_data(ctx.raw_data)
        self._sender.send_image(target, out)

    def _cmd_history(self, ctx: CommandContext) -> None:
        with self._lock:
            st = self._user(ctx.user_id)
            hist = list(st.get("history") or [])[:8]
        if not hist:
            self._sender.reply(ctx, "还没有开包记录喵")
            return
        lines = ["最近开包记录："]
        for h in hist:
            t = time.strftime("%m-%d %H:%M", time.localtime(int(h.get("t", 0)) / 1000))
            pname = PACKS.get(h.get("type"), {}).get("name", "卡包")
            items = []
            for it in h.get("items") or []:
                tag = f"重复+{it.get('gain', 0)}" if it.get("dup") else "新"
                items.append(f"{it.get('n', '')}[{it.get('r', '')}·{tag}]")
            lines.append(f"{t} {pname}：" + "、".join(items))
        self._sender.reply(ctx, "\n".join(lines))
