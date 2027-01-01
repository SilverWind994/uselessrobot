# -*- coding: utf-8 -*-
"""多源交叉核对：比较多源抓取结果，标出可疑作品。

用法：
    python tools/pack_build/crosscheck.py            # 只出报告
    python tools/pack_build/crosscheck.py --fix      # 额外把 AniList 数据补进缺失作品
"""
import argparse
import csv
import json
import os
import re
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
CACHE = os.path.join(ROOT, 'tools', 'pack_build', '.cache')
WORKS_CSV = os.path.join(ROOT, 'docs', 'pack_game', 'works.csv')
REPORT = os.path.join(CACHE, 'crosscheck.csv')


def load_dir(name):
    d = os.path.join(CACHE, name)
    out = {}
    if not os.path.isdir(d):
        return out
    for fn in os.listdir(d):
        if not fn.endswith('.json'):
            continue
        try:
            with open(os.path.join(d, fn), encoding='utf-8') as f:
                data = json.load(f)
            out[data['work_id']] = data
        except Exception:
            continue
    return out


def similar(a, b):
    if not a or not b:
        return False
    if a in b or b in a:
        return True
    # 去掉标点后比较前 3 个字
    ta = ''.join(ch for ch in a if ch.isalnum())
    tb = ''.join(ch for ch in b if ch.isalnum())
    return bool(ta[:3]) and (ta[:3] in tb or tb[:3] in ta)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fix', action='store_true', help='用 AniList 补齐 Bangumi 缺失的作品')
    args = ap.parse_args()

    with open(WORKS_CSV, encoding='utf-8-sig', newline='') as f:
        works = list(csv.DictReader(f))
    bgm = load_dir('chars_bgm')
    ani = load_dir('chars')

    rows, bad, fixed = [], [], 0
    for w in works:
        wid, title = w['work_id'], w['title_cn']
        b = bgm.get(wid)
        a = ani.get(wid)
        b_cnt = len(b['characters']) if b else -1
        a_cnt = len(a['characters']) if a else -1
        b_name = (b.get('subject_name_cn') or b.get('subject_name')) if b else ''
        a_name = (a.get('media_title') or {}).get('romaji') if a else ''

        flag = []
        if b is None:
            flag.append('无Bangumi')
        elif b_cnt == 0:
            flag.append('Bangumi0角色')
        elif b_cnt < 3:
            flag.append('角色过少')
        if b and b_name and not similar(title, b_name):
            flag.append('标题不符')
        if a is not None and b is not None and a_cnt > 0 and b_cnt > 0:
            if abs(a_cnt - b_cnt) >= max(6, b_cnt):
                flag.append('两源数量差大')
        if a is not None and a_name and re.search(r'[\u4e00-\u9fff]', a_name):
            # 仅当 AniList 条目名也是中文时才比对（罗马字与中文标题不可比）
            alias = w.get('aliases') or ''
            if not similar(alias, a_name):
                flag.append('AniList标题不符')

        rows.append([wid, title, w['type'], w['heat'], b_name, b_cnt, a_name, a_cnt, '/'.join(flag)])
        if flag:
            bad.append((wid, title, b_name, b_cnt, a_cnt, '/'.join(flag)))

    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, 'w', encoding='utf-8-sig', newline='') as f:
        wr = csv.writer(f)
        wr.writerow(['work_id', 'title_cn', 'type', 'heat', 'bangumi条目', 'bangumi角色数',
                     'anilist条目', 'anilist角色数', '问题'])
        wr.writerows(rows)

    total = len(works)
    have_b = sum(1 for r in rows if r[5] >= 0)
    have_b_ok = sum(1 for r in rows if r[5] > 0)
    print(f'作品总数 {total}')
    print(f'Bangumi 覆盖 {have_b}，其中有角色 {have_b_ok}')
    print(f'AniList 覆盖 {sum(1 for r in rows if r[7] >= 0)}')
    print(f'可疑 {len(bad)} 项，报告：{os.path.relpath(REPORT, ROOT)}')
    for b in bad[:25]:
        print('  ', b)

    if args.fix:
        os.makedirs(os.path.join(CACHE, 'chars_bgm'), exist_ok=True)
        for wid, title, _, _, a_cnt, flags in bad:
            if '无Bangumi' in flags or 'Bangumi0角色' in flags:
                a = ani.get(wid)
                if a and a['characters']:
                    dst = os.path.join(CACHE, 'chars_bgm', f'{wid}.json')
                    a2 = dict(a, source='anilist', note='由 AniList 补齐')
                    with open(dst, 'w', encoding='utf-8') as f:
                        json.dump(a2, f, ensure_ascii=False, indent=2)
                    fixed += 1
        print(f'已用 AniList 补齐 {fixed} 部')


if __name__ == '__main__':
    sys.exit(main())
