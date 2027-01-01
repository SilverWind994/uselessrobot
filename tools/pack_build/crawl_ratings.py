# -*- coding: utf-8 -*-
"""抓取每部作品的 Bangumi 评分与收藏量，作为稀有度排序的人气依据。

用法：
    python tools/pack_build/crawl_ratings.py --workers 6
产出：
    tools/pack_build/.cache/ratings.json  {"<work_id>": {"subject_id":..,"score":..,"total":..,"rank":..}}
"""
import argparse
import glob
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
CACHE = os.path.join(ROOT, 'tools', 'pack_build', '.cache')
OUT = os.path.join(CACHE, 'ratings.json')
UA = 'uselessrobot-pack/0.1 (https://github.com/SilverWind994/uselessrobot)'


def fetch(sid):
    req = urllib.request.Request(f'https://api.bgm.tv/v0/subjects/{sid}',
                                 headers={'User-Agent': UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(8 * (attempt + 1))
                continue
            return None
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=6)
    args = ap.parse_args()

    targets = {}
    for p in glob.glob(os.path.join(CACHE, 'chars_bgm', '*.json')):
        with open(p, encoding='utf-8') as f:
            d = json.load(f)
        sid = d.get('subject_id')
        if sid and d.get('source') == 'bangumi':
            targets[d['work_id']] = sid

    ratings = {}
    if os.path.exists(OUT):
        with open(OUT, encoding='utf-8') as f:
            ratings = json.load(f)
    todo = {k: v for k, v in targets.items() if k not in ratings}
    print(f'待抓 {len(todo)} / {len(targets)}，并发 {args.workers}', flush=True)

    def job(item):
        wid, sid = item
        data = fetch(sid)
        if not data:
            return wid, None
        rating = data.get('rating') or {}
        return wid, {
            'subject_id': sid,
            'name_cn': data.get('name_cn') or data.get('name'),
            'score': rating.get('score') or 0,
            'total': rating.get('total') or 0,
            'rank': rating.get('rank') or 0,
            'collection': (data.get('collection') or {}).get('collect') or 0,
        }

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for i, (wid, info) in enumerate(pool.map(job, list(todo.items())), 1):
            if info:
                ratings[wid] = info
            if i % 50 == 0:
                print(f'  {i}/{len(todo)}', flush=True)
                with open(OUT, 'w', encoding='utf-8') as f:
                    json.dump(ratings, f, ensure_ascii=False, indent=1)

    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(ratings, f, ensure_ascii=False, indent=1)
    print(f'完成：{len(ratings)} 部作品有评分数据')


if __name__ == '__main__':
    sys.exit(main())
