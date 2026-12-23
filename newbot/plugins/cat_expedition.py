import json
import os
import random
import re
import time
from datetime import date, timedelta
from typing import List, Optional

from PIL import Image, ImageDraw, ImageFont

from config import Config
from plugins.cat_config import CatConfig
from core.message_sender import MessageSender, Target
from core.command_router import CommandRouter, CommandContext
from core.player_names import player_name, needs_qq_name, remember_qq_name
from core.web_auth import check_password_text, hash_password, make_salt

# 稀有度：排序、编号字母、文字颜色（图鉴用）
CAT_RARITY_ORDER = ["normal", "rare", "epic", "legend", "hidden"]
CAT_RARITY_LETTER = {"normal": "N", "rare": "R", "epic": "E", "legend": "L", "hidden": "H"}
CAT_RARITY_RGB = {
    "normal": (90, 90, 90),
    "rare": (40, 110, 200),
    "epic": (150, 70, 200),
    "legend": (210, 140, 20),
    "hidden": (200, 35, 50),
}
CAT_TEXT_RGB = (60, 45, 35)
CAT_STAR_RGB = (225, 170, 30)
# 鱼干 / 猫眼石 全服流水（一行一笔，便于事后对账）
CAT_CURRENCY_LOG_PATH = os.path.join(CatConfig.CAT_EXPEDITION_DIR, "currency_log.jsonl")

# 娱乐指令「喵充值」的汇率文案（充值需找到文中对应的柜员）
RECHARGE_RATES_TEXT = (
    "【喵充值 · 业务细则 第一页】\n"
    "🪄 加隆（巫师界）：1 加隆 ≈ 100 鱼干 + 1 猫眼石\n"
    "   古灵阁柜员：妖精今天心情不错，多给一颗石头，别问，问就是魔法。\n"
    "🧝 卢比（海拉鲁王国）：1 绿卢比 ≈ 200 鱼干 + 2 猫眼石\n"
    "   海拉鲁柜员：砸罐子致富是本地传统，林克已经砸了三十年，罐子还没绝种。\n"
    "🍃 铃钱（狸克商店）：1,000 铃钱 ≈ 100 鱼干 + 1 猫眼石\n"
    "   狸克柜员：可以分期，利息用鱼干结算，还不完就帮你把房贷再续三十年。\n"
    "🖤 吉欧（圣巢）：100 吉欧 ≈ 300 鱼干 + 3 猫眼石\n"
    "   德特茅斯柜员：坐长椅免费，但掉在路上的钱包概不负责。\n"
    "⭐ 信用点（银河帝国）：1 信用点 ≈ 500 鱼干 + 5 猫眼石\n"
    "   帝国铸币局柜员：不接受绝地武士讲价，也不接受原力转账。\n"
    "💠 源色（远征队营地）：1 源色 ≈ 400 鱼干 + 4 猫眼石\n"
    "   远征队柜员：第 33 次远征的预算就这么多，再多就得等第 34 次了。\n"
    "下一页：喵充值 第二页\n"
    "充值需找到本页中对应的柜员办理。"
)

RECHARGE_MORE_TEXT = (
    "【喵充值 · 业务细则 第二页】\n"
    "⛰️ 摩拉（璃月）：1,000 摩拉 ≈ 100 鱼干 + 1 猫眼石\n"
    "   派蒙柜员：就这？我一口能吃掉三千摩拉，还能顺便把你吃穷。\n"
    "💎 源石（泰拉）：1 源石 ≈ 1,200 鱼干 + 12 猫眼石\n"
    "   凯尔希柜员：理智归零可以补，钱包归零没人管。\n"
    "🟩 绿宝石（村民集市）：1 绿宝石 ≈ 800 鱼干 + 8 猫眼石\n"
    "   村民柜员：64 个才肯换，少一个都不行，这叫市场经济。\n"
    "🌍 铂金币（矿工公会）：1 铂金币 ≈ 3,000 鱼干 + 30 猫眼石\n"
    "   向导柜员：建议先挖点矿，再挖点更多矿，最后把矿卖了换猫眼石。\n"
    "🐉 金币（艾泽拉斯）：100 金币 ≈ 600 鱼干 + 6 猫眼石\n"
    "   地精柜员：时间就是金钱，朋友；金钱也是金钱，朋友。\n"
    "💰 通用货币（$）：1,000 $ ≈ 100 鱼干 + 1 猫眼石\n"
    "   馆主柜员：这钱连个正经名字都没取，只认 $ 符号，而且只收现金。\n"
    "🥤 瓶盖（废土）：100 瓶盖 ≈ 700 鱼干 + 7 猫眼石\n"
    "   废土柜员：汇率随辐射尘浮动，全看今天变异老鼠的心情。\n"
    "📜 塞普汀（天际省）：1 塞普汀 ≈ 100 鱼干 + 1 猫眼石\n"
    "   龙裔柜员：先让我在账本上记一笔，万一这单亏了我就划掉。\n"
    "⚔️ 克朗（北方诸国）：10 克朗 ≈ 600 鱼干 + 6 猫眼石\n"
    "   杰洛特柜员：来局昆特牌吗？赢了给你打折，输了把猫眼石留下。\n"
    "🌘 卢恩（交界地）：1,000 卢恩 ≈ 500 鱼干 + 5 猫眼石\n"
    "   褪色者柜员：怎么又被收走了？哦，是又死了一次啊。\n"
    "🌆 欧元（夜之城）：1 欧元 ≈ 1,000 鱼干 + 10 猫眼石\n"
    "   中间人柜员：先抽三成，再抽三成，剩下的看心情给你。\n"
    "下一页：喵充值 第三页\n"
    "充值需找到本页中对应的柜员办理。"
)

RECHARGE_MORE2_TEXT = (
    "【喵充值 · 业务细则 第三页】\n"
    "🧙 吉尔（飞空艇港）：100 吉尔 ≈ 400 鱼干 + 4 猫眼石\n"
    "   陆行鸟柜员：驮货抵账可以，但别指望我驮你去月球。\n"
    "🐲 金币（勇者公会）：100 金币 ≈ 500 鱼干 + 5 猫眼石\n"
    "   史莱姆柜员：交税可以，但请不要一边交税一边打我。\n"
    "🦴 调查点数（猎人公会）：100 点 ≈ 200 鱼干 + 2 猫眼石\n"
    "   猎人柜员：素材比钱值钱，猫眼石比素材值钱，猫比猫眼石值钱。\n"
    "🌌 星琼（星穹列车）：1 星琼 ≈ 2,000 鱼干 + 20 猫眼石\n"
    "   三月七柜员：抽签优先于吃饭，吃饭优先于睡觉，睡觉是什么？\n"
    "🥕 金币（鹈鹕镇）：1,000 金币 ≈ 300 鱼干 + 3 猫眼石\n"
    "   皮埃尔柜员：本周特价，爱买不买，反正你明天还得来。\n"
    "🕯️ 魂（传火祭祀场）：1,000 魂 ≈ 100 鱼干 + 1 猫眼石\n"
    "   防火女柜员：还要再死几次呢？死够了猫眼石就攒够了。\n"
    "🏰 金币（士官学校）：100 金币 ≈ 600 鱼干 + 6 猫眼石\n"
    "   军师柜员：军费一分都不能省，省下来也进不了你的口袋。\n"
    "🍡 金币（丰饶牧场）：1,000 金币 ≈ 200 鱼干 + 2 猫眼石\n"
    "   女神柜员：投币许愿另算，许愿池不接受分期。\n"
    "🧪 G（开发商会）：100 G ≈ 500 鱼干 + 5 猫眼石\n"
    "   社长柜员：账面上从头到尾只有一个 G，先建个能收钱的塔。\n"
    "🪙 银币（剑湾）：100 银币 ≈ 400 鱼干 + 4 猫眼石\n"
    "   盖尔柜员：我只收魔法物品，你要硬塞猫眼石我也不是不能收。\n"
    "下一页：喵充值 第四页\n"
    "充值需找到本页中对应的柜员办理。"
)

RECHARGE_LITERATURE_TEXT = (
    "【喵充值 · 业务细则 第四页】\n"
    "📖 金龙（维斯特洛）：1 金龙 = 210 银鹿 ≈ 2,500 鱼干 + 25 猫眼石\n"
    "   兰尼斯特柜员：有债必偿，没债也照收，冬天来了先囤点猫眼石。\n"
    "🗡️ 金路易（马赛港）：1 金路易 = 20 法郎 ≈ 3,000 鱼干 + 30 猫眼石\n"
    "   伯爵柜员：复仇不找零，多出来的算小费。\n"
    "🔍 几尼（贝克街）：1 几尼 ≈ 1,500 鱼干 + 15 猫眼石\n"
    "   华生柜员：这个案子值这个价，毕竟凶手比汇率还难找。\n"
    "💍 杜卡特（威尼斯）：1 杜卡特 ≈ 1,800 鱼干 + 18 猫眼石\n"
    "   夏洛克柜员：只收一磅肉，不收猫眼石，除非你切得够整齐。\n"
    "🐒 两银子（东土）：1 两银子 ≈ 5,000 鱼干 + 50 猫眼石\n"
    "   悟空柜员：俺老孙只认花果山的钱，你这猫眼石倒是有点眼熟。\n"
    "🌶️ 香料（厄拉科斯）：1 克香料 ≈ 8,800 鱼干 + 88 猫眼石\n"
    "   宇航公会柜员：导航费另计，香料另计，呼吸也另计。\n"
    "🚀 信用点（联合政府）：1 信用点 ≈ 100 鱼干 + 1 猫眼石\n"
    "   面壁者柜员：这是计划的一部分，至于哪部分，我不能说。\n"
    "本细则共四页，已全部列明。\n"
    "充值需找到本页中对应的柜员办理。"
)

# 详情卡片表格线坐标（底图 1536x1536，已检测）
_X_LABEL_END, _X_PHOTO_L, _X_PHOTO_R, _X_RIGHT = 438, 769, 1099, 1428
_Y_TOP, _Y_R1, _Y_R2, _Y_JOB = 235, 401, 483, 566
_Y_STRIP, _Y_TRAIT, _Y_INTRO, _Y_BOTTOM = 816, 899, 1064, 1402
_PAD = 12
CAT_CELLS = {
    "name":   (_X_LABEL_END + _PAD, _Y_TOP + _PAD,  _X_PHOTO_L - _PAD, _Y_R1 - _PAD),
    "star":   (_X_LABEL_END + _PAD, _Y_R1 + _PAD,   _X_PHOTO_L - _PAD, _Y_R2 - _PAD),
    "rarity": (_X_LABEL_END + _PAD, _Y_R2 + _PAD,   _X_PHOTO_L - _PAD, _Y_JOB - _PAD),
    "photo":  (_X_PHOTO_R + _PAD,  _Y_TOP + _PAD,   _X_RIGHT - _PAD,  _Y_JOB - _PAD),
    "job":    (_X_LABEL_END + _PAD, _Y_JOB + _PAD,  _X_PHOTO_L - _PAD, _Y_STRIP - _PAD),
    "job_name": (_X_LABEL_END + _PAD, _Y_STRIP + _PAD, _X_PHOTO_L - _PAD, _Y_TRAIT - _PAD),
    "origin": (_X_PHOTO_R + _PAD,  _Y_JOB + _PAD,  _X_RIGHT - _PAD,  _Y_STRIP - _PAD),
    "origin_name": (_X_PHOTO_R + _PAD, _Y_STRIP + _PAD, _X_RIGHT - _PAD, _Y_TRAIT - _PAD),
    "trait":  (_X_LABEL_END + _PAD, _Y_TRAIT + _PAD, _X_RIGHT - _PAD,  _Y_INTRO - _PAD),
    "intro":  (_X_LABEL_END + _PAD, _Y_INTRO + _PAD, _X_RIGHT - _PAD,  _Y_BOTTOM - _PAD),
}
CAT_FONT_SIZES = {"name": 72, "star": 60, "rarity": 56, "trait": 48, "intro": 40,
                  "job_name": 48, "origin_name": 44, "missing": 30}


def _ensure_dirs():
    """确保数据目录存在"""
    os.makedirs(CatConfig.CAT_EXPEDITION_DIR, exist_ok=True)


def _pad_cat_id(cat_id: Optional[str]) -> Optional[str]:
    """把形如 aue1 的卡池 id 序号补零为 aue01（cin01 等已是两位数则原样返回）"""
    m = re.fullmatch(r"([a-z]+)(\d+)", cat_id or "")
    if not m:
        return cat_id
    return f"{m.group(1)}{int(m.group(2)):02d}"


def _load_json(path: str) -> dict:
    """读 JSON 文件，文件不存在返回空 dict"""
    _ensure_dirs()
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_json(path: str, data: dict) -> None:
    """写 JSON 文件"""
    _ensure_dirs()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def expedition_mult_rank(entries: list, limit: int = 5) -> dict:
    """按本次远征倍率排行（倍率不含天气/地形加成，含暴击）。

    返回倍率最高（最暴力刀）与最低（最平和刀）各 limit 条，均带出刀日期。
    历史记录里没有 mult 字段的条目直接跳过。
    """
    rows = []
    for entry in entries or []:
        mult = entry.get("mult")
        if not isinstance(mult, (int, float)):
            continue
        qq = str(entry.get("qq", ""))
        name = entry.get("name", "")
        rows.append({
            "qq": qq,
            "name": player_name(qq, name) if qq else name,
            "mult": round(float(mult), 4),
            "date": entry.get("date", ""),
        })
    high = sorted(rows, key=lambda r: r["mult"], reverse=True)[:limit]
    low = sorted(rows, key=lambda r: r["mult"])[:limit]
    return {"high": high, "low": low, "count": len(rows)}


class CatExpeditionPlugin:
    """猫猫远征队：抽卡养成 + 远征战斗小游戏"""

    def __init__(self, sender: MessageSender):
        self._sender = sender
        self._countries = {}
        self._pools = {}          # 全部卡池 key -> pool dict
        self._pool = []           # 默认全量卡池（用于图鉴/兑换查询）
        self._stock = None        # 喵股市账本（全服邮件发放猫薄荷用）
        self._pool, self._pools = self._load_pool()
        self._migrate_players()

    def set_stock_plugin(self, stock_plugin) -> None:
        """挂上喵股市插件，供全服邮件发放猫薄荷"""
        self._stock = stock_plugin

    # ==================== 数据加载 ====================

    def _load_pool(self):
        """加载卡池与国家表。返回 (默认全量卡池, 全部卡池dict)。
        主题卡池只存 cat_ids，这里按全量卡池展开成完整猫对象，避免重复维护。"""
        data = _load_json(CatConfig.CAT_POOL_PATH)
        self._countries = data.get("countries", {})
        pools = data.get("pools", {})
        default = pools.get("default", {})
        cats = default.get("cats", [])
        by_id = {c["id"]: c for c in cats}
        for pool in pools.values():
            ids = pool.pop("cat_ids", None)
            if ids is not None:
                pool["cats"] = [by_id[cid] for cid in ids if cid in by_id]
        return cats, pools

    def _migrate_players(self) -> None:
        """启动时迁移玩家存档：把历史 id 补零为两位数。
        收藏里只保留 id 与星级，名称/稀有度/职业一律从卡池按 id 实时推导。"""
        pool_by_id = {c["id"]: c for c in self._pool}
        players = self._load_players()
        changed = False
        for pl in players.values():
            for owned in pl.get("collection", []):
                new_id = _pad_cat_id(owned.get("id"))
                if new_id != owned.get("id"):
                    owned["id"] = new_id
                    changed = True
                if "star" not in owned:
                    owned["star"] = 1
                    changed = True
                if pool_by_id.get(owned.get("id")) is not None:
                    # 淘汰历史冗余字段，读档时会按 id 重新推导
                    for legacy in ("name", "rarity", "job"):
                        if legacy in owned:
                            del owned[legacy]
                            changed = True
            # 补发累计签到应得的隐秘喵喵（老玩家已经超过里程碑的也补上）
            if self._sync_signin_hidden(pl):
                changed = True
            team = pl.get("deploy_team")
            if isinstance(team, list):
                for i, cid in enumerate(team):
                    new_id = _pad_cat_id(cid)
                    if new_id != cid:
                        team[i] = new_id
                        changed = True
        if changed:
            self._save_players(players)

    def _load_players(self) -> dict:
        """加载所有玩家存档"""
        return _load_json(CatConfig.CAT_PLAYERS_PATH)

    def _save_players(self, players: dict) -> None:
        """保存所有玩家存档"""
        _save_json(CatConfig.CAT_PLAYERS_PATH, players)

    def _get_player(self, qq: int) -> dict:
        """获取玩家数据，不存在则新建（首登送1000鱼干）"""
        players = self._load_players()
        if str(qq) not in players:
            players[str(qq)] = {
                "nick": "",
                "fish": CatConfig.CAT_WELCOME_FISH,
                "eye_stones": 0,
                "relics": 0,
                "last_signin": None,
                "signin_streak": 0,
                "signin_total": 0,
                "summon_count": 0,
                "deploy_team": [],
                "collection": [],
                "web_pwd_salt": "",   # 网页登录密码的盐与哈希（仅存哈希，不可回显）
                "web_pwd_hash": "",
                "signin_hidden_granted": 0,  # 累计签到已发放的隐秘喵喵只数
                "insurance": None,    # 喵保险保单：{tier, remaining}，None 表示没有
                "relic_research_date": None   # 遗物研究：上次研究的日期（每人每天一次）
            }
            self._save_players(players)
        return players[str(qq)]

    def _update_player(self, qq: int, player: dict) -> None:
        """更新玩家存档"""
        players = self._load_players()
        players[str(qq)] = player
        self._save_players(players)

    def _log_currency(self, qq, field: str, delta: int,
                      balance: int, reason: str = "") -> None:
        """把一次鱼干/猫眼石变动追加到全服流水；写盘失败不影响业务"""
        if not delta:
            return
        try:
            os.makedirs(os.path.dirname(CAT_CURRENCY_LOG_PATH), exist_ok=True)
            entry = {
                "ts": int(time.time()),
                "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "qq": int(qq),
                "field": field,
                "delta": int(delta),
                "balance": int(balance),
                "reason": str(reason),
            }
            with open(CAT_CURRENCY_LOG_PATH, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except (OSError, TypeError, ValueError):
            pass

    def _change_currency(self, qq, player: dict, field: str, delta: int,
                         reason: str = "") -> int:
        """就地改动玩家鱼干/猫眼石并记流水，返回新余额"""
        player[field] = int(player.get(field, 0)) + int(delta)
        self._log_currency(qq, field, delta, player[field], reason)
        return player[field]

    def add_fish(self, qq: int, amount: int, reason: str = "") -> None:
        """为玩家增加鱼干（供其它插件发放奖励；玩家不存在时自动建档）"""
        player = self._get_player(qq)
        self._change_currency(qq, player, "fish", amount, reason or "其他插件发放")
        self._update_player(qq, player)

    def get_eye_stones(self, qq: int) -> int:
        """查询玩家猫眼石余额（负数表示欠债）"""
        return self._get_player(qq).get("eye_stones", 0)

    def add_eye_stones(self, qq: int, amount: int, reason: str = "") -> int:
        """增减玩家猫眼石（amount 可为负，负余额即欠债）；返回新余额"""
        player = self._get_player(qq)
        balance = self._change_currency(
            qq, player, "eye_stones", amount, reason or "其他插件发放")
        self._update_player(qq, player)
        return balance

    # ==================== 注册命令 ====================

    def register(self, router: CommandRouter) -> None:
        router.register(
            ["喵签到", "catsign", ".catsign"],
            self.cmd_signin,
            description="猫猫远征队·每日签到"
        )
        router.register(
            ["抽喵喵", "catsummon", ".catsummon"],
            self.cmd_summon,
            description="猫猫远征队·抽卡（需指定卡池，输入「全」抽全部）"
        )
        router.register(
            ["兑换喵", "catredeem", ".catredeem"],
            self.cmd_redeem,
            description="猫猫远征队·猫眼石兑换指定猫"
        )
        router.register(
            ["远征队", "catinfo", ".catinfo"],
            self.cmd_team_info,
            description="猫猫远征队·查看远征队基础属性"
        )
        router.register(
            ["远征", "喵远征", "expedition", ".expedition"],
            self.cmd_expedition,
            description="猫猫远征队·每日远征Boss"
        )
        router.register(
            ["喵扫荡", "扫荡", "catsweep", ".catsweep"],
            self.cmd_sweep,
            description="猫猫远征队·一键扫荡（签到+抽干鱼干+远征+遗物研究）"
        )

        router.register(
            ["喵密码", "网页密码", "catpwd", ".catpwd"],
            self.cmd_web_password,
            description="猫猫远征队·设置/修改网页登录密码（仅私聊）"
        )

        router.register(
            ["boss", "bossinfo", ".bossinfo"],
            self.cmd_boss,
            description="猫猫远征队·查看当前Boss信息"
        )
        router.register(
            ["遗物", "relic", "relics"],
            self.cmd_relic,
            description="猫猫远征队·查看各国遗物研究进度与解锁情况"
        )
        router.register(
            ["喵研究", "研究喵", "relicresearch"],
            self.cmd_relic_research,
            description="猫猫远征队·消耗今日研究机会研究某国遗物"
        )
        router.register(
            ["研究排行", "遗物排行", "relicrank", ".relicrank"],
            self.cmd_relic_rank,
            description="猫猫远征队·遗物研究排行（按项目分进度榜与高于期望榜）"
        )
        router.register(
            ["喵图鉴", "catpedia", ".catpedia"],
            self.cmd_catpedia,
            description="猫猫远征队·国家/喵喵图鉴与详情"
        )
        router.register(
            ["喵卡池", "catpool", ".catpool"],
            self.cmd_pool,
            description="猫猫远征队·查看卡池与介绍"
        )
        router.register(
            ["喵保险", "猫保险", "catinsure", ".catinsure"],
            self.cmd_insurance,
            description="猫猫远征队·喵保险（十抽全普通则赔付，喵保险 查看说明与购买）"
        )
        router.register(
            ["喵地图", "catmap", ".catmap"],
            self.cmd_map,
            description="猫猫远征队·世界地图"
        )
        router.register(
            ["赠送", "喵赠送", "catgift", ".catgift"],
            self.cmd_gift,
            description="猫猫远征队·赠送鱼干或猫眼石（不收手续费，不能送成负债）"
        )
        router.register(
            ["喵邮件", "catmail", ".catmail"],
            self.cmd_mail,
            description="猫猫远征队·管理员全服邮件（仅管理员可用）",
            permission_check=lambda ctx: ctx.user_id == Config.CAT_ADMIN_QQ
        )

        # 娱乐指令：不在帮助列表中展示
        router.register(
            ["退游喵", "喵退游"],
            self.cmd_quit_game,
            description="[隐藏] 娱乐指令·退游喵"
        )
        router.register(
            ["分解喵", "喵分解"],
            self.cmd_decompose,
            description="[隐藏] 娱乐指令·分解喵"
        )
        router.register(
            ["喵充值", "充值喵"],
            self.cmd_recharge,
            description="[隐藏] 娱乐指令·喵充值"
        )

    # ==================== 签到 ====================

    def cmd_signin(self, ctx: CommandContext) -> None:
        player = self._get_player(ctx.user_id)
        lines = self._signin_core(player, ctx.user_id)
        self._update_player(ctx.user_id, player)
        self._sender.reply(ctx, "\n".join(lines))

    def _signin_core(self, player: dict, qq=None) -> list:
        """签到核心逻辑（就地修改 player，不落盘），返回消息行列表"""
        today = date.today()
        today_str = today.isoformat()

        if player["last_signin"] == today_str:
            return ["今天已经签过啦~明天再来喵 (=^･ω･^=)"]

        # 连续签到：昨天签过则 +1，否则（首次或断签）重新计为 1 天；累计签到只增不减
        yesterday_str = (today - timedelta(days=1)).isoformat()
        if player.get("last_signin") == yesterday_str:
            player["signin_streak"] = player.get("signin_streak", 0) + 1
        else:
            player["signin_streak"] = 1
        player["last_signin"] = today_str
        player["signin_total"] = player.get("signin_total", 0) + 1
        hidden_granted = self._sync_signin_hidden(player)

        # 随机鱼干 80-120，概率暴击
        base = random.randint(CatConfig.CAT_SIGNIN_MIN, CatConfig.CAT_SIGNIN_MAX)
        crit_chance = CatConfig.CAT_SIGNIN_CRIT_CHANCE
        # 超级暴击率为暴击率的平方：暴击率越高超级暴击率提升越快，但恒不超过暴击率
        super_chance = crit_chance ** 2
        # 非全服战力第一且鱼干不足时，暴击率按战力差提升，超级暴击率随之变为其平方
        if player["fish"] < CatConfig.CAT_SIGNIN_LOW_FISH:
            max_power = self._max_team_base_power()
            own_power = self._team_base_power(player)
            if own_power < max_power:
                crit_chance += (max_power - own_power) / max_power
                super_chance = crit_chance ** 2
        crit_type = "normal"
        r = random.random()
        if r < super_chance:
            base *= 4
            crit_type = "super"
        elif r < super_chance + crit_chance:
            base *= 2
            crit_type = "crit"
        if qq is None:
            player["fish"] += base
        else:
            self._change_currency(qq, player, "fish", base, "喵签到")

        # 累计签到奖励：每满10天一次，天数*10，上限2000（按累计签到天数，与连续无关）
        bonus = 0
        interval = CatConfig.CAT_SIGNIN_BONUS_INTERVAL
        if player["signin_total"] % interval == 0:
            raw_bonus = player["signin_total"] * 10
            bonus = min(raw_bonus, CatConfig.CAT_SIGNIN_BONUS_CAP)
            if qq is None:
                player["fish"] += bonus
            else:
                self._change_currency(qq, player, "fish", bonus, "累计签到奖励")

        crit_icon = ""
        if crit_type == "super":
            crit_icon = "🌟 超级暴击！"
        elif crit_type == "crit":
            crit_icon = "⚡ 暴击！"

        lines = [f"签到成功！{crit_icon}+{base} 鱼干 🐟"]
        if bonus > 0:
            lines.append(f"🎉 累计签到 {player['signin_total']} 天！额外奖励 +{bonus} 鱼干")
        for milestone, result in hidden_granted:
            lines.append(f"🎉 累计签到 {milestone} 天！获得隐秘喵喵「{result['name']}」")
            if result.get("job_up"):
                lines.append(f"  ✨ 转职为 {result['job']}！")
        lines.append(f"当前余额：{player['fish']} 鱼干 | 连续签到：{player['signin_streak']}天")
        return lines

    def _sync_signin_hidden(self, player: dict) -> list:
        """按累计签到里程碑补齐隐秘喵喵，返回 [(里程碑, 发放结果)]"""
        cat = self._find_pool_cat(CatConfig.CAT_SIGNIN_HIDDEN_CAT_ID)
        if cat is None:
            return []
        milestones = CatConfig.CAT_SIGNIN_HIDDEN_MILESTONES
        total = int(player.get("signin_total", 0))
        expected = sum(1 for day in milestones if total >= day)
        granted = int(player.get("signin_hidden_granted", 0))
        if expected <= granted:
            return []
        results = [(day, self._grant_cat(player, cat))
                   for day in milestones[granted:expected]]
        player["signin_hidden_granted"] = expected
        return results

    # ==================== 抽喵 ====================

    @staticmethod
    def _summon_usage() -> str:
        return ("请指定卡池！\n"
                "用法：抽喵 [数量] <卡池名>   例：抽喵 3 方桌骑士\n"
                "输入「全」可从全部卡池抽取：例 抽喵 10 全\n"
                "发送「喵卡池」查看所有卡池与介绍\n"
                "发送「喵保险」了解十抽全普通的赔付保险")

    def cmd_summon(self, ctx: CommandContext) -> None:
        args = ctx.get_args().strip()
        tokens = args.split() if args else []
        if not tokens:
            self._sender.reply(ctx, self._summon_usage())
            return

        count = 1
        pool_name = tokens[0]
        if tokens[0].isdigit():
            count = int(tokens[0])
            if count < 1:
                self._sender.reply(ctx, "数量至少为 1 喵~")
                return
            if len(tokens) < 2:
                self._sender.reply(ctx, self._summon_usage())
                return
            pool_name = tokens[1]

        if pool_name in ("全", "全部", "all"):
            pool_key = None  # 全部卡池：从全量卡池抽取
        else:
            pool_key = self._resolve_pool(pool_name)
            if pool_key is None:
                self._sender.reply(ctx, f"没找到卡池「{pool_name}」。\n{self._summon_usage()}")
                return

        player = self._get_player(ctx.user_id)
        total_cost = count * CatConfig.CAT_SUMMON_COST

        if player["fish"] < total_cost:
            need = total_cost - player["fish"]
            self._sender.reply(
                ctx, f"鱼干不够啦！需要 {total_cost}，还差 {need} 鱼干 🐟"
            )
            return

        results, cost, lucky, insurance, relic_events = self._summon_batch_core(
            player, count, pool_key, ctx.user_id)
        self._update_player(ctx.user_id, player)

        # 拼消息
        header = f"【抽喵结果】共 {len(results)} 只，消耗 {cost} 鱼干"
        if lucky:
            header = f"✨ 欧气爆发！一抽变十连！\n{header}"
        lines = [header]
        if len(results) > 20:
            lines.extend(self._summon_summary_lines(results))
        else:
            lines.extend(self._summon_result_lines(results))
        lines.extend(self._insurance_lines(insurance))
        lines.extend(relic_events)
        lines.append(f"\n当前余额：{player['fish']} 鱼干 | 猫眼石：{player['eye_stones']}")
        self._sender.reply(ctx, "\n".join(lines))

    @staticmethod
    def _summon_result_lines(results: List[dict]) -> List[str]:
        """把一次抽卡结果格式化为逐行文本"""
        lines = []
        for r in results:
            rname = CatConfig.CAT_RARITY_NAMES[r["rarity"]]
            line = f"  [{rname}] {r['name']}"
            if r.get("job"):
                line += f"（{r['job']}）"
            if r.get("is_dup"):
                if r.get("refunded"):
                    line += f"（已满星，返还 {r['refund_amt']} 鱼干）"
                else:
                    line += f"（已拥有，当前 ★{r['star']}）"
            if r.get("star_up"):
                line += f" ★★ 升到 ★{r['star']}！"
            if r.get("job_up"):
                line += f" ✨ 转职为 {r['job']}！"
            lines.append(line)
        return lines

    @staticmethod
    def _summon_summary_lines(results: List[dict]) -> List[str]:
        """抽卡超过 20 只时只输出汇总，避免逐只文本过长发不出去"""
        order = ("hidden", "legend", "epic", "rare", "normal")
        rarity_counts = {r: 0 for r in CatConfig.CAT_RARITY_NAMES}
        new_counts = {r: 0 for r in CatConfig.CAT_RARITY_NAMES}
        refund_count = 0
        refund_total = 0
        star_up = 0
        job_up = 0
        for r in results:
            rarity = r.get("rarity")
            if rarity in rarity_counts:
                rarity_counts[rarity] += 1
            if not r.get("is_dup") and not r.get("refunded"):
                if rarity in new_counts:
                    new_counts[rarity] += 1
            if r.get("refunded"):
                refund_count += 1
                refund_total += int(r.get("refund_amt") or 0)
            if r.get("star_up"):
                star_up += 1
            if r.get("job_up"):
                job_up += 1

        lines = []
        got = "、".join(f"{CatConfig.CAT_RARITY_NAMES[r]}×{rarity_counts[r]}"
                       for r in order if rarity_counts[r])
        if got:
            lines.append(f"获得：{got}")
        new_total = sum(new_counts.values())
        if new_total:
            detail = "、".join(f"{CatConfig.CAT_RARITY_NAMES[r]} {new_counts[r]}"
                              for r in order if new_counts[r])
            lines.append(f"新获得 {new_total} 只（{detail}）")
        if star_up or job_up:
            parts = []
            if star_up:
                parts.append(f"升星 {star_up} 次")
            if job_up:
                parts.append(f"转职 {job_up} 次")
            lines.append(" ｜ ".join(parts))
        if refund_count:
            lines.append(f"满星返还 {refund_count} 只，共 {refund_total} 鱼干")
        return lines

    def _summon_batch_core(self, player: dict, count: int,
                           pool_key: Optional[str] = None, qq=None):
        """执行一次抽卡扣费与结算（就地修改 player），
        返回 (results, total_cost, lucky, insurance, relic_events)。调用方需自行保证鱼干足够。"""
        total_cost = count * CatConfig.CAT_SUMMON_COST
        # 幸运：单抽有概率直接变成十连，仍只按 1 抽扣费
        lucky = (count == 1
                 and random.random() < CatConfig.CAT_SUMMON_LUCKY_CHANCE)
        draw_count = CatConfig.CAT_SUMMON_LUCKY_COUNT if lucky else count
        results = self._do_summon(player, draw_count, pool_key, qq)
        # 每次抽卡获得猫眼石（幸运十连只按实际付费抽数计）
        gained_eye = count * CatConfig.CAT_EYE_STONE_PER_SUMMON

        # 遗物效果按付费抽数逐次判定（欧气十连不额外判定）
        relic_events = []
        refund_fish = 0
        if self._relic_unlocked("au_codex"):
            hits = sum(1 for _ in range(count)
                       if random.random() < CatConfig.CAT_RELIC_CODEX_REFUND_CHANCE)
            if hits:
                refund_fish = hits * CatConfig.CAT_SUMMON_COST
                relic_events.append(
                    f"📜 光典誓言之匣发动 ×{hits}：返还 {refund_fish} 鱼干")
        bonus_eye = 0
        if self._relic_unlocked("au_lens"):
            hits = sum(1 for _ in range(count)
                       if random.random() < CatConfig.CAT_RELIC_LENS_EYE_CHANCE)
            if hits:
                bonus_eye = hits
                relic_events.append(
                    f"🔮 月辉聚光镜发动 ×{hits}：额外获得 {hits} 猫眼石")

        if qq is None:
            player["fish"] -= total_cost
            player["fish"] += refund_fish
            player["eye_stones"] = (player.get("eye_stones", 0)
                                    + gained_eye + bonus_eye)
        else:
            self._change_currency(qq, player, "fish", -total_cost, "抽喵消耗")
            if refund_fish:
                self._change_currency(qq, player, "fish", refund_fish,
                                      "光典誓言之匣返还鱼干")
            self._change_currency(qq, player, "eye_stones", gained_eye, "抽喵附赠猫眼石")
            if bonus_eye:
                self._change_currency(qq, player, "eye_stones", bonus_eye,
                                      "月辉聚光镜额外猫眼石")
        player["summon_count"] = player.get("summon_count", 0) + count
        insurance = self._insurance_consume(player, count, results, lucky, qq)
        return results, total_cost, lucky, insurance, relic_events

    # ==================== 喵保险 ====================

    @staticmethod
    def insurance_tiers() -> List[dict]:
        """全部保险档位（网页端展示用）"""
        return [{"key": key, "name": cfg.get("name", key),
                 "cost_fish": cfg.get("cost_fish", 0),
                 "cost_eye": cfg.get("cost_eye", 0),
                 "payout_text": cfg.get("payout_text", "")}
                for key, cfg in CatConfig.CAT_INSURANCE_TIERS.items()]

    @staticmethod
    def insurance_status(player: dict) -> Optional[dict]:
        """当前保单状态（没有保单返回 None）"""
        policy = player.get("insurance")
        if not policy:
            return None
        window = CatConfig.CAT_INSURANCE_WINDOW
        cfg = CatConfig.CAT_INSURANCE_TIERS.get(policy.get("tier", ""), {})
        remaining = policy.get("remaining", 0)
        return {"tier": policy.get("tier", ""),
                "tier_name": cfg.get("name", policy.get("tier", "")),
                "payout_text": cfg.get("payout_text", ""),
                "window": window,
                "remaining": remaining,
                "used": window - remaining}

    @staticmethod
    def _resolve_insurance_tier(arg: str) -> Optional[str]:
        """按档位 key / 价格 / 简称解析保险档位"""
        aliases = {
            "66": "fish66", "66鱼干": "fish66", "鱼干66": "fish66", "基础保": "fish66",
            "88": "fish88", "88鱼干": "fish88", "鱼干88": "fish88", "豪华保": "fish88",
            "8": "eye8", "8眼": "eye8", "眼8": "eye8", "猫眼8": "eye8",
            "16": "eye16", "16眼": "eye16", "眼16": "eye16", "猫眼16": "eye16",
        }
        if arg in CatConfig.CAT_INSURANCE_TIERS:
            return arg
        return aliases.get(arg)

    def _insurance_buy(self, player: dict, tier: str, qq=None) -> Optional[str]:
        """购买保单（就地修改 player），成功返回 None，失败返回错误信息"""
        if player.get("insurance"):
            return "你已经有一张生效中的保单喵，先抽完这 10 次再来吧"
        cfg = CatConfig.CAT_INSURANCE_TIERS[tier]
        fish = cfg.get("cost_fish", 0)
        eye = cfg.get("cost_eye", 0)
        if fish and player.get("fish", 0) < fish:
            return (f"鱼干不够喵！{cfg['name']}需要 {fish} 鱼干，"
                    f"你还差 {fish - player.get('fish', 0)} 鱼干")
        if eye and player.get("eye_stones", 0) < eye:
            return (f"猫眼石不够喵！{cfg['name']}需要 {eye} 猫眼石，"
                    f"当前只有 {player.get('eye_stones', 0)} 个")
        if fish or eye:
            if qq is None:
                player["fish"] = player.get("fish", 0) - fish
                player["eye_stones"] = player.get("eye_stones", 0) - eye
            else:
                name = cfg["name"]
                if fish:
                    self._change_currency(qq, player, "fish", -fish, f"购买保险·{name}")
                if eye:
                    self._change_currency(qq, player, "eye_stones", -eye, f"购买保险·{name}")
        player["insurance"] = {"tier": tier,
                               "remaining": CatConfig.CAT_INSURANCE_WINDOW}
        return None

    def _insurance_payout(self, player: dict, tier: str, qq=None) -> dict:
        """按档位发放赔付（就地修改 player），返回展示用数据"""
        kind = CatConfig.CAT_INSURANCE_TIERS.get(tier, {}).get("payout")
        if kind == "ten_pull":
            results = self._do_summon(player, 10, None, qq)
            return {"kind": kind, "text": "全卡池十连一次", "results": results}
        if kind == "fish_eye":
            fish = CatConfig.CAT_INSURANCE_PAYOUT_FISH
            eye = CatConfig.CAT_INSURANCE_PAYOUT_EYE
            if qq is None:
                player["fish"] = player.get("fish", 0) + fish
                player["eye_stones"] = player.get("eye_stones", 0) + eye
            else:
                self._change_currency(qq, player, "fish", fish, "保险赔付")
                self._change_currency(qq, player, "eye_stones", eye, "保险赔付")
            return {"kind": kind, "fish": fish, "eye": eye,
                    "text": f"{fish} 鱼干 + {eye} 猫眼石"}
        if kind == "eye":
            eye = CatConfig.CAT_INSURANCE_PAYOUT_EYE_ONLY
            if qq is None:
                player["eye_stones"] = player.get("eye_stones", 0) + eye
            else:
                self._change_currency(qq, player, "eye_stones", eye, "保险赔付")
            return {"kind": kind, "eye": eye, "text": f"{eye} 猫眼石"}
        if kind == "legends":
            # 普通（default）卡池没有传说，从其余卡池中随机抽一个，赔付其全部传说
            pool_keys = [k for k in self._pools if k != "default"]
            pool_key = random.choice(pool_keys)
            pool = self._pools[pool_key]
            cats = [c for c in pool.get("cats", []) if c.get("rarity") == "legend"]
            results = [self._grant_cat(player, c, qq) for c in cats]
            pool_name = pool.get("name", pool_key)
            return {"kind": kind, "pool": pool_name,
                    "text": f"{pool_name} 全部传说各一只", "results": results}
        return {"kind": "none", "text": ""}

    def _insurance_consume(self, player: dict, count: int,
                           results: List[dict], lucky: bool, qq=None) -> dict:
        """结算本次抽卡对保单的影响（就地修改 player），返回展示用事件"""
        policy = player.get("insurance")
        if not policy:
            return {"status": "none"}
        tier = policy.get("tier", "")
        cfg = CatConfig.CAT_INSURANCE_TIERS.get(tier, {})
        window = CatConfig.CAT_INSURANCE_WINDOW
        base = {"tier": tier, "tier_name": cfg.get("name", tier),
                "payout_text": cfg.get("payout_text", ""), "window": window}

        # 欧气十连不消耗保单进度
        if lucky:
            return {**base, "status": "skipped",
                    "remaining": policy.get("remaining", 0),
                    "used": window - policy.get("remaining", 0)}

        # 本次付费抽数逐个结算；十连跨过保单末尾时只结算窗口内的部分
        for r in results[:count]:
            policy["remaining"] -= 1
            if r["rarity"] != "normal":
                player["insurance"] = None
                return {**base, "status": "failed", "remaining": 0, "used": window,
                        "order": window - policy["remaining"],
                        "rarity": r["rarity"], "name": r["name"]}
            if policy["remaining"] <= 0:
                payout = self._insurance_payout(player, tier, qq)
                player["insurance"] = None
                return {**base, "status": "paid", "remaining": 0, "used": window,
                        "payout": payout}
        return {**base, "status": "active",
                "remaining": policy["remaining"],
                "used": window - policy["remaining"]}

    def _insurance_lines(self, insurance: Optional[dict]) -> List[str]:
        """把保险事件转成 QQ 消息行"""
        if not insurance or insurance.get("status") in ("none", None):
            return []
        window = insurance.get("window", CatConfig.CAT_INSURANCE_WINDOW)
        status = insurance["status"]
        if status == "skipped":
            return [f"🛡 欧气十连不消耗保单进度（{insurance.get('used', 0)}/{window}）"]
        if status == "active":
            return [f"🛡 保单进度 {insurance.get('used', 0)}/{window}（全普通才赔付）"]
        if status == "failed":
            rname = CatConfig.CAT_RARITY_NAMES.get(insurance.get("rarity", ""), "非普通")
            return [f"🛡 保单失效：第 {insurance.get('order', 0)} 抽出现"
                    f"[{rname}] {insurance.get('name', '')}，本单不赔付"]
        if status == "paid":
            payout = insurance.get("payout") or {}
            lines = [f"🛡 保险赔付！{insurance.get('tier_name', '')}：{payout.get('text', '')}"]
            if payout.get("results"):
                lines.append("—— 赔付抽卡结果 ——")
                lines.extend(self._summon_result_lines(payout["results"]))
            return lines
        return []

    def _insurance_help(self, player: dict) -> str:
        """保单说明 + 购买方法 + 当前进度"""
        window = CatConfig.CAT_INSURANCE_WINDOW
        lines = ["【喵保险】", 
                 f"购买后，接下来 {window} 次付费抽卡（单抽或十连中的每一抽）全部为普通，即触发赔付。",
                 "· 欧气「一抽变十连」不消耗保单进度",
                 "· 抽到稀有 / 史诗 / 传说立即失效，保费不退",
                 "· 同时只能持有一张保单，赔付或失效后可再买",
                 "",
                 "档位与购买方法："]
        labels = {"fish66": "66", "fish88": "88", "eye8": "8眼", "eye16": "16眼"}
        for key, cfg in CatConfig.CAT_INSURANCE_TIERS.items():
            cost = (f"{cfg['cost_fish']} 鱼干" if cfg.get("cost_fish")
                    else f"{cfg['cost_eye']} 猫眼石")
            lines.append(f"  · 喵保险 {labels.get(key, key)} —— {cost}，{cfg['payout_text']}")
        lines.append("")
        status = self.insurance_status(player)
        if status:
            lines.append(f"当前保单：{status['tier_name']} 生效中"
                         f"（{status['used']}/{status['window']}，{status['payout_text']}）")
        else:
            lines.append("当前保单：无")
        lines.append(f"余额：{player.get('fish', 0)} 鱼干 | {player.get('eye_stones', 0)} 猫眼石")
        return "\n".join(lines)

    def cmd_insurance(self, ctx: CommandContext) -> None:
        args = ctx.get_args().strip()
        player = self._get_player(ctx.user_id)
        if not args or args in ("说明", "状态", "查询", "help"):
            self._sender.reply(ctx, self._insurance_help(player))
            return
        tier = self._resolve_insurance_tier(args.split()[0])
        if tier is None:
            self._sender.reply(ctx, f"没找到保险档位「{args}」喵。\n\n"
                                    f"{self._insurance_help(player)}")
            return
        err = self._insurance_buy(player, tier, ctx.user_id)
        if err:
            self._sender.reply(ctx, err)
            return
        self._update_player(ctx.user_id, player)
        cfg = CatConfig.CAT_INSURANCE_TIERS[tier]
        lines = [f"🛡 购买成功：{cfg['name']}",
                 f"接下来 {CatConfig.CAT_INSURANCE_WINDOW} 次付费抽卡全部为普通即赔付："
                 f"{cfg['payout_text']}",
                 f"当前余额：{player.get('fish', 0)} 鱼干 | 猫眼石：{player.get('eye_stones', 0)}",
                 "发送「喵保险」可随时查看进度"]
        self._sender.reply(ctx, "\n".join(lines))

    # ==================== 卡池查询 ====================

    def cmd_pool(self, ctx: CommandContext) -> None:
        """查看所有卡池或指定卡池详情"""
        args = ctx.get_args().strip()
        if not args:
            lines = ["【喵喵卡池】"]
            for key, pool in self._pools.items():
                if key == "default":
                    continue
                cats = pool.get("cats", [])
                hidden = [c["name"] for c in cats if c["rarity"] == "hidden"]
                legend = [c["name"] for c in cats if c["rarity"] == "legend"]
                desc = pool.get("desc", "")
                line = f"  · {pool.get('name', key)}（{len(cats)}张）"
                if hidden:
                    line += f"  隐秘：{'、'.join(hidden)}"
                if legend:
                    line += f"  传说：{'、'.join(legend)}"
                lines.append(line)
                if desc:
                    lines.append(f"      {desc}")
            lines.append("")
            lines.append("用法：喵卡池 <卡池名>  查看该卡池全部喵喵")
            lines.append("抽卡必须指定卡池：抽喵 3 方桌骑士；抽喵 10 全 为全部卡池")
            self._sender.reply(ctx, "\n".join(lines))
            return

        pool_key = self._resolve_pool(args)
        if pool_key is None:
            self._sender.reply(ctx, f"没找到卡池「{args}」，可用「喵卡池」查看全部卡池")
            return

        pool = self._pools[pool_key]
        cats = pool.get("cats", [])
        lines = [f"【{pool.get('name', pool_key)}】"]
        desc = pool.get("desc")
        if desc:
            lines.append(desc)
        lines.append(f"共 {len(cats)} 张喵喵：")
        order = ["hidden", "legend", "epic", "rare", "normal"]
        for r in order:
            rc = [c for c in cats if c["rarity"] == r]
            if not rc:
                continue
            rname = CatConfig.CAT_RARITY_NAMES.get(r, r)
            lines.append(f"—— {rname}（{len(rc)}）——")
            for c in rc:
                lines.append(f"  · {c['name']}")
        self._sender.reply(ctx, "\n".join(lines))

    def _do_summon(self, player: dict, count: int,
                   pool_key: Optional[str] = None, qq=None) -> List[dict]:
        """核心抽卡逻辑，返回每只的抽卡结果。
        pool_key=None 表示全部卡池（全量池抽取，即「全」）；
        指定 pool_key 时，稀有度 rare 及以上的卡只从该卡池中抽取，
        普通卡始终从全量卡池抽取，卡池缺少某稀有度时回退全量池。"""
        results = []
        default_by_rarity = self._group_by_rarity()

        pool_by_rarity = None
        if pool_key and pool_key in self._pools:
            pool_by_rarity = {}
            for cat in self._pools[pool_key].get("cats", []):
                pool_by_rarity.setdefault(cat["rarity"], []).append(cat)

        for _ in range(count):
            rarity = self._roll_rarity()
            if rarity == "normal":
                candidates = default_by_rarity.get("normal", [])
            elif pool_by_rarity and pool_by_rarity.get(rarity):
                candidates = pool_by_rarity[rarity]
            else:
                candidates = default_by_rarity.get(rarity, [])
            if not candidates:
                candidates = default_by_rarity.get("normal", [])
            cat = random.choice(candidates)
            results.append(self._grant_cat(player, cat, qq))

        return results

    def _grant_cat(self, player: dict, cat_pool: dict, qq=None) -> dict:
        """把一只喵喵给玩家，处理重复、升星、返还、自动转职"""
        job_path = cat_pool.get("job_path", [])

        def _job_for_star(star: int) -> str:
            """根据星级返回当前职业名"""
            if star >= 5 and len(job_path) >= 3:
                return job_path[2]
            if star >= 3 and len(job_path) >= 2:
                return job_path[1]
            if len(job_path) >= 1:
                return job_path[0]
            return ""

        # 查玩家 collection 里有没有这只
        owned = self._find_collection_cat(player, cat_pool["id"])

        if owned is None:
            # 新猫：存档只记 id 与星级，其余展示字段按卡池推导
            owned = {"id": cat_pool["id"], "star": 1}
            player["collection"].append(owned)
            return {**owned, "name": cat_pool["name"], "rarity": cat_pool["rarity"],
                    "job": _job_for_star(1),
                    "is_dup": False, "refunded": False, "refund_amt": 0,
                    "star_up": False, "job_up": False}

        # 重复猫：星级+1（star即抽取次数）
        old_star = owned["star"]
        old_job = _job_for_star(old_star)

        # 已满星：返还鱼干
        if old_star >= CatConfig.CAT_MAX_STAR:
            refund = CatConfig.CAT_DUP_REFUND_BY_RARITY.get(cat_pool["rarity"], 50)
            if qq is None:
                player["fish"] += refund
            else:
                self._change_currency(qq, player, "fish", refund,
                                      f"满星重复返还·{cat_pool['name']}")
            return {**owned, "name": cat_pool["name"], "rarity": cat_pool["rarity"],
                    "job": old_job,
                    "is_dup": True, "refunded": True, "refund_amt": refund,
                    "star_up": False, "job_up": False}

        # 未满星：升星
        owned["star"] += 1
        new_job = _job_for_star(owned["star"])
        job_up = new_job and new_job != old_job

        return {**owned, "name": cat_pool["name"], "rarity": cat_pool["rarity"],
                "job": new_job,
                "is_dup": True, "refunded": False, "refund_amt": 0,
                "star_up": True, "job_up": job_up}

    # ==================== 猫眼石兑换 ====================

    @staticmethod
    def _redeem_cost(rarity: str) -> int:
        """按稀有度取兑换价，表里没有的（传说等）用基础价"""
        return int(CatConfig.CAT_EYE_STONE_COST_BY_RARITY.get(
            rarity, CatConfig.CAT_EYE_STONE_COST))

    def cmd_redeem(self, ctx: CommandContext) -> None:
        args = ctx.get_args().strip()
        if not args:
            prices = []
            for rar in ("normal", "rare", "epic", "legend"):
                prices.append(f"{CatConfig.CAT_RARITY_NAMES[rar]}"
                              f" {self._redeem_cost(rar)}")
            self._sender.reply(
                ctx, "用法：兑换喵 <名字>\n"
                     f"兑换价：{' / '.join(prices)} 猫眼石"
            )
            return

        # 模糊匹配卡池里的猫
        target = self._find_pool_cat_by_name(args)
        if target is None:
            legends = [c["name"] for c in self._pool if c["rarity"] == "legend"]
            self._sender.reply(
                ctx,
                f"没找到叫「{args}」的喵喵。\n"
                f"可兑换的传说喵喵：{'、'.join(legends)}\n"
                f"其他喵喵可用「喵卡池」查看。"
            )
            return

        if target.get("rarity") == "hidden":
            self._sender.reply(ctx, "隐秘喵喵只能用累计签到获得，不能兑换喵")
            return

        cost = self._redeem_cost(target.get("rarity"))
        player = self._get_player(ctx.user_id)
        stones = player.get("eye_stones", 0)

        if stones < cost:
            need = cost - stones
            self._sender.reply(
                ctx, f"猫眼石不够啦！兑换这只需要 {cost}，还差 {need} 个"
            )
            return

        # 扣猫眼石，直接grant给玩家（不走概率，固定这只）
        self._change_currency(ctx.user_id, player, "eye_stones",
                              -cost,
                              f"图鉴兑换·{target['name']}")
        result = self._grant_cat(player, target, ctx.user_id)
        self._update_player(ctx.user_id, player)

        rname = CatConfig.CAT_RARITY_NAMES[target["rarity"]]
        msg = f"🎉 兑换成功！\n"
        msg += f"  [{rname}] {result['name']}（{result.get('job', '')}）"
        if result["star_up"]:
            msg += f" ★★ 升到 ★{result['star']}！"
        if result["job_up"]:
            msg += f" ✨ 转职为 {result['job']}！"
        if result["is_dup"]:
            msg += "\n（已拥有，累计数量+1）"
        msg += f"\n剩余猫眼石：{player['eye_stones']}"
        self._sender.reply(ctx, msg)

    def _find_pool_cat_by_name(self, name: str) -> Optional[dict]:
        """精确匹配卡池里的猫：名字（精确）或 id（大小写不敏感）"""
        for cat in self._pool:
            if cat["name"] == name or cat["id"].lower() == name.lower():
                return cat
        return None

    # ==================== 远征队基础属性 ====================

    def cmd_team_info(self, ctx: CommandContext) -> None:
        player = self._get_player(ctx.user_id)
        collection = player.get("collection", [])
        max_star_num = sum(
            1 for cat in collection if cat.get("star", 0) >= CatConfig.CAT_MAX_STAR
        )

        lines = [
            "【猫猫远征队 · 基础属性】",
            f"🐱 猫猫：{len(collection)} 只（满星 {max_star_num} 只）",
            f"⚔️ 基础战力：{self._team_base_power(player)}",
            f"🐟 鱼干：{player.get('fish', 0)}",
            f"💎 猫眼石：{player.get('eye_stones', 0)}",
            f"📅 累计签到：{player.get('signin_total', 0)} 天"
            f"（连续 {player.get('signin_streak', 0)} 天）",
            f"🎴 累计抽喵：{player.get('summon_count', 0)} 次",
        ]
        self._sender.reply(ctx, "\n".join(lines))

    # ==================== 喵喵图鉴 ====================

    def cmd_catpedia(self, ctx: CommandContext) -> None:
        """无参：已解锁国家列表；国家码：该国喵喵图鉴图；喵喵id/名字：详情卡片图"""
        arg = ctx.get_args().strip()

        if not arg:
            self._reply_country_list(ctx)
            return

        key = arg.lower()
        if key in self._countries:
            try:
                path = self._render_country_book(key, ctx.user_id)
            except Exception as e:
                self._sender.reply(ctx, f"图鉴图生成失败：{e}")
                return
            self._sender.send_image(Target.from_data(ctx.raw_data), path)
            return

        cat = self._find_pool_cat_by_name(arg)
        if cat is not None:
            player = self._peek_player(ctx.user_id)
            owned = self._find_collection_cat(player or {}, cat["id"])
            if not owned:
                self._sender.reply(ctx, f"暂无「{cat['name']}」的档案，先去抽喵解锁吧～")
                return
            star = owned.get("star", 1)
            try:
                path = self._render_cat_card(cat, star)
            except Exception as e:
                self._sender.reply(ctx, f"详情图生成失败：{e}")
                return
            self._sender.send_image(Target.from_data(ctx.raw_data), path)
            return

        codes = "、".join(sorted(self._countries))
        self._sender.reply(
            ctx,
            f"没找到「{arg}」。\n可用国家编号：{codes}\n"
            "用法：喵喵图鉴 / 喵喵图鉴 国家编号 / 喵喵图鉴 喵喵id"
        )

    def cmd_map(self, ctx: CommandContext) -> None:
        """发送世界地图"""
        path = CatConfig.CAT_MAP_PATH
        if not os.path.exists(path):
            self._sender.reply(ctx, "地图还没画好喵～")
            return
        self._sender.send_image(Target.from_data(ctx.raw_data), path)

    def cmd_expedition(self, ctx: CommandContext) -> None:
        """每日远征Boss。一键远征，自动检索所有喵喵"""
        player = self._get_player(ctx.user_id)
        lines = self._expedition_core(ctx, player)
        self._sender.reply(ctx, "\n".join(lines))

    def _expedition_core(self, ctx: CommandContext, player: dict) -> list:
        """远征核心逻辑（就地修改 player 并落盘；全局远征状态落盘），返回消息行列表"""
        today = date.today().isoformat()

        if player.get("last_expedition") == today:
            return ["今天已经远征过了，明天再来喵～"]

        # 读取全局远征状态
        exp = self._load_expedition()
        act_cfg = self._get_act_config(exp["act"])
        stages = act_cfg.get("stages", [])
        if not stages:
            return ["远征关卡配置异常喵～"]

        stage_cfg = None
        for s in stages:
            if s["stage"] == exp["stage"]:
                stage_cfg = s
                break
        if stage_cfg is None:
            return ["远征关卡数据异常喵～"]

        # 天气每次远征都随机，不告诉玩家
        weather = random.choice(CatConfig.CAT_WEATHER_TYPES)
        terrain = stage_cfg.get("terrain", "平原")

        # 计算总伤害：基础战力(全部猫) × (1 + 匹配天气/地形的猫的特性加成比例)
        base_total = 0
        detail_lines = []
        total_bonus_ratio = 0.0

        for owned in player.get("collection", []):
            pool_cat = self._find_pool_cat(owned.get("id", ""))
            rarity = (pool_cat or {}).get("rarity", "normal")
            base = CatConfig.CAT_BASE_POWER_BY_RARITY.get(rarity, 0)
            star_mult = CatConfig.CAT_STAR_POWER_MULT.get(owned.get("star", 1), 1)
            base_power = base * star_mult
            base_total += base_power

            affinity = (pool_cat or {}).get("trait_affinity") or {}
            matched_weather = affinity.get("weather") == weather
            matched_terrain = affinity.get("terrain") == terrain

            matches = 0
            if matched_weather:
                matches += 1
            if matched_terrain:
                matches += 1

            if matches > 0:
                per_match = CatConfig.CAT_TRAIT_BONUS_BY_RARITY.get(rarity, 0.02)
                trait_mult = CatConfig.CAT_TRAIT_MULT_BY_STAR.get(owned.get("star", 1), 1)
                bonus_ratio = per_match * trait_mult * matches
                total_bonus_ratio += bonus_ratio
                name = (pool_cat or {}).get("name", owned.get("id", ""))
                reason = ""
                if matched_weather and matched_terrain:
                    reason = f"（天气+地形匹配，+{bonus_ratio*100:.0f}%）"
                elif matched_weather:
                    reason = f"（天气匹配，+{bonus_ratio*100:.0f}%）"
                else:
                    reason = f"（地形匹配，+{bonus_ratio*100:.0f}%）"
                detail_lines.append(f"  {name}：{base_power}{reason}")

        total_power = int(base_total * (1 + total_bonus_ratio))

        # 遗物·圣辉誓约长剑：战力结算完毕后额外 +1%
        sword_bonus = 0
        if self._relic_unlocked("au_sword"):
            sword_bonus = max(1, int(total_power * CatConfig.CAT_RELIC_SWORD_BONUS))
            total_power += sword_bonus

        if total_power <= 0:
            return ["你还没有喵喵喵～"]

        # 随机倍率：0.0000~2.0000，保留四位小数
        ratio = round(random.uniform(CatConfig.CAT_EXPEDITION_RANDOM_MIN,
                                     CatConfig.CAT_EXPEDITION_RANDOM_MAX), 4)

        # 暴击：概率额外 ×1.5。本次倍率记录暴击，但不含天气/地形加成
        is_crit = random.random() < CatConfig.CAT_EXPEDITION_CRIT_CHANCE
        mult = round(ratio * (CatConfig.CAT_EXPEDITION_CRIT_MULT if is_crit else 1), 4)
        damage = int(total_power * mult)

        # 扣减Boss血量
        exp["boss_hp"] = max(0, exp["boss_hp"] - damage)
        exp["damage_log"].append({
            "qq": str(ctx.user_id),
            "name": player_name(ctx.user_id, ctx.sender_nickname),
            "damage": damage,
            "mult": mult,
            "date": today,
        })

        # 遗物·曦座日轮圣盾：1% 概率本次远征不消耗当日次数
        shield_saved = (self._relic_unlocked("au_shield")
                        and random.random() < CatConfig.CAT_RELIC_SHIELD_CHANCE)

        # 更新玩家记录
        if not shield_saved:
            player["last_expedition"] = today
        player["expedition_total"] = player.get("expedition_total", 0) + 1
        player["expedition_damage"] = player.get("expedition_damage", 0) + damage

        self._update_player(ctx.user_id, player)
        self._save_expedition(exp)

        # 判断是否通关
        if exp["boss_hp"] <= 0:
            lines = self._handle_stage_clear(ctx, exp, stage_cfg, act_cfg)
        else:
            hp_percent = exp["boss_hp"] / stage_cfg["boss_hp"] * 100
            if hp_percent > 10:
                # 血量>10%：显示详细伤害明细
                lines = [
                    f"【远征】{act_cfg.get('name', '???')} 第{exp['stage']}关",
                    f"天气：{weather} | 地形：{terrain}",
                    f"基础战力：{base_total}",
                    "特性加成明细：",
                ]
                if detail_lines:
                    lines.extend(detail_lines)
                else:
                    lines.append("  无匹配天气/地形的猫猫")
                lines.append(f"总战力：{base_total}×{1+total_bonus_ratio:.2f}={total_power}，随机倍率：{ratio:.4f}")
                if sword_bonus:
                    lines.append(f"遗物加成：圣辉誓约长剑 +{sword_bonus} 战力")
                crit_text = f"（⚡暴击 ×{CatConfig.CAT_EXPEDITION_CRIT_MULT}）" if is_crit else ""
                lines.append(f"本次倍率：{mult:.4f}{crit_text}｜本次伤害：{damage}")
                lines.append(f"Boss剩余血量：{exp['boss_hp']}/{stage_cfg['boss_hp']}（{hp_percent:.1f}%）")
            else:
                # 血量≤10%：只显示"???"，不说伤害
                lines = [
                    f"【远征】{act_cfg.get('name', '???')} 第{exp['stage']}关",
                    f"天气：{weather} | 地形：{terrain}",
                    "Boss剩余血量：???",
                ]

        if shield_saved:
            lines.append("🛡️ 曦座日轮圣盾闪耀：本次远征没有消耗今日次数！")
        return lines

    # ==================== 喵扫荡 ====================

    def cmd_sweep(self, ctx: CommandContext) -> None:
        """一键扫荡：签到 → 循环抽全卡池直到鱼干不足 → 远征 → 遗物研究，合并为一条消息"""
        player = self._get_player(ctx.user_id)
        name = player_name(ctx.user_id, ctx.user_name)
        lines = [f"【喵扫荡】{name} 一键日常"]

        # —— 1. 签到 ——
        lines.append("—— 签到 ——")
        lines.extend(self._signin_core(player, ctx.user_id))
        self._update_player(ctx.user_id, player)

        # —— 2. 抽卡：全卡池单抽循环，直到鱼干不足（满星返还会回血，故逐次循环）——
        lines.append("—— 抽喵（全卡池）——")
        cost = CatConfig.CAT_SUMMON_COST
        total_draws = 0      # 实际付费抽数
        total_got = 0        # 实际到手只数（含欧气十连）
        total_spent = 0
        total_refund = 0
        lucky_times = 0
        rarity_counts = {"legend": 0, "epic": 0, "rare": 0, "normal": 0}
        highlights = []
        insurance_notes = []
        relic_notes = []
        MAX_SWEEP_DRAWS = 500   # 安全上限，防止极端返还导致长时间循环
        while player["fish"] >= cost and total_draws < MAX_SWEEP_DRAWS:
            results, spent, lucky, insurance, relic_events = self._summon_batch_core(
                player, 1, None, ctx.user_id)
            total_draws += 1
            total_got += len(results)
            total_spent += spent
            relic_notes.extend(relic_events)
            if lucky:
                lucky_times += 1
            if insurance and insurance.get("status") in ("paid", "failed"):
                insurance_notes.extend(self._insurance_lines(insurance))
            for r in results:
                rarity_counts[r["rarity"]] = rarity_counts.get(r["rarity"], 0) + 1
                rname = CatConfig.CAT_RARITY_NAMES.get(r["rarity"], r["rarity"])
                job_text = f"（{r['job']}）" if r.get("job") else ""
                if r.get("refunded"):
                    total_refund += r["refund_amt"]
                    if r["rarity"] in ("legend", "epic"):
                        highlights.append(
                            f"♻️ [{rname}] {r['name']}{job_text} 已满星，返还 {r['refund_amt']} 鱼干")
                elif not r.get("is_dup"):
                    icon = "🌟" if r["rarity"] == "legend" else ("✨" if r["rarity"] == "epic" else "🐱")
                    highlights.append(f"{icon} 新获得 [{rname}] {r['name']}{job_text}")
                else:
                    if r["rarity"] in ("legend", "epic"):
                        icon = "🌟" if r["rarity"] == "legend" else "✨"
                        hl = f"{icon} [{rname}] {r['name']}{job_text}"
                        if r.get("star_up"):
                            hl += f" 升到 ★{r['star']}！"
                        highlights.append(hl)
                    elif r.get("job_up"):
                        highlights.append(f"⬆️ [{rname}] {r['name']} 转职为 {r['job']}！")

        if total_draws == 0:
            lines.append(f"鱼干不足 {cost}，跳过抽卡")
        else:
            head = f"共抽 {total_draws} 次"
            if total_got > total_draws:
                head += f"（欧气加成到手 {total_got} 只）"
            head += f"，花费 {total_spent} 鱼干"
            if total_refund:
                head += f"，满星返还 {total_refund} 鱼干"
            lines.append(head)
            if lucky_times:
                lines.append(f"✨ 欧气爆发 ×{lucky_times}（单抽变十连）")
            parts = [f"{CatConfig.CAT_RARITY_NAMES.get(r, r)}×{c}"
                     for r, c in (("legend", rarity_counts.get("legend", 0)),
                                  ("epic", rarity_counts.get("epic", 0)),
                                  ("rare", rarity_counts.get("rare", 0)),
                                  ("normal", rarity_counts.get("normal", 0))) if c]
            if parts:
                lines.append("获得：" + "、".join(parts))
            if highlights:
                for hl in highlights[:25]:
                    lines.append(f"  {hl}")
                if len(highlights) > 25:
                    lines.append(f"  …等共 {len(highlights)} 条亮点")

        if insurance_notes:
            lines.append("—— 喵保险 ——")
            lines.extend(insurance_notes)

        if relic_notes:
            lines.append("—— 遗物 ——")
            lines.extend(relic_notes)

        # 抽卡结果立即落盘：远征可能因「今天已经远征过了」提前返回而不落盘
        self._update_player(ctx.user_id, player)

        # —— 3. 远征 ——
        lines.append("—— 远征 ——")
        lines.extend(self._expedition_core(ctx, player))

        # —— 4. 遗物研究（默认研究圣辉教国）——
        lines.append("—— 遗物研究 ——")
        player = self._peek_player(ctx.user_id) or player
        lines.extend(self._relic_research_core(ctx.user_id, player, "au"))

        # 通关奖励可能已另行落盘，余额以重新读取为准
        final = self._peek_player(ctx.user_id) or player
        lines.append("—— 扫荡完毕 ——")
        lines.append(f"当前余额：{final['fish']} 鱼干 | 猫眼石：{final.get('eye_stones', 0)}")
        self._sender.reply(ctx, "\n".join(lines))

    # ==================== 网页登录密码 ====================

    def cmd_web_password(self, ctx: CommandContext) -> None:
        """设置（或覆盖）网页登录密码（仅私聊；只存哈希，无法回显）

        私聊本身就是身份验证，因此不需要旧密码：直接「喵密码 <新密码>」即可，
        设置过之后再次发送同样指令就是改密码。
        """
        if not ctx.is_private:
            self._sender.reply(
                ctx, "网页密码只能私聊设置喵，因为要确认你的身份\n"
                     "请私聊机器人发送「喵密码 你的密码」")
            return

        args = ctx.get_args().split()
        if len(args) != 1:
            player = self._get_player(ctx.user_id)
            tip = "改密码" if player.get("web_pwd_hash") else "设置密码"
            self._sender.reply(
                ctx, "【网页密码】设置后用 QQ 号 + 密码登录网页端喵\n"
                     f"· {tip}：喵密码 <新密码>（6~32 位，不能有空格）\n"
                     "· 私聊即身份验证，所以不需要旧密码；重复发送就是改密码\n"
                     "· 密码只保存哈希、无法回显，请自行记好")
            return

        new_pwd = args[0]
        err = check_password_text(new_pwd)
        if err:
            self._sender.reply(ctx, err)
            return

        player = self._get_player(ctx.user_id)
        is_reset = bool(player.get("web_pwd_hash"))
        salt = make_salt()
        player["web_pwd_salt"] = salt
        player["web_pwd_hash"] = hash_password(new_pwd, salt)
        self._update_player(ctx.user_id, player)
        action = "已更新" if is_reset else "已设置"
        self._sender.reply(
            ctx, f"网页密码{action}喵，之后可用 QQ 号 + 该密码登录网页端（密码不可回显，请自行记好）")

    def cmd_boss(self, ctx: CommandContext) -> None:
        """查看当前Boss信息"""
        exp = self._load_expedition()
        act_cfg = self._get_act_config(exp["act"])
        stages = act_cfg.get("stages", [])
        stage_cfg = None
        for s in stages:
            if s["stage"] == exp["stage"]:
                stage_cfg = s
                break
        if stage_cfg is None:
            self._sender.reply(ctx, "远征关卡数据异常喵～")
            return

        terrain = stage_cfg.get("terrain", "平原")
        boss_name = stage_cfg.get("boss_name", "???")
        boss_max = stage_cfg.get("boss_hp", 1)
        hp_percent = exp["boss_hp"] / boss_max * 100

        lines = [
            f"【{act_cfg.get('name', '???')}】第{exp['stage']}关",
            f"Boss：{boss_name}",
        ]

        # 第1关显示剧情
        if exp["stage"] == 1:
            story = act_cfg.get("story_text", "")
            if story:
                lines.insert(0, "")
                lines.insert(0, story)
                lines.insert(0, "———")
            self._send_act_image(ctx, act_cfg, "story_image")

        # 第10关显示Boss登场
        if exp["stage"] == 10 and hp_percent > 0:
            boss_text = act_cfg.get("boss_text", "")
            if boss_text:
                lines.insert(0, "")
                lines.insert(0, boss_text)
                lines.insert(0, "———")
            self._send_act_image(ctx, act_cfg, "boss_image")

        if hp_percent > 10:
            lines.append(f"血量：{exp['boss_hp']}/{boss_max}（{hp_percent:.1f}%）")
        else:
            lines.append("血量：???")

        lines.append(f"地形：{terrain}")
        lines.append(f"通关奖励：🐟{stage_cfg['reward_fish']} 💎{stage_cfg['reward_eye']}")
        lines.append(f"刀奖励（最暴力/最平和/最幸运/最后刀）："
                     f"🐟{stage_cfg['last_hit_fish']} 💎{stage_cfg['last_hit_eye']}")

        # 倍率榜始终展示（只含随机倍率与日期，不暴露剩余血量）；尾刀只需隐藏血量
        rank_lines = []
        board = expedition_mult_rank(exp.get("damage_log", []))
        rank_lines.append("【倍率榜】")
        if board["count"]:
            rank_lines.append("最暴力刀：")
            for r in board["high"]:
                rank_lines.append(f"  {r['name']} ×{r['mult']:.4f}（{r['date']}）")
            rank_lines.append("最平和刀：")
            for r in board["low"]:
                rank_lines.append(f"  {r['name']} ×{r['mult']:.4f}（{r['date']}）")
        else:
            rank_lines.append("  还没有人出手喵")

        # 拆成两段发：关卡信息一段，倍率榜一段，群聊整条太长容易被拒
        self._reply_lines(ctx, lines)
        if rank_lines:
            self._reply_lines(ctx, rank_lines)

    def _send_act_image(self, ctx: CommandContext, act_cfg: dict, key: str) -> None:
        """只有图片文件存在时才发送；没有图就完全不动作"""
        name = act_cfg.get(key, "")
        if not name:
            return
        path = os.path.join(CatConfig.CAT_EXPEDITION_IMG_DIR, name)
        if not os.path.exists(path):
            return
        self._sender.send_image(Target.from_data(ctx.raw_data), path)

    def _handle_stage_clear(self, ctx: CommandContext, exp: dict,
                            stage_cfg: dict, act_cfg: dict) -> list:
        """通关处理：发放奖励、进入下一关，返回消息行列表"""
        lines = [
            f"🎉 恭喜通关！【{act_cfg.get('name', '???')}】第{exp['stage']}关！",
            f"Boss「{stage_cfg['boss_name']}」被击败了！",
        ]

        # 发放通关奖励（所有参与本关讨伐的玩家）
        participants = []
        seen_qq = set()
        for entry in exp.get("damage_log", []):
            if entry["qq"] not in seen_qq:
                seen_qq.add(entry["qq"])
                participants.append(entry["qq"])
        for qq in participants:
            p = self._peek_player(int(qq))
            if p is None:
                continue
            self._change_currency(int(qq), p, "fish", stage_cfg["reward_fish"], "远征通关奖励")
            self._change_currency(int(qq), p, "eye_stones", stage_cfg["reward_eye"], "远征通关奖励")
            self._update_player(int(qq), p)
        lines.append(f"通关奖励（全员 {len(participants)} 人）：🐟{stage_cfg['reward_fish']} 💎{stage_cfg['reward_eye']}")

        # 四刀奖励：最暴力刀 / 最平和刀 / 最幸运刀 / 最后刀，统一按尾刀标准发放
        damage_log = exp.get("damage_log", [])
        knife_fish = stage_cfg["last_hit_fish"]
        knife_eye = stage_cfg["last_hit_eye"]

        def _award_knife(entry: dict, label: str, detail: str = "") -> None:
            """按尾刀标准给某一刀的发刀人发奖，并在通关信息里列一行"""
            qq = int(entry["qq"])
            p = self._peek_player(qq)
            if p:
                self._change_currency(qq, p, "fish", knife_fish, f"远征{label}")
                self._change_currency(qq, p, "eye_stones", knife_eye, f"远征{label}")
                self._update_player(qq, p)
            suffix = f"（{detail}）" if detail else ""
            lines.append(f"  {label}{suffix} {entry.get('name', qq)}：🐟{knife_fish} 💎{knife_eye}")

        if damage_log:
            # 最暴力刀（倍率最高）与最平和刀（倍率最低）
            mult_entries = [e for e in damage_log if isinstance(e.get("mult"), (int, float))]
            if mult_entries:
                hardest = max(mult_entries, key=lambda e: e["mult"])
                softest = min(mult_entries, key=lambda e: e["mult"])
                _award_knife(hardest, "最暴力刀", f"×{hardest['mult']:.4f}")
                _award_knife(softest, "最平和刀", f"×{softest['mult']:.4f}")

            # 最幸运刀：随机百分比 × 总刀数得到目标刀位，取最接近的那一刀
            # （百分比与计算方式都不告诉玩家，只公布结果）
            target = len(damage_log) * random.uniform(0.01, 1.0)
            _, lucky_hit = min(enumerate(damage_log, 1),
                               key=lambda pair: (abs(pair[0] - target), pair[0]))
            _award_knife(lucky_hit, "最幸运刀")

            # 最后刀：击杀 Boss 的那一刀
            _award_knife(damage_log[-1], "最后刀")

        # 进入下一关
        stages = act_cfg.get("stages", [])
        current_idx = None
        for i, s in enumerate(stages):
            if s["stage"] == exp["stage"]:
                current_idx = i
                break

        if current_idx is not None and current_idx + 1 < len(stages):
            # 下一关
            next_stage = stages[current_idx + 1]
            exp["stage"] = next_stage["stage"]
            exp["boss_hp"] = next_stage["boss_hp"]
            exp["damage_log"] = []
            lines.append("")
            lines.append(f"进入第{next_stage['stage']}关！Boss：{next_stage['boss_name']}")
        else:
            # 本幕最后一关：显示通关剧情 + 通关图
            clear_text = act_cfg.get("clear_text", "")
            if clear_text:
                lines.append("")
                lines.append("———")
                lines.append(clear_text)
            clear_img = act_cfg.get("clear_image", "")
            if clear_img:
                img_path = os.path.join(CatConfig.CAT_EXPEDITION_IMG_DIR, clear_img)
                if os.path.exists(img_path):
                    self._sender.send_image(Target.from_data(ctx.raw_data), img_path)

            # 进入下一幕
            next_act = exp["act"] + 1
            next_act_cfg = self._get_act_config(next_act)
            if next_act_cfg:
                exp["act"] = next_act
                exp["stage"] = 1
                first_stage = next_act_cfg["stages"][0]
                exp["boss_hp"] = first_stage["boss_hp"]
                exp["damage_log"] = []
                lines.append("")
                lines.append(f"🎊 进入新幕【{next_act_cfg.get('name', '???')}】！")

                # 发送剧情图
                story_img = next_act_cfg.get("story_image", "")
                if story_img:
                    img_path = os.path.join(CatConfig.CAT_EXPEDITION_IMG_DIR, story_img)
                    if os.path.exists(img_path):
                        self._sender.send_image(Target.from_data(ctx.raw_data), img_path)
            else:
                lines.append("")
                lines.append("———\n远征队正在等待新的任务...")

        self._save_expedition(exp)
        return lines

    def _load_expedition(self) -> dict:
        """加载全局远征状态"""
        return _load_json(CatConfig.CAT_EXPEDITION_DATA)

    def _save_expedition(self, exp: dict) -> None:
        """保存全局远征状态"""
        _save_json(CatConfig.CAT_EXPEDITION_DATA, exp)

    def _get_act_config(self, act: int) -> dict:
        """从JSON文件读取指定幕的关卡配置"""
        data = _load_json(CatConfig.CAT_EXPEDITION_ACTS_PATH)
        return data.get(str(act), {})

    # ==================== 遗物研究（全服共享） ====================

    @staticmethod
    def _relic_usage() -> str:
        return ("用法：遗物 —— 查看各国遗物解锁情况\n"
                "遗物 <国家> —— 查看该国四件遗物与进度\n"
                "喵研究 <国家> —— 消耗今日研究机会（每人每天一次）\n"
                "研究排行 [国家] [第几件] —— 查看研究排行（默认当前项目）\n"
                "示例：遗物 圣辉教国 / 喵研究 圣辉 / 研究排行 圣辉 2")

    def _load_relics(self) -> dict:
        """加载全服遗物研究进度"""
        return _load_json(CatConfig.CAT_RELIC_RESEARCH_PATH)

    def _save_relics(self, data: dict) -> None:
        """保存全服遗物研究进度"""
        _save_json(CatConfig.CAT_RELIC_RESEARCH_PATH, data)

    @staticmethod
    def _relic_country_state(data: dict, code: str) -> dict:
        """取某国的研究进度，缺省时补默认字段（不落盘，由调用方保存）"""
        state = data.setdefault("countries", {}).setdefault(
            code, {"progress": 0, "unlocked": []})
        state.setdefault("progress", 0)
        state.setdefault("unlocked", [])
        return state

    def _relic_unlocked(self, relic_id: str) -> bool:
        """该遗物是否已被全服解锁"""
        data = self._load_relics()
        for code in CatConfig.CAT_RELICS:
            if relic_id in self._relic_country_state(data, code)["unlocked"]:
                return True
        return False

    def _unlocked_relic_total(self):
        """全服已解锁遗物数 / 遗物总数"""
        data = self._load_relics()
        unlocked = sum(len(self._relic_country_state(data, code)["unlocked"])
                       for code in CatConfig.CAT_RELICS)
        total = sum(len(items) for items in CatConfig.CAT_RELICS.values())
        return unlocked, total

    def _resolve_relic_country(self, text: str) -> Optional[str]:
        """把国家代码 / 全名 / 名字片段解析成国家代码"""
        key = (text or "").strip().lower()
        if not key:
            return None
        if key in self._countries:
            return key
        for code, name in self._countries.items():
            if key == name.lower():
                return code
        for code, name in self._countries.items():
            if key in name.lower():
                return code
        return None

    def _relic_cat_score(self, player: dict, code: str):
        """玩家在该国的猫按稀有度折算研究力，返回 (总分, 各稀有度只数)"""
        counts = {r: 0 for r in CatConfig.CAT_RELIC_RARITY_SCORE}
        for owned in player.get("collection", []):
            cat = self._find_pool_cat(owned.get("id", "")) or {}
            if cat.get("country") != code:
                continue
            rarity = cat.get("rarity")
            if rarity in counts:
                counts[rarity] += 1
        score = sum(counts[r] * CatConfig.CAT_RELIC_RARITY_SCORE[r] for r in counts)
        return score, counts

    def cmd_relic(self, ctx: CommandContext) -> None:
        """遗物：总览；遗物 <国家>：查看该国进度；遗物 研究 <国家>：研究"""
        arg = ctx.get_args().strip()
        if arg.startswith("研究排行"):
            self._relic_rank_cmd(ctx, arg[len("研究排行"):].strip())
            return
        if arg.startswith("排行"):
            self._relic_rank_cmd(ctx, arg[len("排行"):].strip())
            return
        if arg.startswith("研究"):
            self._relic_research_cmd(ctx, arg[2:].strip())
            return
        if not arg:
            self._reply_relic_overview(ctx)
            return
        code = self._resolve_relic_country(arg)
        if not code:
            self._sender.reply(ctx, f"没找到国家「{arg}」。\n{self._relic_usage()}")
            return
        self._reply_relic_country(ctx, code)

    def cmd_relic_research(self, ctx: CommandContext) -> None:
        """喵研究 <国家>：消耗当天唯一一次研究机会"""
        self._relic_research_cmd(ctx, ctx.get_args().strip())

    def _reply_relic_overview(self, ctx: CommandContext) -> None:
        """各国遗物解锁总览"""
        data = self._load_relics()
        lines = ["【全服遗物】研究进度全服共享"]
        for code, relics in CatConfig.CAT_RELICS.items():
            name = self._countries.get(code, code)
            state = self._relic_country_state(data, code)
            unlocked = len(state["unlocked"])
            if unlocked >= len(relics):
                lines.append(f"{name}：遗物已全部解锁（{unlocked}/{len(relics)}）")
            else:
                need = CatConfig.CAT_RELIC_REQUIREMENTS[unlocked]
                lines.append(f"{name}：{state['progress']}/{need} 进度"
                             f"（已解锁 {unlocked}/{len(relics)}）")
        closed = [self._countries.get(c, c) for c in self._countries
                  if c not in CatConfig.CAT_RELICS]
        if closed:
            lines.append(f"暂未开放遗物的国家：{'、'.join(closed)}")
        lines.append(self._relic_usage())
        self._sender.reply(ctx, "\n".join(lines))

    def _reply_relic_country(self, ctx: CommandContext, code: str) -> None:
        """某国四件遗物的名称、需求、效果与解锁状态"""
        relics = CatConfig.CAT_RELICS.get(code)
        name = self._countries.get(code, code)
        if not relics:
            self._sender.reply(ctx, f"{name}暂时还没有遗物喵～\n{self._relic_usage()}")
            return
        state = self._relic_country_state(self._load_relics(), code)
        unlocked = state["unlocked"]
        by_id = {r["id"]: r for r in relics}
        remaining = len(relics) - len(unlocked)
        lines = [f"【{name} · 遗物】研究进度 {state['progress']}"
                 f"｜已解锁 {len(unlocked)}/{len(relics)}"]
        # 只展示已经研究出来的遗物（按随机解锁顺序），未解锁不暴露任何信息
        for relic_id in unlocked:
            relic = by_id.get(relic_id)
            if relic:
                lines.append(f"✅ {relic['name']}\n　{relic['effect']}")
        if remaining > 0:
            need = CatConfig.CAT_RELIC_REQUIREMENTS[len(unlocked)]
            lines.append(f"🔒 还有 {remaining} 件遗物尚未研究出来"
                         f"（下一件需 {need} 进度，还差 "
                         f"{max(0, need - int(state['progress']))}）")
        lines.append("达到需求会随机解锁一件尚未获得的遗物")
        lines.append(self._relic_usage())
        self._sender.reply(ctx, "\n".join(lines))
        try:
            path = self._render_relic_panel(code, state)
        except Exception:
            return
        if path:
            self._sender.send_image(Target.from_data(ctx.raw_data), path)

    def _relic_research_cmd(self, ctx: CommandContext, arg: str) -> None:
        """解析国家并执行一次研究"""
        if not arg:
            self._sender.reply(ctx, "要研究哪个国家的遗物喵？\n" + self._relic_usage())
            return
        code = self._resolve_relic_country(arg)
        if not code:
            self._sender.reply(ctx, f"没找到国家「{arg}」。\n{self._relic_usage()}")
            return
        player = self._get_player(ctx.user_id)
        self._sender.reply(ctx, "\n".join(self._relic_research_core(ctx.user_id, player, code)))

    def _relic_research_core(self, qq: int, player: dict, code: str) -> List[str]:
        """研究一次：成功率按该国猫猫稀有度折算，成功进度 +1，并可触发尤里卡直接完成"""
        relics = CatConfig.CAT_RELICS.get(code)
        name = self._countries.get(code, code)
        if not relics:
            return [f"{name}暂时还没有遗物喵～"]
        data = self._load_relics()
        state = self._relic_country_state(data, code)
        if len(state["unlocked"]) >= len(relics):
            return [f"{name}的遗物已经全部解锁喵～"]

        today = date.today().isoformat()
        if player.get("relic_research_date") == today:
            return ["今天的研究机会已经用过了，明天再来喵～"]

        target = CatConfig.CAT_RELIC_REQUIREMENTS[len(state["unlocked"])]
        tier = len(state["unlocked"])
        progress = int(state["progress"])
        start_progress = progress
        score, counts = self._relic_cat_score(player, code)
        total_score = score + CatConfig.CAT_RELIC_BASE_SCORE
        # 斩杀线：距离完成还剩 100 进度；成功率不受斩杀线影响
        kill_line = max(0, target - CatConfig.CAT_RELIC_FINAL_REMAIN)
        in_kill = progress >= kill_line
        chance = total_score / CatConfig.CAT_RELIC_DIVISOR
        # 尤里卡 = 成功后再用同样的成功率判定一次，两次都成功才触发
        eureka_chance = chance * chance
        # 期望进度按本次研究瞬间的概率计算；斩杀阶段按「距离研究成功」的实际剩余数计算
        expected_gain = self._relic_expected_gain(
            chance, eureka_chance, progress, target, kill_line)

        # 当天机会无论成败都会消耗
        player["relic_research_date"] = today

        breakdown = " ".join(
            f"{CatConfig.CAT_RARITY_NAMES[r]}×{counts[r]}"
            for r in ("normal", "rare", "epic", "legend", "hidden") if counts[r])
        lines = [
            f"【遗物研究】{name}",
            f"研究力：{CatConfig.CAT_RELIC_BASE_SCORE} + {score}"
            + (f"（{breakdown}）" if breakdown else ""),
            f"成功率：{chance * 100:.2f}%" + ("（已进入斩杀线）" if in_kill else ""),
            f"当前进度：{progress}/{target}（斩杀线 {kill_line}）",
        ]

        if random.random() >= chance:
            lines.append("研究失败，这次没有进展喵～")
            self._append_relic_log(qq, player, code, tier, chance, eureka_chance,
                                   start_progress, target, 0, expected_gain, in_kill)
            self._update_player(qq, player)
            self._save_relics(data)
            return lines

        progress += 1
        lines.append("研究成功！进度 +1")

        # 尤里卡 = 再按同样的成功率判定一次；任何阶段都能触发，斩杀线前最多推到斩杀线
        if random.random() < chance:
            if progress >= kill_line:
                progress = max(progress, target)
                lines.append("⚡ 尤里卡！灵感迸发，直接完成本次研究")
            else:
                gain = min(kill_line, progress + CatConfig.CAT_RELIC_EUREKA_GAIN) - progress
                progress += gain
                lines.append(f"⚡ 尤里卡！额外进度 +{gain}（最多到斩杀线 {kill_line}）")

        # 本次研究第一次跨入斩杀线：刷新所有人当日研究次数，
        # 免得早上先研究过的人反而赶不上最后的冲刺
        if not in_kill and progress >= kill_line:
            player["relic_research_date"] = None
            self._refresh_relic_research_chances()
            lines.append("⚡ 全服进入斩杀线：今日研究次数已刷新，所有人都可以再研究一次")

        # 实际进度按真实增量记（尤里卡被斩杀线削减就按削减后的数）；完成时只算到本项目需求
        actual_gain = min(progress, target) - start_progress
        self._append_relic_log(qq, player, code, tier, chance, eureka_chance,
                               start_progress, target, actual_gain, expected_gain, in_kill)

        # 到达需求随机解锁一件未获得的遗物，溢出进度留给下一件
        unlocked_any = False
        while len(state["unlocked"]) < len(relics):
            need = CatConfig.CAT_RELIC_REQUIREMENTS[len(state["unlocked"])]
            if progress < need:
                break
            locked = [r for r in relics if r["id"] not in state["unlocked"]]
            if not locked:
                break
            relic = random.choice(locked)
            state["unlocked"].append(relic["id"])
            progress -= need
            unlocked_any = True
            lines.append(f"🎉 解锁遗物：{relic['name']}\n　效果：{relic['effect']}")
        state["progress"] = progress

        if unlocked_any:
            self._reward_relic_completion(qq, player)
            lines.append(f"🐟 研究完成奖励：完成者 +{CatConfig.CAT_RELIC_COMPLETE_FISH} 鱼干，"
                         f"其他玩家 +{CatConfig.CAT_RELIC_OTHER_FISH} 鱼干")

        if len(state["unlocked"]) < len(relics):
            need = CatConfig.CAT_RELIC_REQUIREMENTS[len(state["unlocked"])]
            lines.append(f"当前进度：{progress}/{need}")
        else:
            lines.append(f"当前进度：{progress}（该国遗物已全部解锁）")

        self._update_player(qq, player)
        self._save_relics(data)
        return lines

    def _refresh_relic_research_chances(self) -> None:
        """遗物进入斩杀线：清空所有人的当日研究标记，让提前研究过的人也能再参与"""
        players = self._load_players()
        changed = False
        for record in players.values():
            if record.get("relic_research_date"):
                record["relic_research_date"] = None
                changed = True
        if changed:
            self._save_players(players)

    @staticmethod
    def _relic_expected_gain(chance: float, eureka_chance: float,
                             progress: int, target: int, kill_line: int) -> float:
        """一次研究的期望进度；斩杀阶段尤里卡直接完成，增量按实际剩余距离计算

        eureka_chance 是「一次研究触发尤里卡」的无条件概率（成功率平方）。
        """
        chance = max(0.0, min(1.0, chance))
        after = progress + 1
        if after >= kill_line:
            eureka_gain = max(0, target - after)
        else:
            eureka_gain = min(CatConfig.CAT_RELIC_EUREKA_GAIN, kill_line - after)
        expected = chance + eureka_chance * eureka_gain
        return min(expected, float(max(0, target - progress)))

    def _append_relic_log(self, qq, player: dict, code: str, tier: int,
                          chance: float, eureka_chance: float,
                          before: int, target: int,
                          actual: float, expected: float, kill: bool) -> None:
        """把一次研究追加到流水；写盘失败不影响研究本身"""
        try:
            os.makedirs(os.path.dirname(CatConfig.CAT_RELIC_LOG_PATH), exist_ok=True)
            entry = {
                "ts": int(time.time()),
                "qq": int(qq),
                "nick": (player.get("nick") or "").strip(),
                "code": code,
                "tier": int(tier),
                "before": int(before),
                "target": int(target),
                "chance": round(float(chance), 6),
                "eureka": round(float(eureka_chance), 6),
                "actual": float(actual),
                "expected": round(float(expected), 6),
                "kill": bool(kill),
            }
            with open(CatConfig.CAT_RELIC_LOG_PATH, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except (OSError, TypeError, ValueError):
            pass

    def _load_relic_logs(self) -> list:
        """读取研究流水（JSONL），损坏行直接跳过"""
        path = CatConfig.CAT_RELIC_LOG_PATH
        if not os.path.exists(path):
            return []
        records = []
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        records.append(json.loads(line))
                    except ValueError:
                        continue
        except OSError:
            return []
        return records

    def cmd_relic_rank(self, ctx: CommandContext) -> None:
        """研究排行 [国家] [第几件]：每个研究项目分开的进度榜与高于期望榜"""
        self._relic_rank_cmd(ctx, ctx.get_args().strip())

    def _relic_rank_cmd(self, ctx: CommandContext, arg: str) -> None:
        """解析国家与序号并输出某个项目的排行"""
        # 允许「圣辉 2」「圣辉 第2件」这类写法
        match = re.search(r"(?:第\s*)?(\d+)\s*件?\s*$", arg)
        tier = None
        if match and arg[:match.start()].strip():
            tier = int(match.group(1)) - 1
            arg = arg[:match.start()].strip()
        if not arg:
            if tier is not None:
                self._sender.reply(ctx, "要指定国家喵～\n" + self._relic_usage())
                return
            self._reply_relic_rank_overview(ctx)
            return
        code = self._resolve_relic_country(arg)
        if not code:
            self._sender.reply(ctx, f"没找到国家「{arg}」。\n{self._relic_usage()}")
            return
        relics = CatConfig.CAT_RELICS.get(code) or []
        if not relics:
            self._sender.reply(ctx, f"{self._countries.get(code, code)}暂时还没有遗物喵～")
            return
        state = self._relic_country_state(self._load_relics(), code)
        if tier is None:
            tier = min(len(state["unlocked"]), len(relics) - 1)
        if tier < 0 or tier >= len(relics):
            self._sender.reply(ctx, f"序号要在 1~{len(relics)} 之间喵～")
            return
        if tier > len(state["unlocked"]):
            self._sender.reply(ctx, f"第{tier + 1}件还没开始研究，暂时没有记录喵～")
            return
        self._reply_relic_rank(ctx, code, tier)

    def _reply_relic_rank_overview(self, ctx: CommandContext) -> None:
        """列出各国全部研究项目与记录量（完整但不啰嗦）"""
        logs = self._load_relic_logs()
        data = self._load_relics()
        lines = ["【遗物研究排行】按项目分开统计"]
        for code, relics in CatConfig.CAT_RELICS.items():
            name = self._countries.get(code, code)
            state = self._relic_country_state(data, code)
            unlocked = state["unlocked"]
            by_id = {r["id"]: r for r in relics}
            if len(unlocked) >= len(relics):
                head = f"{name}（已解锁 {len(unlocked)}/{len(relics)}，全部完成）"
            else:
                need = CatConfig.CAT_RELIC_REQUIREMENTS[len(unlocked)]
                head = (f"{name}（已解锁 {len(unlocked)}/{len(relics)}，"
                        f"当前 {state['progress']}/{need}）")
            lines.append(head)
            for tier in range(len(relics)):
                entries = [e for e in logs
                           if e.get("code") == code and e.get("tier") == tier]
                people = {str(e.get("qq")) for e in entries if e.get("qq") is not None}
                stat = f"{len(people)}人/{len(entries)}次" if entries else "暂无记录"
                if tier < len(unlocked):
                    relic = by_id.get(unlocked[tier]) or {}
                    label = f"✅ {relic.get('name', '???')}"
                elif tier == len(unlocked):
                    label = f"⏳ 第{tier + 1}件·研究中"
                else:
                    label = f"🔒 第{tier + 1}件·未开启"
                lines.append(f"　{tier + 1}. {label}｜{stat}")
        total_actual = sum(float(e.get("actual") or 0) for e in logs)
        total_expected = sum(float(e.get("expected") or 0) for e in logs)
        if logs:
            if total_expected > 0:
                luck = (total_actual - total_expected) / total_expected * 100
                lines.append(f"全体合计：实际 {total_actual:.0f} / 期望 {total_expected:.1f}"
                             f"（{luck:+.1f}%）")
            else:
                lines.append(f"全体合计：实际 {total_actual:.0f}")
        lines.append("研究排行 <国家> <序号> —— 查看该项目排行")
        self._reply_lines(ctx, lines)

    def _reply_lines(self, ctx: CommandContext, lines: list, limit: int = 1500) -> None:
        """分段发送长文本：群消息过长会发送失败，也会让人看不过来"""
        buf, size = [], 0
        for line in lines:
            length = len(line) + 1
            if buf and size + length > limit:
                self._sender.reply(ctx, "\n".join(buf))
                buf, size = [], 0
            buf.append(line)
            size += length
        if buf:
            self._sender.reply(ctx, "\n".join(buf))

    def _fill_names_from_group(self, ctx: CommandContext, qqs) -> None:
        """排行榜缺名字时，用群成员列表补一次 QQ 昵称（补到 player_names.json 里）"""
        if not ctx.is_group:
            return
        now = time.time()
        if now - getattr(self, "_name_fill_ts", 0.0) < 600:
            return      # 十分钟内最多补一次，避免每次看榜都拉全群成员
        missing = {str(qq) for qq in qqs if str(qq).isdigit() and needs_qq_name(qq)}
        if not missing:
            return
        self._name_fill_ts = now
        try:
            resp = self._sender.get_group_member_list(ctx.group_id)
        except Exception:
            return
        if resp is None or getattr(resp, "status_code", 0) != 200:
            return
        try:
            members = resp.json().get("data") or []
        except Exception:
            return
        for member in members:
            qq = str(member.get("user_id") or "")
            if qq in missing:
                remember_qq_name(qq, (member.get("nickname") or "").strip()
                                 or (member.get("card") or "").strip())

    def _reply_relic_rank(self, ctx: CommandContext, code: str, tier: int) -> None:
        """某个研究项目的完整双榜：实际进度、高于期望百分比（文字从简）"""
        relics = CatConfig.CAT_RELICS.get(code) or []
        name = self._countries.get(code, code)
        state = self._relic_country_state(self._load_relics(), code)
        unlocked = state["unlocked"]
        by_id = {r["id"]: r for r in relics}
        if tier < len(unlocked):
            relic = by_id.get(unlocked[tier]) or {}
            title = f"第{tier + 1}件（{relic.get('name', '???')}）"
        else:
            title = f"第{tier + 1}件（研究中）"
        entries = [e for e in self._load_relic_logs()
                   if e.get("code") == code and e.get("tier") == tier]
        lines = [f"【遗物研究排行】{name} · {title}"]
        if tier >= len(unlocked):
            need = CatConfig.CAT_RELIC_REQUIREMENTS[tier]
            kill_line = max(0, need - CatConfig.CAT_RELIC_FINAL_REMAIN)
            lines.append(f"进度 {state['progress']}/{need}｜斩杀线 {kill_line}")
        if not entries:
            lines.append("这个项目还没有研究记录喵～（从现在开始记录）")
            self._reply_lines(ctx, lines)
            return

        players = self._load_players()
        agg = {}
        for entry in entries:
            key = str(entry.get("qq"))
            stat = agg.get(key)
            if stat is None:
                stat = agg[key] = {"nick": "", "actual": 0.0, "expected": 0.0, "count": 0}
            nick = (players.get(key) or {}).get("nick") or entry.get("nick") or ""
            if nick:
                stat["nick"] = nick
            stat["actual"] += float(entry.get("actual") or 0)
            stat["expected"] += float(entry.get("expected") or 0)
            stat["count"] += 1

        def nick_of(key: str) -> str:
            return agg[key]["nick"] or player_name(key)

        self._fill_names_from_group(ctx, agg.keys())

        total_actual = sum(stat["actual"] for stat in agg.values())
        total_expected = sum(stat["expected"] for stat in agg.values())
        if total_expected > 0:
            total_rate = (total_actual - total_expected) / total_expected * 100
            lines.append(f"全体合计：实际 {total_actual:.0f} / 期望 {total_expected:.1f}"
                         f"（{total_rate:+.1f}%）")
        else:
            lines.append(f"全体合计：实际 {total_actual:.0f}")

        lines.append(f"—— {len(agg)} 人 / {len(entries)} 次 ——")

        def rate_of(stat: dict):
            return ((stat["actual"] - stat["expected"]) / stat["expected"] * 100
                    if stat["expected"] > 0 else None)

        # 高于期望越多排越前；没有期望数据的排在最后
        ordered = sorted(agg.items(),
                         key=lambda kv: (rate_of(kv[1]) is None,
                                         -(rate_of(kv[1]) or 0),
                                         -kv[1]["actual"], kv[0]))
        for index, (key, stat) in enumerate(ordered, 1):
            rate = rate_of(stat)
            rate_text = "—" if rate is None else f"{rate:+.1f}%"
            lines.append(f"{index}. {nick_of(key)} {rate_text}"
                         f"｜期望 {stat['expected']:.1f}｜实际 {stat['actual']:.0f}"
                         f"｜{stat['count']}次")
        lines.append("实际按真实增量，斩杀阶段按剩余距离计算")
        self._reply_lines(ctx, lines)

    def _reward_relic_completion(self, qq: int, player: dict) -> None:
        """研究完成：完成者拿全额奖励，其他玩家拿参与奖励"""
        players = self._load_players()
        for key, record in players.items():
            if key == str(qq):
                record["fish"] = record.get("fish", 0) + CatConfig.CAT_RELIC_COMPLETE_FISH
                player["fish"] = record["fish"]
            else:
                record["fish"] = record.get("fish", 0) + CatConfig.CAT_RELIC_OTHER_FISH
        self._save_players(players)

    def _render_relic_panel(self, code: str, state: dict):
        """把某国遗物画成 2×2 面板：已解锁按解锁顺序展示，未解锁只画未知占位"""
        relics = CatConfig.CAT_RELICS.get(code) or []
        if not relics:
            return None
        width, height = 900, 830
        margin, gap, header = 30, 20, 150
        cell_w = (width - margin * 2 - gap) // 2
        cell_h = 320
        canvas = Image.new("RGBA", (width, height), (253, 249, 242, 255))
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((6, 6, width - 7, height - 7), outline=(190, 165, 130), width=4)
        name = self._countries.get(code, code)
        self._center_text(draw, (0, 20, width, 92),
                          f"{name} · 遗物", self._font(52), CAT_TEXT_RGB)
        self._center_text(
            draw, (0, 94, width, 138),
            f"全服研究进度 {state.get('progress', 0)}｜已解锁 "
            f"{len(state.get('unlocked', []))}/{len(relics)}",
            self._font(30), (130, 110, 85))
        by_id = {r["id"]: r for r in relics}
        unlocked_ids = state.get("unlocked", [])
        # 已解锁按解锁顺序（随机）在前，其余只留未知占位，不暴露图标/名称/效果
        cells = [by_id[rid] for rid in unlocked_ids if rid in by_id]
        cells.extend([None] * (len(relics) - len(cells)))
        for index, relic in enumerate(cells):
            row, col = divmod(index, 2)
            x0 = margin + col * (cell_w + gap)
            y0 = header + row * (cell_h + gap)
            if relic is None:
                draw.rounded_rectangle((x0, y0, x0 + cell_w, y0 + cell_h), radius=18,
                                       fill=(242, 237, 230, 255),
                                       outline=(210, 190, 160), width=2)
                self._center_text(draw, (x0 + 20, y0 + 70, x0 + cell_w - 20, y0 + 170),
                                  "？？？", self._font(64), (160, 150, 140))
                self._center_text(draw, (x0 + 10, y0 + 202, x0 + cell_w - 10, y0 + 244),
                                  "未解锁", self._font(34), (150, 110, 90))
                self._center_text(draw, (x0 + 10, y0 + 246, x0 + cell_w - 10, y0 + 278),
                                  "研究进度达到后随机解锁", self._font(22), (150, 110, 90))
                continue
            draw.rounded_rectangle((x0, y0, x0 + cell_w, y0 + cell_h), radius=18,
                                   fill=(255, 255, 255, 255),
                                   outline=(210, 190, 160), width=2)
            icon_box = (x0 + 20, y0 + 16, x0 + cell_w - 20, y0 + 196)
            icon = self._find_img(CatConfig.CAT_RELIC_IMG_DIR,
                                  relic.get("icon") or relic["name"])
            if icon:
                self._paste_fit(canvas, icon, icon_box)
            self._center_text(draw, (x0 + 10, y0 + 202, x0 + cell_w - 10, y0 + 244),
                              relic["name"], self._font(34), CAT_TEXT_RGB)
            self._center_text(draw, (x0 + 10, y0 + 246, x0 + cell_w - 10, y0 + 278),
                              "已解锁", self._font(22), (60, 130, 70))
            self._draw_intro(draw, (x0 + 16, y0 + 280, x0 + cell_w - 16, y0 + cell_h - 10),
                             relic["effect"], self._font(20), (110, 95, 80))
        os.makedirs(CatConfig.CAT_CARD_CACHE_DIR, exist_ok=True)
        path = os.path.join(CatConfig.CAT_CARD_CACHE_DIR, f"relic_{code}.png")
        canvas.convert("RGB").save(path)
        return path

    # ==================== 赠送 ====================

    @staticmethod
    def _gift_usage() -> str:
        return ("用法：赠送 @某人 数量 鱼干/猫眼石\n"
                "例：赠送 @群友 100 鱼干\n"
                "例：赠送 123456789 2 猫眼石\n"
                "不收手续费；自己有多少才能送多少，送完不能变成欠债")

    @staticmethod
    def _extract_at_qq(ctx: CommandContext) -> Optional[int]:
        """取出消息里被 @ 的 QQ 号：优先 message 段，再退回 CQ 码"""
        message = ctx.raw_data.get("message")
        if isinstance(message, list):
            for seg in message:
                if seg.get("type") != "at":
                    continue
                qq = str(seg.get("data", {}).get("qq", ""))
                if qq.isdigit():
                    return int(qq)
        m = re.search(r"\[CQ:at,qq=(\d+)\]", ctx.raw_message or "")
        return int(m.group(1)) if m else None

    def cmd_gift(self, ctx: CommandContext) -> None:
        """赠送鱼干或猫眼石给其他玩家（不收手续费，赠送方不能送成负债）"""
        # 参数顺序随意：赠送 @某人 100 鱼干 / 赠送 100 鱼干 @某人
        args = re.sub(r"\[CQ:[^\]]*\]", " ", ctx.get_args() or "")
        target_qq = self._extract_at_qq(ctx)
        amount = None
        field = None
        for token in args.split():
            if token in ("鱼干", "鱼", "fish"):
                field = "fish"
            elif token in ("猫眼石", "猫眼", "石头", "stone", "eye"):
                field = "eye_stones"
            elif token.isdigit():
                value = int(token)
                if value == target_qq:
                    continue                # @ 过就不必再写一遍 QQ 号
                if target_qq is None and len(token) >= 5:
                    target_qq = value          # 没 @ 人时，第一个长数字当 QQ 号
                elif amount is None:
                    amount = value

        if target_qq is None or amount is None or field is None:
            self._sender.reply(ctx, self._gift_usage())
            return
        if target_qq == ctx.user_id:
            self._sender.reply(ctx, "不能送给自己喵~")
            return
        if amount <= 0:
            self._sender.reply(ctx, "赠送数量要大于 0 喵~")
            return

        if str(ctx.user_id) not in self._load_players():
            self._get_player(ctx.user_id)      # 自己还没建档时先建档（正常不会走到）
        players = self._load_players()
        me = players[str(ctx.user_id)]
        target = players.get(str(target_qq))
        if target is None:
            self._sender.reply(
                ctx, f"找不到 QQ {target_qq} 的存档喵，对方先在群里发「喵签到」建档吧")
            return

        name = "鱼干" if field == "fish" else "猫眼石"
        balance = me.get(field, 0)
        if balance < amount:
            self._sender.reply(
                ctx, f"{name}不够啦！你现在有 {balance} {name}，赠送后不能欠债喵")
            return

        me[field] = balance - amount
        target[field] = target.get(field, 0) + amount
        who = player_name(target_qq)
        self._log_currency(ctx.user_id, field, -amount, me[field],
                           f"赠送{name}给 {who}")
        self._log_currency(target_qq, field, amount, target[field],
                           f"收到 {ctx.user_id} 赠送的{name}")
        self._save_players(players)

        self._sender.reply(
            ctx,
            f"已赠送给 {who} {amount} {name} 🎁\n"
            f"你的余额：{me[field]} {name} | {who} 的余额：{target[field]} {name}")

    def cmd_mail(self, ctx: CommandContext) -> None:
        """管理员全服邮件：给所有玩家发放鱼干、猫眼石或猫薄荷"""
        # 用法：邮件 鱼干 500 / 邮件 猫眼石 10 / 邮件 猫薄荷 1000 [附言]
        args = ctx.get_args().strip()
        parts = args.split(None, 2)
        if len(parts) < 2:
            self._sender.reply(ctx, "用法：邮件 <鱼干|猫眼石|猫薄荷> <数量> [附言]")
            return

        kind_text, amount_text = parts[0], parts[1]
        note = parts[2].strip() if len(parts) > 2 else ""

        if kind_text in ("鱼干", "fish"):
            field, icon = "fish", "🐟"
        elif kind_text in ("猫眼石", "eye", "eyestone"):
            field, icon = "eye_stones", "💎"
        elif kind_text in ("猫薄荷", "薄荷", "catnip"):
            field, icon = "catnip", "🌿"
        else:
            self._sender.reply(ctx, "发放类型只能是「鱼干」「猫眼石」或「猫薄荷」喵")
            return

        try:
            amount = int(amount_text)
        except ValueError:
            self._sender.reply(ctx, f"数量得是整数喵，收到了「{amount_text}」")
            return
        if amount == 0:
            self._sender.reply(ctx, "发放数量不能是 0 喵")
            return
        if amount < 0:
            # 负数为回收，不允许扣成负数，单列判断
            self._sender.reply(ctx, "暂时不支持回收喵，数量要为正数")
            return

        players = self._load_players()
        if not players:
            self._sender.reply(ctx, "还没有玩家注册过喵，无人可发")
            return

        count = 0
        if field == "catnip":
            if self._stock is None:
                self._sender.reply(ctx, "喵股市账本还没接上，暂时发不了猫薄荷喵")
                return
            for qq in players:
                try:
                    self._stock.catnip_transfer_in(int(qq), amount)
                    count += 1
                except Exception as e:
                    print(f"[cat_mail] catnip grant failed for {qq}: {e}")
        else:
            for qq, player in players.items():
                self._change_currency(qq, player, field, amount,
                                      f"全服邮件·{note}" if note else "全服邮件")
                count += 1
            self._save_players(players)

        lines = [f"【全服邮件】已向 {count} 位玩家发放 {icon} {amount} {kind_text}"]
        if note:
            lines.append(f"附言：{note}")
        self._sender.reply(ctx, "\n".join(lines))

    def _reply_country_list(self, ctx: CommandContext) -> None:
        """文本回复：当前卡池里有喵喵的国家"""
        counts = {}
        for cat in self._pool:
            code = cat.get("country")
            if code:
                counts[code] = counts.get(code, 0) + 1

        lines = ["【喵喵图鉴】当前已解锁的国家："]
        for code in sorted(counts):
            name = self._countries.get(code, "未知国家")
            lines.append(f"{code} {name}（{counts[code]}只）")
        lines += [
            "",
            "发送「喵喵图鉴 国家编号」查看该国喵喵",
            "发送「喵喵图鉴 喵喵id」查看详细档案",
        ]
        self._sender.reply(ctx, "\n".join(lines))

    # ---------- 图鉴拼图 ----------

    def _render_country_book(self, code: str, qq: int) -> str:
        """生成某国家全部喵喵（按稀有度分组）的图鉴拼图，未拥有显示问号"""
        all_cats = [c for c in self._pool if c.get("country") == code]
        player = self._peek_player(qq)
        owned_ids = {c["id"] for c in (player or {}).get("collection", [])}
        owned_stars = {c["id"]: c.get("star", 1)
                       for c in (player or {}).get("collection", [])}

        # 按稀有度分组（只保留有猫的组，顺序 legend→epic→rare→normal，传说在前）
        groups = []
        for r in reversed(CAT_RARITY_ORDER):
            rc = sorted((c for c in all_cats if c["rarity"] == r),
                        key=lambda c: c["id"])
            if rc:
                groups.append((r, rc))

        margin = 48
        header_h = 380
        group_h = 56
        gap = 16
        cell_w = 380
        portrait = 300
        caption_h = 110
        cell_h = portrait + caption_h
        cols = min(4, max((len(rc) for _, rc in groups), default=1))

        # 计算总高度
        body_h = 0
        for _, rc in groups:
            rows = (len(rc) + cols - 1) // cols
            body_h += group_h + rows * cell_h
        body_h += gap * (len(groups) - 1) if len(groups) > 1 else 0

        width = margin * 2 + cols * cell_w
        height = header_h + body_h + margin

        book = Image.new("RGBA", (width, height), (253, 249, 242, 255))
        draw = ImageDraw.Draw(book)
        draw.rectangle((6, 6, width - 7, height - 7), outline=(190, 165, 130), width=4)

        name = self._countries.get(code, "未知国家")
        self._center_text(
            draw, (0, 22, width, 92), name, self._font(60), CAT_TEXT_RGB
        )
        # 国家名称下方绘制国家图标（旗帜）
        origin_img = self._find_img(CatConfig.CAT_IMG_ORIGINS_DIR, name)
        if origin_img:
            flag_w, flag_h = 450, 234
            cx = width // 2
            self._paste_fit(book, origin_img,
                            (cx - flag_w // 2, 96,
                             cx + flag_w // 2, 96 + flag_h))
        got = sum(1 for c in all_cats if c["id"] in owned_ids)
        self._center_text(
            draw, (0, 338, width, 376),
            f"{code} · 收集进度 {got}/{len(all_cats)}",
            self._font(32), (130, 110, 85)
        )

        q_img = self._find_img(CatConfig.CAT_IMG_CATS_DIR, "?")

        y = header_h
        for rarity, rc in groups:
            # 稀有度分组小标题
            self._center_text(
                draw, (margin, y, width - margin, y + group_h),
                f"—— {CatConfig.CAT_RARITY_NAMES[rarity]} ——",
                self._font(36), CAT_RARITY_RGB[rarity]
            )
            y += group_h

            for i, cat in enumerate(rc):
                r, col = divmod(i, cols)
                x0 = margin + col * cell_w
                y0 = y + r * cell_h
                img_box = (x0 + (cell_w - portrait) // 2, y0 + 10,
                           x0 + (cell_w + portrait) // 2, y0 + 10 + portrait)
                is_owned = cat["id"] in owned_ids

                if is_owned:
                    pic = self._cat_portrait_path(cat)
                    if pic:
                        self._paste_fit(book, pic, img_box)
                    else:
                        self._draw_question_block(draw, img_box, cat["name"], missing_asset=True)
                elif q_img:
                    self._paste_fit(book, q_img, img_box)
                else:
                    self._draw_question_block(draw, img_box, "?", missing_asset=False)

                cap_y0 = img_box[3] + 6
                self._center_text(draw, (x0, cap_y0, x0 + cell_w, cap_y0 + 34),
                                  cat["id"], self._font(28), (140, 140, 140))
                if is_owned:
                    label = f"{cat['name']} ★{owned_stars[cat['id']]}"
                    self._center_text_fit(
                        draw, (x0, cap_y0 + 34, x0 + cell_w, cap_y0 + 80),
                        label, 38, CAT_RARITY_RGB[cat["rarity"]], min_size=22
                    )
                else:
                    self._center_text(
                        draw, (x0, cap_y0 + 34, x0 + cell_w, cap_y0 + 80),
                        "？？？", self._font(38), (170, 170, 170)
                    )

            rows = (len(rc) + cols - 1) // cols
            y += rows * cell_h + gap

        os.makedirs(CatConfig.CAT_CARD_CACHE_DIR, exist_ok=True)
        path = os.path.join(CatConfig.CAT_CARD_CACHE_DIR, f"book_{code}_{qq}.png")
        book.convert("RGB").save(path)
        return path

    @staticmethod
    def _draw_question_block(draw: ImageDraw.ImageDraw, box, label: str,
                             missing_asset: bool) -> None:
        """缺立绘/未拥有时的灰色问号占位块"""
        draw.rounded_rectangle(box, radius=24, fill=(232, 228, 220))
        if missing_asset:
            CatExpeditionPlugin._center_text(
                draw, box, label, CatExpeditionPlugin._font(34), (160, 150, 135)
            )
        else:
            CatExpeditionPlugin._center_text(
                draw, box, "?", CatExpeditionPlugin._font(190), (170, 170, 170)
            )

    # ---------- 详情卡片（队员表格） ----------

    def _render_cat_card(self, cat: dict, star: int) -> str:
        """按队员表格模板合成单只喵喵详情卡片"""
        job_path = cat.get("job_path", [])
        # 当前职业：1-2星初心、3-4星二转、5星终转
        if star >= 5 and len(job_path) >= 3:
            cur_job = job_path[2]
        elif star >= 3 and len(job_path) >= 2:
            cur_job = job_path[1]
        elif job_path:
            cur_job = job_path[0]
        else:
            cur_job = ""
        country_name = self._countries.get(cat.get("country"), cat.get("country", ""))

        # 照片：cats/猫名.png 专属立绘 → cats/最终职业.png 兜底
        photo = None
        if job_path:
            photo = (self._find_img(CatConfig.CAT_IMG_CATS_DIR, cat["name"])
                     or self._find_img(CatConfig.CAT_IMG_CATS_DIR, job_path[-1]))
        job_img = self._find_img(CatConfig.CAT_IMG_JOBS_DIR, cur_job) if cur_job else None
        origin_img = self._find_img(CatConfig.CAT_IMG_ORIGINS_DIR, country_name)

        card = Image.open(CatConfig.CAT_CARD_TEMPLATE).convert("RGBA")
        draw = ImageDraw.Draw(card)

        for key, path, want in (
            ("photo", photo, cat["name"]),
            ("job", job_img, cur_job),
            ("origin", origin_img, country_name),
        ):
            if path:
                self._paste_fit(card, path, CAT_CELLS[key])
            else:
                self._center_text(
                    draw, CAT_CELLS[key], f"（缺图片）{want}",
                    self._font(CAT_FONT_SIZES["missing"]), (180, 90, 90)
                )

        self._center_text_fit(
            draw, CAT_CELLS["name"], cat["name"],
            CAT_FONT_SIZES["name"], CAT_TEXT_RGB
        )
        self._center_text(draw, CAT_CELLS["star"], "★" * star,
                          self._font(CAT_FONT_SIZES["star"]), CAT_STAR_RGB)
        self._center_text(
            draw, CAT_CELLS["rarity"], CatConfig.CAT_RARITY_NAMES[cat["rarity"]],
            self._font(CAT_FONT_SIZES["rarity"]), CAT_RARITY_RGB[cat["rarity"]]
        )
        self._center_text_fit(
            draw, CAT_CELLS["job_name"], cur_job,
            CAT_FONT_SIZES["job_name"], CAT_TEXT_RGB
        )
        self._center_text_fit(
            draw, CAT_CELLS["origin_name"], country_name,
            CAT_FONT_SIZES["origin_name"], CAT_TEXT_RGB
        )
        self._center_text(
            draw, CAT_CELLS["trait"], cat.get("trait_desc") or "—",
            self._font(CAT_FONT_SIZES["trait"]), CAT_TEXT_RGB
        )
        self._draw_intro(
            draw, CAT_CELLS["intro"], cat.get("intro", ""),
            self._font(CAT_FONT_SIZES["intro"]), CAT_TEXT_RGB
        )

        os.makedirs(CatConfig.CAT_CARD_CACHE_DIR, exist_ok=True)
        path = os.path.join(CatConfig.CAT_CARD_CACHE_DIR, f"card_{cat['id']}_{star}星.png")
        card.convert("RGB").save(path)
        return path

    def _peek_player(self, qq: int) -> Optional[dict]:
        """只读获取玩家存档，不存在返回 None（不触发新玩家建档）"""
        return self._load_players().get(str(qq))

    def _cat_portrait_path(self, cat: dict) -> Optional[str]:
        """专属立绘 cats/猫名.png，缺则用 cats/最终职业.png"""
        path = self._find_img(CatConfig.CAT_IMG_CATS_DIR, cat["name"])
        if path is None and cat.get("job_path"):
            path = self._find_img(CatConfig.CAT_IMG_CATS_DIR, cat["job_path"][-1])
        return path

    @staticmethod
    def _img_key(name: str) -> str:
        """图片名归一化：去掉空格与不可见字符（部分素材文件名带零宽字符）"""
        return "".join(ch for ch in name
                       if ch not in " \t\u200b\u200c\u200d\u200e\u200f\ufeff")

    @staticmethod
    def _find_img(folder: str, name: str) -> Optional[str]:
        """精确匹配文件名，容忍多余空格与不可见字符；找不到返回 None"""
        if not name or not os.path.isdir(folder):
            return None
        exact = os.path.join(folder, f"{name}.png")
        if os.path.exists(exact):
            return exact
        compact = CatExpeditionPlugin._img_key(name)
        for fn in os.listdir(folder):
            if fn.lower().endswith(".png") and \
                    CatExpeditionPlugin._img_key(os.path.splitext(fn)[0]) == compact:
                return os.path.join(folder, fn)
        return None

    @staticmethod
    def _font(size: int) -> ImageFont.FreeTypeFont:
        for fp in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf",
                   r"C:\Windows\Fonts\simsun.ttc"):
            if os.path.exists(fp):
                return ImageFont.truetype(fp, size)
        return ImageFont.load_default()

    @staticmethod
    def _paste_fit(canvas: Image.Image, path: str, box) -> None:
        """图片等比缩放放进格子并居中"""
        x0, y0, x1, y1 = box
        im = Image.open(path).convert("RGBA")
        im.thumbnail((x1 - x0, y1 - y0), Image.LANCZOS)
        pos = (x0 + (x1 - x0 - im.width) // 2,
               y0 + (y1 - y0 - im.height) // 2)
        canvas.alpha_composite(im, pos)

    @staticmethod
    def _center_text(draw: ImageDraw.ImageDraw, box, text: str,
                     fnt, fill) -> None:
        x0, y0, x1, y1 = box
        l, t, r, b = draw.textbbox((0, 0), text, font=fnt)
        x = x0 + (x1 - x0 - (r - l)) / 2 - l
        y = y0 + (y1 - y0 - (b - t)) / 2 - t
        draw.text((x, y), text, font=fnt, fill=fill)

    def _center_text_fit(self, draw, box, text: str, max_size: int,
                         fill, min_size: int = 24) -> None:
        """居中文字；宽度超格时自动逐级缩字号"""
        x0, _, x1, _ = box
        size = max_size
        while size > min_size and \
                draw.textlength(text, font=self._font(size)) > x1 - x0:
            size -= 2
        self._center_text(draw, box, text, self._font(size), fill)

    @staticmethod
    def _wrap_cn(draw, text, fnt, max_w: int) -> List[str]:
        lines, cur = [], ""
        for ch in text:
            if draw.textlength(cur + ch, font=fnt) <= max_w:
                cur += ch
            else:
                lines.append(cur)
                cur = ch
        if cur:
            lines.append(cur)
        return lines

    def _draw_intro(self, draw, box, text: str, fnt, fill) -> None:
        """简介按宽度自动换行，整块垂直居中"""
        x0, y0, x1, y1 = box
        lines = self._wrap_cn(draw, text, fnt, x1 - x0)
        line_h = fnt.size + 10
        y = y0 + (y1 - y0 - len(lines) * line_h) / 2
        for line in lines:
            l, t, r, b = draw.textbbox((0, 0), line, font=fnt)
            draw.text((x0 + (x1 - x0 - (r - l)) / 2 - l, y - t),
                      line, font=fnt, fill=fill)
            y += line_h

    # ==================== 战力计算（战斗系统预留） ====================

    def _team_base_power(self, player: dict) -> int:
        """远征队基础战力：目前只由猫猫决定（各猫 基础战力×星级倍率 之和），
        以后会叠加遗物加成。"""
        total = 0
        for owned in player.get("collection", []):
            pool_cat = self._find_pool_cat(owned.get("id", ""))
            rarity = (pool_cat or {}).get("rarity", "normal")
            base = CatConfig.CAT_BASE_POWER_BY_RARITY.get(rarity, 0)
            total += base * CatConfig.CAT_STAR_POWER_MULT.get(owned.get("star", 1), 1)
        return total

    def _max_team_base_power(self) -> int:
        """全服玩家中最高的基础战力（签到暴击提升判定用）"""
        players = self._load_players()
        return max((self._team_base_power(p) for p in players.values()), default=0)

    def _cat_power(self, owned_cat: dict, pool_cat: Optional[dict],
                   battle_type: Optional[str] = None,
                   weather: Optional[str] = None,
                   terrain: Optional[str] = None) -> int:
        """出阵猫战力：基础战力×星级倍率，再叠加适性特性加成。
        仅对出征队员调用，非出阵猫不享受特性加成。"""
        star = owned_cat.get("star", 1)
        rarity = (pool_cat or {}).get("rarity", "normal")
        base = CatConfig.CAT_BASE_POWER_BY_RARITY[rarity]
        power = base * CatConfig.CAT_STAR_POWER_MULT.get(star, 1)
        bonus = self._trait_bonus_ratio(pool_cat, rarity, star,
                                        battle_type, weather, terrain)
        return int(power * (1 + bonus))

    @staticmethod
    def _trait_bonus_ratio(pool_cat: Optional[dict], rarity: str, star: int,
                           battle_type: Optional[str],
                           weather: Optional[str],
                           terrain: Optional[str]) -> float:
        """适性特性加成比例：战斗类型/天气/地形每匹配一项，
        按稀有度加 2%/3%/4%/5%/8%（隐秘），3星×2、5星×3。
        猫的适性（trait_affinity）以后在 cat_pool.json 分配，留空时无加成。"""
        affinity = (pool_cat or {}).get("trait_affinity") or {}
        conditions = (
            ("battle", battle_type),
            ("weather", weather),
            ("terrain", terrain),
        )
        matched = sum(
            1 for key, value in conditions
            if value is not None and affinity.get(key) == value
        )
        if matched == 0:
            return 0.0
        per_match = CatConfig.CAT_TRAIT_BONUS_BY_RARITY.get(rarity, 0.02)
        multiplier = CatConfig.CAT_TRAIT_MULT_BY_STAR.get(star, 1)
        return matched * per_match * multiplier

    # ==================== 辅助方法 ====================

    def _roll_rarity(self) -> str:
        """按概率 roll 稀有度"""
        rates = CatConfig.CAT_RARITY_RATES
        r = random.random()
        cum = 0.0
        for rarity, rate in rates.items():
            cum += rate
            if r <= cum:
                return rarity
        return "normal"  # 兜底

    def _group_by_rarity(self) -> dict:
        """把卡池按稀有度分组"""
        groups = {}
        for cat in self._pool:
            r = cat["rarity"]
            if r not in groups:
                groups[r] = []
            groups[r].append(cat)
        return groups

    def _find_pool_cat(self, cat_id: str) -> Optional[dict]:
        """在卡池里按 ID 找喵喵"""
        for cat in self._pool:
            if cat["id"] == cat_id:
                return cat
        return None

    def _resolve_pool(self, name: str) -> Optional[str]:
        """按卡池显示名或 key 解析卡池 key，找不到返回 None"""
        if not name:
            return None
        for key, pool in self._pools.items():
            if key == name or pool.get("name") == name:
                return key
        return None

    @staticmethod
    def _find_collection_cat(player: dict, cat_id: str) -> Optional[dict]:
        """在玩家收藏里按 ID 找喵喵"""
        for cat in player.get("collection", []):
            if cat["id"] == cat_id:
                return cat
        return None

    # ==================== 娱乐指令（不在帮助列表中展示） ====================

    def cmd_quit_game(self, ctx: CommandContext) -> None:
        """「退游喵」：假装删档，实际不做任何修改"""
        self._sender.reply(
            ctx,
            "⚠️ 已注销你的喵喵远征队档案喵。\n"
            "所有猫猫、鱼干、猫眼石与远征记录都已删除。\n"
            "\n……骗你的喵！档案好好地在这儿，一只猫都没少。"
        )

    def cmd_decompose(self, ctx: CommandContext) -> None:
        """「分解喵」：按星级估价可返还的鱼干，但不会真的分解"""
        player = self._get_player(ctx.user_id)
        collection = player.get("collection", [])
        if not collection:
            self._sender.reply(ctx, "你还没有猫猫可以分解喵～先去「抽喵喵」吧")
            return

        arg = ctx.get_args().strip()
        if arg:
            owned = None
            key = arg.lower()
            for cat in collection:
                pool_cat = self._find_pool_cat(cat.get("id", "")) or {}
                if pool_cat.get("name") == arg or str(cat.get("id", "")).lower() == key:
                    owned = cat
                    break
            if owned is None:
                self._sender.reply(ctx, f"你的图鉴里没有「{arg}」这只猫喵")
                return
            pool_cat = self._find_pool_cat(owned.get("id", "")) or {}
            star = max(1, min(CatConfig.CAT_MAX_STAR, int(owned.get("star", 1))))
            self._sender.reply(
                ctx,
                f"【分解喵 · 估价】\n"
                f"{pool_cat.get('name', arg)} ★{star} → {star} 鱼干\n"
                f"（只是估价，猫猫不会被真的分解喵～）"
            )
            return

        by_star = [0] * (CatConfig.CAT_MAX_STAR + 1)
        total = 0
        for cat in collection:
            star = max(1, min(CatConfig.CAT_MAX_STAR, int(cat.get("star", 1))))
            by_star[star] += 1
            total += star

        lines = ["【分解喵 · 估价】", f"当前共有 {len(collection)} 只猫猫"]
        for star in range(1, CatConfig.CAT_MAX_STAR + 1):
            if by_star[star]:
                lines.append(f"★{star} × {by_star[star]} 只 → {star * by_star[star]} 鱼干")
        lines.append(f"全部估价：{total} 鱼干")
        lines.append("（只是估价，猫猫不会被真的分解喵～）")
        self._sender.reply(ctx, "\n".join(lines))

    def cmd_recharge(self, ctx: CommandContext) -> None:
        """「喵充值」：只提示查阅细则，细则按页调阅"""
        arg = ctx.get_args().strip().lower()
        if arg in ("第一页", "第1页", "1", "一"):
            self._sender.reply(ctx, RECHARGE_RATES_TEXT)
            return
        if arg in ("第二页", "第2页", "2", "二"):
            self._sender.reply(ctx, RECHARGE_MORE_TEXT)
            return
        if arg in ("第三页", "第3页", "3", "三"):
            self._sender.reply(ctx, RECHARGE_MORE2_TEXT)
            return
        if arg in ("第四页", "第4页", "4", "四"):
            self._sender.reply(ctx, RECHARGE_LITERATURE_TEXT)
            return
        self._sender.reply(
            ctx,
            "喵充值 · 客户须知\n"
            "本业务细则共四页，请按页查阅：\n"
            "　第一页：常见通货\n"
            "　第二页：各地通货\n"
            "　第三页：各地通货（续）\n"
            "　第四页：远方通货\n"
            "发送「喵充值 第X页」即可调阅对应细则。\n"
            "具体汇率、柜员及办理方式均以细则为准，本处不再列明。"
        )
