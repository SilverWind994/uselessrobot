# -*- coding: utf-8 -*-
"""从 AniList 抓取作品的角色列表与立绘。

用法：
    python tools/pack_build/crawl_anilist.py --works frieren,danganronpa --per-work 15
    python tools/pack_build/crawl_anilist.py --all-anime --limit-works 50

产出：
    tools/pack_build/.cache/chars/<work_id>.json   作品 -> 角色列表（含本地图片路径）
    tools/pack_build/.cache/img/<work_id>/<id>.jpg  角色立绘原图
"""
import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
WORKS_CSV = os.path.join(ROOT, 'docs', 'pack_game', 'works.csv')
CACHE = os.path.join(ROOT, 'tools', 'pack_build', '.cache')
API = 'https://graphql.anilist.co'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
      'Chrome/120.0 Safari/537.36')

QUERY = '''
query ($search: String, $type: MediaType, $perPage: Int) {
  Media(search: $search, type: $type) {
    id
    title { romaji native english }
    format
    characters(sort: [ROLE, RELEVANCE, ID], perPage: $perPage) {
      pageInfo { hasNextPage }
      nodes {
        id
        name { full native }
        image { large medium }
      }
    }
  }
}
'''


def gql(query, variables, retries=3):
    body = json.dumps({'query': query, 'variables': variables}).encode('utf-8')
    for attempt in range(retries):
        req = urllib.request.Request(API, data=body, headers={
            'User-Agent': UA, 'Content-Type': 'application/json', 'Accept': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = 30 * (attempt + 1)
                print(f'    限流，等待 {wait}s')
                time.sleep(wait)
                continue
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))


def download(url, dst):
    if os.path.exists(dst) and os.path.getsize(dst) > 1024:
        return True
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            data = r.read()
    except Exception as e:
        print(f'    下载失败 {type(e).__name__} {url[:60]}')
        return False
    if len(data) < 1024:
        return False
    with open(dst, 'wb') as f:
        f.write(data)
    return True


def pick_search_term(row):
    """优先用外文原名搜索，AniList 对原名匹配更准。"""
    return (row.get('aliases') or '').strip() or row['title_cn']


def crawl_work(row, per_work, force=False):
    work_id = row['work_id']
    out_path = os.path.join(CACHE, 'chars', f'{work_id}.json')
    if os.path.exists(out_path) and not force:
        print(f'  跳过（已缓存） {work_id}')
        return True

    term = pick_search_term(row)
    media = None
    for mtype in ('ANIME', 'MANGA'):
        try:
            res = gql(QUERY, {'search': term, 'type': mtype, 'perPage': per_work})
        except Exception as e:
            print(f'  查询异常 {work_id} {type(e).__name__}: {e}')
            return False
        media = (res.get('data') or {}).get('Media')
        if media and media.get('characters', {}).get('nodes'):
            break
        time.sleep(1.2)

    if not media or not media.get('characters', {}).get('nodes'):
        print(f'  无结果 {work_id} ({term})')
        return False

    chars = []
    for node in media['characters']['nodes']:
        if not node.get('image', {}).get('large'):
            continue
        url = node['image']['large']
        ext = '.png' if url.lower().endswith('.png') else '.jpg'
        dst = os.path.join(CACHE, 'img', work_id, f"{node['id']}{ext}")
        if not download(url, dst):
            continue
        chars.append({
            'source_id': node['id'],
            'name': node['name'].get('full') or '',
            'name_native': node['name'].get('native') or '',
            'image': os.path.relpath(dst, ROOT).replace('\\', '/'),
        })
        time.sleep(0.25)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump({
            'work_id': work_id,
            'title_cn': row['title_cn'],
            'type': row['type'],
            'heat': row['heat'],
            'source': 'anilist',
            'media_id': media['id'],
            'media_title': media['title'],
            'media_format': media.get('format'),
            'characters': chars,
        }, f, ensure_ascii=False, indent=2)
    print(f'  OK {work_id}: {len(chars)} 个角色')
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--works', default='', help='逗号分隔的 work_id')
    ap.add_argument('--type', default='', help='按类型过滤：动画/游戏/小说/影视')
    ap.add_argument('--region', default='', help='按地区过滤：日本/中国/美国…')
    ap.add_argument('--heat', default='', help='按热度过滤，逗号分隔：S,A')
    ap.add_argument('--limit-works', type=int, default=0)
    ap.add_argument('--per-work', type=int, default=15)
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()

    with open(WORKS_CSV, encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    by_id = {r['work_id']: r for r in rows}

    if args.works:
        targets = [by_id[w] for w in args.works.split(',') if w in by_id]
        missing = [w for w in args.works.split(',') if w not in by_id]
        if missing:
            print('未找到 work_id:', missing)
    else:
        heats = [h.strip() for h in args.heat.split(',') if h.strip()]
        targets = [r for r in rows
                   if (not args.type or r['type'] == args.type)
                   and (not args.region or r['region'] == args.region)
                   and (not heats or r['heat'] in heats)]
    if args.limit_works:
        targets = targets[:args.limit_works]

    print(f'目标 {len(targets)} 部作品，每部最多 {args.per_work} 个角色')
    ok = 0
    for i, row in enumerate(targets, 1):
        print(f'[{i}/{len(targets)}] {row["work_id"]} {row["title_cn"]}')
        if crawl_work(row, args.per_work, args.force):
            ok += 1
        time.sleep(1.0)
    print(f'完成：{ok}/{len(targets)}')


if __name__ == '__main__':
    sys.exit(main())
