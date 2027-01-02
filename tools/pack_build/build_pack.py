# -*- coding: utf-8 -*-
"""把抓取到的角色数据 + 立绘打包成内容包（雪碧图 + cards.json + manifest.json）。

用法：
    python tools/pack_build/build_pack.py --pack pack-001 --works frieren,danganronpa,bocchi_the_rock --cell 160x200

产出：
    web/static/pack/packs/pack-001/cards.json
    web/static/pack/packs/pack-001/sprite-01.webp ...
    web/static/pack/manifest.json
"""
import argparse
import csv
import glob
import hashlib
import json
import os
import sys

import numpy as np
from PIL import Image

try:
    import zhconv
except ImportError:
    zhconv = None

# 日文新字体里 zhconv 不处理的常用字
JP_MAP = str.maketrans({
    '黒': '黑', '沢': '泽', '浜': '滨', '広': '广', '辺': '边', '圏': '圈', '亜': '亚',
    '竜': '龙', '仏': '佛', '剣': '剑', '恵': '惠', '絵': '绘', '蛍': '萤', '桜': '樱',
    '縁': '缘', '鉄': '铁', '銭': '钱', '隣': '邻', '悪': '恶', '圧': '压', '変': '变',
    '実': '实', '対': '对', '戦': '战', '医': '医', '歩': '步', '歯': '齿', '髪': '发',
    '闘': '斗', '歴': '历', '説': '说', '読': '读', '売': '卖', '団': '团', '囲': '围',
    '壊': '坏', '軽': '轻', '雑': '杂', '臓': '脏', '児': '儿', '剤': '剂', '塩': '盐',
    '戸': '户', '徳': '德', '鍵': '键', '顔': '颜', '術': '术', '弾': '弹', '獣': '兽',
})


def to_simplified(name):
    if zhconv:
        name = zhconv.convert(name, 'zh-hans')
    return name.translate(JP_MAP)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
CACHE = os.path.join(ROOT, 'tools', 'pack_build', '.cache')
WORKS_CSV = os.path.join(ROOT, 'docs', 'pack_game', 'works.csv')
OUT_ROOT = os.path.join(ROOT, 'web', 'static', 'pack')
LABELS_JSON = os.path.join(ROOT, 'tools', 'pack_build', 'stat_labels.json')
CHAR_LABELS_JSON = os.path.join(ROOT, 'tools', 'pack_build', 'stat_labels_char.json')
NAMES_JSON = os.path.join(ROOT, 'tools', 'pack_build', 'name_cn.json')

DEFAULT_LABELS = ['魅力', '实力', '智谋', '人气', '意志', '独特']

# 稀有度（中文）与出现率，按热度给出不同的池内配比
RARITY_TABLE = {
    'S': [('普通', 48), ('稀有', 27), ('史诗', 15), ('辉煌', 5.5), ('传说', 3.5), ('璀璨', 1.0)],
    'A': [('普通', 58), ('稀有', 26), ('史诗', 11), ('辉煌', 3.5), ('传说', 1.2), ('璀璨', 0.2)],
    'B': [('普通', 70), ('稀有', 22), ('史诗', 6.5), ('辉煌', 1.4), ('传说', 0.1), ('璀璨', 0)],
    'C': [('普通', 84), ('稀有', 13), ('史诗', 3), ('辉煌', 0), ('传说', 0), ('璀璨', 0)],
}


def hnum(key, mod):
    """稳定哈希 -> 0..mod-1，保证同一角色每次生成结果一致。"""
    return int(hashlib.md5(key.encode('utf-8')).hexdigest()[:8], 16) % mod


def pick_rarity(card_id, heat, relation='', rank=99):
    table = RARITY_TABLE.get(heat, RARITY_TABLE['B'])
    primary = relation == '主角' and rank < 1
    if primary:
        table = RARITY_TABLE['S'] if heat in ('S', 'A') else RARITY_TABLE['A']
    total = sum(w for _, w in table)
    r = hnum(card_id, 10000) / 10000 * total
    acc = 0
    for label, w in table:
        acc += w
        if r < acc:
            picked = label
            break
    else:
        picked = table[0][0]
    # 主角保底：前两位主角不低于辉煌（S 级作品）或史诗
    if primary:
        floor = '辉煌' if heat == 'S' else '史诗'
        order = [x[0] for x in RARITY_TABLE['S']]
        if order.index(picked) < order.index(floor):
            picked = floor
    return picked


# 各稀有度的六维基准分：稀有度越高，整体数值越强
RARITY_BASE = {
    '普通': 48, '稀有': 58, '史诗': 68, '辉煌': 78, '传说': 86, '璀璨': 92,
}


def make_stats(card_id, labels, rarity='普通'):
    """六维数值：按稀有度给基准分，两个「招牌维度」再抬高，其余在基准附近浮动。"""
    base = RARITY_BASE.get(rarity, RARITY_BASE['普通'])
    strong = {hnum(f'{card_id}:strong', 6), hnum(f'{card_id}:strong2', 6)}
    stats = []
    for i, label in enumerate(labels):
        v = base + hnum(f'{card_id}:s{i}', 19) - 9              # 基准 ±9
        if i in strong:
            v += 14 + hnum(f'{card_id}:hi{i}', 8)               # 招牌维度 +14~21
        stats.append({'label': label, 'value': max(25, min(99, v))})
    return stats


def make_total(stats):
    """总评由六维均值换算，避免出现「六维不错但总评很低」的矛盾。"""
    if not stats:
        return 0
    return int(round(sum(s['value'] for s in stats) / len(stats) * 2))


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    return default


def _content_mask(img):
    """返回 (mask, bbox)：mask 为非背景像素，bbox 为 (x0, y0, x1, y1)。"""
    arr = np.asarray(img.convert('RGBA'))
    rgb = arr[:, :, :3].astype(np.int16)
    alpha = arr[:, :, 3]
    bg = rgb[2, 2]
    diff = np.abs(rgb - bg).sum(axis=2)
    mask = (diff > 34) & (alpha > 32)
    rows = np.where(mask.any(axis=1))[0]
    cols = np.where(mask.any(axis=0))[0]
    if len(rows) == 0 or len(cols) == 0:
        return None, None
    return mask, (int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1)


def crop_cover(img, cell_w, cell_h, anchor_y=0.28):
    """等比缩放后用 cover 裁切，纵向按 anchor_y 定位。"""
    img = img.convert('RGBA')
    sw, sh = img.size
    scale = max(cell_w / sw, cell_h / sh)
    nw, nh = max(cell_w, int(sw * scale + 0.5)), max(cell_h, int(sh * scale + 0.5))
    img = img.resize((nw, nh), Image.LANCZOS)
    left = (nw - cell_w) // 2
    top = int((nh - cell_h) * anchor_y)
    top = max(0, min(nh - cell_h, top))
    return img.crop((left, top, left + cell_w, top + cell_h))


def crop_card(img, cell_w, cell_h, anchor_y=0.28):
    """智能裁切：全身立绘取头肩特写，半身/头像走常规 cover。"""
    img = img.convert('RGBA')
    mask, bbox = _content_mask(img)
    if not bbox:
        return crop_cover(img, cell_w, cell_h, anchor_y)

    W, H = img.size
    x0, y0, x1, y1 = bbox
    bw, bh = x1 - x0, y1 - y0
    if bw <= 8 or bh <= 8:
        return crop_cover(img, cell_w, cell_h, anchor_y)

    ratio = bh / bw
    if ratio < 1.55:
        # 已经是半身或头像：只做轻微上移的 cover
        return crop_cover(img, cell_w, cell_h, min(anchor_y, 0.16))

    # 全身立绘：取顶部 42% 高度做头肩特写
    head_band = mask[y0:y0 + max(10, int(bh * 0.30)), x0:x1]
    xs = np.where(head_band.any(axis=0))[0]
    cx = x0 + ((xs[0] + xs[-1]) / 2 if len(xs) else bw / 2)
    crop_h = bh * 0.42
    crop_w = crop_h * cell_w / cell_h
    if crop_w > bw * 1.15:
        crop_w = bw * 1.15
        crop_h = crop_w * cell_h / cell_w
    left = int(round(cx - crop_w / 2))
    top = int(round(y0 - bh * 0.02))
    left = max(0, min(W - int(crop_w), left))
    top = max(0, min(H - int(crop_h), top))
    box = (left, top, left + int(crop_w), top + int(crop_h))
    return img.crop(box).resize((cell_w, cell_h), Image.LANCZOS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pack', default='pack-001')
    ap.add_argument('--works', required=True, help='逗号分隔的 work_id')
    ap.add_argument('--cell', default='160x200')
    ap.add_argument('--grid', default='10x10')
    ap.add_argument('--quality', type=int, default=52)
    ap.add_argument('--version', type=int, default=1)
    ap.add_argument('--anchor-y', type=float, default=0.28)
    ap.add_argument('--source', default='bangumi', choices=['bangumi', 'anilist'])
    args = ap.parse_args()

    chars_dir = os.path.join(CACHE, 'chars_bgm' if args.source == 'bangumi' else 'chars')

    cell_w, cell_h = (int(x) for x in args.cell.lower().split('x'))
    cols, rows = (int(x) for x in args.grid.lower().split('x'))
    per_sheet = cols * rows

    with open(WORKS_CSV, encoding='utf-8-sig', newline='') as f:
        works = {r['work_id']: r for r in csv.DictReader(f)}
    labels_map = load_json(LABELS_JSON, {})
    char_labels_map = load_json(CHAR_LABELS_JSON, {})
    names_map = load_json(NAMES_JSON, {})
    rarity_map = load_json(os.path.join(CACHE, 'rarity.json'), {})

    pack_dir = os.path.join(OUT_ROOT, 'packs', args.pack)
    os.makedirs(pack_dir, exist_ok=True)
    for old in glob.glob(os.path.join(pack_dir, 'sprite-*.webp')):
        os.remove(old)

    cards, missing, sheets = [], [], []
    sheet_no = 1
    canvas = None
    idx = 0

    for work_id in [w for w in args.works.split(',') if w]:
        work = works.get(work_id)
        if not work:
            print('未知 work_id:', work_id)
            continue
        cache_path = os.path.join(chars_dir, f'{work_id}.json')
        if not os.path.exists(cache_path):
            print('缺少缓存:', work_id)
            continue
        with open(cache_path, encoding='utf-8') as f:
            data = json.load(f)
        labels = labels_map.get(work_id, DEFAULT_LABELS)

        for rank, ch in enumerate(data['characters']):
            img_path = os.path.join(ROOT, ch['image'])
            if not os.path.exists(img_path):
                continue
            card_id = f"{work_id}_{ch['source_id']}"
            try:
                img = Image.open(img_path)
            except Exception:
                missing.append(card_id)
                continue

            if canvas is None:
                canvas = Image.new('RGBA', (cell_w * cols, cell_h * rows), (0, 0, 0, 0))
            col, row = idx % cols, idx // cols
            tile = crop_card(img, cell_w, cell_h, args.anchor_y)
            canvas.paste(tile, (col * cell_w, row * cell_h))

            name_cn = names_map.get(card_id) or ch.get('name') or ch.get('name_native') or ''
            name_cn = to_simplified(name_cn)
            rarity = rarity_map.get(card_id) \
                or pick_rarity(card_id, work['heat'], ch.get('relation') or '', rank)
            card_stats = make_stats(card_id, char_labels_map.get(card_id) or labels, rarity)
            cards.append({
                'id': card_id,
                'name': name_cn,
                'source': work['title_cn'],
                'work_id': work_id,
                'rarity': rarity,
                'stats': card_stats,
                'total': make_total(card_stats),
                'image': {'sprite': f'sprite-{sheet_no:02d}.webp', 'col': col, 'row': row},
            })
            idx += 1

            if idx % per_sheet == 0:
                path = os.path.join(pack_dir, f'sprite-{sheet_no:02d}.webp')
                canvas.convert('RGB').save(path, 'WEBP', quality=args.quality, method=5)
                sheets.append(path)
                canvas, sheet_no = None, sheet_no + 1

    if canvas is not None and idx % per_sheet != 0:
        path = os.path.join(pack_dir, f'sprite-{sheet_no:02d}.webp')
        canvas.convert('RGB').save(path, 'WEBP', quality=args.quality, method=5)
        sheets.append(path)

    with open(os.path.join(pack_dir, 'cards.json'), 'w', encoding='utf-8') as f:
        json.dump({'pack': args.pack, 'cards': cards}, f, ensure_ascii=False, indent=1)

    size = sum(os.path.getsize(p) for p in sheets)
    manifest_path = os.path.join(OUT_ROOT, 'manifest.json')
    manifest = load_json(manifest_path, {'latest': 0, 'packs': []})
    manifest['packs'] = [p for p in manifest['packs'] if p['id'] != args.pack]
    manifest['packs'].append({
        'id': args.pack, 'version': args.version, 'cards': len(cards), 'size': size,
    })
    manifest['packs'].sort(key=lambda p: p['id'])
    manifest['latest'] = max([p['version'] for p in manifest['packs']] or [0])
    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print(f'卡牌 {len(cards)} 张，雪碧图 {len(sheets)} 张，共 {size / 1024:.0f} KB')
    for p in sheets:
        print('  ', os.path.basename(p), f'{os.path.getsize(p) / 1024:.0f} KB')
    if missing:
        print('图片损坏跳过:', missing)


if __name__ == '__main__':
    sys.exit(main())
