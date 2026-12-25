"""海战棋（Battleship）网页版游戏引擎。

房间只存在于网页进程的内存里（不落盘）：大厅建房 -> 2 人入座 -> 房主开始
-> 双方各自在 10×10 棋盘上摆好 5 艘舰船（可手动、可随机，对手看不到）
-> 双方都确认布阵后轮流开炮，每次一炮，命中/未中都换手；击沉会公开船名，
先把对手 5 艘舰船全部击沉的一方获胜。

坐标：列 A~J、行 1~10（A1 为左上角）。舰船不可重叠，允许相邻。
"""

import random
import threading
import time

BOARD_SIZE = 10
COLS = "ABCDEFGHIJ"
FLEET = [
    {"name": "航母", "size": 5},
    {"name": "战列舰", "size": 4},
    {"name": "巡洋舰", "size": 3},
    {"name": "潜艇", "size": 3},
    {"name": "驱逐舰", "size": 2},
]
MIN_PLAYERS = 2
MAX_PLAYERS = 2
IDLE_SECONDS = 1800
_FINISHED_KEEP_SECONDS = 120
BOT_NAME = "电脑喵"      # 人机对战时电脑的显示名
BOT_DELAY = 1.2          # 电脑每次开炮前停顿几秒，方便玩家看清自己那一炮

_ROOMS = {}
_ROOMS_LOCK = threading.RLock()


# ==================== 坐标与舰船 ====================

def _cell_key(col: int, row: int) -> str:
    return f"{COLS[col]}{row + 1}"


def _parse_cell(cell):
    """'a10' -> (列下标, 行下标)；不合法返回 None"""
    text = str(cell or "").strip().upper()
    if len(text) < 2 or text[0] not in COLS:
        return None
    try:
        row = int(text[1:])
    except ValueError:
        return None
    if not 1 <= row <= BOARD_SIZE:
        return None
    return COLS.index(text[0]), row - 1


def _cells_from(col: int, row: int, size: int, orient: str):
    """从锚点向横/竖延伸 size 格；超出棋盘返回 None"""
    if orient == "v":
        if row + size > BOARD_SIZE:
            return None
        return [_cell_key(col, row + i) for i in range(size)]
    if col + size > BOARD_SIZE:
        return None
    return [_cell_key(col + i, row) for i in range(size)]


def _ship_cells(cell, size: int, orient: str):
    pos = _parse_cell(cell)
    if pos is None:
        return None
    return _cells_from(pos[0], pos[1], size, orient)


def _around8(cell: str) -> list:
    """某格周围的 8 格（含斜角）"""
    col, row = _parse_cell(cell)
    out = []
    for dc in (-1, 0, 1):
        for dr in (-1, 0, 1):
            if dc == 0 and dr == 0:
                continue
            c, r = col + dc, row + dr
            if 0 <= c < BOARD_SIZE and 0 <= r < BOARD_SIZE:
                out.append(_cell_key(c, r))
    return out


def _surrounding(cells) -> set:
    """一组格子周围的全部格子（不含自身）"""
    out = set()
    for c in cells:
        out.update(_around8(c))
    return out - set(cells)


class Room:
    """一局海战棋的完整状态。公开方法统一返回错误文案（None 表示成功）。"""

    def __init__(self, code: str, host_qq: int, host_name: str):
        self.code = code
        self.phase = "waiting"        # waiting / placing / playing / finished
        self.players = [self._new_player(host_qq, host_name)]
        self.turn = 0
        self.winner = None
        self.last = None              # 最近一炮：{by, cell, result, sunk}
        self.result_lines = []
        self.rematch_votes = set()
        self.next_code = None
        self.log = []
        self.turn_started = time.time()   # 本回合开始时间（电脑按此延时开炮）
        self.created_at = time.time()
        self.updated_at = time.time()

    # ==================== 小工具 ====================

    @staticmethod
    def _new_player(qq: int, name: str, bot: bool = False) -> dict:
        return {"qq": qq, "name": name, "bot": bot, "ready": False, "left": False,
                "given_up": False,
                "ships": [{"cells": []} for _ in FLEET], "shots": {}}

    @staticmethod
    def _placed_count(p: dict) -> int:
        return sum(1 for s in p["ships"] if s["cells"])

    @classmethod
    def _all_placed(cls, p: dict) -> bool:
        return cls._placed_count(p) == len(FLEET)

    @staticmethod
    def _sunk_names(p: dict, shots: dict) -> list:
        """p 的船里，被 shots（对手打过来的炮）全部命中的那些"""
        out = []
        for i, ship in enumerate((p or {}).get("ships") or []):
            cells = ship["cells"]
            if cells and all(shots.get(c) == "hit" for c in cells):
                out.append(FLEET[i]["name"])
        return out

    def _touch(self) -> None:
        self.updated_at = time.time()

    def _log(self, text: str) -> None:
        self.log.append(text)
        if len(self.log) > 120:
            self.log = self.log[-120:]

    def _idx(self, qq: int) -> int:
        for i, p in enumerate(self.players):
            if p["qq"] == qq:
                return i
        return -1

    def _opponent(self, idx: int):
        """对手；房间里只有自己一人时返回 None"""
        if len(self.players) < 2:
            return None
        return self.players[1 - idx]

    def _occupancy(self, p: dict, skip: int = None) -> dict:
        """已占用的格子 -> 船下标（skip 用于把自己那艘先空出来重摆）"""
        out = {}
        for i, ship in enumerate(p["ships"]):
            if i == skip:
                continue
            for c in ship["cells"]:
                out[c] = i
        return out

    # ==================== 开局 / 加入 ====================

    def join(self, qq: int, name: str, bot: bool = False):
        if self.phase != "waiting":
            return "这局已经开始或结束了喵"
        if self._idx(qq) >= 0:
            return "你已经在房间里了喵"
        if len(self.players) >= MAX_PLAYERS:
            return "人数已满喵"
        self.players.append(self._new_player(qq, name, bot=bot))
        self._log(f"{name}{'（电脑）' if bot else ''} 入座（{len(self.players)}/{MAX_PLAYERS}）")
        self._touch()
        return None

    def start(self, qq: int):
        if self.phase != "waiting":
            return "这局已经开始或结束了喵"
        if self.players[0]["qq"] != qq:
            return "只有房主能开始对局喵"
        if len(self.players) < MIN_PLAYERS:
            return f"至少 {MIN_PLAYERS} 人才能开始喵"
        self.phase = "placing"
        for p in self.players:
            p["ready"] = False
        names = "、".join(p["name"] for p in self.players)
        self._log(f"对局开始：{names}，请各自布阵")
        # 电脑直接自己摆好并确认，玩家摆完就开打
        for p in self.players:
            if p.get("bot"):
                self._bot_place(p)
                p["ready"] = True
                self._log(f"{p['name']} 已布阵完成")
        self._touch()
        return None

    def _bot_place(self, p: dict) -> None:
        """电脑随机布阵"""
        for _ in range(200):
            layout = self._random_layout()
            if layout:
                for i, cells in enumerate(layout):
                    p["ships"][i]["cells"] = cells
                return

    # ==================== 布阵 ====================

    def _placement_guard(self, qq: int):
        if self.phase != "placing":
            return "现在不是布阵阶段喵"
        idx = self._idx(qq)
        if idx < 0:
            return "你不是本局玩家喵"
        if self.players[idx]["ready"]:
            return "你已经确认布阵了，先取消确认再改喵"
        return None

    def place(self, qq: int, index, cell, orient):
        err = self._placement_guard(qq)
        if err:
            return err
        p = self.players[self._idx(qq)]
        try:
            si = int(index)
        except (TypeError, ValueError):
            return "没有这艘船喵"
        if not 0 <= si < len(FLEET):
            return "没有这艘船喵"
        orient = "v" if str(orient or "").lower().startswith("v") else "h"
        cells = _ship_cells(cell, FLEET[si]["size"], orient)
        if cells is None:
            return "这个位置放不下这艘船喵"
        occ = self._occupancy(p, skip=si)
        if any(c in occ for c in cells):
            return "和别的船重叠了喵"
        # 经典规则：船与船不能相邻（横竖斜都不行），中间至少要空一格
        blocked = _surrounding(occ)
        if any(c in blocked for c in cells) or any(nb in occ for c in cells for nb in _around8(c)):
            return "船和别的船挨着了，中间要空一格喵"
        p["ships"][si]["cells"] = cells
        self._touch()
        return None

    def unplace(self, qq: int, index):
        err = self._placement_guard(qq)
        if err:
            return err
        p = self.players[self._idx(qq)]
        try:
            si = int(index)
        except (TypeError, ValueError):
            return "没有这艘船喵"
        if not 0 <= si < len(FLEET):
            return "没有这艘船喵"
        p["ships"][si]["cells"] = []
        self._touch()
        return None

    def clear(self, qq: int):
        err = self._placement_guard(qq)
        if err:
            return err
        p = self.players[self._idx(qq)]
        for ship in p["ships"]:
            ship["cells"] = []
        self._touch()
        return None

    def _random_layout(self):
        """随机摆五艘船（互不相邻）；摆不下返回 None（重试由调用方负责）"""
        occupied = set()
        blocked = set()      # 已占格 + 它们周围一格，新船不能落在这里
        result = [None] * len(FLEET)
        order = list(range(len(FLEET)))
        random.shuffle(order)
        for si in order:
            size = FLEET[si]["size"]
            candidates = []
            for orient in ("h", "v"):
                max_col = BOARD_SIZE - size + 1 if orient == "h" else BOARD_SIZE
                max_row = BOARD_SIZE if orient == "h" else BOARD_SIZE - size + 1
                for col in range(max_col):
                    for row in range(max_row):
                        cells = _cells_from(col, row, size, orient)
                        if cells and not any(c in blocked for c in cells):
                            candidates.append(cells)
            if not candidates:
                return None
            chosen = random.choice(candidates)
            occupied.update(chosen)
            blocked.update(chosen)
            blocked.update(_surrounding(chosen))
            result[si] = chosen
        return result

    def random_place(self, qq: int):
        err = self._placement_guard(qq)
        if err:
            return err
        p = self.players[self._idx(qq)]
        for _ in range(200):
            layout = self._random_layout()
            if layout:
                for i, cells in enumerate(layout):
                    p["ships"][i]["cells"] = cells
                self._touch()
                return None
        return "随机布阵失败了喵，再试一次"

    def ready(self, qq: int):
        if self.phase != "placing":
            return "现在不是布阵阶段喵"
        idx = self._idx(qq)
        if idx < 0:
            return "你不是本局玩家喵"
        p = self.players[idx]
        if p["ready"]:
            return "你已经确认过布阵了喵"
        if not self._all_placed(p):
            return f"还有 {len(FLEET) - self._placed_count(p)} 艘船没摆好喵"
        p["ready"] = True
        self._log(f"{p['name']} 布阵完成")
        if all(q["ready"] for q in self.players):
            self.phase = "playing"
            self.turn = random.randrange(len(self.players))
            self.last = None
            self.turn_started = time.time()
            self._log(f"双方就位，由 {self.players[self.turn]['name']} 先开炮")
        self._touch()
        return None

    def unready(self, qq: int):
        if self.phase != "placing":
            return "对局已经开始，不能取消确认喵"
        idx = self._idx(qq)
        if idx < 0:
            return "你不是本局玩家喵"
        p = self.players[idx]
        if not p["ready"]:
            return "你还没有确认布阵喵"
        p["ready"] = False
        self._log(f"{p['name']} 取消了布阵确认")
        self._touch()
        return None

    # ==================== 开炮 ====================

    def fire(self, qq: int, cell):
        if self.phase != "playing":
            return "现在没有进行中的对局喵"
        idx = self._idx(qq)
        if idx < 0:
            return "你不是本局玩家喵"
        me = self.players[idx]
        if me["given_up"] or me["left"]:
            return "你已经不参与这局了喵"
        if self.turn != idx:
            return f"当前该 {self.players[self.turn]['name']} 开炮喵"
        pos = _parse_cell(cell)
        if pos is None:
            return "坐标要在 A1 ~ J10 之间喵"
        key = _cell_key(*pos)
        if key in me["shots"]:
            return "这个坐标已经打过了喵"
        opp = self._opponent(idx)
        target = None
        for i, ship in enumerate(opp["ships"]):
            if key in ship["cells"]:
                target = i
                break
        if target is None:
            me["shots"][key] = "miss"
            self.last = {"by": idx, "cell": key, "result": "miss", "sunk": None}
            self._log(f"{me['name']} 打 {key}，未命中")
        else:
            me["shots"][key] = "hit"
            ship = opp["ships"][target]
            sunk = all(me["shots"].get(c) == "hit" for c in ship["cells"])
            self.last = {"by": idx, "cell": key, "result": "hit",
                         "sunk": FLEET[target]["name"] if sunk else None}
            if sunk:
                self._log(f"{me['name']} 打 {key}，击沉 {opp['name']} 的{FLEET[target]['name']}！")
                revealed = self._reveal_around(me, ship)
                if revealed:
                    self._log(f"船周围 {revealed} 格水域自动探明（船不相邻）")
            else:
                self._log(f"{me['name']} 打 {key}，命中！")
        if len(self._sunk_names(opp, me["shots"])) >= len(FLEET):
            self._finalize(me, "击沉了对方全部舰船")
            return None
        if target is not None:
            # 打中（含击沉一艘）可以继续开炮，打空才换手
            self.turn = idx
            self._log(f"{me['name']} 继续开炮")
        else:
            self.turn = 1 - idx
        self.turn_started = time.time()
        self._touch()
        return None

    # ==================== 电脑对手 ====================

    @staticmethod
    def _reveal_around(shooter: dict, ship: dict) -> int:
        """击沉后把船周围 8 格自动标成未中：船不相邻，周围必定没船"""
        cells = set(ship["cells"])
        count = 0
        for c in cells:
            for nb in _around8(c):
                if nb in cells or nb in shooter["shots"]:
                    continue
                shooter["shots"][nb] = "miss"
                count += 1
        return count

    def _has_bot(self) -> bool:
        return any(p.get("bot") for p in self.players)

    def tick(self) -> None:
        """人机对局时让电脑到点开炮。

        不另开线程：每次有人读状态（轮询）时顺带推进一格，够快也不会抢跑。
        """
        if self.phase != "playing":
            return
        p = self.players[self.turn]
        if not p.get("bot"):
            return
        if time.time() - self.turn_started < BOT_DELAY:
            return
        opp = self._opponent(self.turn)
        if opp is None:
            return
        cell = self._bot_pick(p, opp)
        if cell:
            self.fire(p["qq"], cell)

    @staticmethod
    def _neighbors(cell: str) -> list:
        col, row = _parse_cell(cell)
        out = []
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            c, r = col + dc, row + dr
            if 0 <= c < BOARD_SIZE and 0 <= r < BOARD_SIZE:
                out.append(_cell_key(c, r))
        return out

    def _bot_pick(self, bot: dict, opp: dict):
        """电脑选炮位：先围着已命中的船补刀，没有线索就按国际象棋格点均匀搜索"""
        shots = bot["shots"]
        targets = []
        for ship in opp["ships"]:
            cells = ship["cells"]
            hits = [c for c in cells if shots.get(c) == "hit"]
            if not hits:
                continue
            if all(shots.get(c) == "hit" for c in cells):
                continue      # 这艘已经沉了，不用再追
            for hit in hits:
                for nb in self._neighbors(hit):
                    if nb not in shots and nb not in targets:
                        targets.append(nb)
        if targets:
            return random.choice(targets)
        parity = []
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                cell = _cell_key(col, row)
                if (col + row) % 2 == 0 and cell not in shots:
                    parity.append(cell)
        if parity:
            return random.choice(parity)
        rest = [_cell_key(c, r) for r in range(BOARD_SIZE) for c in range(BOARD_SIZE)
                if _cell_key(c, r) not in shots]
        return random.choice(rest) if rest else None

    # ==================== 退出 ====================

    def leave(self, qq: int):
        idx = self._idx(qq)
        if idx < 0:
            return "你没有参与这局游戏喵"
        p = self.players[idx]
        if self.phase == "waiting":
            self.players.pop(idx)
            self._log(f"{p['name']} 离开了房间")
            self.turn = 0
            self._touch()
            return None
        if self.phase == "finished":
            p["left"] = True
            self._touch()
            return None
        if p["left"]:
            return "你已经离开本局了喵"
        p["left"] = True
        self._log(f"{p['name']} 离开了对局")
        remaining = [q for q in self.players if not q["left"]]
        if len(remaining) <= 1:
            self._finalize(remaining[0] if remaining else None, "对手已离开")
        self._touch()
        return None

    def giveup(self, qq: int):
        """认输：本局判负，但仍留在房间里可以参与再来一局"""
        if self.phase != "playing":
            return "现在没有进行中的对局喵"
        idx = self._idx(qq)
        if idx < 0:
            return "你不是本局玩家喵"
        p = self.players[idx]
        if p["left"]:
            return "你已经离开本局了喵"
        if p["given_up"]:
            return "你已经认输过了喵"
        p["given_up"] = True
        self._log(f"{p['name']} 认输")
        self._finalize(self._opponent(idx), f"{p['name']} 认输")
        return None

    def _finalize(self, winner=None, reason: str = "对局结束") -> None:
        self.phase = "finished"
        self.winner = winner["qq"] if winner else None
        head = f"🏆 {winner['name']} 获胜（{reason}）" if winner else "🏆 本局结束"
        self.result_lines = [head]
        for i, p in enumerate(self.players):
            opp = self._opponent(i)
            opp_shots = opp["shots"] if opp else {}
            sunk = self._sunk_names(p, opp_shots)
            hits = sum(1 for v in opp_shots.values() if v == "hit")
            tag = "（已离开）" if p["left"] else ("（已认输）" if p["given_up"] else "")
            self.result_lines.append(
                f"{p['name']}{tag}：损失 {len(sunk)}/{len(FLEET)} 艘，被命中 {hits} 格")
        for line in self.result_lines:
            self._log(line)
        self._touch()

    # ==================== 视图 ====================

    def view(self, qq: int) -> dict:
        mine = self._idx(qq)
        players = []
        for i, p in enumerate(self.players):
            opp = self._opponent(i)
            sunk = self._sunk_names(p, opp["shots"] if opp else {})
            players.append({
                "qq": p["qq"],
                "name": p["name"],
                "bot": bool(p.get("bot")),
                "ready": p["ready"],
                "left": p["left"],
                "given_up": p["given_up"],
                "placed": self._placed_count(p),
                "ships_left": len(FLEET) - len(sunk),
                "sunk": sunk,
            })

        my_board = None
        enemy_board = None
        if mine >= 0:
            me = self.players[mine]
            opp = self._opponent(mine)
            opp_shots = opp["shots"] if opp else {}
            ships = []
            for i, ship in enumerate(me["ships"]):
                cells = list(ship["cells"])
                hits = [c for c in cells if opp_shots.get(c) == "hit"]
                ships.append({
                    "name": FLEET[i]["name"],
                    "size": FLEET[i]["size"],
                    "cells": cells,
                    "hits": hits,
                    "sunk": bool(cells) and len(hits) == len(cells),
                })
            my_board = {"ships": ships, "shots": dict(opp_shots)}
            enemy_board = {"shots": dict(me["shots"]),
                           "sunk": self._sunk_names(opp, me["shots"])}

        reveal = None
        if self.phase == "finished":
            reveal = []
            for p in self.players:
                reveal.append({
                    "name": p["name"],
                    "ships": [{"name": FLEET[i]["name"], "cells": list(ship["cells"])}
                              for i, ship in enumerate(p["ships"])],
                })

        spectate = None
        if mine < 0:
            spectate = []
            for i, p in enumerate(self.players):
                opp = self._opponent(i)
                spectate.append({"name": p["name"],
                                 "shots": dict(opp["shots"] if opp else {})})

        return {
            "code": self.code,
            "phase": self.phase,
            "turn": self.turn,
            "my_index": mine,
            "is_player": mine >= 0,
            "is_turn": mine >= 0 and mine == self.turn and self.phase == "playing",
            "players": players,
            "fleet": [{"name": f["name"], "size": f["size"]} for f in FLEET],
            "board_size": BOARD_SIZE,
            "cols": COLS,
            "my_board": my_board,
            "enemy_board": enemy_board,
            "spectate": spectate,
            "reveal": reveal,
            "last": self.last,
            "winner": self.winner,
            "result_lines": self.result_lines,
            "rematch_votes": sorted(self.rematch_votes),
            "rematch_need": len([p for p in self.players if not p["left"]]),
            "i_voted": qq in self.rematch_votes,
            "next_code": self.next_code,
            "log": self.log[-40:],
        }


# ==================== 房间管理 ====================

def _new_code() -> str:
    while True:
        code = str(random.randint(1000, 9999))
        if code not in _ROOMS:
            return code


def _reap_locked() -> None:
    """清理闲置超时与已结束一段时间的房间（调用方需持有锁）"""
    now = time.time()
    for code in list(_ROOMS.keys()):
        room = _ROOMS[code]
        idle = now - room.updated_at
        if room.phase == "finished" and idle > _FINISHED_KEEP_SECONDS:
            _ROOMS.pop(code, None)
        elif idle > IDLE_SECONDS:
            _ROOMS.pop(code, None)


def _in_other_room_locked(qq: int, exclude: str = None):
    for code, room in _ROOMS.items():
        if code == exclude:
            continue
        if room.phase != "finished" and room._idx(qq) >= 0:
            return code
    return None


# ==================== 对外接口（供 server.py 调用）====================

def list_rooms() -> list:
    """大厅房间列表：等待中可加入、进行中可观战（已结束的不列出）"""
    with _ROOMS_LOCK:
        _reap_locked()
        rooms = []
        for r in _ROOMS.values():
            if r.phase == "finished":
                continue
            rooms.append({
                "code": r.code,
                "host": r.players[0]["name"],
                "phase": r.phase,
                "count": len(r.players),
                "max": MAX_PLAYERS,
                "pve": r._has_bot(),
                "players": [p["name"] for p in r.players],
            })
        return rooms


def my_room(qq: int):
    with _ROOMS_LOCK:
        _reap_locked()
        return _in_other_room_locked(qq)


def create_room(qq: int, name: str, bot: bool = False):
    """创建房间，返回 (code, 错误文案)；bot=True 时直接带上电脑对手"""
    with _ROOMS_LOCK:
        _reap_locked()
        exist = _in_other_room_locked(qq)
        if exist:
            return None, f"你已经在房间（{exist}）里了喵"
        code = _new_code()
        room = Room(code, qq, name)
        if bot:
            room.join(0, BOT_NAME, bot=True)
        _ROOMS[code] = room
        return code, None


def join_room(code: str, qq: int, name: str):
    with _ROOMS_LOCK:
        _reap_locked()
        room = _ROOMS.get(code)
        if room is None:
            return "房间不存在或已结束喵"
        if room._idx(qq) >= 0:
            return None    # 已在房里，直接进入
        exist = _in_other_room_locked(qq, exclude=code)
        if exist:
            return f"你已经在另一个房间（{exist}）里了喵"
        return room.join(qq, name)


def cancel_room(code: str, qq: int):
    with _ROOMS_LOCK:
        room = _ROOMS.get(code)
        if room is None:
            return "房间不存在喵"
        if room.phase != "waiting":
            return "对局已经开始，不能解散喵"
        if room.players[0]["qq"] != qq:
            return "只有房主能解散房间喵"
        _ROOMS.pop(code, None)
        return None


def rematch(code: str, qq: int):
    """已结束的对局需双方都同意才重开一局，返回 (新房号, 错误文案)。

    同意人数不足时返回 (None, None)，客户端继续轮询等待；双方都同意后旧房间
    会记下新房间号，其他客户端轮询到时自动进入新房间。
    """
    with _ROOMS_LOCK:
        _reap_locked()
        room = _ROOMS.get(code)
        if room is None or room.phase != "finished":
            return None, "只有已结束的对局才能再来一局喵"
        mine = room._idx(qq)
        if mine < 0:
            return None, "你不是本局玩家喵"
        if room.players[mine]["left"]:
            return None, "你已经离开本局了喵"
        if room.next_code:
            return room.next_code, None
        exist = _in_other_room_locked(qq)
        if exist:
            return exist, None
        alive = [p for p in room.players if not p["left"]]
        if len(alive) < MIN_PLAYERS:
            return None, f"至少 {MIN_PLAYERS} 人才能再来一局喵"
        if qq not in room.rematch_votes:
            room.rematch_votes.add(qq)
            room._log(f"{room.players[mine]['name']} 同意再来一局"
                      f"（{len(room.rematch_votes)}/{len(alive)}）")
            room._touch()
        # 电脑不用问，直接同意
        for p in alive:
            if p.get("bot") and p["qq"] not in room.rematch_votes:
                room.rematch_votes.add(p["qq"])
        if len(room.rematch_votes) < len(alive):
            return None, None
        order = sorted(alive, key=lambda p: 0 if p["qq"] == qq else 1)
        new_code = _new_code()
        new_room = Room(new_code, order[0]["qq"], order[0]["name"])
        _ROOMS[new_code] = new_room
        for p in order[1:]:
            new_room.join(p["qq"], p["name"], bot=p.get("bot", False))
        new_room.start(new_room.players[0]["qq"])
        room.next_code = new_code
        room._log(f"双方同意，新对局 {new_code} 开始")
        room._touch()
        return new_code, None


def snapshot(code: str, qq: int):
    with _ROOMS_LOCK:
        room = _ROOMS.get(code)
        if room is None:
            return None
        room.tick()      # 人机对局：顺带让电脑开炮
        return room.view(qq)


def act(code: str, qq: int, action: str, payload: dict):
    """执行一步操作，返回 (错误文案, 房间视图)；房间被解散时视图为 None"""
    payload = payload or {}
    with _ROOMS_LOCK:
        room = _ROOMS.get(code)
        if room is None:
            return "房间不存在或已结束喵", None
        room.tick()      # 先把电脑这一炮补上，再执行玩家操作
        if action == "start":
            err = room.start(qq)
        elif action == "place":
            err = room.place(qq, payload.get("index"), payload.get("cell"),
                             payload.get("orient"))
        elif action == "unplace":
            err = room.unplace(qq, payload.get("index"))
        elif action == "clear":
            err = room.clear(qq)
        elif action == "random":
            err = room.random_place(qq)
        elif action == "ready":
            err = room.ready(qq)
        elif action == "unready":
            err = room.unready(qq)
        elif action == "fire":
            err = room.fire(qq, payload.get("cell"))
        elif action == "giveup":
            err = room.giveup(qq)
        elif action == "leave":
            err = room.leave(qq)
        else:
            err = "未知操作喵"
        if err is None and not any(not p.get("bot") for p in room.players):
            # 一个活人都没有了（只剩电脑或空房），房间直接收掉
            _ROOMS.pop(code, None)
            return None, None
        return err, room.view(qq)
