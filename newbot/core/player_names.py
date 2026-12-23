"""玩家显示名解析：改名昵称优先 → QQ 昵称 → 「玩家+QQ号」。

改名昵称存在远征队玩家存档的 nick 字段；QQ 昵称在机器人收到消息时顺带
记到 assets/player_names.json，这样网页端等拿不到消息上下文的地方也能用。
"""

import json
import os
import re
import threading

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # newbot/
_QQ_NAMES_PATH = os.path.join(_BASE_DIR, "assets", "player_names.json")

_LOCK = threading.RLock()
_qq_names = {}
_qq_names_mtime = None
_nicks = {}
_nicks_mtime = None


def _players_path() -> str:
    from plugins.cat_config import CatConfig
    return CatConfig.CAT_PLAYERS_PATH


def _read_json(path: str):
    try:
        with open(path, "r", encoding="utf-8") as fp:
            return json.load(fp)
    except (OSError, ValueError):
        return {}


def _load_qq_names() -> None:
    """QQ 昵称缓存，文件变动（mtime 变化）时重新加载"""
    global _qq_names, _qq_names_mtime
    try:
        mtime = os.path.getmtime(_QQ_NAMES_PATH)
    except OSError:
        return
    if mtime == _qq_names_mtime:
        return
    with _LOCK:
        if mtime == _qq_names_mtime:
            return
        data = _read_json(_QQ_NAMES_PATH)
        _qq_names = {str(k): str(v) for k, v in data.items() if v}
        _qq_names_mtime = mtime


def _load_nicks() -> None:
    """玩家改名昵称缓存，玩家存档变动时重新加载"""
    global _nicks, _nicks_mtime
    path = _players_path()
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return
    if mtime == _nicks_mtime:
        return
    with _LOCK:
        if mtime == _nicks_mtime:
            return
        data = _read_json(path)
        _nicks = {str(k): str((v or {}).get("nick") or "").strip()
                  for k, v in data.items() if isinstance(v, dict)}
        _nicks_mtime = mtime


def is_default_name(name: str, qq) -> bool:
    """是否还是「玩家+QQ号」这类初始名字"""
    name = (name or "").strip()
    if not name:
        return True
    return bool(re.fullmatch(rf"玩家\s*[-—－_·\s]*{re.escape(str(qq))}", name))


def remember_qq_name(qq, name: str) -> None:
    """记下 QQ 昵称（仅名字变化时才写文件）"""
    global _qq_names_mtime
    qq = str(qq or "").strip()
    name = (name or "").strip()
    if not qq or not name:
        return
    _load_qq_names()
    with _LOCK:
        if _qq_names.get(qq) == name:
            return
        _qq_names[qq] = name
        try:
            os.makedirs(os.path.dirname(_QQ_NAMES_PATH), exist_ok=True)
            tmp = _QQ_NAMES_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fp:
                json.dump(_qq_names, fp, ensure_ascii=False, indent=1)
            os.replace(tmp, _QQ_NAMES_PATH)
            _qq_names_mtime = os.path.getmtime(_QQ_NAMES_PATH)
        except OSError:
            pass


def player_name(qq, qq_name: str = "") -> str:
    """玩家显示名：改名优先，其次 QQ 昵称（本次消息里的或记下的），最后「玩家+QQ号」"""
    _load_nicks()
    _load_qq_names()
    key = str(qq)
    nick = (_nicks.get(key) or "").strip()
    if nick and not is_default_name(nick, key):
        return nick
    name = (qq_name or "").strip() or (_qq_names.get(key) or "")
    return name or f"玩家{key}"


def needs_qq_name(qq) -> bool:
    """没改名、也没记下 QQ 昵称，显示出来只会是「玩家+QQ号」"""
    _load_nicks()
    _load_qq_names()
    key = str(qq)
    nick = (_nicks.get(key) or "").strip()
    if nick and not is_default_name(nick, key):
        return False
    return not _qq_names.get(key)
