# -*- coding: utf-8 -*-
"""把已抓取的全部作品批量打成多个内容包。

用法：
    python tools/pack_build/build_all.py                 # 每包约 100 张
    python tools/pack_build/build_all.py --cards 100 --type 动画
    python tools/pack_build/build_all.py --dry-run       # 只看分组，不实际生成
"""
import argparse
import csv
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
CACHE = os.path.join(ROOT, 'tools', 'pack_build', '.cache')
WORKS_CSV = os.path.join(ROOT, 'docs', 'pack_game', 'works.csv')
BUILD = os.path.join(ROOT, 'tools', 'pack_build', 'build_pack.py')

HEAT_ORDER = {'S': 0, 'A': 1, 'B': 2, 'C': 3}
TYPE_ORDER = {'动画': 0, '游戏': 1, '小说': 2, '影视': 3}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cards', type=int, default=100, help='每个内容包的目标卡数')
    ap.add_argument('--works-per-pack', type=int, default=0, help='按作品数分包（优先于 --cards）')
    ap.add_argument('--type', default='')
    ap.add_argument('--start', type=int, default=1, help='起始包号')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    with open(WORKS_CSV, encoding='utf-8-sig', newline='') as f:
        works = {r['work_id']: r for r in csv.DictReader(f)}

    items = []
    for fn in os.listdir(os.path.join(CACHE, 'chars_bgm')):
        if not fn.endswith('.json'):
            continue
        with open(os.path.join(CACHE, 'chars_bgm', fn), encoding='utf-8') as f:
            d = json.load(f)
        w = works.get(d['work_id'])
        if not w or (args.type and w['type'] != args.type):
            continue
        n = len(d['characters'])
        if n:
            items.append((w, n))

    items.sort(key=lambda x: (TYPE_ORDER.get(x[0]['type'], 9), HEAT_ORDER.get(x[0]['heat'], 9), x[0]['title_cn']))
    print(f'可用作品 {len(items)} 部，角色合计 {sum(n for _, n in items)}')

    groups, cur, cur_cards = [], [], 0
    for w, n in items:
        if args.works_per_pack:
            if len(cur) >= args.works_per_pack:
                groups.append(cur)
                cur, cur_cards = [], 0
        elif cur and cur_cards + n > args.cards:
            groups.append(cur)
            cur, cur_cards = [], 0
        cur.append(w['work_id'])
        cur_cards += n
    if cur:
        groups.append(cur)

    print(f'计划生成 {len(groups)} 个内容包')
    for i, g in enumerate(groups, args.start):
        total = sum(n for w, n in items if w['work_id'] in g)
        print(f'  pack-{i:03d}: {len(g)} 部作品 / {total} 张卡')

    if args.dry_run:
        return 0

    for i, g in enumerate(groups, args.start):
        pack = f'pack-{i:03d}'
        print(f'== 生成 {pack}', flush=True)
        cmd = [sys.executable, BUILD, '--pack', pack, '--works', ','.join(g)]
        r = subprocess.run(cmd, cwd=ROOT)
        if r.returncode != 0:
            print(f'{pack} 失败', flush=True)
            return r.returncode
    return 0


if __name__ == '__main__':
    sys.exit(main())
