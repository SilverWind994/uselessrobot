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

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
CACHE = os.path.join(ROOT, 'tools', 'pack_build', '.cache')
RATINGS = os.path.join(CACHE, 'ratings.json')
OUT = os.path.join(CACHE, 'rarity.json')

# 各档目标数量（总数约 8000）
TIERS = [('璀璨', 10), ('传说', 80), ('辉煌', 260), ('史诗', 1100), ('稀有', 1600)]

# 团体/组织类条目不算核心角色
GROUP_PATTERN = re.compile(r'(一伙|全员|全员|战队|小队|部队|军团|家族|团伙|众|团|队)$')


def hnum(key, mod):
    return int(hashlib.md5(key.encode('utf-8')).hexdigest()[:8], 16) % mod


def role_factor(rank, relation):
    if rank == 0:
        f = 2.2
    elif rank == 1:
        f = 1.6
    elif rank <= 3:
        f = 1.2
    else:
        f = 1.0
    if relation == '配角':
        f *= 0.6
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
        for rank, c in enumerate(d['characters']):
            card_id = f"{work_id}_{c['source_id']}"
            f = role_factor(rank, c.get('relation') or '')
            if GROUP_PATTERN.search(c.get('name') or ''):
                f *= 0.45
            score = work_score * f + hnum(card_id, 1000) / 100000.0
            cards.append((score, card_id, names_map.get(card_id) or c.get('name'), d['title_cn']))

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
