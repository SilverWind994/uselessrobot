# -*- coding: utf-8 -*-
"""按「作品人气 × 角色重要度」全局重排稀有度。

用法：
    python tools/pack_build/assign_rarity.py            # 生成 .cache/rarity.json 并打印榜单
    python tools/pack_build/assign_rarity.py --top 30   # 多看一些榜首
"""
import argparse
import glob
import hashlib
import json
import math
import os
import re
import sys

try:
    import zhconv
except ImportError:
    zhconv = None

try:
    from build_pack import to_simplified as _to_simplified
except Exception:
    def _to_simplified(name):
        return name

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
CACHE = os.path.join(ROOT, 'tools', 'pack_build', '.cache')
RATINGS = os.path.join(CACHE, 'ratings.json')
OUT = os.path.join(CACHE, 'rarity.json')

# 各档目标数量（总数约 8000）
TIERS = [('璀璨', 10), ('传说', 80), ('辉煌', 260), ('史诗', 1100), ('稀有', 1600)]

# 团体/组织类条目不算核心角色
GROUP_PATTERN = re.compile(r'(一伙|全员|全员|战队|小队|部队|军团|家族|团伙|众|团|队)$')
# 明显是路人/占位性质的名字（relation 为主角的同名角色不受影响，如「无名」「士兵」）
PLACEHOLDER_PATTERN = re.compile(r'^(路人角色|路人|路人甲|路人乙|无名氏|モブ|モブキャラ|村民|群众|兵士|士兵|通行人|其他|其它|旁白)$')

# 关系对应的权重：客串/闲角/未标注都不该和主角配角同档
RELATION_FACTOR = {
    '主角': 1.0,
    '配角': 0.95,
    '客串': 0.55,
    '闲角': 0.35,
}


def hnum(key, mod):
    return int(hashlib.md5(key.encode('utf-8')).hexdigest()[:8], 16) % mod


def norm_name(name):
    """繁简/日文新字体统一，便于主角表匹配（表里写的是卡面简体名）。"""
    return _to_simplified((name or '').strip())


def order_characters(chars, names_map, work_id, protagonist):
    """按人工主角表把指定角色排到最前（可以是任意 relation）；其余主角保持原序，再是其他角色。

    主角表判据（核心角色标准）：
      1. 作品标题直指/同名角色（《兰斯》《芙莉莲》《信长之野望》）；
      2. 叙事型作品（动画/小说/影视/剧情游戏）取故事围绕其展开的第一主角；
         gal/视觉小说取「最重要的女主」（真结局/封面/官方主推），乙女向取女主/玩家；
         恋爱喜剧/群像取主线核心或标题指向的一方；
      3. 无固定主角的类型（MOBA/格斗/音游/抽卡/模拟/竞技）取官方看板角色，池内没有则保留原序；
      4. 玩家化身（主人公/我/漂泊者/褪色者等）保留，代表玩家视角。
    """
    if not protagonist:
        return chars
    wanted = protagonist if isinstance(protagonist, list) else [protagonist]
    wanted = [norm_name(w) for w in wanted if w]
    ordered, used = [], set()
    for w in wanted:
        for c in chars:
            if c['source_id'] in used:
                continue
            nm = names_map.get(f"{work_id}_{c['source_id']}") or c.get('name') or ''
            if norm_name(nm) == w:
                ordered.append(c)
                used.add(c['source_id'])
                break
    rest_mains = [c for c in chars
                  if c['source_id'] not in used and (c.get('relation') or '').strip() == '主角']
    rest_others = [c for c in chars
                   if c['source_id'] not in used and (c.get('relation') or '').strip() != '主角']
    return ordered + rest_mains + rest_others


def role_factor(rank, relation, name=''):
    if rank == 0:
        f = 2.2
    elif rank == 1:
        f = 1.6
    elif rank <= 3:
        f = 1.2
    else:
        f = 1.0
    rel = (relation or '').strip()
    f *= RELATION_FACTOR.get(rel, 0.7)       # 没标关系按次要角色处理
    if rel != '主角' and PLACEHOLDER_PATTERN.match(name or ''):
        f *= 0.25                            # 路人/占位角色直接压到底
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--top', type=int, default=15)
    args = ap.parse_args()

    with open(RATINGS, encoding='utf-8') as f:
        ratings = json.load(f)

    cards = []
    names_map = {}
    names_path = os.path.join(ROOT, 'tools', 'pack_build', 'name_cn.json')
    if os.path.exists(names_path):
        with open(names_path, encoding='utf-8') as f:
            names_map = json.load(f)

    # AniList 全球热度，用于校正 Bangumi 收藏数的核心向偏差
    anilist_pop, media_of = {}, {}
    pop_path = os.path.join(CACHE, 'anilist_pop.json')
    if os.path.exists(pop_path):
        with open(pop_path, encoding='utf-8') as f:
            anilist_pop = json.load(f)
    for p in glob.glob(os.path.join(CACHE, 'chars', '*.json')):
        with open(p, encoding='utf-8') as f:
            d = json.load(f)
        if d.get('media_id'):
            media_of[d['work_id']] = str(d['media_id'])

    # 人工标注的真正主角：Bangumi 的角色列表顺序是数据库 id 顺序，不代表重要度
    protagonist_path = os.path.join(ROOT, 'tools', 'pack_build', 'protagonist_override.json')
    protagonist_map = {}
    if os.path.exists(protagonist_path):
        with open(protagonist_path, encoding='utf-8') as f:
            protagonist_map = json.load(f)

    for p in glob.glob(os.path.join(CACHE, 'chars_bgm', '*.json')):
        with open(p, encoding='utf-8') as f:
            d = json.load(f)
        work_id = d['work_id']
        r = ratings.get(work_id)
        al_pop = anilist_pop.get(media_of.get(work_id) or '')
        bgm_fame = math.log10((r or {}).get('total') + 10) / 5.0 if r and r.get('total') else 0.55
        if al_pop:
            al_fame = math.log10(al_pop + 10) / 6.0
            fame = 0.5 * bgm_fame + 0.5 * al_fame
        else:
            fame = bgm_fame
        quality = max((r or {}).get('score') or 6.0, 5.0) / 10.0
        work_score = 100 * (0.6 * fame + 0.4 * quality)
        # 叠加人工热度分级：Bangumi 收藏数偏核心向，用热度校正全球知名度
        work_score *= {'S': 1.35, 'A': 1.15, 'B': 1.0, 'C': 0.85}.get(d.get('heat'), 1.0)
        prot = protagonist_map.get(work_id)
        chars = order_characters(d['characters'], names_map, work_id, prot)
        # 主角表点名的角色一律按「主角」算，即使 Bangumi 把它标成配角/未标注
        wanted = [norm_name(x) for x in (prot if isinstance(prot, list) else [prot]) if x] if prot else []
        promoted = set()
        for c in chars[:len(wanted)]:
            card_id = f"{work_id}_{c['source_id']}"
            name_cn = names_map.get(card_id) or c.get('name') or ''
            if norm_name(name_cn) in wanted:
                promoted.add(card_id)
        for rank, c in enumerate(chars):
            card_id = f"{work_id}_{c['source_id']}"
            name_cn = names_map.get(card_id) or c.get('name') or ''
            rel = '主角' if card_id in promoted else (c.get('relation') or '')
            f = role_factor(rank, rel, name_cn)
            if GROUP_PATTERN.search(c.get('name') or ''):
                f *= 0.45
            score = work_score * f + hnum(card_id, 1000) / 100000.0
            cards.append((score, card_id, name_cn, d['title_cn']))

    # 人工主角表：检查有没有写错名字/没匹配上的
    for wid, prot in protagonist_map.items():
        p = os.path.join(CACHE, 'chars_bgm', f'{wid}.json')
        if not os.path.exists(p):
            print(f'主角表未匹配（无作品缓存）: {wid}')
            continue
        with open(p, encoding='utf-8') as f:
            d = json.load(f)
        want = prot[0] if isinstance(prot, list) else prot
        ordered = order_characters(d['characters'], names_map, wid, prot)
        first = ordered[0] if ordered else None
        got = (names_map.get(f"{wid}_{first['source_id']}") or first.get('name')) if first else ''
        if norm_name(got) != norm_name(want):
            print(f'主角表未匹配: {wid} 想要 {want} 实际 {got}')

    cards.sort(key=lambda x: -x[0])
    rarity = {}
    i = 0
    for tier, n in TIERS:
        for item in cards[i:i + n]:
            rarity[item[1]] = tier
        i += n
    for item in cards[i:]:
        rarity[item[1]] = '普通'

    # 人工覆盖：rarity_override.json 里指到谁就是谁
    override_path = os.path.join(ROOT, 'tools', 'pack_build', 'rarity_override.json')
    if os.path.exists(override_path):
        with open(override_path, encoding='utf-8') as f:
            override = json.load(f)
        for cid, tier in override.items():
            if cid in rarity:
                rarity[cid] = tier
        print(f'应用人工覆盖 {len(override)} 条')

    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(rarity, f, ensure_ascii=False)

    print(f'共 {len(cards)} 张卡，已写入 {os.path.relpath(OUT, ROOT)}')
    for tier, _ in TIERS:
        sel = [c for c in cards if rarity[c[1]] == tier][:args.top]
        print(f'== {tier}（{sum(1 for v in rarity.values() if v == tier)} 张）')
        print('  ' + ' / '.join(f'{c[2]}《{c[3]}》' for c in sel))
    print(f'== 普通（{sum(1 for v in rarity.values() if v == "普通")} 张）')


if __name__ == '__main__':
    sys.exit(main())
