"""串子小车网页端：登录 + 喵喵远征队 + 小游戏。

启动（在仓库根目录执行）：
    py -3 -m uvicorn web.server:app --host 0.0.0.0 --port 8090

玩家身份 = QQ 号 + 网页密码；密码在 QQ 私聊里用「喵密码 你的密码」设置。
玩家存档沿用 newbot/assets/cat_expedition/players.json。
"""

import json
import mimetypes
import os
import sys
import threading
import time

mimetypes.add_type("image/webp", ".webp")  # Windows 注册表可能缺 webp 映射

from fastapi import Cookie, FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

_REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_NEWBOT_DIR = os.path.join(_REPO_DIR, "newbot")
_WEB_DIR = os.path.dirname(os.path.abspath(__file__))
for _p in (_NEWBOT_DIR, _WEB_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from config import Config                                            # noqa: E402
from plugins.cat_config import CatConfig                             # noqa: E402
from plugins.yahtzee import (YahtzeePlugin, _WEEKLY_PATH,            # noqa: E402
                             WEEKLY_REWARDS, WEEKLY_MAX_SCORES,
                             _save_json, _entry_scores, _entry_avg, _rank_rewards)
from core.web_auth import (make_token, parse_token, verify_password,           # noqa: E402
                          check_password_text, hash_password, make_salt)
from core.player_names import player_name                            # noqa: E402
import cat_web                                                       # noqa: E402
import farkle_web                                                    # noqa: E402
import yahtzee_web                                                   # noqa: E402
import cantstop_web                                                  # noqa: E402
import battleship_web                                                # noqa: E402
import mahjong17_web                                                 # noqa: E402
import mahjong_gold_web                                              # noqa: E402
import tournament_web                                                # noqa: E402
import ucml_web                                                      # noqa: E402
import stock_web                                                     # noqa: E402
import avatar_web                                                    # noqa: E402

_STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
# 麻将牌面素材（mj0.png ~ mj37.png），供 17 步麻将网页版直接引用
_MAHJONG_TILE_DIR = os.path.join(_NEWBOT_DIR, "assets", "mahjong")
# 麻酱宝藏牌面素材（1.png ~ 204.png），沿用旧仓库的牌图
_MGOLD_DIR = os.path.join(_REPO_DIR, "archive", "mybot", "mahjong_gold")
_SECRET = Config.WEB_SECRET.encode("utf-8") or os.urandom(32)
_COOKIE_NAME = "cat_token"
_COOKIE_MAX_AGE = 7 * 24 * 60 * 60

app = FastAPI(title="串子小车")
app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")
app.mount("/mahjong", StaticFiles(directory=_MAHJONG_TILE_DIR), name="mahjong")
app.mount("/mgold", StaticFiles(directory=_MGOLD_DIR), name="mgold")
# 喵喵远征队素材：喵喵立绘 / 职业图标 / 国家旗帜 / 章节插画 / 世界地图（只挂素材目录，不暴露存档）
app.mount("/catexp/cats", StaticFiles(directory=cat_web.CATS_DIR), name="catexp-cats")
app.mount("/catexp/jobs", StaticFiles(directory=cat_web.JOBS_DIR), name="catexp-jobs")
app.mount("/catexp/origins", StaticFiles(directory=cat_web.ORIGINS_DIR), name="catexp-origins")
app.mount("/catexp/expedition", StaticFiles(directory=cat_web.EXPEDITION_IMG_DIR), name="catexp-expedition")
app.mount("/catexp/data", StaticFiles(directory=cat_web.DATA_DIR), name="catexp-data")
# 喵股市素材：第一世代随机世界地图
app.mount("/stock-assets", StaticFiles(directory=stock_web.STOCK_DIR), name="stock-assets")
# 玩家头像（{qq}.png），上传后各排行榜直接引用
app.mount("/avatars", StaticFiles(directory=avatar_web.AVATAR_DIR), name="avatars")


@app.middleware("http")
async def _no_cache_static(request, call_next):
    """首页与静态资源始终向浏览器要求校验，避免改版后旧 app.js 被缓存住"""
    resp = await call_next(request)
    path = request.url.path
    if path.startswith("/static/pack/"):
        # 卡池数据与立绘体积大且内容不会频繁变，放长缓存，避免每次进卡牌页重新下载
        resp.headers["Cache-Control"] = "public, max-age=86400"
    elif (path == "/" or path.startswith("/static")
            or path.startswith("/avatars")
            or path.startswith("/api/cat/book") or path.startswith("/api/cat/card")):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


def _load_players() -> dict:
    """读取全部玩家存档（不存在则视为空）"""
    if not os.path.exists(CatConfig.CAT_PLAYERS_PATH):
        return {}
    with open(CatConfig.CAT_PLAYERS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_players(players: dict) -> None:
    """写回全部玩家存档"""
    os.makedirs(os.path.dirname(CatConfig.CAT_PLAYERS_PATH), exist_ok=True)
    with open(CatConfig.CAT_PLAYERS_PATH, "w", encoding="utf-8") as f:
        json.dump(players, f, ensure_ascii=False, indent=2)


def _player_card(qq: int, player: dict) -> dict:
    """返回给网页的玩家信息（不含任何密码字段）"""
    return {
        "nick": player.get("nick") or "",
        "name": player_name(qq),
        "fish": player.get("fish", 0),
        "eye_stones": player.get("eye_stones", 0),
        "cats": len(player.get("collection", [])),
        "summon_count": player.get("summon_count", 0),
        "signin_total": player.get("signin_total", 0),
        # 尚未设置密码时，默认密码就是 QQ 号，登录后需强制改密
        "must_change_pwd": not player.get("web_pwd_hash"),
        # 管理员才会看到「管理」导航页
        "is_admin": Config.is_admin(qq),
        # 已上传头像的地址（没有则为空串，前端回退昵称首字）
        "avatar": avatar_web.avatar_url(qq),
    }


@app.get("/")
def index() -> FileResponse:
    return FileResponse(os.path.join(_STATIC_DIR, "index.html"))


@app.post("/api/login")
def login(payload: dict) -> JSONResponse:
    try:
        qq = int(str(payload.get("qq", "")).strip())
    except ValueError:
        return JSONResponse({"ok": False, "msg": "QQ 号格式不正确喵"}, status_code=400)

    password = str(payload.get("password", ""))
    player = _load_players().get(str(qq))
    if player is None:
        return JSONResponse(
            {"ok": False, "msg": "还没有这个 QQ 的存档喵，先在群里发「喵签到」建档"},
            status_code=404)
    if not player.get("web_pwd_hash"):
        # 还没设过密码：默认密码就是 QQ 号本身，登录后强制跳转改密
        if password != str(qq):
            return JSONResponse(
                {"ok": False, "msg": "QQ 号或密码不对喵（首次登录的默认密码就是你的 QQ 号）"},
                status_code=403)
    elif not verify_password(password, player.get("web_pwd_salt", ""), player["web_pwd_hash"]):
        return JSONResponse({"ok": False, "msg": "QQ 号或密码不对喵"}, status_code=403)

    resp = JSONResponse({"ok": True, "player": _player_card(qq, player)})
    resp.set_cookie(_COOKIE_NAME, make_token(qq, _SECRET), max_age=_COOKIE_MAX_AGE,
                    httponly=True, samesite="lax")
    return resp


@app.post("/api/logout")
def logout() -> JSONResponse:
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(_COOKIE_NAME)
    return resp


@app.get("/api/me")
def me(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = parse_token(cat_token, _SECRET)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)

    player = _load_players().get(str(qq))
    if player is None:
        return JSONResponse({"ok": False, "msg": "存档不存在喵"}, status_code=404)

    card = _player_card(qq, player)
    card["qq"] = qq
    return JSONResponse({"ok": True, "player": card})


@app.post("/api/change_password")
def change_password(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """网页端修改密码：需输入原密码；未设密码时原密码即 QQ 号"""
    qq = parse_token(cat_token, _SECRET)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)

    players = _load_players()
    player = players.get(str(qq))
    if player is None:
        return JSONResponse({"ok": False, "msg": "存档不存在喵"}, status_code=404)

    old = str(payload.get("old", ""))
    if player.get("web_pwd_hash"):
        if not verify_password(old, player.get("web_pwd_salt", ""), player["web_pwd_hash"]):
            return JSONResponse({"ok": False, "msg": "原密码不对喵"}, status_code=403)
    elif old != str(qq):
        return JSONResponse(
            {"ok": False, "msg": "原密码不对喵（还没设过密码时，原密码就是你的 QQ 号）"},
            status_code=403)

    new = str(payload.get("new", ""))
    err = check_password_text(new)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)

    salt = make_salt()
    player["web_pwd_salt"] = salt
    player["web_pwd_hash"] = hash_password(new, salt)
    _save_players(players)
    return JSONResponse({"ok": True, "msg": "密码已更新喵"})


# ==================== Farkle 网页版 ====================

def _auth_qq(cat_token: str):
    """从登录 Cookie 解析 QQ 号，未登录返回 None"""
    return parse_token(cat_token, _SECRET)


def _with_avatars(rows: list) -> list:
    """给排行榜行补上头像地址（行内需要有 qq 字段）"""
    for row in rows or []:
        row["avatar"] = avatar_web.avatar_url(row.get("qq"))
    return rows


def _nick_of(qq: int) -> str:
    return player_name(qq)


@app.get("/api/farkle/rooms")
def farkle_rooms(cat_token: str = Cookie(default="")) -> JSONResponse:
    if _auth_qq(cat_token) is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "rooms": farkle_web.list_rooms()})


@app.get("/api/farkle/mine")
def farkle_mine(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "code": farkle_web.my_room(qq)})


@app.post("/api/farkle/create")
def farkle_create(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code, err = farkle_web.create_room(qq, _nick_of(qq),
                                       payload.get("target"), payload.get("stones"))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/farkle/bot")
def farkle_bot(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """人机对战：直接开一局玩家 vs 机器人（可下注猫眼石；dumb=true 为笨笨机器人）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code, err = farkle_web.create_bot_room(qq, _nick_of(qq), payload.get("target"),
                                           payload.get("stones"),
                                           dumb=bool(payload.get("dumb")))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.get("/api/farkle/bot_rank")
def farkle_bot_rank(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    data = farkle_web.bot_rank(qq)
    _with_avatars(data.get("rows"))
    return JSONResponse({"ok": True, **data})


@app.get("/api/farkle/dumb_week")
def farkle_dumb_week(cat_token: str = Cookie(default="")) -> JSONResponse:
    """笨笨机器人周榜（周三 00:00 刷新；新规则周次每局即时发鱼干，榜单只展示）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    data = farkle_web.dumb_week(qq)
    _with_avatars(data.get("rows"))
    _with_avatars(data.get("rest"))
    return JSONResponse({"ok": True, **data})


@app.get("/api/farkle/loadouts")
def farkle_loadouts(cat_token: str = Cookie(default="")) -> JSONResponse:
    if _auth_qq(cat_token) is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "loadouts": farkle_web.loadouts_info()})


@app.post("/api/farkle/join")
def farkle_join(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code = str(payload.get("code", "")).strip()
    err = farkle_web.join_room(code, qq, _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/farkle/cancel")
def farkle_cancel(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err = farkle_web.cancel_room(str(payload.get("code", "")).strip(), qq)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True})


@app.post("/api/farkle/rematch")
def farkle_rematch(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code, err = farkle_web.rematch(str(payload.get("code", "")).strip(), qq)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.get("/api/farkle/state")
def farkle_state(code: str, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    room = farkle_web.snapshot(code, qq)
    if room is None:
        return JSONResponse({"ok": False, "msg": "房间不存在或已结束喵"}, status_code=404)
    return JSONResponse({"ok": True, "room": room})


@app.post("/api/farkle/action")
def farkle_action(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code = str(payload.get("code", "")).strip()
    action = str(payload.get("action", "")).strip()
    err, room = farkle_web.act(code, qq, action, payload)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "room": room})


@app.post("/api/farkle/say")
def farkle_say(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err, room = farkle_web.say(str(payload.get("code", "")).strip(), qq,
                               payload.get("text"), _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "room": room})


# ==================== 快艇骰子网页版 ====================

@app.get("/api/yahtzee/rooms")
def yahtzee_rooms(cat_token: str = Cookie(default="")) -> JSONResponse:
    if _auth_qq(cat_token) is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "rooms": yahtzee_web.list_rooms()})


@app.get("/api/yahtzee/mine")
def yahtzee_mine(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "code": yahtzee_web.my_room(qq)})


@app.post("/api/yahtzee/create")
def yahtzee_create(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code, err = yahtzee_web.create_room(qq, _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/yahtzee/join")
def yahtzee_join(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code = str(payload.get("code", "")).strip()
    err = yahtzee_web.join_room(code, qq, _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/yahtzee/cancel")
def yahtzee_cancel(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err = yahtzee_web.cancel_room(str(payload.get("code", "")).strip(), qq)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True})


@app.post("/api/yahtzee/rematch")
def yahtzee_rematch(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code, err = yahtzee_web.rematch(str(payload.get("code", "")).strip(), qq)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.get("/api/yahtzee/state")
def yahtzee_state(code: str, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    room = yahtzee_web.snapshot(code, qq)
    if room is None:
        return JSONResponse({"ok": False, "msg": "房间不存在或已结束喵"}, status_code=404)
    return JSONResponse({"ok": True, "room": room})


@app.post("/api/yahtzee/action")
def yahtzee_action(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code = str(payload.get("code", "")).strip()
    action = str(payload.get("action", "")).strip()
    err, room = yahtzee_web.act(code, qq, action, payload)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "room": room})


@app.post("/api/yahtzee/say")
def yahtzee_say(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err, room = yahtzee_web.say(str(payload.get("code", "")).strip(), qq,
                                payload.get("text"), _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "room": room})


# ==================== Can't Stop 网页版 ====================

@app.get("/api/cantstop/rooms")
def cantstop_rooms(cat_token: str = Cookie(default="")) -> JSONResponse:
    if _auth_qq(cat_token) is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "rooms": cantstop_web.list_rooms()})


@app.get("/api/cantstop/mine")
def cantstop_mine(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "code": cantstop_web.my_room(qq)})


@app.post("/api/cantstop/create")
def cantstop_create(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code, err = cantstop_web.create_room(qq, _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/cantstop/join")
def cantstop_join(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code = str(payload.get("code", "")).strip()
    err = cantstop_web.join_room(code, qq, _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/cantstop/cancel")
def cantstop_cancel(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err = cantstop_web.cancel_room(str(payload.get("code", "")).strip(), qq)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True})


@app.post("/api/cantstop/rematch")
def cantstop_rematch(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code, err = cantstop_web.rematch(str(payload.get("code", "")).strip(), qq)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.get("/api/cantstop/state")
def cantstop_state(code: str, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    room = cantstop_web.snapshot(code, qq)
    if room is None:
        return JSONResponse({"ok": False, "msg": "房间不存在或已结束喵"}, status_code=404)
    return JSONResponse({"ok": True, "room": room})


@app.post("/api/cantstop/action")
def cantstop_action(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code = str(payload.get("code", "")).strip()
    action = str(payload.get("action", "")).strip()
    err, room = cantstop_web.act(code, qq, action, payload)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "room": room})


# ==================== 海战棋网页版 ====================

@app.get("/api/battleship/rooms")
def battleship_rooms(cat_token: str = Cookie(default="")) -> JSONResponse:
    if _auth_qq(cat_token) is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "rooms": battleship_web.list_rooms()})


@app.get("/api/battleship/mine")
def battleship_mine(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "code": battleship_web.my_room(qq)})


@app.post("/api/battleship/create")
def battleship_create(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code, err = battleship_web.create_room(qq, _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/battleship/bot")
def battleship_bot(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code, err = battleship_web.create_room(qq, _nick_of(qq), bot=True)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/battleship/join")
def battleship_join(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code = str(payload.get("code", "")).strip()
    err = battleship_web.join_room(code, qq, _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/battleship/cancel")
def battleship_cancel(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err = battleship_web.cancel_room(str(payload.get("code", "")).strip(), qq)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True})


@app.post("/api/battleship/rematch")
def battleship_rematch(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code, err = battleship_web.rematch(str(payload.get("code", "")).strip(), qq)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.get("/api/battleship/state")
def battleship_state(code: str, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    room = battleship_web.snapshot(code, qq)
    if room is None:
        return JSONResponse({"ok": False, "msg": "房间不存在或已结束喵"}, status_code=404)
    return JSONResponse({"ok": True, "room": room})


@app.post("/api/battleship/action")
def battleship_action(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code = str(payload.get("code", "")).strip()
    action = str(payload.get("action", "")).strip()
    err, room = battleship_web.act(code, qq, action, payload)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "room": room})


# ==================== 17步麻将网页版 ====================

@app.get("/api/mahjong17/rooms")
def mahjong17_rooms(cat_token: str = Cookie(default="")) -> JSONResponse:
    if _auth_qq(cat_token) is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "rooms": mahjong17_web.list_rooms()})


@app.get("/api/mahjong17/mine")
def mahjong17_mine(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "code": mahjong17_web.my_room(qq)})


@app.post("/api/mahjong17/create")
def mahjong17_create(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code, err = mahjong17_web.create_room(qq, _nick_of(qq), payload.get("stones"))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/mahjong17/join")
def mahjong17_join(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code = str(payload.get("code", "")).strip()
    err = mahjong17_web.join_room(code, qq, _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/mahjong17/cancel")
def mahjong17_cancel(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err = mahjong17_web.cancel_room(str(payload.get("code", "")).strip(), qq)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True})


@app.post("/api/mahjong17/rematch")
def mahjong17_rematch(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code, err = mahjong17_web.rematch(str(payload.get("code", "")).strip(), qq)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.get("/api/mahjong17/state")
def mahjong17_state(code: str, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    room = mahjong17_web.snapshot(code, qq)
    if room is None:
        return JSONResponse({"ok": False, "msg": "房间不存在或已结束喵"}, status_code=404)
    return JSONResponse({"ok": True, "room": room})


@app.post("/api/mahjong17/action")
def mahjong17_action(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code = str(payload.get("code", "")).strip()
    action = str(payload.get("action", "")).strip()
    err, room, need_confirm = mahjong17_web.act(code, qq, action, payload)
    if err:
        return JSONResponse({"ok": False, "msg": err,
                             "need_confirm": bool(need_confirm)}, status_code=400)
    return JSONResponse({"ok": True, "room": room})


@app.post("/api/mahjong17/say")
def mahjong17_say(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err, room = mahjong17_web.say(str(payload.get("code", "")).strip(), qq,
                                   payload.get("text"), _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "room": room})


# ==================== 麻酱宝藏网页版 ====================

@app.get("/api/mahjong_gold/rooms")
def mahjong_gold_rooms(cat_token: str = Cookie(default="")) -> JSONResponse:
    if _auth_qq(cat_token) is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "rooms": mahjong_gold_web.list_rooms()})


@app.get("/api/mahjong_gold/mine")
def mahjong_gold_mine(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "code": mahjong_gold_web.my_room(qq)})


@app.post("/api/mahjong_gold/create")
def mahjong_gold_create(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code, err = mahjong_gold_web.create_room(qq, _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/mahjong_gold/join")
def mahjong_gold_join(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code = str(payload.get("code", "")).strip()
    err = mahjong_gold_web.join_room(code, qq, _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/mahjong_gold/cancel")
def mahjong_gold_cancel(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err = mahjong_gold_web.cancel_room(str(payload.get("code", "")).strip(), qq)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True})


@app.post("/api/mahjong_gold/rematch")
def mahjong_gold_rematch(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code, err = mahjong_gold_web.rematch(str(payload.get("code", "")).strip(), qq)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.get("/api/mahjong_gold/state")
def mahjong_gold_state(code: str, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    room = mahjong_gold_web.snapshot(code, qq)
    if room is None:
        return JSONResponse({"ok": False, "msg": "房间不存在或已结束喵"}, status_code=404)
    return JSONResponse({"ok": True, "room": room})


@app.post("/api/mahjong_gold/action")
def mahjong_gold_action(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code = str(payload.get("code", "")).strip()
    action = str(payload.get("action", "")).strip()
    err, room = mahjong_gold_web.act(code, qq, action, payload)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "room": room})


@app.post("/api/mahjong_gold/say")
def mahjong_gold_say(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err, room = mahjong_gold_web.say(str(payload.get("code", "")).strip(), qq,
                                      payload.get("text"), _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "room": room})


# ==================== 锦标赛网页版 ====================

@app.get("/api/tournament/state")
def tournament_state(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    data = tournament_web.state_for(qq, Config.is_admin(qq))
    data.update({
        "ok": True,
        "qq": qq,
        "is_admin": Config.is_admin(qq),
        "reward_admin": qq == Config.TOURNAMENT_ADMIN_QQ,
    })
    return JSONResponse(data)


@app.post("/api/tournament/create")
def tournament_create(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    if not Config.is_admin(qq):
        return JSONResponse({"ok": False, "msg": "只有管理员可以创建锦标赛喵"}, status_code=403)
    code, err = tournament_web.create(
        qq, _nick_of(qq), payload.get("size"), payload.get("projects"),
        payload.get("champion_fish"), payload.get("champion_stone"))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/tournament/join")
def tournament_join(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    code = str(payload.get("code", "")).strip()
    err = tournament_web.join(code, qq, _nick_of(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "code": code})


@app.post("/api/tournament/leave")
def tournament_leave(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err = tournament_web.leave(str(payload.get("code", "")).strip(), qq)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True})


@app.post("/api/tournament/start")
def tournament_start(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err = tournament_web.start(str(payload.get("code", "")).strip())
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True})


@app.post("/api/tournament/cancel")
def tournament_cancel(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err = tournament_web.cancel(str(payload.get("code", "")).strip(), qq,
                                Config.is_admin(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True})


@app.post("/api/tournament/force_end")
def tournament_force_end(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err = tournament_web.force_end(str(payload.get("code", "")).strip(), qq,
                                   Config.is_admin(qq))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True})


# ==================== UCML / UEML 赛事计分 ====================

def _ucml_viewer(cat_token: str):
    """已登录即可查看；返回 (qq, 错误响应)"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return None, JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return qq, None


def _ucml_admin(cat_token: str):
    """计分与赛事管理仅限默认的两个管理员"""
    qq, err = _ucml_viewer(cat_token)
    if err:
        return None, err
    if not Config.is_admin(qq):
        return None, JSONResponse({"ok": False, "msg": "只有管理员可以计分喵"},
                                  status_code=403)
    return qq, None


@app.get("/api/ucml/overview")
def ucml_overview(season: int = 0, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq, err = _ucml_viewer(cat_token)
    if err:
        return err
    data = ucml_web.overview(Config.is_admin(qq), season or None)
    if data is None:
        return JSONResponse({"ok": False, "msg": "该历史赛季不存在喵"}, status_code=404)
    return JSONResponse({"ok": True, "data": data})


@app.post("/api/ucml/match/preview")
def ucml_match_preview(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    _, err = _ucml_admin(cat_token)
    if err:
        return err
    msg, entries = ucml_web.preview_match(payload.get("players"), payload.get("scores"))
    if msg:
        return JSONResponse({"ok": False, "msg": msg}, status_code=400)
    return JSONResponse({"ok": True, "entries": entries})


@app.post("/api/ucml/match/record")
def ucml_match_record(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    _, err = _ucml_admin(cat_token)
    if err:
        return err
    msg, data = ucml_web.record_match(payload.get("players"), payload.get("scores"), True)
    if msg:
        return JSONResponse({"ok": False, "msg": msg}, status_code=400)
    return JSONResponse({"ok": True, "data": data})


@app.post("/api/ucml/match/undo")
def ucml_match_undo(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    _, err = _ucml_admin(cat_token)
    if err:
        return err
    msg, data = ucml_web.undo_match(True)
    if msg:
        return JSONResponse({"ok": False, "msg": msg}, status_code=400)
    return JSONResponse({"ok": True, "data": data})


@app.post("/api/ucml/stage/next")
def ucml_stage_next(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    _, err = _ucml_admin(cat_token)
    if err:
        return err
    msg, data = ucml_web.next_stage(True)
    if msg:
        return JSONResponse({"ok": False, "msg": msg}, status_code=400)
    return JSONResponse({"ok": True, "data": data})


@app.post("/api/ucml/season/new")
def ucml_season_new(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    _, err = _ucml_admin(cat_token)
    if err:
        return err
    msg, data = ucml_web.new_season(True)
    if msg:
        return JSONResponse({"ok": False, "msg": msg}, status_code=400)
    return JSONResponse({"ok": True, "data": data})


@app.post("/api/ucml/team/add")
def ucml_team_add(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    _, err = _ucml_admin(cat_token)
    if err:
        return err
    msg, data = ucml_web.add_team(payload.get("name"), payload.get("color"), True)
    if msg:
        return JSONResponse({"ok": False, "msg": msg}, status_code=400)
    return JSONResponse({"ok": True, "data": data})


@app.post("/api/ucml/team/delete")
def ucml_team_delete(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    _, err = _ucml_admin(cat_token)
    if err:
        return err
    msg, data = ucml_web.delete_team(payload.get("name"), True)
    if msg:
        return JSONResponse({"ok": False, "msg": msg}, status_code=400)
    return JSONResponse({"ok": True, "data": data})


@app.post("/api/ucml/player/add")
def ucml_player_add(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    _, err = _ucml_admin(cat_token)
    if err:
        return err
    msg, data = ucml_web.add_player(payload.get("name"), payload.get("team"), True)
    if msg:
        return JSONResponse({"ok": False, "msg": msg}, status_code=400)
    return JSONResponse({"ok": True, "data": data})


@app.post("/api/ucml/player/delete")
def ucml_player_delete(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    _, err = _ucml_admin(cat_token)
    if err:
        return err
    msg, data = ucml_web.delete_player(payload.get("name"), True)
    if msg:
        return JSONResponse({"ok": False, "msg": msg}, status_code=400)
    return JSONResponse({"ok": True, "data": data})


# ==================== 喵喵远征队（图鉴 / 远征队 / 远征 / 绘图） ====================

@app.get("/api/cat/index")
def cat_index(cat_token: str = Cookie(default="")) -> JSONResponse:
    """图鉴索引：国家表、卡池表、全部喵喵（含本人星级）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "index": cat_web.cat_index(qq)})


@app.get("/api/cat/detail")
def cat_detail(id: str, cat_token: str = Cookie(default="")) -> JSONResponse:
    """单只喵喵详情（按 id 查询）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    detail = cat_web.cat_detail(qq, id.strip())
    if detail is None:
        return JSONResponse({"ok": False, "msg": "没有这只喵喵喵"}, status_code=404)
    return JSONResponse({"ok": True, "cat": detail})


@app.get("/api/cat/collection")
def cat_collection(cat_token: str = Cookie(default="")) -> JSONResponse:
    """远征队：本人的基础属性 + 每只喵喵的情况"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "team": cat_web.cat_collection(qq)})


@app.get("/api/expedition/state")
def expedition_state(cat_token: str = Cookie(default="")) -> JSONResponse:
    """当前远征 Boss 情况：血量、奖励、倍率榜"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    state = cat_web.expedition_state(qq)
    if state is None:
        return JSONResponse({"ok": False, "msg": "远征关卡数据异常喵"}, status_code=500)
    return JSONResponse({"ok": True, "state": state})


@app.post("/api/expedition/run")
def expedition_run(cat_token: str = Cookie(default="")) -> JSONResponse:
    """执行一次远征（每人每天一次）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    lines = cat_web.expedition_run(qq, _nick_of(qq))
    return JSONResponse({"ok": True, "lines": lines, "state": cat_web.expedition_state(qq)})


# ==================== 遗物研究 ====================

@app.get("/api/relic/overview")
def relic_overview(cat_token: str = Cookie(default="")) -> JSONResponse:
    """遗物研究总览：各国项目状态、个人研究力、今日机会"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, **cat_web.relic_info(qq)})


@app.get("/api/relic/rank")
def relic_rank(code: str = "", tier: int = 0,
               cat_token: str = Cookie(default="")) -> JSONResponse:
    """某个研究项目的完整双榜（tier 从 0 开始）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    data = cat_web.relic_rank(code.strip(), tier)
    if not data.get("ok"):
        return JSONResponse(data, status_code=404)
    return JSONResponse(data)


@app.post("/api/relic/research")
def relic_research(payload: dict,
                   cat_token: str = Cookie(default="")) -> JSONResponse:
    """执行一次遗物研究（每人每天一次）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    msg, data = cat_web.relic_research(qq, payload.get("code", ""))
    if msg:
        return JSONResponse({"ok": False, "msg": msg}, status_code=400)
    return JSONResponse({"ok": True, **data})


@app.post("/api/cat/signin")
def cat_signin(cat_token: str = Cookie(default="")) -> JSONResponse:
    """每日签到（复用插件签到逻辑）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, **cat_web.signin(qq)})


@app.post("/api/cat/summon")
def cat_summon(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """抽卡（复用插件抽卡逻辑）；pool 为空或「全」表示全部卡池"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err, data = cat_web.summon(qq, payload.get("count", 1), str(payload.get("pool", "")))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, **data})


@app.get("/api/cat/insurance")
def cat_insurance(cat_token: str = Cookie(default="")) -> JSONResponse:
    """喵保险：档位说明与当前保单状态"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, **cat_web.insurance_info(qq)})


@app.post("/api/cat/insurance/buy")
def cat_insurance_buy(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """购买喵保险（复用插件保单逻辑）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    err, data = cat_web.insurance_buy(qq, str(payload.get("tier", "")))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, **data})


@app.get("/api/cat/book")
def cat_book(code: str, cat_token: str = Cookie(default="")) -> FileResponse:
    """国家图鉴拼图（PIL 合成，含本人收集情况）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    try:
        path = cat_web.render_book(qq, code.strip().lower())
    except Exception as e:
        return JSONResponse({"ok": False, "msg": f"图鉴图生成失败：{e}"}, status_code=500)
    if path is None:
        return JSONResponse({"ok": False, "msg": "没有这个国家喵"}, status_code=404)
    return FileResponse(path, media_type="image/png")


@app.get("/api/cat/card")
def cat_card(id: str, cat_token: str = Cookie(default="")) -> FileResponse:
    """单只喵喵的队员卡片（PIL 合成；仅本人已拥有的喵喵可出图）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    try:
        path = cat_web.render_card(qq, id.strip())
    except Exception as e:
        return JSONResponse({"ok": False, "msg": f"详情图生成失败：{e}"}, status_code=500)
    if path is None:
        return JSONResponse({"ok": False, "msg": "这只喵喵还没有解锁喵"}, status_code=404)
    return FileResponse(path, media_type="image/png")


# ==================== 快艇骰子·每周挑战 ====================

# 复用机器人的 YahtzeePlugin（含跨周结算发鱼干）与猫猫插件的 add_fish
_yz_plugin = YahtzeePlugin(cat_web._plugin._sender, cat_plugin=cat_web._plugin)


def _record_weekly(entries: list) -> None:
    """网页端对局结束后：把分数计入本周（每人最多计前 3 局）"""
    weekly = _yz_plugin._ensure_week()
    scores = weekly.setdefault("scores", {})
    changed = False
    for item in entries:
        key = str(item["qq"])
        rec = scores.get(key)
        if rec is None:
            rec = {"name": item["name"], "scores": []}
            scores[key] = rec
        rec["name"] = item["name"]
        if "scores" not in rec:      # 兼容旧存档：单局 score 转成列表
            rec["scores"] = _entry_scores(rec)
            rec.pop("score", None)
        if len(rec["scores"]) < WEEKLY_MAX_SCORES:
            rec["scores"].append(int(item["score"]))
            changed = True
    if changed:
        _save_json(_WEEKLY_PATH, weekly)


yahtzee_web.set_weekly_recorder(_record_weekly)


@app.get("/api/yahtzee/weekly")
def yahtzee_weekly(cat_token: str = Cookie(default="")) -> JSONResponse:
    """快艇骰子本周排行榜（本周前 3 局平均分，满 3 局才算数领奖）"""
    if _auth_qq(cat_token) is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    weekly = _yz_plugin._ensure_week()
    scores = weekly.get("scores") or {}
    entries = sorted(scores.items(), key=lambda kv: _entry_avg(kv[1]), reverse=True)
    full = [kv for kv in entries
            if len(_entry_scores(kv[1])) >= WEEKLY_MAX_SCORES]
    rest = [kv for kv in entries
            if len(_entry_scores(kv[1])) < WEEKLY_MAX_SCORES]
    tiers = _rank_rewards([_entry_avg(info) for _, info in full], WEEKLY_REWARDS)
    ranks = [{
        "rank": rank,
        "qq": qq,
        "avatar": avatar_web.avatar_url(qq),
        "name": player_name(qq, info.get("name") or ""),
        "score": round(_entry_avg(info), 1),
        "played": len(_entry_scores(info)),
        "reward": reward,
    } for (rank, reward), (qq, info) in zip(tiers, full)]
    rest_ranks = [{
        "qq": qq,
        "avatar": avatar_web.avatar_url(qq),
        "name": player_name(qq, info.get("name") or ""),
        "score": round(_entry_avg(info), 1),
        "played": len(_entry_scores(info)),
    } for qq, info in rest[:10]]
    return JSONResponse({"ok": True, "week": weekly.get("week", ""),
                         "max_games": WEEKLY_MAX_SCORES,
                         "basis": f"本周前 {WEEKLY_MAX_SCORES} 局平均分",
                         "ranks": ranks, "rest": rest_ranks})


# ==================== 个人中心 / 管理员 ====================

def _check_nick(nick: str) -> str:
    """校验昵称是否合法，返回错误提示（合法时为空串）"""
    if not nick:
        return "昵称不能为空喵"
    if len(nick) > 16:
        return "昵称最多 16 个字喵"
    if any(c in nick for c in "\r\n"):
        return "昵称不能包含换行喵"
    return ""


@app.post("/api/profile/rename")
def profile_rename(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """修改自己的昵称（只改玩家存档里的 nick 字段）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)

    nick = str(payload.get("nick", "")).strip()
    err = _check_nick(nick)
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)

    players = _load_players()
    player = players.get(str(qq))
    if player is None:
        return JSONResponse({"ok": False, "msg": "存档不存在喵"}, status_code=404)

    player["nick"] = nick
    _save_players(players)
    return JSONResponse({"ok": True, "nick": nick, "msg": "改名成功喵"})


@app.post("/api/profile/avatar")
def profile_avatar(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """上传头像：前端传 base64 图片，服务端裁成方形 PNG 保存"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)

    err = avatar_web.save_avatar(qq, payload.get("data", ""))
    if err:
        return JSONResponse({"ok": False, "msg": err}, status_code=400)
    return JSONResponse({"ok": True, "avatar": avatar_web.avatar_url(qq),
                         "msg": "头像已更新喵"})


@app.post("/api/gift")
def profile_gift(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """赠送鱼干/猫眼石给其他玩家：不收手续费，赠送后自己的余额不能为负"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)

    try:
        target_qq = int(str(payload.get("target", "")).strip())
    except ValueError:
        return JSONResponse({"ok": False, "msg": "对方 QQ 号格式不正确喵"}, status_code=400)
    try:
        amount = int(payload.get("amount", 0))
    except (TypeError, ValueError):
        return JSONResponse({"ok": False, "msg": "数量得是整数喵"}, status_code=400)

    field = str(payload.get("kind", ""))
    if field not in ("fish", "eye_stones"):
        return JSONResponse({"ok": False, "msg": "只能赠送鱼干或猫眼石喵"}, status_code=400)
    name = "鱼干" if field == "fish" else "猫眼石"

    if target_qq == qq:
        return JSONResponse({"ok": False, "msg": "不能送给自己喵~"}, status_code=400)
    if amount <= 0:
        return JSONResponse({"ok": False, "msg": "赠送数量要大于 0 喵~"}, status_code=400)

    players = _load_players()
    me = players.get(str(qq))
    if me is None:
        return JSONResponse({"ok": False, "msg": "存档不存在喵"}, status_code=404)
    target = players.get(str(target_qq))
    if target is None:
        return JSONResponse(
            {"ok": False, "msg": f"找不到 QQ {target_qq} 的存档喵，让对方先在群里发「喵签到」建档"},
            status_code=404)

    balance = me.get(field, 0)
    if balance < amount:
        return JSONResponse(
            {"ok": False, "msg": f"{name}不够啦！你现在有 {balance} {name}，赠送后不能欠债喵"},
            status_code=400)

    me[field] = balance - amount
    target[field] = target.get(field, 0) + amount
    _save_players(players)

    who = target.get("nick") or str(target_qq)
    return JSONResponse({
        "ok": True,
        "msg": f"已赠送给 {who} {amount} {name} 🎁",
        "fish": me.get("fish", 0),
        "eye_stones": me.get("eye_stones", 0),
        "target_balance": target.get(field, 0),
        "target_name": who,
    })


@app.post("/api/admin/create_user")
def admin_create_user(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """管理员在网页端为新 QQ 开一份空白存档（默认密码即该 QQ 号，首次登录强制改密）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    if not Config.is_admin(qq):
        return JSONResponse({"ok": False, "msg": "只有管理员能在网页开新档喵"}, status_code=403)

    try:
        new_qq = int(str(payload.get("qq", "")).strip())
    except ValueError:
        return JSONResponse({"ok": False, "msg": "QQ 号格式不正确喵"}, status_code=400)
    if new_qq <= 0:
        return JSONResponse({"ok": False, "msg": "QQ 号格式不正确喵"}, status_code=400)

    nick = str(payload.get("nick", "")).strip()
    if nick:
        err = _check_nick(nick)
        if err:
            return JSONResponse({"ok": False, "msg": err}, status_code=400)

    if str(new_qq) in _load_players():
        return JSONResponse({"ok": False, "msg": "这个 QQ 已经有存档了喵"}, status_code=400)

    # 复用远征队插件的建档逻辑，保证与机器人端存档结构完全一致
    player = cat_web._plugin._get_player(new_qq)
    if nick:
        player["nick"] = nick
        cat_web._plugin._update_player(new_qq, player)
    return JSONResponse({"ok": True, "msg": f"已创建 {new_qq} 的存档喵，默认密码就是该 QQ 号"})


# ==================== 喵股市 ====================

def _stock_admin(qq: int) -> bool:
    """网页端掌管者：站内管理员，或 QQ 端的掌管者"""
    return Config.is_admin(qq) or stock_web.is_world_admin(qq)


@app.get("/api/stock/map")
def stock_map(cat_token: str = Cookie(default="")) -> JSONResponse:
    """世界地图地址（股票页轮询用，亡国/商战重绘后自动换图）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return JSONResponse({"ok": True, "map": stock_web.map_url()})


@app.get("/api/stock/overview")
def stock_overview(cat_token: str = Cookie(default="")) -> JSONResponse:
    """大盘行情 + 新闻 + 本人持仓（规则与 QQ 端完全同源）"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    data = stock_web.overview(qq)
    # 隐藏设置只回给掌管者，普通玩家的响应里不会出现这个字段
    if _stock_admin(qq):
        data["admin"] = stock_web.news_effect_range()
    return JSONResponse({"ok": True, **data})


@app.post("/api/stock/news_range")
def stock_news_range(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """掌管者调整新闻对股价的影响幅度"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    if not _stock_admin(qq):
        return JSONResponse({"ok": False, "msg": "没有这个权限喵"}, status_code=403)
    msg = stock_web.set_news_effect_range(payload.get("up"), payload.get("down"))
    return JSONResponse({"ok": True, "msg": msg,
                         **stock_web.news_effect_range()})


def _stock_action(result: str, qq: int) -> JSONResponse:
    """把 QQ 端原本文案 + 操作后的最新状态一起返回给网页"""
    data = stock_web.overview(qq)
    if _stock_admin(qq):
        data["admin"] = stock_web.news_effect_range()
    return JSONResponse({"ok": True, "msg": result, "overview": data})


@app.post("/api/stock/buy")
def stock_buy(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return _stock_action(stock_web.buy(
        qq, payload.get("code"), payload.get("shares"),
        payload.get("leverage", 1)), qq)


@app.post("/api/stock/sell")
def stock_sell(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return _stock_action(stock_web.sell(qq, payload.get("code"), payload.get("shares")), qq)


@app.post("/api/stock/short")
def stock_short(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """开空：押注某家企业会跌"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return _stock_action(stock_web.short(qq, payload.get("code"), payload.get("shares")), qq)


@app.post("/api/stock/cover")
def stock_cover(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """平空：传 id 只平那一笔；不填则全部了结"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return _stock_action(stock_web.cover(qq, payload.get("code"), payload.get("shares"),
                                         payload.get("id")), qq)


@app.post("/api/stock/sector")
def stock_sector(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """最大股东改营 / 拓展经营方向"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return _stock_action(
        stock_web.change_sector(qq, payload.get("code"), payload.get("sectors"),
                                payload.get("replace", True)), qq)


@app.post("/api/stock/bond_buy")
def stock_bond_buy(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return _stock_action(stock_web.bond_buy(qq, payload.get("code"), payload.get("shares")), qq)


@app.post("/api/stock/bond_sell")
def stock_bond_sell(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return _stock_action(stock_web.bond_sell(qq, payload.get("code"), payload.get("shares")), qq)


@app.post("/api/stock/bond_policy")
def stock_bond_policy(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return _stock_action(stock_web.bond_policy(qq, payload.get("code"), payload.get("text")), qq)


@app.post("/api/stock/deposit")
def stock_deposit(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """猫眼石兑换猫薄荷"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return _stock_action(stock_web.deposit(qq, payload.get("stone")), qq)


@app.post("/api/stock/withdraw")
def stock_withdraw(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """猫薄荷兑换猫眼石"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return _stock_action(stock_web.withdraw(qq, payload.get("stone")), qq)


# ---------- 股东大会 ----------

def _meeting_response(data: dict, qq: int) -> JSONResponse:
    data["overview"] = stock_web.overview(qq)
    return JSONResponse(data)


@app.get("/api/stock/meeting")
def stock_meeting_state(code: str = "", cat_token: str = Cookie(default="")) -> JSONResponse:
    """读取董事会状态；到点时会自动推进总结与确认"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    data = stock_web.meeting_state(qq, code)
    # 散会时顺带带回最新行情，前端据此刷新公司方针，不用退出重进
    if not data.get("active") or (data.get("meeting") or {}).get("status") == "closed":
        data["overview"] = stock_web.overview(qq)
    return JSONResponse(data)


@app.post("/api/stock/meeting/start")
def stock_meeting_start(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return _meeting_response(stock_web.meeting_start(qq, payload.get("code")), qq)


@app.post("/api/stock/meeting/say")
def stock_meeting_say(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return _meeting_response(
        stock_web.meeting_say(qq, payload.get("code"), payload.get("text")), qq)


@app.post("/api/stock/meeting/policy")
def stock_meeting_policy(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return _meeting_response(
        stock_web.meeting_set_policy(qq, payload.get("code"), payload.get("text")), qq)


@app.post("/api/stock/meeting/vote")
def stock_meeting_vote(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    choice = payload.get("choice")
    if not choice and "approve" in payload:
        choice = "ai" if payload.get("approve") else "old"
    return _meeting_response(
        stock_web.meeting_vote(qq, payload.get("code"), choice), qq)


@app.post("/api/stock/meeting/finish")
def stock_meeting_finish(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    return _meeting_response(stock_web.meeting_finish(qq, payload.get("code")), qq)


@app.post("/api/stock/war/start")
def stock_war_start(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """大股东对同业公司发动商战"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    data = stock_web.war_start(qq, payload.get("code"), payload.get("my_code"))
    data["overview"] = stock_web.overview(qq)
    return JSONResponse(data)


@app.post("/api/stock/war/activity")
def stock_war_activity(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    """交战股东在当地花钱挤压对手或宣传自己"""
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    data = stock_web.war_activity(qq, payload.get("code"),
                                  payload.get("country"), payload.get("kind"))
    data["overview"] = stock_web.overview(qq)
    return JSONResponse(data)


# ==================== 意见栏 ====================

_FEEDBACK_PATH = os.path.join(_NEWBOT_DIR, "assets", "feedback.json")
_FEEDBACK_MAX = 300          # 最多保留多少条留言
_FEEDBACK_TEXT_MAX = 500
_FEEDBACK_REPLY_MAX = 300
_FEEDBACK_COOLDOWN = 15      # 同一账号两次留言的最小间隔（秒）
_FEEDBACK_LOCK = threading.Lock()


def _load_feedback() -> list:
    if not os.path.exists(_FEEDBACK_PATH):
        return []
    try:
        with open(_FEEDBACK_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def _save_feedback(items: list) -> None:
    os.makedirs(os.path.dirname(_FEEDBACK_PATH), exist_ok=True)
    tmp = _FEEDBACK_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items[-_FEEDBACK_MAX:], f, ensure_ascii=False, indent=2)
    os.replace(tmp, _FEEDBACK_PATH)


def _feedback_view(item: dict, qq: int, is_admin: bool) -> dict:
    """留言对外结构：普通玩家看不到别人的 QQ"""
    view = {
        "id": int(item.get("id", 0) or 0),
        "nick": (player_name(item.get("qq"), item.get("nick") or "")
                 if item.get("qq") else (item.get("nick") or "无名喵")),
        "text": item.get("text", ""),
        "ts": float(item.get("ts", 0) or 0),
        "status": item.get("status") or "pending",
        "reply": item.get("reply", ""),
        "reply_ts": float(item.get("reply_ts", 0) or 0),
        "is_mine": int(item.get("qq", 0) or 0) == qq,
    }
    if is_admin:
        view["qq"] = int(item.get("qq", 0) or 0)
    return view


@app.get("/api/feedback")
def feedback_list(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    is_admin = Config.is_admin(qq)
    items = _load_feedback()
    views = [_feedback_view(item, qq, is_admin) for item in items]
    views.reverse()
    return JSONResponse({"ok": True, "items": views, "qq": qq, "is_admin": is_admin})


@app.post("/api/feedback")
def feedback_add(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    text = str(payload.get("text", "")).strip()
    if not text:
        return JSONResponse({"ok": False, "msg": "留言不能是空的喵"}, status_code=400)
    if len(text) > _FEEDBACK_TEXT_MAX:
        return JSONResponse(
            {"ok": False, "msg": f"留言最多 {_FEEDBACK_TEXT_MAX} 字喵"}, status_code=400)
    with _FEEDBACK_LOCK:
        items = _load_feedback()
        now = time.time()
        for item in items:
            if int(item.get("qq", 0) or 0) == qq \
                    and now - float(item.get("ts", 0) or 0) < _FEEDBACK_COOLDOWN:
                return JSONResponse(
                    {"ok": False, "msg": "留言太快了，稍等几秒再发喵"}, status_code=429)
        entry = {
            "id": max([int(i.get("id", 0) or 0) for i in items] + [0]) + 1,
            "qq": qq, "nick": _nick_of(qq), "text": text, "ts": now,
            "status": "pending", "reply": "", "reply_ts": 0,
        }
        items.append(entry)
        _save_feedback(items)
    return JSONResponse({"ok": True, "item": _feedback_view(entry, qq, Config.is_admin(qq))})


@app.post("/api/feedback/review")
def feedback_review(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    if not Config.is_admin(qq):
        return JSONResponse({"ok": False, "msg": "只有管理员能处理留言喵"}, status_code=403)
    try:
        fid = int(payload.get("id"))
    except (TypeError, ValueError):
        return JSONResponse({"ok": False, "msg": "留言编号不对喵"}, status_code=400)
    status = str(payload.get("status") or "").strip()
    if status and status not in ("pending", "approved", "rejected"):
        return JSONResponse({"ok": False, "msg": "状态只能是 pending/approved/rejected"}, status_code=400)
    reply = str(payload.get("reply") or "").strip()
    if len(reply) > _FEEDBACK_REPLY_MAX:
        return JSONResponse(
            {"ok": False, "msg": f"回复最多 {_FEEDBACK_REPLY_MAX} 字喵"}, status_code=400)
    with _FEEDBACK_LOCK:
        items = _load_feedback()
        target = None
        for item in items:
            if int(item.get("id", 0) or 0) == fid:
                target = item
                break
        if target is None:
            return JSONResponse({"ok": False, "msg": "找不到这条留言喵"}, status_code=404)
        if status:
            target["status"] = status
        if reply or "reply" in payload:
            target["reply"] = reply
            target["reply_ts"] = time.time() if reply else 0
        _save_feedback(items)
    return JSONResponse({"ok": True, "item": _feedback_view(target, qq, True)})


# ==================== 卡牌问题反馈（独立存储，不混进网页意见栏） ====================

_CG_FB_PATH = os.path.join(_NEWBOT_DIR, "assets", "card_feedback.json")
_CG_FB_MAX = 2000
_CG_FB_TEXT_MAX = 500
_CG_FB_REPLY_MAX = 300
_CG_FB_COOLDOWN = 10
_CG_FB_LOCK = threading.Lock()


def _load_cg_fb() -> list:
    if not os.path.exists(_CG_FB_PATH):
        return []
    try:
        with open(_CG_FB_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def _save_cg_fb(items: list) -> None:
    os.makedirs(os.path.dirname(_CG_FB_PATH), exist_ok=True)
    tmp = _CG_FB_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items[-_CG_FB_MAX:], f, ensure_ascii=False, indent=2)
    os.replace(tmp, _CG_FB_PATH)


def _cg_fb_view(item: dict, qq: int, is_admin: bool) -> dict:
    view = {
        "id": int(item.get("id", 0) or 0),
        "nick": (player_name(item.get("qq"), item.get("nick") or "")
                 if item.get("qq") else (item.get("nick") or "无名喵")),
        "card_id": item.get("card_id", ""),
        "card_name": item.get("card_name", ""),
        "source": item.get("source", ""),
        "type": item.get("type", ""),
        "text": item.get("text", ""),
        "ts": float(item.get("ts", 0) or 0),
        "status": item.get("status") or "pending",
        "reply": item.get("reply", ""),
        "reply_ts": float(item.get("reply_ts", 0) or 0),
        "is_mine": int(item.get("qq", 0) or 0) == qq,
    }
    if is_admin:
        view["qq"] = int(item.get("qq", 0) or 0)
    return view


@app.get("/api/cg/feedback")
def cg_feedback_list(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    is_admin = Config.is_admin(qq)
    items = _load_cg_fb()
    views = [_cg_fb_view(item, qq, is_admin) for item in items]
    views.reverse()
    return JSONResponse({"ok": True, "items": views, "qq": qq, "is_admin": is_admin})


@app.post("/api/cg/feedback")
def cg_feedback_add(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    text = str(payload.get("text", "")).strip()
    if not text:
        return JSONResponse({"ok": False, "msg": "说说这张卡哪里不对喵"}, status_code=400)
    if len(text) > _CG_FB_TEXT_MAX:
        return JSONResponse(
            {"ok": False, "msg": f"说明最多 {_CG_FB_TEXT_MAX} 字喵"}, status_code=400)
    with _CG_FB_LOCK:
        items = _load_cg_fb()
        now = time.time()
        for item in items:
            if int(item.get("qq", 0) or 0) == qq \
                    and now - float(item.get("ts", 0) or 0) < _CG_FB_COOLDOWN:
                return JSONResponse(
                    {"ok": False, "msg": "提交太快了，稍等几秒再发喵"}, status_code=429)
        entry = {
            "id": max([int(i.get("id", 0) or 0) for i in items] + [0]) + 1,
            "qq": qq, "nick": _nick_of(qq),
            "card_id": str(payload.get("card_id") or "")[:64],
            "card_name": str(payload.get("card_name") or "")[:64],
            "source": str(payload.get("source") or "")[:64],
            "type": str(payload.get("type") or "其他")[:24],
            "text": text, "ts": now,
            "status": "pending", "reply": "", "reply_ts": 0,
        }
        items.append(entry)
        _save_cg_fb(items)
    return JSONResponse({"ok": True, "item": _cg_fb_view(entry, qq, Config.is_admin(qq))})


@app.post("/api/cg/feedback/review")
def cg_feedback_review(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    if not Config.is_admin(qq):
        return JSONResponse({"ok": False, "msg": "只有管理员能处理反馈喵"}, status_code=403)
    try:
        fid = int(payload.get("id"))
    except (TypeError, ValueError):
        return JSONResponse({"ok": False, "msg": "反馈编号不对喵"}, status_code=400)
    status = str(payload.get("status") or "").strip()
    if status and status not in ("pending", "approved", "rejected"):
        return JSONResponse({"ok": False, "msg": "状态只能是 pending/approved/rejected"}, status_code=400)
    reply = str(payload.get("reply") or "").strip()
    if len(reply) > _CG_FB_REPLY_MAX:
        return JSONResponse(
            {"ok": False, "msg": f"回复最多 {_CG_FB_REPLY_MAX} 字喵"}, status_code=400)
    with _CG_FB_LOCK:
        items = _load_cg_fb()
        target = None
        for item in items:
            if int(item.get("id", 0) or 0) == fid:
                target = item
                break
        if target is None:
            return JSONResponse({"ok": False, "msg": "找不到这条反馈喵"}, status_code=404)
        if status:
            target["status"] = status
        if reply or "reply" in payload:
            target["reply"] = reply
            target["reply_ts"] = time.time() if reply else 0
        _save_cg_fb(items)
    return JSONResponse({"ok": True, "item": _cg_fb_view(target, qq, True)})


# ==================== 卡牌抽卡存档（登录玩家存服务器，游客只存本地） ====================

_CG_SAVE_DIR = os.path.join(_NEWBOT_DIR, "assets", "cardgame", "web_saves")
_CG_SAVE_LOCK = threading.Lock()


def _cg_save_path(qq: int) -> str:
    return os.path.join(_CG_SAVE_DIR, f"{int(qq)}.json")


def _cg_int(v, lo: int, hi: int, default: int = 0) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def _cg_sanitize_state(raw):
    """只保留卡牌存档需要的字段并限制大小，防止脏数据写进服务器"""
    if not isinstance(raw, dict):
        return None
    packs_raw = raw.get("packs") if isinstance(raw.get("packs"), dict) else {}
    free_raw = raw.get("free") if isinstance(raw.get("free"), dict) else {}
    state = {
        "v": 1,
        "yarn": _cg_int(raw.get("yarn"), 0, 10 ** 9),
        "packs": {k: _cg_int(packs_raw.get(k), 0, 10 ** 6)
                  for k in ("normal", "big", "rare")},
        "free": {k: _cg_int(free_raw.get(k), 0, 10 ** 15)
                 for k in ("normal", "big", "rare")},
    }
    owned = {}
    owned_raw = raw.get("owned") if isinstance(raw.get("owned"), dict) else {}
    for cid, val in owned_raw.items():
        if len(owned) >= 10000:
            break
        cid = str(cid)[:100]
        if cid and val:
            owned[cid] = 1
    state["owned"] = owned

    history = []
    for h in (raw.get("history") if isinstance(raw.get("history"), list) else [])[:20]:
        if not isinstance(h, dict):
            continue
        items = []
        for it in (h.get("items") if isinstance(h.get("items"), list) else [])[:6]:
            if not isinstance(it, dict):
                continue
            items.append({
                "n": str(it.get("n", ""))[:64],
                "r": str(it.get("r", ""))[:16],
                "dup": bool(it.get("dup")),
                "gain": _cg_int(it.get("gain"), 0, 1000),
            })
        history.append({
            "t": _cg_int(h.get("t"), 0, 10 ** 15),
            "type": str(h.get("type", ""))[:16],
            "items": items,
        })
    state["history"] = history

    feedback = []
    for f in (raw.get("feedback") if isinstance(raw.get("feedback"), list) else [])[:60]:
        if not isinstance(f, dict):
            continue
        feedback.append({
            "t": _cg_int(f.get("t"), 0, 10 ** 15),
            "type": str(f.get("type", ""))[:32],
            "card": str(f.get("card", ""))[:64],
            "text": str(f.get("text", ""))[:500],
            "sent": bool(f.get("sent")),
        })
    state["feedback"] = feedback
    return state


def _cg_load_save(qq: int):
    path = _cg_save_path(qq)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("state"), dict):
        return None
    return data


@app.get("/api/cardgame/state")
def cardgame_state_get(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    with _CG_SAVE_LOCK:
        item = _cg_load_save(qq)
    if not item:
        return JSONResponse({"ok": True, "state": None, "updated_at": 0})
    return JSONResponse({"ok": True, "state": item.get("state"),
                         "updated_at": float(item.get("updated_at", 0) or 0)})


@app.post("/api/cardgame/state")
def cardgame_state_save(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    state = _cg_sanitize_state(payload.get("state"))
    if state is None:
        return JSONResponse({"ok": False, "msg": "存档格式不对喵"}, status_code=400)
    now = time.time()
    with _CG_SAVE_LOCK:
        os.makedirs(_CG_SAVE_DIR, exist_ok=True)
        path = _cg_save_path(qq)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"state": state, "updated_at": now}, f, ensure_ascii=False)
        os.replace(tmp, path)
    return JSONResponse({"ok": True, "updated_at": now})


# ==================== 猜谜题库修正（仅管理员） ====================

_GUESS_FIX = {
    "sanguo": {
        "title": "猜三国",
        "path": os.path.join(_NEWBOT_DIR, "assets", "sanguo_guess", "data_cleaned.json"),
        "key": "characters",
        "columns": ["name", "aliases", "faction", "factions", "identity", "gender", "clan",
                    "hometown", "hometown_detail", "hometown_region", "hometown_state",
                    "birth", "birth_approx", "death", "death_approx",
                    "active_period", "ending", "leadership", "war", "intellect", "politics",
                    "charm", "fame", "rank", "events", "relations"],
    },
    "game": {
        "title": "猜游戏",
        "path": os.path.join(_NEWBOT_DIR, "assets", "game_guess", "data.json"),
        "key": "games",
        "columns": ["name", "name_en", "aliases", "platforms", "genres", "year",
                    "developers", "publishers", "metacritic", "steam_pct", "sales",
                    "series", "themes", "steam_reviews", "award_nominee", "award_sources",
                    "sitelinks"],
    },
    "mh": {
        "title": "猜怪物猎人",
        "path": os.path.join(_NEWBOT_DIR, "assets", "monster_hunter", "data.json"),
        "key": "monsters",
        "columns": ["name", "name_en", "name_ja", "aliases", "species", "elements",
                    "weaknesses", "ailments", "first_game", "debut_year", "tags"],
    },
    "sts": {
        "title": "猜杀戮尖塔卡牌",
        "path": os.path.join(_NEWBOT_DIR, "assets", "sts_cards", "data.json"),
        "key": "cards",
        "columns": ["name", "name_en", "base_name", "aliases", "color", "type",
                    "rarity", "rarity_num", "cost_num", "cost_text", "damage", "block",
                    "target", "traits", "version", "description", "upgrade_description"],
    },
}
_GUESS_LOCK = threading.Lock()
_GUESS_ALWAYS = ["name", "name_en", "id", "aliases"]


def _guess_load(conf: dict) -> dict:
    if not os.path.exists(conf["path"]):
        return {conf["key"]: []}
    with open(conf["path"], "r", encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, dict) else {conf["key"]: data}


def _guess_save(conf: dict, data: dict) -> None:
    path = conf["path"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        with open(path, "rb") as src, open(path + ".bak", "wb") as dst:
            dst.write(src.read())
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def _guess_cast(old, raw):
    """按原值类型把前端传来的文本转回去（列表用逗号/换行分隔）。"""
    if isinstance(old, bool):
        return str(raw).strip().lower() in ("1", "true", "yes", "是")
    if isinstance(old, list):
        if isinstance(raw, list):
            return [str(x).strip() for x in raw if str(x).strip()]
        text = str(raw).replace("，", ",").replace("、", ",").replace(";", ",").replace("；", ",")
        parts = []
        for chunk in text.replace("\r", "\n").split("\n"):
            parts.extend(chunk.split(","))
        return [p.strip() for p in parts if p.strip()]
    if isinstance(old, int) and not isinstance(old, bool):
        text = str(raw).strip()
        try:
            return int(float(text))
        except ValueError:
            return 0
    if isinstance(old, float):
        text = str(raw).strip()
        try:
            return float(text)
        except ValueError:
            return 0.0
    return str(raw)


def _guess_row(row: dict, columns: list) -> dict:
    out = {"id": row.get("id", "")}
    for col in columns:
        out[col] = row.get(col, "")
    return out


@app.get("/api/guessfix/meta")
def guessfix_meta(cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    if not Config.is_admin(qq):
        return JSONResponse({"ok": False, "msg": "只有管理员能改题库喵"}, status_code=403)
    games = []
    for key, conf in _GUESS_FIX.items():
        item = {"key": key, "title": conf["title"], "columns": conf["columns"], "count": 0}
        try:
            rows = _guess_load(conf).get(conf["key"]) or []
            item["count"] = len(rows)
        except (OSError, ValueError) as exc:
            item["error"] = str(exc)
        games.append(item)
    return JSONResponse({"ok": True, "games": games, "is_admin": True})


@app.get("/api/guessfix/list")
def guessfix_list(game: str = "", q: str = "", limit: int = 50, offset: int = 0,
                  cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    if not Config.is_admin(qq):
        return JSONResponse({"ok": False, "msg": "只有管理员能改题库喵"}, status_code=403)
    conf = _GUESS_FIX.get(game)
    if not conf:
        return JSONResponse({"ok": False, "msg": "未知题库喵"}, status_code=400)
    try:
        rows = _guess_load(conf).get(conf["key"]) or []
    except (OSError, ValueError) as exc:
        return JSONResponse({"ok": False, "msg": f"题库读取失败：{exc}"}, status_code=500)
    kw = (q or "").strip().lower()
    if kw:
        def hit(row: dict) -> bool:
            for field in ("id", "name", "name_en", "base_name", "key"):
                if kw in str(row.get(field, "")).lower():
                    return True
            alias = row.get("aliases") or []
            if isinstance(alias, list) and any(kw in str(a).lower() for a in alias):
                return True
            return False
        rows = [r for r in rows if hit(r)]
    limit = max(1, min(int(limit or 50), 200))
    offset = max(0, int(offset or 0))
    page = [_guess_row(r, conf["columns"]) for r in rows[offset:offset + limit]]
    return JSONResponse({"ok": True, "total": len(rows), "offset": offset,
                         "limit": limit, "columns": conf["columns"], "rows": page})


@app.post("/api/guessfix/update")
def guessfix_update(payload: dict, cat_token: str = Cookie(default="")) -> JSONResponse:
    qq = _auth_qq(cat_token)
    if qq is None:
        return JSONResponse({"ok": False, "msg": "未登录喵"}, status_code=401)
    if not Config.is_admin(qq):
        return JSONResponse({"ok": False, "msg": "只有管理员能改题库喵"}, status_code=403)
    game = str(payload.get("game") or "")
    conf = _GUESS_FIX.get(game)
    if not conf:
        return JSONResponse({"ok": False, "msg": "未知题库喵"}, status_code=400)
    rid = str(payload.get("id") or "")
    fields = payload.get("fields") or {}
    if not rid or not isinstance(fields, dict) or not fields:
        return JSONResponse({"ok": False, "msg": "缺少要修改的字段喵"}, status_code=400)
    allowed = set(conf["columns"]) | set(_GUESS_ALWAYS)
    bad = [f for f in fields if f not in allowed]
    if bad:
        return JSONResponse({"ok": False, "msg": f"不支持修改字段：{','.join(bad)}"}, status_code=400)
    with _GUESS_LOCK:
        data = _guess_load(conf)
        rows = data.get(conf["key"]) or []
        target = None
        for row in rows:
            if str(row.get("id", "")) == rid:
                target = row
                break
        if target is None:
            return JSONResponse({"ok": False, "msg": "找不到这条记录喵"}, status_code=404)
        for field, raw in fields.items():
            target[field] = _guess_cast(target.get(field), raw)
        data[conf["key"]] = rows
        _guess_save(conf, data)
    return JSONResponse({"ok": True, "row": _guess_row(target, conf["columns"])})
