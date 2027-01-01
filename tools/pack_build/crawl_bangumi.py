# -*- coding: utf-8 -*-
"""从 Bangumi（bgm.tv）抓取作品的角色列表与立绘 —— 主数据源。

特点：中文角色名、主角/配角标注、覆盖动画/游戏/书籍/三次元全类型。

用法：
    python tools/pack_build/crawl_bangumi.py --works frieren,danganronpa --per-work 15
    python tools/pack_build/crawl_bangumi.py --type 游戏 --heat S,A --per-work 12
    python tools/pack_build/crawl_bangumi.py --type 动画 --region 日本 --workers 6

产出：
    tools/pack_build/.cache/chars_bgm/<work_id>.json
    tools/pack_build/.cache/img_bgm/<work_id>/<char_id>.jpg
"""
import argparse
import csv
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
WORKS_CSV = os.path.join(ROOT, 'docs', 'pack_game', 'works.csv')
CACHE = os.path.join(ROOT, 'tools', 'pack_build', '.cache')
UA = 'uselessrobot-pack/0.1 (https://github.com/SilverWind994/uselessrobot)'

# works.csv 的类型 -> Bangumi 条目类型
TYPE_MAP = {'书籍': 1, '动画': 2, '游戏': 4, '影视': 6,
            '小说': 1, '漫画': 1}
TYPE_MAP.update({'动画': 2, '游戏': 4, '小说': 1, '影视': 6})

_lock = threading.Lock()
_override = None


def load_override():
    """手动钉住匹配错误的作品：{'作品中文名': bangumi_subject_id}"""
    global _override
    if _override is None:
        path = os.path.join(os.path.dirname(__file__), 'bangumi_override.json')
        try:
            with open(path, encoding='utf-8') as f:
                _override = json.load(f)
        except Exception:
            _override = {}
    return _override


def api(path, body=None):
    url = 'https://api.bgm.tv' + path
    headers = {'User-Agent': UA}
    data = None
    if body is not None:
        data = json.dumps(body).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))


def search_work(title_cn, aliases, bgm_type, retries=3):
    """按中文名/原名搜索，优先完全匹配，其次取名字长度最接近的（避免「海贼王」命中「海贼王女」）。"""
    override = load_override().get(title_cn)
    if override:
        try:
            return api(f'/v0/subjects/{override}')
        except Exception:
            pass
    keywords = [k for k in (title_cn, (aliases or '').split('/')[0].strip()) if k]
    names = {title_cn}
    if aliases:
        names.update(x.strip() for x in aliases.replace('/', '|').replace('、', '|').split('|') if x.strip())

    best, best_score = None, 0
    for kw in keywords:
        for attempt in range(retries):
            try:
                res = api(f'/v0/search/subjects?limit=10',
                          {'keyword': kw, 'filter': {'type': [bgm_type]}})
                break
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    time.sleep(10 * (attempt + 1))
                    continue
                res = {}
                break
            except Exception:
                res = {}
                time.sleep(2)
        for d in (res or {}).get('data') or []:
            cn, jp = (d.get('name_cn') or '').strip(), (d.get('name') or '').strip()
            if cn in names or jp in names:
                return d
            score = 0
            for n in names:
                if cn and (n in cn or cn in n):
                    score = max(score, 2 if abs(len(cn) - len(n)) <= 2 else 1)
                if jp and (n in jp or jp in n):
                    score = max(score, 2 if abs(len(jp) - len(n)) <= 2 else 1)
            if score and (best is None or score > best_score):
                best, best_score = d, score
    return best


def download(url, dst):
    if os.path.exists(dst) and os.path.getsize(dst) > 2048:
        return True
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Referer': 'https://bgm.tv/'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                data = r.read()
            if len(data) < 2048:
                return False
            with open(dst, 'wb') as f:
                f.write(data)
            return True
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return False


def fetch_one(row, per_work, force=False):
    work_id = row['work_id']
    out_path = os.path.join(CACHE, 'chars_bgm', f'{work_id}.json')

    if os.path.exists(out_path) and not force:
        with open(out_path, encoding='utf-8') as f:
            n = len(json.load(f)['characters'])
        return f'跳过 {work_id}（已缓存 {n}）'

    bgm_type = TYPE_MAP.get(row['type'], 2)
    subject = search_work(row['title_cn'], row.get('aliases') or '', bgm_type)
    if not subject:
        return f'无结果 {work_id} ({row["title_cn"]})'

    try:
        raw_chars = api(f'/v0/subjects/{subject["id"]}/characters')
    except Exception as e:
        return f'角色接口失败 {work_id} {type(e).__name__}'
    time.sleep(0.4)

    # 主角优先，其次配角
    order = {'主角': 0, '配角': 1}
    raw_chars.sort(key=lambda c: order.get(c.get('relation') or '', 2))

    chars = []
    targets_list = []
    for c in raw_chars[:per_work]:
        imgs = c.get('images') or {}
        url = imgs.get('large') or imgs.get('medium') or imgs.get('grid')
        if not url:
            continue
        dst = os.path.join(CACHE, 'img_bgm', work_id, f'{c["id"]}.jpg')
        targets_list.append((c, dst, url))

    def _dl(item):
        c, dst, url = item
        return c, dst, download(url, dst)

    with ThreadPoolExecutor(max_workers=6) as pool:
        for c, dst, ok in pool.map(_dl, targets_list):
            if not ok:
                continue
            chars.append({
                'source_id': c['id'],
                'name': c.get('name') or '',
                'relation': c.get('relation') or '',
                'image': os.path.relpath(dst, ROOT).replace('\\', '/'),
            })

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump({
            'work_id': work_id,
            'title_cn': row['title_cn'],
            'type': row['type'],
            'heat': row['heat'],
            'source': 'bangumi',
            'subject_id': subject['id'],
            'subject_name': subject.get('name'),
            'subject_name_cn': subject.get('name_cn'),
            'characters': chars,
        }, f, ensure_ascii=False, indent=2)
    return f'OK {work_id}: {len(chars)} 个角色 <- {subject.get("name_cn") or subject.get("name")}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--works', default='')
    ap.add_argument('--type', default='')
    ap.add_argument('--region', default='')
    ap.add_argument('--heat', default='')
    ap.add_argument('--limit-works', type=int, default=0)
    ap.add_argument('--per-work', type=int, default=15)
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()

    with open(WORKS_CSV, encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    by_id = {r['work_id']: r for r in rows}

    if args.works:
        targets = [by_id[w] for w in args.works.split(',') if w in by_id]
    else:
        heats = [h.strip() for h in args.heat.split(',') if h.strip()]
        targets = [r for r in rows
                   if (not args.type or r['type'] == args.type)
                   and (not args.region or r['region'] == args.region)
                   and (not heats or r['heat'] in heats)]
    if args.limit_works:
        targets = targets[:args.limit_works]

    print(f'目标 {len(targets)} 部作品，每部上限 {args.per_work} 角色，并发 {args.workers}', flush=True)
    done = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(fetch_one, row, args.per_work, args.force): row for row in targets}
        for i, fut in enumerate(as_completed(futures), 1):
            try:
                msg = fut.result()
            except Exception as e:
                msg = f'异常 {type(e).__name__}: {e}'
            if msg.startswith('OK'):
                done += 1
            print(f'[{i}/{len(targets)}] {msg}', flush=True)
            time.sleep(0.3)
    print(f'完成：成功 {done}/{len(targets)}', flush=True)


if __name__ == '__main__':
    sys.exit(main())
