# -*- coding: utf-8 -*-
"""抓取 AniList 各作品的全球热度（popularity），用于稀有度排序的全球知名度加权。

用法：
    python tools/pack_build/fetch_anilist_pop.py
产出：
    tools/pack_build/.cache/anilist_pop.json  {"<media_id>": popularity}
"""
import glob
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
CACHE = os.path.join(ROOT, 'tools', 'pack_build', '.cache')
OUT = os.path.join(CACHE, 'anilist_pop.json')
UA = 'uselessrobot-pack/0.1 (https://github.com/SilverWind994/uselessrobot)'

QUERY = 'query($ids:[Int]){Page(perPage:50){media(id_in:$ids){id popularity}}}'


def main():
    ids = set()
    for p in glob.glob(os.path.join(CACHE, 'chars', '*.json')):
        with open(p, encoding='utf-8') as f:
            d = json.load(f)
        if d.get('source') == 'anilist' and d.get('media_id'):
            ids.add(d['media_id'])

    pop = {}
    if os.path.exists(OUT):
        with open(OUT, encoding='utf-8') as f:
            pop = json.load(f)
    todo = sorted(i for i in ids if str(i) not in pop)
    print(f'待抓 {len(todo)} / {len(ids)}')

    for i in range(0, len(todo), 50):
        chunk = todo[i:i + 50]
        body = json.dumps({'query': QUERY, 'variables': {'ids': chunk}}).encode('utf-8')
        for attempt in range(4):
            try:
                req = urllib.request.Request('https://graphql.anilist.co', data=body,
                                             headers={'User-Agent': UA, 'Content-Type': 'application/json'})
                with urllib.request.urlopen(req, timeout=40) as r:
                    data = json.loads(r.read().decode('utf-8'))
                for m in data['data']['Page']['media']:
                    pop[str(m['id'])] = m.get('popularity') or 0
                break
            except Exception as e:
                if attempt == 3:
                    print('  失败', chunk[:3], type(e).__name__)
                time.sleep(3 * (attempt + 1))
        print(f'  {min(i + 50, len(todo))}/{len(todo)}', flush=True)
        time.sleep(1.2)

    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(pop, f, ensure_ascii=False, indent=1)
    print(f'完成：{len(pop)} 部作品有 AniList 热度')


if __name__ == '__main__':
    sys.exit(main())
