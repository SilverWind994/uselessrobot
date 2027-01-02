# -*- coding: utf-8 -*-
"""离线生成每张卡的专属六维：不再用「魅力/实力/智谋/人气/意志/独特」。

两层拼装，保证「贴合作品 + 同作品内角色不重样」：
  1) 作品维度池 stat_label_pool/pool-*.json —— 每部作品 6~8 个贴合其世界观/能力体系的维度，每张卡取其中 4 个；
  2) 风格向维度按 card_id 散列到六种「角色倾向」（猛攻/智略/技巧/人际/坚韧/神秘），各取 2 个。
合起来正好六个，维度池相同时不同角色也会拿到不同组合与不同雷达形状。

用法：
    python tools/pack_build/gen_stat_labels.py            # 只生成 stat_labels_char.json
    python tools/pack_build/gen_stat_labels.py --apply    # 同时把六维写回各包 cards.json
"""
import argparse
import glob
import hashlib
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'pack_build'))

from build_pack import make_stats, make_total  # noqa: E402  复用同一套数值算法

POOL_DIR = os.path.join(ROOT, 'tools', 'pack_build', 'stat_label_pool')
OUT_JSON = os.path.join(ROOT, 'tools', 'pack_build', 'stat_labels_char.json')
PACK_ROOT = os.path.join(ROOT, 'web', 'static', 'pack', 'packs')
DEFAULT_LABELS = ['魅力', '实力', '智谋', '人气', '意志', '独特']

# 六种角色倾向：每张卡按 card_id 落到其中一组，用来补齐六维
PROFILES = [
    ['胆识', '爆发力', '耐力', '直觉', '压迫感', '气势'],
    ['洞察', '布局', '应变', '记忆', '计算', '谈判'],
    ['手法', '精细', '节奏', '专注', '手艺', '平衡'],
    ['亲和', '说服', '气场', '察言', '义气', '分寸'],
    ['韧性', '忍耐', '抗压', '恢复', '沉稳', '执念'],
    ['感知', '灵觉', '隐秘', '预兆', '静观', '通感'],
]

# 池子里的角色专属招式会被随机派给别的角色，统一换成体系化说法
NORMALIZE = {
    '写轮眼': '瞳术', '尾兽': '查克拉量', '影分身': '分身术', '二刀流': '双刀',
    '黄金精神': '觉悟', '波纹': '气功', '舞空术': '飞行', '仙豆': '补给',
    '流星拳': '拳技', '王之力': '王者', '纳萨力克': '据点', '小樱牌': '封印牌',
    '直死': '死线', '神之卡': '王牌', '魂之共识': '武器化', '鬼之笼手': '鬼手',
    '魔女时间': '时停', '反魔法': '灭魔', '螺旋力': '螺旋', '心之钥': '心灵',
}


def hnum(key, mod):
    return int(hashlib.md5(key.encode('utf-8')).hexdigest()[:8], 16) % mod


def load_pool():
    pool = {}
    for path in sorted(glob.glob(os.path.join(POOL_DIR, 'pool-*.json'))):
        with open(path, encoding='utf-8') as f:
            pool.update(json.load(f))
    return {w: list(dict.fromkeys(NORMALIZE.get(x, x) for x in ls)) for w, ls in pool.items()}


def rotate(items, card_id, k):
    """从 items 里稳定地取 k 个不重复项。"""
    n = len(items)
    if n == 0:
        return []
    if k >= n:
        return list(items)
    h = hnum(card_id, n * 977)
    start = h % n
    step = 1 + (h // n) % (n - 1) if n > 1 else 1
    seen, out = set(), []
    for i in range(n * 2):
        if len(out) >= k:
            break
        idx = (start + i * step) % n
        if idx in seen:
            continue
        seen.add(idx)
        out.append(items[idx])
    return out


def pick_labels(card_id, work_pool):
    labels = rotate(work_pool, card_id + ':w', 4) if work_pool else []
    seen = set(labels)
    start = hnum(card_id + ':p', len(PROFILES))
    for gi in list(range(start, len(PROFILES))) + list(range(start)):
        for x in rotate(PROFILES[gi], f'{card_id}:s{gi}', 3):
            if x in seen:
                continue
            labels.append(x)
            seen.add(x)
            if len(labels) >= 6:
                return labels
    for x in DEFAULT_LABELS:
        if len(labels) >= 6:
            break
        if x not in seen:
            labels.append(x)
            seen.add(x)
    return labels[:6]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true', help='把六维写回各包 cards.json')
    args = ap.parse_args()

    pool = load_pool()
    labels_by_card = {}
    missing = set()
    packs = sorted(glob.glob(os.path.join(PACK_ROOT, 'pack-*', 'cards.json')))
    changed = 0

    for path in packs:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        touched = False
        for card in data.get('cards', []):
            wid = card.get('work_id')
            work_pool = pool.get(wid)
            if not work_pool:
                missing.add(wid)
                continue
            picked = pick_labels(card['id'], work_pool)
            labels_by_card[card['id']] = picked
            if args.apply:
                stats = make_stats(card['id'], picked, card.get('rarity') or '普通')
                total = make_total(stats)
                if card.get('stats') != stats or card.get('total') != total:
                    card['stats'] = stats
                    card['total'] = total
                    touched = True
        if touched:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            changed += 1

    with open(OUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(labels_by_card, f, ensure_ascii=False, separators=(',', ':'))

    combos = len({tuple(v) for v in labels_by_card.values()})
    print(f'作品维度池 {len(pool)} 部，卡牌 {len(labels_by_card)} 张已分配六维，组合数 {combos}')
    if missing:
        print(f'缺少维度池的作品 {len(missing)} 部: {sorted(missing)[:20]}')
    if args.apply:
        print(f'已更新 {changed} 个 cards.json')
    return 0


if __name__ == '__main__':
    sys.exit(main())
