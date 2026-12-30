import random
import os
import re
import json
import time
from collections import defaultdict
from datetime import datetime
from typing import Optional

from core.message_sender import MessageSender, Target
from core.command_router import CommandRouter, CommandContext
from core.player_names import player_name
from core.database import Database, JSONRepository

# 答案之书题库（来自旧 answer.py）
ANSWER_BOOK = [
    "别难过，你是最棒的", "时间会证明一切", "需要一个相当大的努力",
    "专注你眼下的生活", "遵循别人的引导", "遵循专家的建议",
    "从现在开始,一年也没有关系", "按照你的意愿", "开始改变你的日常习惯",
    "遇上方知有", "采用一个冒险的态度", "允许你先休息一下",
    "好运将会降临", "避免第一个解决方案", "寻求援助会让你成功",
    "需要耐心", "实际一点吧", "合作将会是关键",
    "考虑一下这个机会", "早点去做", "无需多问，尽力去做",
    "别让压力打乱你的节奏", "也许会有好转", "是时候做新的打算了",
    "不用怀疑了", "不要陷入你的感情", "不要犹豫",
    "别浪费时间了", "先完成其他事倩", "坚持终有回报",
    "做好调查研究，然后做好它!", "这不可能失败", "也许是一段奇妙的旅程",
    "这是你不会忘记的", "这肯定会让事情变得有趣", "这是不确定的",
    "木已成舟", "这可能很难，但你会发现它的价", "这将影响别人对你的看法",
    "这将是一种享受", "这会带来好运", "前路仍不可预测",
    "这是不明智的", "它会让你付出代价", "现在就是绝佳的时机",
    "不值得反抗", "是你走的时候", "保持开放的心态",
    "不要让别人知道", "笑一下", "请摆脱当前束缚",
    "有充分的理由保持乐观", "让它过去吧", "会有障碍要克服",
    "为什么不列出原因", "这是制定新计划的好时机", "也许",
    "想做出最佳决策，需要保持冷静", "一直走下去", "相信自己的直觉",
    "你不会一个人", "别忘记你的初心", "只做一次",
    "尝试一种不太可能的解决方案", "注重细节", "不宜在这个时候",
    "为突发事件做好准备", "无论如何你可以提升", "重新考虑你的方法",
    "你能以任何方式改变现状", "等一等", "得真正地努力一下",
    "等待一个更好的机会", "重新考虑优先级", "尊重规则",
    "一个正在到来的晴天", "寻找更多选择", "注意你的节奏",
    "很快就会解决它", "不管你做什么，结果将会影响你", "整个宇宙都会过来帮你",
    "可以", "结果可能会令人震惊", "不",
    "需冒险一试", "是的，但不要勉强", "花更多的时间来决定",
    "你会发现自己无法妥协", "那将是浪费钱", "你知道现在比以前好",
    "这会超出你的控制", "你可能会放弃其他东西", "解决办法可能不太明显",
    "你现在必须行动", "机会不会很快再来", "你会发现一切你所需要知道的",
    "情况将很快发生改变", "岁月静好，长乐未央", "结果会是好的",
    "你需要适应", "你不会失望的", "你会庆幸你做了",
    "学会妥协", "您需要了解更多信息", "你需要考虑其他办法",
    "你需要主动出击", "你会后悔的", "期涂一点更好",
    "感恩，运气会越来越好", "学会自我欣赏，你很棒", "复杂的事情简单做",
    "小题大做", "学会保护自己", "给自己一个肯定",
    "你的行动会使一切变得更好", "把握现在", "不必为你无法控制的事情而担心",
    "会取得更好的结果", "不要忘记微笑", "看看会发生什么",
    "一切从头开始", "下这一注稳赢", "你失去的某天会归还与你",
    "且行且思", "你的状态很不对", "你或许需要突破",
    "你唯一能做的只有把握现在", "学会珍惜", "调整心情，重新出发",
    "请坚持不懈的努力", "不合适", "换一个方向",
    "放轻松，这很简单", "也许会迟到", "你的行动会改变现状",
    "奇迹会降临", "放手", "做最重要的决定",
    "亏本买卖", "今朝有酒，今朝醉", "及时行乐",
    "以甜治甜，以丧治丧", "你不是真心的在意", "你不用最棒",
    "你会因为你做了而感到快乐", "你很棒，自信起来吧", "你心里已有答案",
    "停止emo", "我们需要去打开窗", "糖吃多了会傻，苦一点没关系",
    "自己选择的路，跪着也要走完", "你说了算", "有一个重要的东西用来过渡",
    "准备迎接意料之外的结果", "难分好坏", "高兴起来吧，你这么厉害",
    "随波逐流未必是好事", "随波逐流未必是坏事", "需要一腔孤勇",
    "出门会遇到贵人", "别指望所有人理解你", "别灰心，人生总是起起落落的",
    "别要求太多", "别辜负了自己就好", "问问自己，为什么要这么干",
    "千万不能失败", "见好就收", "试着去爱",
    "答案就在你身边", "珍惜身边人", "另择吉日",
    "学会自我自愈", "学会表达自己", "尽人事，听天命",
    "由于是必经的过程", "带着你顽皮的好奇心去探索它", "令人期待的事情马上就要发生",
    "很多事会随着时间好起来的", "每天做一点，将会大不相同", "主动一点，人生会大不相同",
    "以后再说", "会很棒的", "会很顺利",
    "会感到庆幸", "会是完美的", "会有一个风光明媚的未来",
    "会是甜的", "你肯定会获得支持", "你开心就好",
    "时间会告诉你一切", "相信你最初的想法", "眼光长远一点",
    "研究它，然后享受它", "跟随其他人的领导", "值不值得争取",
    "这是必然的，不要抗拒", "不要刻意隐藏", "停止伤悲",
    "不要刻意压抑", "背不动就放下", "不要怕",
    "回家吧，家是永远的避风港", "不要去忘记", "自信起来吧",
    "接受那些消失的", "到此为止", "时间有限",
    "慢下来", "挥手道别", "事情会朝目标发展",
    "未来可期", "平平安安", "挥别错的",
    "有一些重要的事必须去做", "用平淡的心态去追求", "一切皆有可能",
    "控制自己的情绪", "一切顺其自然", "一场铺满鲜花的道路",
    "暂且不要判断", "不要一成不变", "你祈求的一切顺利",
    "享受全心全意的付出", "站在了最重要的地方", "你会得到大多数的支持",
    "十分好的预感", "学会改变什么", "最划算的交易",
    "学会成长", "最好的事情正要发生", "没有什么是对的",
    "必须努力奔跑起来", "会有人陪着你", "站起来去战斗",
    "不要看轻别人", "多读一本书", "出发",
    "差不多得了", "不要给人添麻烦", "有人浪费了你的时间",
    "最后什么都没改变", "对，去吧", "找回自己",
    "你会得到重生", "慢些，我们就会更快", "需要直面残酷",
    "你大概会受点伤", "回头看看", "当然",
    "别傻了", "烦恼快要消失了", "结束倒计时",
    "并不会让你高兴", "没什么放不下", "等待",
    "伤口很快会愈合", "如你所息", "悄悄躲开",
    "完美的", "不要做出任何决定", "浪费光阴",
    "停止向前", "再也不要见", "不会让你痛苦的",
    "试着慷慨一点", "这是不能犹豫的事", "试着安静一会",
    "戒掉过分的急躁", "不要隐藏起来", "你好像舍不得",
    "有点儿心疼", "车到山前必有路", "你有必要傻一点",
    "你会忘记它", "只是一场梦", "你要勇敢的离开",
    "先主后次", "尽你最大的努力", "去忘记",
    "大家好像都不认同", "认真起来", "值得去做的事",
    "转个身忘记吧", "这绝对是个好主意", "马上停下来",
    "你很幸运", "机会就在眼前", "不如忘掉这个问题",
    "专注一点", "殊途同归", "背道而驰",
    "吃点东西，冷静一下", "这大概会让你哭泣", "高兴起来吧，你这么厉害",
    "既往不恋", "捍卫它", "不必耿耿于怀",
    "放在心里吧，这样比较好点", "不用伪装到面目全非", "别压抑自己的天性",
    "一个人安安静静呆一会儿", "不要去想走多远", "大哭一场会好受一点",
    "总会慢慢淡去的", "明天就会有新鲜事发生", "这种事情要靠缘分",
    "这是起跑线", "没事，有我在", "可能会很累",
    "会让周围的人感到温暖", "大概要多想一会", "值得肯定",
    "注意一下周围", "看见的都不是真的", "那将是一件乐事",
    "看向未来", "不要把所有表情都写在脸上", "未来会变得特别繁忙",
    "别人会对你苦笑", "好像会很累", "你需要的只是勇气",
    "不甘心的话，就努力争取吧", "无条件的付出", "试着更快一些",
    "不能永远一成不变", "会有一些困难", "等待下一个故事的发生",
    "试着面对自己的真实想法", "愿意并且相信", "将要奔赴一场未知的旅程",
    "隐忍", "不必要的退让", "这大概会让你有点寂寞",
    "不要轻易去相信", "这简直太有趣了", "胜券在握",
    "突如其来的幸福", "特别的见解", "值得喝一杯",
    "并不确定真伪", "不要迫于压力草率行事", "保持你的好奇心，去挖掘真相",
    "谁说得准呢，先观望着", "天上要掉馅饼了", "还有另一种情况",
    "别让它影响到你", "时机不对", "照你想的那样去做",
    "量力面行", "但行好事，莫问前程", "迷途慢慢，终有一归",
    "抛弃首选方案", "走容易走的路", "最佳方案不一定可行",
    "借助他人的经验", "再多考虑", "说出来吧",
    "机会稍纵即逝", "你就是答案", "培养一项新爱好",
    "观察形势", "休息，休息一会", "这是你最后的机会",
    "并不明智", "保持头脑清醒", "保存你的实力",
    "不确定的因素有点多", "结果不错", "等待更好的",
    "制定计划", "很麻烦", "克服困难",
    "想法太多，选择太少", "一年后就不那么重要了", "去行动",
    "发挥你的想象力", "寻找一个指路人", "能让你快乐的那个决定",
    "若眼未来", "不要等了", "不要被情绪左右",
    "不要做得太过分", "改变自己", "这是一个机会",
    "问自己什么事最重要的", "不要忧虑", "你必须弥补这个缺点",
    "忽略了一件显而易见的事", "别太赶了", "还有别的选择",
    "不好忽视自己的力量", "尽在掌握之中", "无论怎样天塌不下来",
    "这件事会给你带来极大的乐趣", "无需纠结", "老天也许在给你准备惊喜",
    "是好的", "这是最佳选择之一", "没有更好的选择",
    "铸造自己的辉煌", "不一定", "是个很好的想法",
    "无尽的可能性", "请谨慎考虑后果", "这是一个明智的投资",
    "可以从过去的经验中学习", "请利用自己的优势", "证明自己的潜力和价值",
    "这是一个有潜力的想法", "可以期待的未来", "转移你的注意力",
    "下一页才是你的人生答案(哦书里这个答案在最后一页)", "试试吧", "等待，并心怀希望",
    "answer", "为什么不问问神奇海螺呢", "我觉得你应该先开一把雀魂",
    "不懂，关注优衣先辈谢谢喵", "事已至此先睡觉吧", "嘎拉吗！",
    "为什么不问问神奇的HasFin呢", "关注斗鱼优衣先辈谢谢喵"
]


GUESS_OVERVIEW = (
    "🎲 猜谜游戏一览（都是猜属性类小游戏：发送指令开局，然后直接发名字猜）\n"
    "\n"
    "1️⃣ 猜怪猎（别名：猜怪物 / 怪物猜猜 / 猜龙）\n"
    "是什么：猜《怪物猎人》的一只怪物，每次猜测返回一张属性反馈图\n"
    "列：种类 / 自身属性 / 主弱点 / 状态异常 / 首次登场 / 标签\n"
    "操作：\n"
    "  猜怪猎 —— 开局（默认简单：只出龙种 165 只）\n"
    "  猜怪猎 简单 / 猜怪猎 普通 / 猜怪猎 困难 —— 简单只出龙（165 只）；普通加其他大型（204 只，不含小怪）；困难所有怪物 279 只（其他大型 39 + 小怪 75，小怪含草食种/鸟龙种/牙兽种/甲虫种/翼龙种等）\n"
    "  直接发怪物名 / 猜怪猎 火龙 —— 猜测\n"
    "  猜怪猎 提示 / 猜怪猎 教学 / 猜怪猎 结束 / 猜怪猎 换一题 [难度]\n"
    "  猜怪猎 开始 困难 —— 指定难度重开（换一题不写难度则沿用当前难度）\n"
    "  支持中文/英文/日文名与常见别名；每局最多 15 次\n"
    "\n"
    "2️⃣ 猜游戏（别名：猜作品 / 猜游戏名 / 游戏猜猜）\n"
    "是什么：猜一款电子游戏，每次猜测返回一张属性反馈图\n"
    "列：平台 / 类型 / 题材 / 年份 / 销量 / Steam好评率 / MC评分 / 开发商 / 发行商\n"
    "操作：\n"
    "  猜游戏 —— 开局（默认困难：当前出题池 2833 款）\n"
    "  猜游戏 简单 —— 只出 TGA / VGA / 金摇杆奖提名游戏（1112 款）\n"
    "  猜游戏 普通 —— 简单 + 销量>300万 或 Steam评测≥10000（1558 款）\n"
    "  猜游戏 困难 —— 当前出题池（2833 款，默认）\n"
    "  猜游戏 超难 —— 全部游戏（6120 款）\n"
    "  猜游戏 2012-2026 —— 年份限定（也支持 2012- / -2012 / 2015）\n"
    "  猜游戏 简单 2012-2026 / 猜游戏 2015 普通 —— 难度+年份组合\n"
    "  直接发游戏名 / 猜游戏 巫师3 —— 猜测\n"
    "  猜游戏 提示 / 猜游戏 教学 / 猜游戏 结束 / 猜游戏 换一题 [难度/年份]\n"
    "  猜游戏 开始 普通 2012-2026 —— 指定难度/年份重开\n"
    "  支持中文/英文/简称/别名，错别字与英文缩写（如 mhw）也能模糊匹配\n"
    "\n"
    "3️⃣ 猜尖塔（别名：猜尖塔卡牌 / 猜杀戮尖塔 / 尖塔猜卡）\n"
    "是什么：猜《杀戮尖塔》的一张卡牌，每次猜测返回一张属性反馈图\n"
    "列：版本 / 角色 / 稀有度 / 类型 / 费用 / 目标 / 伤害 / 格挡 / 特性\n"
    "操作：\n"
    "  猜尖塔 —— 开局（两代全出 910 张）\n"
    "  猜尖塔 一代 —— 只出 1 代卡（含两代都有，359 张）\n"
    "  猜尖塔 二代 —— 只出 2 代卡（含两代都有，642 张）\n"
    "  直接发卡牌名 / 猜尖塔 痛击 —— 猜测\n"
    "  猜尖塔 提示 / 猜尖塔 教学 / 猜尖塔 结束 / 猜尖塔 换一题 [一代/二代]\n"
    "  猜尖塔 开始 一代 —— 指定世代重开\n"
    "  同名卡要带角色/世代，如 铁甲战士打击、亮剑二代；错别字也能模糊匹配\n"
    "\n"
    "通用规则：\n"
    "  · 群里全群共用一局，私聊每人独立一局；每局最多猜 15 次\n"
    "  · 任意进行中的猜谜对局都可以发「结束猜测」放弃并公布答案\n"
    "  · 反馈图：绿=完全一致 黄=有交集/接近 红=不对 灰=无数据\n"
    "    色盲友好：格子右上角 ○=绿 △=黄 ×=红\n"
    "  · 单个游戏完整说明：帮助 猜怪猎 / 帮助 猜游戏 / 帮助 猜尖塔\n"
    "  · 也可以发「猜xx提示 猜游戏」只看某一个游戏"
)


class SimpleFunctionsPlugin:
    def __init__(self, sender: MessageSender, db: Database, json_repo: JSONRepository,
                 assets_config: dict):
        self._sender = sender
        self._db = db
        self._json_repo = json_repo
        self._assets = assets_config
        self._router: Optional[CommandRouter] = None

    def register(self, router: CommandRouter) -> None:
        self._router = router
        router.register(
            ["帮助", "help", ".help", "/help"],
            self.cmd_help,
            description="查看帮助信息"
        )
        router.register(
            ["猜xx提示", "猜谜提示", "猜谜", "猜谜帮助", "猜谜说明"],
            self.cmd_guess_overview,
            description="所有猜谜游戏简介与操作提示（猜怪猎/猜游戏/猜尖塔）"
        )
        router.register(
            ["随机UE", "randomue", ".randomue", "/randomue"],
            self.cmd_random_ue,
            description="随机发送一张UE表情包"
        )
        router.register(
            ["随机hasfin", "randomhasfin", ".randomhasfin", "/randomhasfin"],
            self.cmd_random_hasfin,
            description="随机发送一张hasfin表情包"
        )
        router.register(
            ["随机半吨", "random#", ".random#", "/random#"],
            self.cmd_random_ht,
            description="随机发送一张半吨表情包"
        )
        router.register(
            ["骰子", "dice", ".dice", "/dice"],
            self.cmd_dice,
            description="掷骰子 (如: 1d100)"
        )
        router.register(
            ["抽签", "lots", ".lots", "/lots"],
            self.cmd_draw_lots,
            description="抽签,用逗号分隔选项"
        )
        router.register(
            ["抽群友", "lotsgm", ".lotsgm", "/lotsgm"],
            self.cmd_draw_lots_gm,
            description="随机抽取群友"
        )
        router.register(
            ["名人名言", "wks", ".wks#", "/wks#"],
            self.cmd_random_tale,
            description="随机名人名言"
        )
        router.register(
            ["答案之书", "answer", ".answer", "/answer"],
            self.cmd_answer_book,
            description="随机翻一个答案之书"
        )
        router.register(
            ["今日运势", "fortune", ".fortune", "/fortune"],
            self.cmd_fortune,
            description="今日运势"
        )
        router.register(
            ["今日麻将运势", "mjfortune", ".mjfortune", "/mjfortune"],
            self.cmd_mj_fortune,
            description="今日麻将运势"
        )
        router.register(
            ["记事", "note", ".note", "/note"],
            self.cmd_record_reminder,
            description="记事提醒"
        )
        # --- 暂不可用 ---
        router.register(
            ["早安", "morning", ".morning", "/morning"],
            self.cmd_deprecated,
            description="[暂不可用] 早安打卡"
        )
        # --- 未迁移：图片相关 ---
        router.register(
            ["meme", "随机梗图", ".meme", "/meme"],
            self.cmd_deprecated,
            description="[暂不可用] 随机梗图"
        )
        router.register(
            ["gethat", "圣诞帽", ".gethat", "/gethat"],
            self.cmd_deprecated,
            description="[暂不可用] 给头像P圣诞帽"
        )
        # --- 未迁移：联赛计分（改由 leaguetwo 插件提供：立直联赛 / rmnl） ---
        # --- 未迁移：赛事计分(ueml) ---
        router.register(
            ["ueml", "赛事计分", ".ueml", "/ueml"],
            self.cmd_deprecated,
            description="[暂不可用] 联赛赛事计分"
        )
        router.register(
            ["今日运势-", "fortune-", ".fortune-", "/fortune-"],
            self.cmd_fortune_minus,
            description="今日运势（另一个骰子）"
        )
        # --- 未迁移：运势 ---
        router.register(
            ["今日运势+", "fortune+", ".fortune+", "/fortune+"],
            self.cmd_deprecated,
            description="[暂不可用] 新版运势(未区分)"
        )
        # --- 未迁移：祝福/占卜 ---
        router.register(
            ["秘密祝福", "secretbless", ".secretbless", "/secretbless"],
            self.cmd_deprecated,
            description="[暂不可用] 匿名秘密祝福"
        )
        router.register(
            ["赛博占卜", "赛博塔罗", "cybertarot", ".cybertarot", "ct"],
            self.cmd_deprecated,
            description="[暂不可用] 赛博塔罗牌占卜"
        )
        # --- 未迁移：麻将小游戏 ---
        router.register(
            ["清一色", "fullflush", ".fullflush", "/fullflush"],
            self.cmd_deprecated,
            description="[暂不可用] 清一色小游戏"
        )
        router.register(
            ["麻酱宝藏", "mahjonggold", "mg", ".mg"],
            self.cmd_deprecated,
            description="[暂不可用] 麻将宝藏"
        )
        router.register(
            ["17步麻将", "十七步麻将", "m17", ".m17"],
            self.cmd_deprecated,
            description="[暂不可用] 17步麻将"
        )
        router.register(
            ["麻将比大小", "mahjongwar", "mgw", ".mgw"],
            self.cmd_deprecated,
            description="[暂不可用] 麻将比大小"
        )
        router.register(
            ["麻将帝国", "mahjongempire", "mje", ".mje"],
            self.cmd_deprecated,
            description="[暂不可用] 麻将帝国"
        )
        # --- 未迁移：其他小游戏 ---
        router.register(
            ["猜单词", "hardle", ".hardle", "/hardle"],
            self.cmd_deprecated,
            description="[暂不可用] Wordle猜单词"
        )
        router.register(
            ["飞行棋", "flightchess", "fc", ".fc"],
            self.cmd_deprecated,
            description="[暂不可用] 飞行棋游戏"
        )

    def cmd_deprecated(self, ctx: CommandContext) -> None:
        target = Target.from_data(ctx.raw_data)
        self._sender.send_text(target, "这个功能暂时不可用喵~ 使用 help 查看当前可用功能")

    def cmd_help(self, ctx: CommandContext) -> None:
        args = ctx.get_args().lower()
        msg = self._generate_help(args)
        target = Target.from_data(ctx.raw_data)
        for part in self._split_help(msg):
            self._sender.send_text(target, part)

    def cmd_guess_overview(self, ctx: CommandContext) -> None:
        """「猜xx提示」：列出所有猜谜游戏是什么、怎么玩；带游戏名时只看该游戏"""
        args = ctx.get_args().strip().lower()
        target = Target.from_data(ctx.raw_data)
        if args:
            key = args.split()[0]
            mapping = {
                "猜怪猎": "猜怪猎", "猜怪物": "猜怪猎", "怪物猜猜": "猜怪猎", "猜龙": "猜怪猎",
                "猜游戏": "猜游戏", "猜作品": "猜游戏", "猜游戏名": "猜游戏", "游戏猜猜": "猜游戏",
                "猜尖塔": "猜尖塔", "猜尖塔卡牌": "猜尖塔", "猜杀戮尖塔": "猜尖塔", "尖塔猜卡": "猜尖塔",
            }
            if key in mapping:
                msg = self._generate_help(mapping[key])
                for part in self._split_help(msg):
                    self._sender.send_text(target, part)
                return
        for part in self._split_help(GUESS_OVERVIEW):
            self._sender.send_text(target, part)

    @staticmethod
    def _split_help(text: str) -> list:
        """帮助太长时按行均分成两条消息"""
        if len(text) <= 260:
            return [text]
        lines = text.split("\n")
        half = len(text) / 2
        acc = 0
        cut = 1
        best = None
        for idx in range(1, len(lines)):
            acc += len(lines[idx - 1]) + 1
            diff = abs(acc - half)
            if best is None or diff < best:
                best = diff
                cut = idx
        return [
            "\n".join(lines[:cut]).strip("\n"),
            "\n".join(lines[cut:]).strip("\n"),
        ]

    def _generate_help(self, message: str) -> str:
        if not message:
            lines = ["使用 help <指令> 查看详细说明和示例", "指令格式: 中文 | .英文 | /英文 | 英文", ""]
            if self._router:
                normal = []
                cat_cmds = []
                unavailable = []
                for cmd in self._router.get_all_commands():
                    names = "/".join(cmd.names[:3])
                    desc = cmd.description
                    if desc.startswith("[隐藏]"):
                        continue
                    if "[暂不可用]" in desc:
                        unavailable.append(f"  {names} - {desc.replace('[暂不可用] ', '')}")
                    elif desc.startswith("猫猫远征队"):
                        cat_cmds.append(f"  {names} - {desc.replace('猫猫远征队·', '')}")
                    elif names not in ("帮助", "help", ".help", "/help"):
                        normal.append(f"  {names} - {desc}")
                if normal:
                    lines.append("── 可用指令 ──")
                    lines.extend(normal)
                if cat_cmds:
                    lines.append("")
                    lines.append("── 猫猫远征队 ──")
                    lines.extend(cat_cmds)
                    lines.append("  (help 猫猫远征队 单独查看)")
                if unavailable:
                    lines.append("")
                    lines.append("── 暂不可用 ──")
                    lines.extend(unavailable)
            return "\n".join(lines)

        # 分组查看：help 猫猫远征队
        if message.strip() == "猫猫远征队":
            if self._router:
                cat_lines = ["── 猫猫远征队 ──"]
                for cmd in self._router.get_all_commands():
                    desc = cmd.description
                    if desc.startswith("[隐藏]"):
                        continue
                    if desc.startswith("猫猫远征队"):
                        names = "/".join(cmd.names[:3])
                        cat_lines.append(f"  {names} - {desc.replace('猫猫远征队·', '')}")
                return "\n".join(cat_lines)
            return "指令系统未初始化"

        help_map = {
            # --- 基础功能 ---
            "帮助": "查看帮助信息\n示例: 帮助 / help 骰子",
            "help": "查看帮助信息\n示例: 帮助 / help 骰子",
            "骰子": "ndm格式，n=数量 d=面数，默认1d100\n示例: 骰子 1d100 → 掷1个100面骰子\n示例: dice 3d6 → 掷3个6面骰子\n示例: .dice d20 → 掷1个20面骰子",
            "抽签": "逗号分隔选项，随机抽一个\n示例: 抽签 火锅,烧烤,点外卖 → 三选一\n示例: lots 睡觉,吃饭 → 二选一\n特殊: 选项含'睡觉'直接命中",
            "抽群友": "群聊中随机抽取群友，数字指定人数(默认1，最多10)\n示例: 抽群友 → 抽1个\n示例: lotsgm 3 → 抽3个\n注意: 仅群聊可用",
            "随机ue": "随机发送一张UE表情包图片\n示例: 随机UE / randomue",
            "随机hasfin": "随机发送一张hasfin表情包图片\n示例: 随机hasfin / randomhasfin",
            "随机半吨": "随机发送一张半吨表情包图片\n示例: 随机半吨 / random#",
            "名人名言": "随机发送一张名人名言图片\n示例: 名人名言 → 随机一张\n示例: wks s → 统计所有名言\n示例: wks 鲁迅 → 指定人物名言",
            "今日运势": "每人每天固定运势数值(1-100)\n示例: 今日运势 / fortune\n注意: 同一天同一人结果固定",
            "今日麻将运势": "预测麻将顺位概率(四个位置百分比)\n示例: 今日麻将运势 / mjfortune\n注意: 同一天同一人结果固定",
            "记事": "设置定时提醒\n格式: 记事 <时间> <内容> [@用户QQ号]\n时间简写: 8位(YYYYMMDD 默认早8点)\n         10位(YYYYMMDDHH 默认00分)\n         12位(YYYYMMDDHHMM 精确到分)\n示例: 记事 202609041830 开组会\n示例: 记事 20260904 交作业 → 当日8点\n示例: 记事 202609050900 123456789 交学费 → 群内@某人",
            # --- AI功能 ---
            "ai": "AI对话(带上下文，按用户/群隔离)\n示例: ai 今天金价多少\n示例: .ai 推荐几本科幻小说\n注意: 时效性问题会自动联网搜索，可用 ai清空 重置对话",
            "ai清空": "清空AI对话上下文\n示例: ai清空 / .aiclear",
            "群聊总结": "暂不可用",
            "ai设置": "设置群AI自动回复概率(万分比)；只填概率就只改本群概率，不改性格\n格式: ai设置 <概率(万分比)> [性格词]\n性格词是所有人共用的统一性格\n示例: ai设置 50 / ai设置 50 你是个毒舌的群友",
            "aisetvoice": "设置AI语音音色(仅管理员)\n示例: aisetvoice 你是个磁性大叔",
            "aivoice": "AI语音合成预览\n示例: aivoice 大家好啊",
            # --- 猫猫远征队 ---
            "喵签到": "猫猫远征队·每日签到\n每天领鱼干80-120，10%双倍，1%四倍\n累计签到每满10天额外奖励(天数×10，上限2000)\n示例: 喵签到 / catsign",
            "抽喵喵": "猫猫远征队·抽卡\n100鱼干/次，概率: 普通75% 稀有20% 史诗4% 传说1%\n重复获得升星(最高5★)，3★/5★自动转职\n满星后重复返还鱼干(普通20/稀有50/史诗100/传说500)\n每次抽卡+1猫眼石\n示例: 抽喵喵 / 抽喵喵 10",
            "兑换喵": "猫猫远征队·猫眼石兑换\n按稀有度消耗猫眼石：普通10 / 稀有30 / 史诗60 / 传说100\n名字或id精确匹配\n示例: 兑换喵 aul1\n示例: 兑换喵 优衣喵",
            "远征队": "猫猫远征队·基础属性面板\n查看猫猫数、基础战力、鱼干、猫眼石、\n签到与抽喵统计\n示例: 远征队 / catinfo",
            "喵远征": "猫猫远征队·每日远征Boss\n每天1次，对全服共享Boss造成伤害\n用法：远征（一键远征，自动使用全部猫猫）\n伤害=(全部猫基础战力+特性加成)×(0.0000~2.0000随机倍率)\n每次远征天气随机（隐藏），匹配天气/地形的猫有特性加成\n暴击额外×1.5，记录进本次倍率\n血量>10%时显示详细伤害明细\n血量≤10%时只显示???\nBoss被击败后结算四刀奖励（均为尾刀奖励）：\n最暴力刀（倍率最高）、最平和刀（倍率最低）、最幸运刀、最后刀\n示例: 远征",
            "boss": "猫猫远征队·查看当前Boss信息\n显示当前关卡、Boss名、血量、地形、\n奖励预览、倍率榜（最暴力刀/最平和刀，标注日期）\n血量≤10%时只隐藏血量\n示例: boss / bossinfo",
            "遗物": "猫猫远征队·全服遗物研究\n查看各国遗物研究进度、解锁情况与效果\n用法: 遗物 / 遗物 <国家> / 遗物 排行\n示例: 遗物 / 遗物 圣辉教国",
            "喵研究": "猫猫远征队·研究遗物\n每人每天一次研究机会，进度与解锁全服共享\n成功率 = (基础10 + 本国猫猫稀有度折算) ÷ 1000\n普通2 / 稀有3 / 史诗4 / 传说5 / 隐秘8\n成功进度+1；尤里卡 = 成功后按同样成功率再判定一次，两次都成功才触发\n斩杀线前尤里卡+10进度(最多到斩杀线)，斩杀线后直接完成\n斩杀线 = 距离完成还剩 100 进度\n每件遗物需求 200/300/400/500，解锁后重新累计\n完成研究时完成者 +10000 鱼干，其他玩家 +2000 鱼干\n未解锁的遗物不会提前公开\n喵扫荡会自动研究圣辉教国\n示例: 喵研究 圣辉教国 / 研究喵 圣辉",
            "研究排行": "猫猫远征队·遗物研究排行\n按每个研究项目（国家+第几件）分开统计\n所有参与者合成一榜，高于期望越多排越前\n期望按每次研究瞬间的成功率与尤里卡概率计算\n斩杀阶段期望与实际都按距离研究成功的数目计算\n被斩杀线削减的尤里卡按实际增量记账\n用法: 研究排行 / 研究排行 <国家> <第几件>\n示例: 研究排行 / 研究排行 圣辉 2",
            "遗物排行": "同『研究排行』\n示例: 遗物排行 圣辉教国 第1件",
            "relicrank": "同『研究排行』\n示例: relicrank 圣辉 2",
            "喵图鉴": "猫猫远征队·图鉴\n无参: 已解锁国家列表\n国家编号: 该国全部喵喵图鉴图\n喵喵id/名字: 喵喵详情卡片(需已拥有)\n示例: 喵喵图鉴 / 喵喵图鉴 ci / 喵喵图鉴 cin01 / 喵喵图鉴 斩",
            "喵地图": "猫猫远征队·世界地图\n查看世界地图\n示例: 喵地图 / catmap",
            "喵密码": "猫猫远征队·网页登录密码(仅私聊)\n网页端用「QQ号 + 网页密码」登录\n设置/修改: 喵密码 <新密码>(6~32位,不能有空格)\n私聊即身份验证，不需要旧密码；重复发送就是改密码\n密码只保存哈希、无法回显，请自行记好\n示例: 喵密码 kawaii2026",
            "赠送": "猫猫远征队·赠送资源\n把鱼干或猫眼石送给其他玩家，不收手续费\n自己有多少才能送多少，送完不能变成欠债\n示例: 赠送 @群友 100 鱼干\n示例: 赠送 123456789 2 猫眼石",
            "喵红包": "喵红包·发鱼干/猫眼石/猫薄荷\n随机分成不等金额，每份至少 1，不收手续费\n发: 喵红包 发 <总金额> <份数> <类型>\n抢: 喵红包 抢 <红包id>\n查: 喵红包 查 <红包id>\n不带参数: 查看本群还在抢的红包\n24小时内没抢完，剩余自动退回\n示例: 喵红包 发 1000 5 鱼干\n示例: 喵红包 发 500 3 猫薄荷",
            "喵邮件": "猫猫远征队·全服邮件(仅管理员)\n给全服所有玩家发放鱼干、猫眼石或猫薄荷\n示例: 邮件 鱼干 500 开服庆典！\n示例: 邮件 猫眼石 10\n示例: 邮件 猫薄荷 1000 开服庆典！",
            # --- 立直联赛 ---
            "立直联赛": "立直联赛成绩（arena.pesiu.org 赛事数据）\n立直联赛 超级/主级/次级 [1|2] → 对应级别的队伍排行\n  默认看当前阶段，写 1/2 或 I/II 看指定阶段；继承附加分单列在「附加」列\n立直联赛 队员 <队伍ID或队名> → 该队队员排行(按每局平均得分，同样只看当前阶段)\n示例: 立直联赛 主级 2\n示例: rmnl 队员 东三国",
            "rmnl": "同『立直联赛』\n示例: rmnl 超级 / rmnl 次级 1 / rmnl 队员 <队伍>",
            # --- 暂不可用 ---
            "dsc": "暂不可用 - Steam游戏品味评价",
            "dsc2": "暂不可用 - Steam游戏品味评价(过滤短时)",
            "aifig": "暂不可用 - AI文生图",
            "aifig2": "暂不可用 - AI图生图",
            "aifig3": "暂不可用 - AI图生图(即梦)",
            "aifig4": "暂不可用 - AI图片扩边",
            "早安": "暂不可用 - 早安打卡",
            "meme": "暂不可用 - 随机梗图",
            "gethat": "暂不可用 - 给QQ头像P圣诞帽",
            "l2t": "同『立直联赛』- 次级队伍排行\n示例: l2t / 立直联赛 次级",
            "l1t": "同『立直联赛』- 主级队伍排行\n示例: l1t / 立直联赛 主级",
            "slt": "同『立直联赛』- 超级队伍排行\n示例: slt / 立直联赛 超级",
            "l2p": "同『立直联赛』- 队员排行\n示例: l2p <队伍ID或队名>",
            "ueml": "暂不可用 - 联赛赛事计分系统",
            "今日运势-": "今日运势的另一个骰子(取较小值)\n示例: 今日运势- / fortune-\n注意: 同一天同一人结果固定",
            "今日运势+": "暂不可用 - 新版运势(未区分)",
            "秘密祝福": "暂不可用 - 匿名秘密祝福",
            "赛博占卜": "暂不可用 - 赛博塔罗牌占卜",
            "清一色": "暂不可用 - 清一色麻将小游戏",
            "麻酱宝藏": "暂不可用 - 麻将宝藏",
            "麻将比大小": "暂不可用 - 麻将比大小",
            "麻将帝国": "暂不可用 - 麻将帝国",
            "猜单词": "暂不可用 - Wordle猜单词",
            "飞行棋": "暂不可用 - 飞行棋游戏",
            # --- 快艇骰子 ---
            "快艇骰子": "快艇骰子（Yahtzee）·群聊/私聊掷骰计分（群聊1~4人，私聊单人）\n指令: 快艇骰子（也可用 yahtzee / y / .y）\n【组局】加入→加入对局；开始→提前开始；人满自动开始；私聊发送「快艇骰子」即自动建局并开始\n开局前「放弃」=退出大厅，最后一人退出则对局自动取消\n【每回合】掷5颗骰子，最多重投2次（合计3投），然后必须计分一格；每人12格，格子一旦记分不可改\n重投: 快艇骰子 重投 1 3（可连写 重投 13），序号1~5=从左到右第几颗\n计分: 快艇骰子 计分 快艇→把当前骰子记到该格\n【计分规则】\n一点~六点=只把对应点数的骰子相加（如2、2、5记「二点」=4）\n全选=5颗骰子直接相加，不看组合\n四同=至少4颗相同，记5颗之和；否则0\n葫芦=3颗同点+2颗同点，记5颗之和；否则0\n小顺=1-4/2-5/3-6中任意4连，记15；否则0\n大顺=1-5或2-6全顺，记30；否则0\n快艇=5颗全同，记50；否则0\n上区(一点~六点)合计≥63额外+35（显示在「奖励分」行）\n【显示】掷骰/重投只发骰子小图；计分后自动发完整计分板，也可随时「快艇骰子」查看\n【放弃】快艇骰子 放弃→自己退出本局，剩余格子按0锁定，当前分数立即固定，其余人继续\n【结束】所有人填满12格自动结束；有人放弃时其余人继续，直到没人能行动才结束；闲置超6小时自动作废（作废不计分）\n【排行与奖励】每周只记你「本周第一次」的分数（正常打完或放弃都算），同周再玩不刷新\n换周后按这份分数从高到低排名发鱼干: 第1名1000、第2名900……逐名-100，发到第10名100，之后无奖励\n奖励在换周后第一次用到快艇骰子时自动发放\n示例: 快艇骰子 加入 → 加入对局\n示例: 快艇骰子 重投 1 2 或 12 → 重投第1、2颗\n示例: 快艇骰子 计分 大顺 → 把当前骰子记到「大顺」格\n示例: 快艇骰子 放弃 → 退出本局并锁定当前分数\n示例: 快艇骰子 排行榜 → 查看本周排行",
            # --- 17步麻将 ---
            "17步麻将": "17步麻将·群聊两人对局（可选猫眼石局）\n用法: 群聊里开局者「17步麻将 猫眼石」或「17步麻将 普通」开局，另一位「17步麻将 加入」\n开局后双方在【私聊】操作（群聊只看牌桌）:\n选牌: 17步麻将 123m456p789s11z（共13张，红五写作0，如 0m）\n打牌: 17步麻将 5m（只能打「舍牌候补」里的牌）\n荣和: 17步麻将 荣；最后一巡只能「荣」或「流局」\n玩法: 每人从34张牌中选13张手牌，其余为舍牌候补，轮流打17巡\n荣和但得分不足满贯（8000分）视为平局，不判胜负、不结算\n【猫眼石结算】仅猫眼石局结算: 满贯（8000分）起才会结算，每4000分由输家支付1猫眼石（役满按32000分=8猫眼石）\n诈胡（宣布荣和但无役）由诈胡者赔给对方5猫眼石\n猫眼石不足则余额记成负数（欠债），欠债者不能参与猫眼石局，还清后才能再玩\n闲置超6小时自动作废\n示例: 17步麻将 普通 → 创建普通对局\n示例: 17步麻将 加入 → 加入并开局\n示例: 17步麻将（群聊）→ 查看牌桌；17步麻将 荣（私聊）→ 宣布荣和",
            # --- Farkle 骰子 ---
            "farkle": "Farkle骰子·群里两人对战（规则取自《天国：拯救》）\n指令: farkle（也可用 骰子对决 / .farkle / /farkle），仅群聊可用\n【开局】开局者「farkle 开局 <目标分> [猫眼石]」创建，如「farkle 开局 5000 10」\n目标分500~50000(缺省4000)；猫眼石0~10(缺省0=普通局)\n另一位「farkle 加入」，两人到齐后进入先手拍卖；开局前可「farkle 取消」解散，两人到齐后必须打完\n有猫眼石的对局，开局者与加入者余额都不能为负（欠债者禁入）\n【先手拍卖】两人到齐后先拍卖谁拿先手，由后加入的人先出价\n出价=你愿意以「负多少分」的代价换取先手，如「farkle 出价 300」=愿意开局-300分\n双方轮流出价，每次必须高于对方；也可「farkle 接受」\n接受方把先手让给出价方: 出价方先手并以自己的出价负分开局，接受方以0分开局\n【回合操作】轮到你时:\n第一次掷骰自动进行，不用手动发送\nfarkle 留 <点数>→锁定至少一颗能计分的骰子，如「farkle 留 15」（=锁1个1点、1个5点）、「farkle 留 1 5 5」\nfarkle 入账→把本回合累计分加进总分，然后换手\n锁定后可「farkle 掷」继续博更多分（有爆骰风险），或「farkle 入账」收分换手\n【爆骰】掷出的骰子完全无法计分→本回合已累计的分全部作废，回合结束并换手\n【热骰】6颗骰子全部计分用完→拿回全部骰子继续掷，回合延续\n【计分规则】\n单颗1=100；单颗5=50；散落的2/3/4/6不能单独计分\n三张同点=点数×100（2~6点依次200/300/400/500/600）；三个1特殊=1000\n四张及以上在「三张」基础上逐级翻倍（4个1=2000/5个1=4000/6个1=8000，如4个4=800、5个4=1600、4个5=1000、6个6=4800）\n顺子(1,2,3,4,5,6)=1500；小顺子1~5=500、2~6=750（如 23456）\n【结算】先达到目标分者获胜；有猫眼石时由输家支付给赢家相应数量\n输家猫眼石不足则余额记成负数（欠债），还清前不能参与猫眼石局\n认输可「farkle 投降」，投降方判负，对方直接获胜并按猫眼石结算\n「farkle」查看牌桌；对局闲置超6小时自动作废\n示例: farkle 开局 5000 10 → 创建目标5000分、10猫眼石的对局\n示例: farkle 加入 → 第二位加入，随后进入先手拍卖\n示例: farkle 出价 300 → 愿意开局-300分换先手；farkle 接受 → 接受对方的出价\n示例: farkle 留 15 / farkle 掷 / farkle 入账\n示例: farkle 投降 → 认输，对方获胜并按猫眼石结算",
            # --- 喵股市（猫猫远征队 if 线） ---
            "喵股市": "喵股市·奇幻世界 if 线股票小游戏（群聊/私聊）\n"
                    "指令: 喵股市（也可用 stock / .stock / /stock）\n"
                    "开市: 每天 08:00~20:00，每个整点 AI 发布世界新闻并重新定价，休市不能买卖\n"
                    "初始猫薄荷: 新开户赠送 1000 猫薄荷，也可用猫眼石充值\n"
                    "充值: 喵股市 充值 <猫眼石数>（1 猫眼石 = 95 猫薄荷）\n"
                    "提现: 喵股市 提现 <猫眼石数>（105 猫薄荷 = 1 猫眼石）\n"
                    "手续费: 买入 1%、卖出 1%（每笔最低 1 猫薄荷）\n"
                    "交易: 单笔最多买 100 万股，不设最少购入限制；当天买入的股份要到第二天才能卖\n"
                    "退市: 经营不善或遭遇意外的企业会被摘牌，持仓按最新价 70% 清算\n"
                    "方针: 持股 ≥1000 股且为最大股东时，可在网页召集股东大会；大股东定稿、书记员汇总、旧方针三选一，30 分钟内确认，AI 方针过半或大股东方针超三分之二才启用\n"
                    "查看: 喵股市 大盘 / 喵股市 新闻 / 喵股市 持仓 / 喵股市 <代码>\n"
                    "排行: 喵股市 排行 查看收益榜与亏得最惨榜\n"
                    "买入: 喵股市 买 <代码> <股数>｜卖出: 喵股市 卖 <代码> <股数>\n"
                    "清仓: 喵股市 清仓 一键卖出全部可卖持仓（当天买入与商战冻结的跳过）\n"
                    "提示: 大额持仓可能被空头狙击，别把猫薄荷都押在一只股上",
            "stock": "同「喵股市」，见 帮助 喵股市",
            # --- 锦标赛 ---
            "锦标赛": "锦标赛·用现有对战游戏进行淘汰赛（群聊）\n指令: 锦标赛（也可用 tournament / .tournament / /tournament），仅群聊可用\n【创建】锦标赛 创建 <人数> <项目…> [冠军鱼干] [冠军猫眼石]\n人数: 4/8/16；项目: 写一个或多个，从现有游戏里选（快艇骰子 / 17步麻将 / Farkle）\n示例: 锦标赛 创建 8 快艇骰子 farkle 1000 10 → 8人、用快艇骰子与Farkle、冠军1000鱼干+10猫眼石\n奖励按名次对半砍向下取整: 亚军=冠军/2、四强=冠军/4、八强=冠军/8、十六强=冠军/16\n只有管理员可以开出带鱼干/猫眼石奖励的锦标赛；其他玩家请把奖励填0\n【报名与开始】创建者不自动参赛，想参赛需自己「锦标赛 加入」\n锦标赛 加入 报名，报满设定人数后任何人「锦标赛 开始」即可开始（赛事开始后与创建者无关，创建者中途退出也不影响赛程）；报名期间可用「锦标赛 退出」取消自己的报名（开始后不能退出），创建者可「锦标赛 取消」解散\n带猫眼石奖励时，欠债（猫眼石为负）的玩家不能报名\n【赛制】开局随机分组两两对局、负者淘汰，每场的谁先开局也随机\n只选1个项目: 全程固定该项目，非决赛单场定胜负，平局（如17步麻将流局、或荣和得分不足满贯）加赛一次、再平局随机晋级，决赛三局两胜\n选了多个项目: 每场从这些项目里随机抽取，决赛尽量抽不同项目（够三个就三个不同，只有两个就都用上）打三局两胜\n【进行方式】每场开始时机器人公告对阵与项目，并直接为两位选手自动开局（不开放加入，杜绝外人乱入）\n锦标赛期间本群禁止手动开这三种游戏的普通对局，避免与赛程冲突\n若某场因本群还有未结束的同款对局而开局失败: 打完或取消那局后发「锦标赛 继续」重新开局\n（17步麻将需双方到私聊选牌出牌；对局奖励由锦标赛单独结算，故对局本身按普通局进行）\n「锦标赛」/「锦标赛 状态」查看晋级图与赛程；闲置超6小时自动作废",
            "tournament": "同「锦标赛」，见 帮助 锦标赛",
            # --- 怪物猎人猜怪 ---
            "猜怪猎": "怪物猎人猜怪（类 Pokédle 猜属性）\n"
                    "是什么：猜《怪物猎人》的一只怪物，每次猜测返回一张属性反馈图\n"
                    "列：种类 / 自身属性 / 主弱点 / 状态异常 / 首次登场 / 标签\n"
                    "反馈图：绿=一致 黄=有交集/接近 红=不对；色盲友好右上角 ○=绿 △=黄 ×=红\n"
                    "首次登场列带 ↑ 答案更晚、↓ 答案更早\n"
                    "难度：\n"
                    "  猜怪猎 —— 默认简单（只出龙种 165 只）\n"
                    "  猜怪猎 简单 —— 只出龙（飞龙/鸟龙/兽龙/海龙/牙龙/鱼龙/古龙/蛇龙/造龙种，165 只）\n"
                    "  猜怪猎 普通 —— 龙 + 其他大型（不含小怪，204 只）\n"
                    "  猜怪猎 困难 —— 所有怪物 279 只（龙种 165 + 其他大型 39 + 小怪 75：草食种/鸟龙种/牙兽种/甲虫种/翼龙种/两生种/甲壳种/鱼龙种/蛇龙种/兽人种/飞龙种等）\n"
                    "全部操作：\n"
                    "  猜怪猎 —— 开始一局（简单）\n"
                    "  猜怪猎 简单 / 猜怪猎 普通 / 猜怪猎 困难 —— 指定难度开新局\n"
                    "  猜怪猎 开始 / 猜怪猎 开始 普通 —— 开局或指定难度重开\n"
                    "  直接发怪物名 —— 猜测（进行中的对局里直接发名字即可）\n"
                    "  猜怪猎 火龙 —— 带名字猜\n"
                    "  猜怪猎 提示 —— 逐步给提示（共3条）\n"
                    "  猜怪猎 教学 / 猜怪猎 帮助 —— 查看完整玩法\n"
                    "  猜怪猎 换一题 [简单/普通/困难] —— 重开一局（不写难度则沿用当前难度）\n"
                    "  猜怪猎 结束 / 结束猜测 —— 放弃并公布答案\n"
                    "每局最多猜 15 次；群里全群共用一局，私聊每人独立一局\n"
                    "支持中文名、英文名、日文名、常见别名/简称\n"
                    "示例: 猜怪猎 / 猜怪猎 困难 / 猜怪猎 火龙 / 猜怪猎 换一题 简单",
            "猜怪物": "同「猜怪猎」，见 帮助 猜怪猎",
            "怪物猜猜": "同「猜怪猎」，见 帮助 猜怪猎",
            "猜龙": "同「猜怪猎」，见 帮助 猜怪猎",
            # --- 猜游戏作品 ---
            "猜游戏": "猜游戏作品（类 GameDle 猜属性）\n"
                    "是什么：猜一款电子游戏，每次猜测返回一张属性反馈图\n"
                    "列：平台 / 类型 / 题材 / 年份 / 销量(百万份) / Steam好评率 / Metacritic / 开发商 / 发行商\n"
                    "题材：科幻/奇幻/历史/战争/末日/恐怖/赛博朋克/蒸汽朋克/机甲/犯罪悬疑/超级英雄/恋爱/生存\n"
                    "反馈图：绿=一致 黄=有交集/接近 红=不对 灰=无数据；右上角 ○=绿 △=黄 ×=红\n"
                    "年份/销量/好评率/MC评分带 ↑ 答案更大更晚，↓ 答案更小更早\n"
                    "难度四档：\n"
                    "  猜游戏 简单 —— 只出 TGA / VGA / 金摇杆奖提名过的游戏（含获奖，1112款）\n"
                    "  猜游戏 普通 —— 简单 + 销量>300万 或 Steam评测数≥10000 的游戏（1558款）\n"
                    "  猜游戏 困难 —— 当前出题池（2833款，默认）\n"
                    "  猜游戏 超难 —— 全部游戏都出（6120款）\n"
                    "全部操作：\n"
                    "  猜游戏 —— 开始一局（默认困难、无年份限定）\n"
                    "  猜游戏 简单 / 普通 / 困难 / 超难 —— 指定难度开新局\n"
                    "  猜游戏 2012-2026 —— 只出该年份区间（也支持 2012- / -2012 / 2015 单年）\n"
                    "  猜游戏 简单 2012-2026 / 猜游戏 2015 普通 —— 难度+年份组合\n"
                    "  猜游戏 开始 普通 / 猜游戏 开始 简单 2012-2026 —— 指定难度/年份重开\n"
                    "  直接发游戏名 —— 猜测（进行中的对局里直接发名字即可）\n"
                    "  猜游戏 巫师3 —— 带名字猜\n"
                    "  猜游戏 提示 —— 逐步给提示（共4条）\n"
                    "  猜游戏 教学 / 猜游戏 帮助 —— 查看完整玩法\n"
                    "  猜游戏 换一题 [难度/年份] —— 重开一局（未写的沿用当前设置）\n"
                    "  猜游戏 结束 / 结束猜测 —— 放弃并公布答案\n"
                    "每局最多猜 15 次；群里全群共用一局，私聊每人独立一局\n"
                    "题库6120款（跨平台合并版本，含 Steam 热门独立游戏）；未进答案池的作品也可以猜，用来缩小范围\n"
                    "名字记不全、打错字、英文首字母缩写（如 mhw）也能模糊匹配\n"
                    "世代数字写法互通：巫师3/巫师三、文明5/文明V、最终幻想8/VIII、如龙7/人中之龙7\n"
                    "示例: 猜游戏 / 猜游戏 简单 2012-2026 / 猜游戏 巫师3 / 猜游戏 超难",
            "猜作品": "同「猜游戏」，见 帮助 猜游戏",
            "猜游戏名": "同「猜游戏」，见 帮助 猜游戏",
            "游戏猜猜": "同「猜游戏」，见 帮助 猜游戏",
            # --- 杀戮尖塔猜卡牌 ---
            "猜尖塔": "杀戮尖塔猜卡牌（类 Pokédle 猜属性）\n"
                    "是什么：猜《杀戮尖塔》的一张卡牌，每次猜测返回一张属性反馈图\n"
                    "列：版本 / 角色 / 稀有度 / 类型 / 费用 / 目标 / 伤害 / 格挡 / 特性\n"
                    "版本：一代 / 二代 / 两代都有（两代完全一样的卡已合并）；「两代都有」和一代/二代比对算黄\n"
                    "两代同名但有差异的卡会分两张，如 亮剑（铁甲战士·一代）/ 亮剑（铁甲战士·二代）\n"
                    "稀有度：基础<普通<罕见<稀有<先古，相邻算黄；费用数字差1算黄；星费显示为「能量+星★」\n"
                    "伤害/格挡差25%内算黄；数值列带 ↑ 答案更大更高，↓ 答案更小更低\n"
                    "特性：消耗/虚无/固有/保留/抽牌/能量/易伤/虚弱/脆弱/中毒/力量/敏捷/治疗/弃牌/充能球/姿态/小刀\n"
                    "      射击/瞄准/拉伸/悲伤/喜悦/旋律/扎穿/松脱/塔罗牌/荆棘/活力\n"
                    "      奇巧/永恒/召唤/奥斯提/灾厄/灵魂/铸造/星费/覆甲/重放\n"
                    "世代选择：\n"
                    "  猜尖塔 —— 两代全出（910张，默认）\n"
                    "  猜尖塔 一代 —— 只出1代卡（含两代都有，359张）\n"
                    "  猜尖塔 二代 —— 只出2代卡（含两代都有，642张）\n"
                    "全部操作：\n"
                    "  猜尖塔 —— 开始一局（两代全出）\n"
                    "  猜尖塔 一代 / 猜尖塔 二代 —— 指定世代开新局\n"
                    "  猜尖塔 开始 一代 / 猜尖塔 开始 二代 —— 指定世代重开\n"
                    "  直接发卡牌名 —— 猜测（进行中的对局里直接发名字即可）\n"
                    "  猜尖塔 痛击 —— 带名字猜\n"
                    "  猜尖塔 提示 —— 逐步给提示（共4条）\n"
                    "  猜尖塔 教学 / 猜尖塔 帮助 —— 查看完整玩法\n"
                    "  猜尖塔 换一题 [一代/二代] —— 重开一局（不写世代则沿用当前世代）\n"
                    "  猜尖塔 结束 / 结束猜测 —— 放弃并公布答案\n"
                    "每局最多猜 15 次；群里全群共用一局，私聊每人独立一局\n"
                    "题库910张（两代合并后，一代268/二代551/两代都有91），全部都会出题（含诅咒/状态牌）\n"
                    "角色：铁甲战士/静默猎手/故障机器人/无色/诅咒（两代共用）、观者（一代）、储君/亡灵契约师/愚者（二代）\n"
                    "同名卡要带上角色或世代再猜，如 铁甲战士打击 / 观者防御 / 亮剑二代\n"
                    "记不全、错别字也能模糊匹配\n"
                    "示例: 猜尖塔 / 猜尖塔 一代 / 猜尖塔 铁甲战士痛击 / 猜尖塔 换一题 二代",
            "猜尖塔卡牌": "同「猜尖塔」，见 帮助 猜尖塔",
            "猜杀戮尖塔": "同「猜尖塔」，见 帮助 猜尖塔",
            "尖塔猜卡": "同「猜尖塔」，见 帮助 猜尖塔",
            # --- 猜谜一览与统一终止指令 ---
            "猜xx提示": GUESS_OVERVIEW,
            "猜谜提示": "同「猜xx提示」，见 帮助 猜xx提示",
            "猜谜": "同「猜xx提示」，见 帮助 猜xx提示",
            "猜谜帮助": "同「猜xx提示」，见 帮助 猜xx提示",
            "猜谜说明": "同「猜xx提示」，见 帮助 猜xx提示",
            "结束猜测": "结束进行中的猜谜对局（猜怪猎 / 猜游戏 / 猜尖塔）\n"
                    "发送「结束猜测」会结束当前群里/你私聊里正在进行的猜谜对局并公布答案\n"
                    "如果没有进行中的对局会提示当前没有对局\n"
                    "别名：终止猜测 / 结束猜谜 / 终止猜谜\n"
                    "各游戏自己的「猜xxx 结束」仍然可用",
            "终止猜测": "同「结束猜测」，见 帮助 结束猜测",
            "结束猜谜": "同「结束猜测」，见 帮助 结束猜测",
            "终止猜谜": "同「结束猜测」，见 帮助 结束猜测",
        }
        msg = message.strip().lower()
        return help_map.get(msg, "没有该指令的详细说明\n使用 help 查看全部指令")

    def cmd_random_ue(self, ctx: CommandContext) -> None:
        path = self._random_file(self._assets.get("uefig", ""))
        if path:
            self._sender.send_image(Target.from_data(ctx.raw_data), path)

    def cmd_random_hasfin(self, ctx: CommandContext) -> None:
        path = self._random_file(self._assets.get("hasfinfig", ""))
        if path:
            self._sender.send_image(Target.from_data(ctx.raw_data), path)

    def cmd_random_ht(self, ctx: CommandContext) -> None:
        path = self._random_file(self._assets.get("htfig", ""))
        if path:
            self._sender.send_image(Target.from_data(ctx.raw_data), path)

    def _random_file(self, folder_path: str) -> Optional[str]:
        if not folder_path or not os.path.isdir(folder_path):
            return None
        files = os.listdir(folder_path)
        if not files:
            return None
        return os.path.join(folder_path, random.choice(files))

    def cmd_dice(self, ctx: CommandContext) -> None:
        args = ctx.get_args()
        num, face = 1, 100

        if args:
            args_lower = args.lower()
            if args_lower.startswith("d"):
                face_str = args_lower[1:]
                if not face_str.isdecimal():
                    self._sender.send_text(Target.from_data(ctx.raw_data), "骰子炸了")
                    return
                face = int(face_str)
                if len(face_str) > 8:
                    self._sender.send_text(Target.from_data(ctx.raw_data), "面数太多看不清是啥")
                    return
            else:
                parts = re.split("d", args_lower)
                if len(parts) != 2 or not parts[0].isdecimal() or not parts[1].isdecimal():
                    self._sender.send_text(Target.from_data(ctx.raw_data), "骰子炸了")
                    return
                if len(parts[0]) > 3:
                    self._sender.send_text(Target.from_data(ctx.raw_data), "寄器人被骰子埋了")
                    return
                if len(parts[1]) > 8:
                    self._sender.send_text(Target.from_data(ctx.raw_data), "面数太多看不清是啥")
                    return
                num = int(parts[0])
                face = int(parts[1])

        results = [str(random.randint(1, face)) for _ in range(num)]
        self._sender.send_text(Target.from_data(ctx.raw_data), " ".join(results))

    def cmd_draw_lots(self, ctx: CommandContext) -> None:
        args = ctx.get_args()
        if not args:
            self._sender.send_text(Target.from_data(ctx.raw_data), "缺少抽签内容")
            return
        lots = re.split("[,，]", args)
        for item in lots:
            if item.strip() == "睡觉":
                self._sender.send_text(Target.from_data(ctx.raw_data), "抽到了 睡觉")
                return
        chosen = random.choice([l for l in lots if l.strip()])
        self._sender.send_text(Target.from_data(ctx.raw_data), f"抽到了 {chosen}")

    def cmd_draw_lots_gm(self, ctx: CommandContext) -> None:
        target = Target.from_data(ctx.raw_data)
        if not target.is_group:
            self._sender.send_text(target, "需要在群聊中进行")
            return

        args = ctx.get_args().strip()
        num = int(args) if args.isdigit() and args else 1
        num = max(1, min(num, 10))

        resp = self._sender.get_group_members(target.group_id)
        if resp is None:
            self._sender.send_text(target, "获取群成员失败")
            return

        try:
            members = resp.json().get("data", [])
        except (json.JSONDecodeError, KeyError):
            self._sender.send_text(target, "解析群成员失败")
            return

        selected = random.sample(members, min(num, len(members))) if members else []
        names = [m.get("nickname", str(m.get("user_id", "?"))) for m in selected]
        self._sender.send_text(target, f"抽中了: {', '.join(names)}")

    def cmd_random_tale(self, ctx: CommandContext) -> None:
        target = Target.from_data(ctx.raw_data)
        args = ctx.get_args().lower()
        folder = self._assets.get("tale", "")

        if args == "s":
            result = self._generate_tale_stats(folder)
            self._sender.send_text(target, result)
            return

        if args:
            files = [f for f in os.listdir(folder) if f.startswith(args)]
            if not files:
                self._sender.send_text(target, "没有找到匹配的名人名言")
                return
            path = os.path.join(folder, random.choice(files))
        else:
            path = self._random_file(folder)

        if path:
            self._sender.send_image(target, path)

    def cmd_answer_book(self, ctx: CommandContext) -> None:
        """答案之书：随机返回一个答案"""
        target = Target.from_data(ctx.raw_data)
        self._sender.send_text(target, random.choice(ANSWER_BOOK))

    def _generate_tale_stats(self, folder: str) -> str:
        files = os.listdir(folder)
        name_stats = defaultdict(int)
        pattern = re.compile(r"^([^\d]+)\d+")
        for filename in files:
            match = pattern.match(filename)
            if match:
                name = match.group(1).rstrip()
                name_stats[name] += 1

        result = f"名言统计：{len(files)}\n"
        newline = False
        for name, count in sorted(name_stats.items(), key=lambda x: x[1], reverse=True):
            result += f"{name}: {count}"
            result += "\n" if newline else "     "
            newline = not newline
        return result.strip()

    def cmd_fortune(self, ctx: CommandContext) -> None:
        target = Target.from_data(ctx.raw_data)
        today = str(datetime.now().strftime("%Y-%m-%d"))
        f1 = hash(today + str(target.user_id) + "123") % 100 + 1
        f2 = hash(today + str(target.user_id) + "456") % 100 + 1
        fortune = max(f1, f2)
        name = player_name(ctx.user_id, ctx.sender_nickname)

        if target.user_id in [904994820]:
            self._sender.send_text(target, f"太坏的小熊猫老师 今日运势：{fortune}")
        elif fortune == 1:
            self._sender.send_text(target, f"{name} 今日运势不足2,不予显示")
        else:
            self._sender.send_text(target, f"{name} 今日运势：{fortune}")

    def cmd_fortune_minus(self, ctx: CommandContext) -> None:
        target = Target.from_data(ctx.raw_data)
        today = str(datetime.now().strftime("%Y-%m-%d"))
        f1 = hash(today + str(target.user_id) + "123") % 100 + 1
        f2 = hash(today + str(target.user_id) + "456") % 100 + 1
        fortune = min(f1, f2)
        self._sender.send_text(target, f"{player_name(ctx.user_id, ctx.sender_nickname)} 另一个骰子是{fortune}")

    def cmd_mj_fortune(self, ctx: CommandContext) -> None:
        target = Target.from_data(ctx.raw_data)
        today = str(datetime.now().strftime("%Y-%m-%d"))
        stats = [0, 0, 0, 0]
        for i in range(100):
            f = hash(today + str(target.user_id) + str(i)) % 4
            stats[f] += 1
        name = player_name(ctx.user_id, ctx.sender_nickname)
        self._sender.send_text(
            target,
            f"{name} 今日顺位概率{stats[0]}-{stats[1]}-{stats[2]}-{stats[3]}"
        )

    def cmd_record_reminder(self, ctx: CommandContext) -> None:
        target = Target.from_data(ctx.raw_data)
        args = ctx.get_args().split(" ", 1)

        if len(args) < 2:
            self._sender.send_text(target, "听不懂喵")
            return

        time_str = args[0]
        content = args[1]

        if not time_str.isdecimal():
            self._sender.send_text(target, "看不懂时间喵")
            return
        if len(time_str) > 12:
            self._sender.send_text(target, "时间太精确了做不到喵")
            return
        if len(time_str) < 8:
            self._sender.send_text(target, "时间太宽泛了不知道啥时候提醒嘞")
            return
        if len(time_str) in (9, 11):
            self._sender.send_text(target, "晕了喵")
            return

        if len(time_str) == 8:
            time_str = time_str + "0800"
        elif len(time_str) == 10:
            time_str = time_str + "00"

        formatted = f"{time_str[0:4]}-{time_str[4:6]}-{time_str[6:8]} {time_str[8:10]}:{time_str[10:]}:00"

        if not self._is_valid_datetime(formatted):
            self._sender.send_text(target, "这个时间是存在的吗,看不明白喵")
            return

        user_id = target.user_id
        is_group = target.is_group
        group_id = target.group_id

        parts = content.split(" ", 1) if content else []
        if len(parts) >= 2 and parts[0].isdecimal():
            user_id = int(parts[0])
            content = parts[1]
            if not target.is_group:
                self._sender.send_text(target, "只有群里能艾特别人哦")
                return

        try:
            self._db.insert_reminder(user_id, is_group, group_id, content, formatted)
            self._sender.send_text(target, "记住了(希望不会忘记提醒)")
        except Exception as e:
            self._sender.send_text(target, f"记录失败: {e}")

    @staticmethod
    def _is_valid_datetime(date_str: str) -> bool:
        try:
            time.strptime(date_str, "%Y-%m-%d %H:%M:%S")
            return True
        except ValueError:
            return False
