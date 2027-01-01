# -*- coding: utf-8 -*-
"""角色中文名工具：导出待翻译名单、合并翻译结果。

用法：
    python tools/pack_build/names.py --dump 40        # 每批 40 个角色，导出到 .cache/names_batches/
    python tools/pack_build/names.py --merge           # 合并 .cache/names_done/*.json 到 name_cn.json
    python tools/pack_build/names.py --stat            # 统计还有多少角色没有中文名
"""
import argparse
import glob
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
CACHE = os.path.join(ROOT, 'tools', 'pack_build', '.cache')
NAMES_JSON = os.path.join(ROOT, 'tools', 'pack_build', 'name_cn.json')
BATCH_DIR = os.path.join(CACHE, 'names_batches')
DONE_DIR = os.path.join(CACHE, 'names_done')

KANA = re.compile(r'[\u3040-\u30ff]')
LATIN = re.compile(r'[A-Za-z]')


def need_translate(name):
    return bool(KANA.search(name) or LATIN.search(name))


def load_map(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def iter_chars(chars_dir):
    for p in glob.glob(os.path.join(chars_dir, '*.json')):
        with open(p, encoding='utf-8') as f:
            yield json.load(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dump', type=int, default=0, help='每批角色数，导出待翻译名单')
    ap.add_argument('--merge', action='store_true', help='合并翻译结果')
    ap.add_argument('--stat', action='store_true', help='统计待翻译数量')
    ap.add_argument('--source', default='bangumi', choices=['bangumi', 'anilist'])
    args = ap.parse_args()

    chars_dir = os.path.join(CACHE, 'chars_bgm' if args.source == 'bangumi' else 'chars')
    names = load_map(NAMES_JSON)

    todo = []
    for data in iter_chars(chars_dir):
        work_id = data['work_id']
        for c in data['characters']:
            card_id = f"{work_id}_{c['source_id']}"
            if card_id in names:
                continue
            if need_translate(c['name']):
                todo.append({'card_id': card_id, 'work': data['title_cn'], 'raw': c['name']})

    if args.stat or (not args.dump and not args.merge):
        print(f'角色总数待译 {len(todo)}，已映射 {len(names)}')

    if args.dump:
        os.makedirs(BATCH_DIR, exist_ok=True)
        size = max(1, args.dump)
        n = 0
        for i in range(0, len(todo), size):
            n += 1
            path = os.path.join(BATCH_DIR, f'batch_{n:03d}.json')
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(todo[i:i + size], f, ensure_ascii=False, indent=1)
        print(f'导出 {n} 个批次到 {os.path.relpath(BATCH_DIR, ROOT)}')

    if args.merge:
        added = 0
        for p in glob.glob(os.path.join(DONE_DIR, '*.json')):
            data = load_map(p)
            for k, v in data.items():
                if isinstance(v, str) and v.strip() and k not in names:
                    names[k] = v.strip()
                    added += 1
        with open(NAMES_JSON, 'w', encoding='utf-8') as f:
            json.dump(dict(sorted(names.items())), f, ensure_ascii=False, indent=1)
        print(f'合并新增 {added}，合计 {len(names)}')


if __name__ == '__main__':
    sys.exit(main())
