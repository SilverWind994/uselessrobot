#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""猜游戏 · 题库查询工具（本地网页版，零额外依赖）。

用法（仓库根目录执行）：
    python web/guess_query.py
    python web/guess_query.py --port 8765 --no-open

数据每次请求都实时读取 newbot/assets/game_guess/data.json，
以后重新生成/扩充游戏池子后，点页面右上角「刷新数据」即可看到最新内容，无需改本工具。
难度判定与 plugins/game_guess.py 的 _difficulty_pool 保持一致：
    简单 = 有 TGA / VGA / 金摇杆奖提名（award_nominee）
    普通 = 简单 + 销量 > 300 万 OR Steam 评测数 ≥ 10000
    困难 = 当前出题池（answer = true）
    超难 = 全部游戏
"""

import argparse
import json
import os
import re
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
DATA_PATH = os.path.join(_REPO, "newbot", "assets", "game_guess", "data.json")
_PLUGIN_PATH = os.path.join(_REPO, "newbot", "plugins", "game_guess.py")

_STATE = {"mtime_ns": None, "payload": None}
_LOCK = threading.Lock()


def _load_rules():
    """从插件的 game_guess.py 读取判定阈值，保证查询工具与机器人反馈规则同步"""
    rules = {"year_close": 3, "sales_ratio": 0.25, "steam_close": 5, "mc_close": 5}
    try:
        src = open(_PLUGIN_PATH, encoding="utf-8").read()
        for key, pat in (
            ("year_close", r"YEAR_CLOSE_DIFF\s*=\s*(\d+)"),
            ("sales_ratio", r"SALES_CLOSE_RATIO\s*=\s*([\d.]+)"),
            ("steam_close", r"STEAM_CLOSE_DIFF\s*=\s*(\d+)"),
            ("mc_close", r"MC_CLOSE_DIFF\s*=\s*(\d+)"),
        ):
            m = re.search(pat, src)
            if m:
                rules[key] = float(m.group(1)) if key == "sales_ratio" else int(m.group(1))
    except Exception:
        pass
    return rules


def _tier_info(g):
    tier_reasons = {}
    easy_reasons = []
    if g.get("award_nominee"):
        src = g.get("award_sources") or []
        easy_reasons.append("TGA / VGA / 金摇杆奖提名" + (f"（{'、'.join(src)}）" if src else ""))
    normal_reasons = []
    if g.get("award_nominee"):
        normal_reasons.append("奖项提名")
    if (g.get("sales") or 0) > 3:
        normal_reasons.append(f"销量 {g.get('sales')} 百万 > 300 万")
    if (g.get("steam_reviews") or 0) >= 10000:
        normal_reasons.append(f"Steam 评测数 {g.get('steam_reviews')} ≥ 10000")
    tier_reasons["easy"] = easy_reasons
    tier_reasons["normal"] = normal_reasons
    tier_reasons["hard"] = ["当前出题池（answer=true）"] if g.get("answer") else []
    tier_reasons["insane"] = ["全部游戏"]
    return tier_reasons


def _load_payload():
    st = os.stat(DATA_PATH)
    with _LOCK:
        if _STATE["mtime_ns"] == st.st_mtime_ns and _STATE["payload"] is not None:
            return _STATE["payload"]
        raw = json.load(open(DATA_PATH, encoding="utf-8"))
        games = raw.get("games", [])
        out = []
        counts = {"easy": 0, "normal": 0, "hard": 0, "insane": 0, "award": 0}
        platforms = {}
        genres = {}
        themes = {}
        developers = {}
        publishers = {}
        for g in games:
            reasons = _tier_info(g)
            item = dict(g)
            item["tier_reasons"] = reasons
            out.append(item)
            if reasons["easy"]:
                counts["easy"] += 1
            if reasons["normal"]:
                counts["normal"] += 1
            if reasons["hard"]:
                counts["hard"] += 1
            counts["insane"] += 1
            if g.get("award_nominee"):
                counts["award"] += 1
            for p in g.get("platforms") or []:
                platforms[p] = platforms.get(p, 0) + 1
            for x in g.get("genres") or []:
                genres[x] = genres.get(x, 0) + 1
            for x in g.get("themes") or []:
                themes[x] = themes.get(x, 0) + 1
            for x in g.get("developers") or []:
                developers[x] = developers.get(x, 0) + 1
            for x in g.get("publishers") or []:
                publishers[x] = publishers.get(x, 0) + 1
        data_stat = {
            "sales": sum(1 for g in games if g.get("sales") is not None),
            "steam_pct": sum(1 for g in games if g.get("steam_pct") is not None),
            "steam_reviews": sum(1 for g in games if g.get("steam_reviews") is not None),
            "metacritic": sum(1 for g in games if g.get("metacritic") is not None),
            "themes": sum(1 for g in games if g.get("themes")),
        }
        payload = {
            "meta": raw.get("meta") or {},
            "total": len(games),
            "counts": counts,
            "data_stat": data_stat,
            "platforms": sorted(platforms, key=lambda k: (-platforms[k], k)),
            "genres": sorted(genres, key=lambda k: (-genres[k], k)),
            "themes": sorted(themes, key=lambda k: (-themes[k], k)),
            "developers": sorted(developers, key=lambda k: (-developers[k], k)),
            "publishers": sorted(publishers, key=lambda k: (-publishers[k], k)),
            "data_mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)),
            "data_path": DATA_PATH,
            "rules": _load_rules(),
            "games": out,
        }
        _STATE["mtime_ns"] = st.st_mtime_ns
        _STATE["payload"] = payload
        return payload


HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>猜游戏 · 题库查询工具</title>
<style>
:root{
  --bg:#f4f6fb; --panel:#ffffff; --line:#e3e7f0; --text:#1c2333; --muted:#68718a;
  --accent:#4f6ef7; --accent-soft:#eef2ff;
  --easy:#1f9d55; --easy-bg:#e7f7ee;
  --normal:#0e8a8a; --normal-bg:#e2f5f5;
  --hard:#d97706; --hard-bg:#fdf1df;
  --insane:#c2410c; --insane-bg:#fdebe2;
  --yes:#15803d; --yes-bg:#e8f8ee; --yes-line:#8fd9ab;
  --no:#c81e1e; --no-bg:#feecec; --no-line:#f2a8a8;
  --or:#b45309; --or-bg:#fff4e0; --or-line:#f0c68a;
  --green:#1f9d55; --yellow:#d97706; --red:#dc2626; --gray:#94a3b8;
  --shadow:0 8px 28px rgba(28,35,51,.08);
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:"Microsoft YaHei","PingFang SC","Segoe UI",system-ui,sans-serif;font-size:14px}
button,input,select{font:inherit;color:inherit}
button{cursor:pointer}
.top{position:sticky;top:0;z-index:20;background:linear-gradient(180deg,#ffffff 0%,rgba(255,255,255,.94) 100%);border-bottom:1px solid var(--line);backdrop-filter:blur(8px)}
.top-inner{max-width:1560px;margin:0 auto;padding:14px 20px 10px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:10px;font-weight:800;font-size:19px;letter-spacing:.2px}
.brand .dot{width:30px;height:30px;border-radius:9px;background:linear-gradient(135deg,#4f6ef7,#8b5cf6);display:inline-flex;align-items:center;justify-content:center;color:#fff;font-size:16px}
.sub{color:var(--muted);font-size:12px;margin-top:2px}
.spacer{flex:1}
.meta-right{display:flex;align-items:center;gap:10px;color:var(--muted);font-size:12px;flex-wrap:wrap}
.btn{border:1px solid var(--line);background:#fff;border-radius:9px;padding:7px 12px;transition:.15s;white-space:nowrap}
.btn:hover{border-color:var(--accent);color:var(--accent);background:var(--accent-soft)}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}
.btn.primary:hover{background:#3f5ce6;color:#fff}
.chips{max-width:1560px;margin:0 auto;padding:0 20px 12px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.chip{border:1px solid var(--line);background:#fff;border-radius:999px;padding:6px 13px;display:inline-flex;gap:7px;align-items:center;transition:.15s;font-weight:600}
.chip small{font-weight:500;color:var(--muted)}
.chip:hover{border-color:#b9c4e8}
.chip.active{background:#1c2333;color:#fff;border-color:#1c2333}
.chip.active small{color:rgba(255,255,255,.75)}
.chip.t-easy.active{background:var(--easy);border-color:var(--easy)}
.chip.t-normal.active{background:var(--normal);border-color:var(--normal)}
.chip.t-hard.active{background:var(--hard);border-color:var(--hard)}
.chip.t-insane.active{background:var(--insane);border-color:var(--insane)}
.wrap{max-width:1560px;margin:0 auto;padding:16px 20px 40px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow);padding:14px;margin-bottom:14px}
/* 条件设置面板 */
.cond-head{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.cond-title{font-weight:800;font-size:15px}
.cond-sub{color:var(--muted);font-size:12px;margin-top:3px;line-height:1.55}
.cond-sub b.y{color:var(--yes)} .cond-sub b.n{color:var(--no)} .cond-sub b.o{color:var(--or)}
.cond-count{font-size:12px;color:var(--accent);font-weight:700;background:var(--accent-soft);padding:4px 9px;border-radius:999px}
.cond-section{margin-top:12px;padding-top:10px;border-top:1px dashed var(--line)}
.cond-section h4{margin:0 0 8px;font-size:12px;color:var(--muted);font-weight:700;letter-spacing:.3px}
.cond-section h4 small{font-weight:400;color:#98a2b8;margin-left:6px}
.range-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px}
.range-field{background:#fafbff;border:1px solid #eef1f8;border-radius:10px;padding:8px 10px}
.range-field label{display:block;font-size:11px;color:var(--muted);margin-bottom:5px;font-weight:700}
.range-row{display:flex;gap:6px;align-items:center}
.range-row input{width:100%;min-width:0;border:1px solid var(--line);border-radius:8px;padding:6px 8px;background:#fff;outline:none}
.range-row input:focus{border-color:var(--accent);box-shadow:0 0 0 2px rgba(79,110,247,.12)}
.range-row span{color:#b0b8cc}
.opt-grid{display:flex;flex-wrap:wrap;gap:7px}
.opt-chip{display:inline-flex;align-items:center;gap:6px;border:1.5px solid var(--line);background:#fff;border-radius:999px;padding:4px 6px 4px 11px;font-size:13px;transition:.12s;user-select:none}
.opt-chip:hover{border-color:#b9c4e8}
.opt-chip .marks{display:inline-flex;gap:2px}
.opt-chip .mark{display:inline-flex;width:21px;height:21px;border-radius:50%;align-items:center;justify-content:center;font-size:12px;font-weight:800;color:#b6bfd2;border:1px solid transparent;line-height:1;cursor:pointer}
.opt-chip .mark:hover{background:#f1f4fb;color:#5b657a}
.opt-chip[data-state="yes"]{border-color:var(--yes-line);background:var(--yes-bg);color:var(--yes);font-weight:700}
.opt-chip[data-state="yes"] .mark[data-mark="yes"]{background:var(--yes);color:#fff}
.opt-chip[data-state="no"]{border-color:var(--no-line);background:var(--no-bg);color:var(--no);font-weight:700}
.opt-chip[data-state="no"] .mark[data-mark="no"]{background:var(--no);color:#fff}
.opt-chip[data-state="or"]{border-color:var(--or-line);background:var(--or-bg);color:var(--or);font-weight:700}
.opt-chip[data-state="or"] .mark[data-mark="or"]{background:var(--or);color:#fff}
.dp-details{margin-top:12px;border-top:1px dashed var(--line);padding-top:10px}
.dp-details summary{cursor:pointer;color:var(--muted);font-size:12px;font-weight:700;user-select:none}
.dp-details summary:hover{color:var(--accent)}
.dp-cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:12px;margin-top:10px}
.dp-block{background:#fafbff;border:1px solid #eef1f8;border-radius:10px;padding:10px}
.dp-head{display:flex;gap:8px;align-items:center;margin-bottom:8px}
.dp-head span{font-size:12px;color:var(--muted);font-weight:700;white-space:nowrap}
.dp-head input{flex:1;min-width:0;border:1px solid var(--line);border-radius:8px;padding:6px 9px;background:#fff;outline:none}
.dp-head input:focus{border-color:var(--accent)}
.dp-empty{color:var(--muted);font-size:12px;padding:4px 2px}
/* 工具栏 + 表格 */
.toolbar{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.search{position:relative;flex:1;min-width:260px}
.search input{width:100%;padding:10px 36px 10px 36px;border:1.5px solid var(--line);border-radius:10px;outline:none;background:#fbfcff}
.search input:focus{border-color:var(--accent);box-shadow:0 0 0 3px rgba(79,110,247,.12)}
.search .ico{position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted)}
.search .kbd{position:absolute;right:10px;top:50%;transform:translateY(-50%);color:#9aa3b8;border:1px solid var(--line);border-radius:5px;padding:1px 6px;font-size:11px;background:#fff}
.ctl{display:flex;align-items:center;gap:6px;white-space:nowrap}
.ctl label{color:var(--muted);font-size:12px}
select{border:1px solid var(--line);border-radius:9px;padding:8px 9px;background:#fff;outline:none}
select:focus{border-color:var(--accent)}
.check{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);padding:7px 10px;border-radius:9px;background:#fff;white-space:nowrap;cursor:pointer;user-select:none}
.check input{accent-color:var(--accent)}
.summary{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin:0 2px 10px;color:var(--muted);font-size:12px}
.summary b{color:var(--text)}
.table-wrap{background:#fff;border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow);overflow:auto;max-height:calc(100vh - 260px)}
table{width:100%;border-collapse:collapse;min-width:1080px}
thead th{position:sticky;top:0;z-index:5;background:#f7f9fd;color:#46506a;text-align:left;font-size:12px;font-weight:700;padding:11px 10px;border-bottom:1px solid var(--line);white-space:nowrap;cursor:pointer;user-select:none}
thead th:hover{color:var(--accent)}
thead th .arrow{color:#a6b0c6;margin-left:3px;font-size:10px}
tbody td{padding:9px 10px;border-bottom:1px solid #f0f2f8;vertical-align:middle;white-space:nowrap}
tbody tr{cursor:pointer;transition:background .08s}
tbody tr:hover{background:#f7f9ff}
tbody tr:last-child td{border-bottom:none}
.name-cell{max-width:250px;white-space:normal;line-height:1.3}
.name-cell .cn{font-weight:700}
.name-cell .en{color:var(--muted);font-size:11px;margin-top:2px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:240px}
.badges{display:inline-flex;gap:4px;flex-wrap:wrap}
.badge{display:inline-block;padding:2px 7px;border-radius:999px;font-size:11px;font-weight:700;line-height:1.6}
.b-easy{background:var(--easy-bg);color:var(--easy)}
.b-normal{background:var(--normal-bg);color:var(--normal)}
.b-hard{background:var(--hard-bg);color:var(--hard)}
.b-insane{background:var(--insane-bg);color:var(--insane)}
.tag{display:inline-block;padding:2px 7px;border-radius:6px;background:#f1f4fb;color:#46506a;font-size:11px;margin:2px 3px 2px 0}
.tag.award{background:#f3ecff;color:#7c3aed}
.muted{color:var(--muted)}
.mono{font-variant-numeric:tabular-nums}
.pager{display:flex;align-items:center;justify-content:center;gap:8px;padding:14px 0 4px;flex-wrap:wrap}
.pager .btn{padding:5px 10px}
.pager .btn:disabled{opacity:.45;cursor:not-allowed}
.empty{padding:52px 20px;text-align:center;color:var(--muted)}
.empty .big{font-size:30px;margin-bottom:8px}
/* modal */
.mask{position:fixed;inset:0;background:rgba(17,24,39,.45);z-index:50;display:none;align-items:flex-start;justify-content:center;padding:42px 16px;overflow:auto}
.mask.open{display:flex}
.modal{width:min(880px,100%);background:#fff;border-radius:16px;box-shadow:0 24px 70px rgba(0,0,0,.28);overflow:hidden}
.modal-head{padding:18px 22px;background:linear-gradient(135deg,#f5f7ff,#ffffff);border-bottom:1px solid var(--line);display:flex;gap:12px;align-items:flex-start}
.modal-head h2{margin:0;font-size:22px;line-height:1.25}
.modal-head .en{color:var(--muted);font-size:13px;margin-top:4px}
.modal-close{margin-left:auto;border:none;background:#fff;border-radius:10px;width:34px;height:34px;font-size:18px;color:#667;box-shadow:0 1px 4px rgba(0,0,0,.1)}
.modal-close:hover{color:#dc2626}
.modal-body{padding:18px 22px 22px}
.sec{margin-bottom:18px}
.sec h3{margin:0 0 9px;font-size:13px;color:var(--muted);letter-spacing:.4px}
.tier-list{display:grid;gap:8px}
.tier-item{display:flex;gap:10px;align-items:flex-start;border:1px solid var(--line);border-radius:10px;padding:9px 11px;background:#fcfdff}
.tier-item.yes{border-color:#cfe8d9;background:#f7fdf9}
.tier-item.no{opacity:.62}
.tier-name{font-weight:800;white-space:nowrap;min-width:44px}
.tier-why{color:var(--muted);font-size:12px;line-height:1.5}
.kv{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:9px 16px}
.kv .k{font-size:11px;color:var(--muted);margin-bottom:2px}
.kv .v{font-size:13px;word-break:break-word}
.detail-actions{display:flex;gap:8px;margin-top:6px}
details.raw{margin-top:6px;border:1px dashed var(--line);border-radius:10px;padding:9px 12px;background:#fafbff}
details.raw summary{cursor:pointer;color:var(--muted);font-size:12px}
details.raw pre{white-space:pre-wrap;word-break:break-word;font-size:12px;margin:9px 0 0;max-height:280px;overflow:auto}
@media (max-width:720px){
  .top-inner{padding:10px 12px 8px}.chips{padding:0 12px 10px}.wrap{padding:12px 12px 28px}
  .modal-head h2{font-size:18px}.modal-body{padding:14px}
  .dp-cols{grid-template-columns:1fr}
}
</style>
</head>
<body>
<div class="top">
  <div class="top-inner">
    <div>
      <div class="brand"><span class="dot">🎮</span>猜游戏 · 题库查询工具</div>
      <div class="sub">实时读取 data.json · 难度规则与机器人「猜游戏」一致</div>
    </div>
    <div class="spacer"></div>
    <div class="meta-right">
      <span id="metaInfo">加载中…</span>
      <button class="btn" id="btnReset">重置全部</button>
      <button class="btn primary" id="btnRefresh">刷新数据</button>
    </div>
  </div>
  <div class="chips" id="tierChips"></div>
</div>

<div class="wrap">
  <div class="panel" id="condPanel">
    <div class="cond-head">
      <div>
        <div class="cond-title">🎯 条件设置 · 直接设范围 / 给选项打标记</div>
        <div class="cond-sub">
          每个选项可点 <b class="y">✓ 必须包含</b>（多个✓要全部满足）、<b class="n">✗ 排除</b>（不能包含）、<b class="o">△ 至少一个</b>（所有三角里满足任意一个即可）；再点一次取消，留空=不限。
          和上方难度按钮、搜索框同时生效。
        </div>
      </div>
      <div class="spacer"></div>
      <span class="cond-count" id="condCount" style="display:none"></span>
      <button class="btn" id="btnClearCond">清空条件</button>
    </div>

    <div class="cond-section">
      <h4>数值范围 <small>留空表示不限；填了范围则缺该数据的游戏会被排除</small></h4>
      <div class="range-grid">
        <div class="range-field"><label>发行年份</label><div class="range-row">
          <input id="r_yearMin" type="number" placeholder="起始年" min="1950" max="2035"><span>—</span>
          <input id="r_yearMax" type="number" placeholder="结束年" min="1950" max="2035"></div></div>
        <div class="range-field"><label>销量（百万份）</label><div class="range-row">
          <input id="r_salesMin" type="number" placeholder="最小" step="0.1" min="0"><span>—</span>
          <input id="r_salesMax" type="number" placeholder="最大" step="0.1" min="0"></div></div>
        <div class="range-field"><label>Steam 好评率（%）</label><div class="range-row">
          <input id="r_steamMin" type="number" placeholder="最低" min="0" max="100"><span>—</span>
          <input id="r_steamMax" type="number" placeholder="最高" min="0" max="100"></div></div>
        <div class="range-field"><label>Steam 评测数</label><div class="range-row">
          <input id="r_reviewsMin" type="number" placeholder="最少" min="0" step="100"><span>—</span>
          <input id="r_reviewsMax" type="number" placeholder="最多" min="0" step="100"></div></div>
        <div class="range-field"><label>Metacritic 评分</label><div class="range-row">
          <input id="r_mcMin" type="number" placeholder="最低" min="0" max="100"><span>—</span>
          <input id="r_mcMax" type="number" placeholder="最高" min="0" max="100"></div></div>
      </div>
    </div>

    <div class="cond-section">
      <h4>平台 <small>可标记 ✓必须 / ✗排除 / △至少一个</small></h4>
      <div class="opt-grid" id="opt-platforms"></div>
    </div>
    <div class="cond-section">
      <h4>类型 <small>可标记 ✓必须 / ✗排除 / △至少一个</small></h4>
      <div class="opt-grid" id="opt-genres"></div>
    </div>
    <div class="cond-section">
      <h4>题材 <small>可标记 ✓必须 / ✗排除 / △至少一个</small></h4>
      <div class="opt-grid" id="opt-themes"></div>
    </div>

    <details class="dp-details" id="dpDetails">
      <summary>开发商 / 发行商（可展开搜索并标记 ✓ / ✗ / △）</summary>
      <div class="dp-cols">
        <div class="dp-block">
          <div class="dp-head"><span>开发商</span>
            <input class="dp-search" data-field="developers" placeholder="输入开发商名称搜索（如 SNK、卡普空、任天堂）" autocomplete="off"></div>
          <div class="opt-grid" id="opt-developers"></div>
        </div>
        <div class="dp-block">
          <div class="dp-head"><span>发行商</span>
            <input class="dp-search" data-field="publishers" placeholder="输入发行商名称搜索（如 腾讯、索尼、SEGA）" autocomplete="off"></div>
          <div class="opt-grid" id="opt-publishers"></div>
        </div>
      </div>
    </details>
  </div>

  <div class="panel">
    <div class="toolbar">
      <div class="search">
        <span class="ico">🔍</span>
        <input id="q" type="search" autocomplete="off" placeholder="搜索中文名 / 英文名 / 别名 / 开发商 / 发行商…">
        <span class="kbd">/</span>
      </div>
      <label class="check"><input type="checkbox" id="awardOnly"> 仅奖项提名</label>
      <div class="ctl">
        <label>排序</label>
        <select id="sortBy">
          <option value="year">年份</option>
          <option value="sales">销量</option>
          <option value="steam_reviews">Steam评测数</option>
          <option value="steam_pct">Steam好评率</option>
          <option value="metacritic">Metacritic</option>
          <option value="name">中文名</option>
          <option value="sitelinks">维基语言数</option>
        </select>
        <select id="sortDir"><option value="desc">降序</option><option value="asc">升序</option></select>
      </div>
    </div>
  </div>

  <div class="summary">
    <div id="resultInfo">加载中…</div>
    <div class="ctl">
      <label>每页</label>
      <select id="pageSize">
        <option value="30">30</option>
        <option value="50" selected>50</option>
        <option value="100">100</option>
        <option value="200">200</option>
      </select>
      <span class="muted">点击任意一行查看完整数据与难度判定原因</span>
    </div>
  </div>

  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th data-sort="name">游戏 <span class="arrow"></span></th>
          <th>难度</th>
          <th data-sort="year">年份 <span class="arrow"></span></th>
          <th>平台</th>
          <th>类型</th>
          <th>题材</th>
          <th data-sort="sales">销量(百万) <span class="arrow"></span></th>
          <th data-sort="steam_pct">Steam <span class="arrow"></span></th>
          <th data-sort="metacritic">MC <span class="arrow"></span></th>
          <th>开发商 / 发行商</th>
        </tr>
      </thead>
      <tbody id="tbody"></tbody>
    </table>
    <div class="empty" id="emptyBox" style="display:none">
      <div class="big">🔍</div>
      <div>没有符合条件的游戏，试试放宽条件</div>
    </div>
  </div>
  <div class="pager" id="pager"></div>
</div>

<div class="mask" id="mask">
  <div class="modal" role="dialog" aria-modal="true">
    <div class="modal-head">
      <div>
        <h2 id="mName">—</h2>
        <div class="en" id="mEn"></div>
      </div>
      <button class="modal-close" id="mClose" title="关闭 (Esc)">✕</button>
    </div>
    <div class="modal-body">
      <div class="sec">
        <h3>难度判定（对应机器人里能出现的池子）</h3>
        <div class="tier-list" id="mTiers"></div>
      </div>
      <div class="sec">
        <h3>基础信息</h3>
        <div class="kv" id="mKv"></div>
      </div>
      <div class="sec">
        <h3>别名 / 奖项来源</h3>
        <div id="mAlias"></div>
        <div id="mAwards" style="margin-top:8px"></div>
      </div>
      <div class="detail-actions">
        <button class="btn" id="mCopy">复制中文名</button>
      </div>
      <details class="raw">
        <summary>查看原始 JSON 字段</summary>
        <pre id="mRaw"></pre>
      </details>
    </div>
  </div>
</div>

<script>
const TIER_META = {
  easy:   {label:'简单', cls:'b-easy', color:'var(--easy)'},
  normal: {label:'普通', cls:'b-normal', color:'var(--normal)'},
  hard:   {label:'困难', cls:'b-hard', color:'var(--hard)'},
  insane: {label:'超难', cls:'b-insane', color:'var(--insane)'}
};
const OPT_FIELDS = ['platforms', 'genres', 'themes', 'developers', 'publishers'];
const RANGE_FIELDS = ['year', 'sales', 'steam', 'reviews', 'mc'];
const RANGE_META = {
  year:    {label:'年份', min:'r_yearMin', max:'r_yearMax', field:'year'},
  sales:   {label:'销量', min:'r_salesMin', max:'r_salesMax', field:'sales'},
  steam:   {label:'Steam好评率', min:'r_steamMin', max:'r_steamMax', field:'steam_pct'},
  reviews: {label:'Steam评测数', min:'r_reviewsMin', max:'r_reviewsMax', field:'steam_reviews'},
  mc:      {label:'Metacritic', min:'r_mcMin', max:'r_mcMax', field:'metacritic'}
};

function emptyMarks() {
  const m = {};
  for (const f of OPT_FIELDS) m[f] = {};
  return m;
}
function emptyRanges() {
  const r = {};
  for (const k of RANGE_FIELDS) { r[k + 'Min'] = ''; r[k + 'Max'] = ''; }
  return r;
}

const state = {
  payload: null,
  games: [],
  cond: { ranges: emptyRanges(), marks: emptyMarks() },
  filters: {
    q: '', diff: 'all', awardOnly: false,
    sort: 'year', dir: 'desc', page: 1, pageSize: 50
  }
};

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const normSearch = (s) => String(s ?? '').toLowerCase().replace(/[\s\p{P}\p{S}]/gu, '');
const fmtNum = (v) => {
  if (v === null || v === undefined || v === '') return '';
  const n = Number(v);
  if (!isFinite(n)) return String(v);
  if (Math.abs(n - Math.round(n)) < 1e-9) return String(Math.round(n));
  return (Math.round(n * 100) / 100).toString();
};
const hasTier = (g, key) => {
  if (key === 'insane') return true;
  if (key === 'easy') return !!g.award_nominee;
  if (key === 'normal') return !!g.award_nominee || (g.sales || 0) > 3 || (g.steam_reviews || 0) >= 10000;
  if (key === 'hard') return !!g.answer;
  return false;
};
function badgeHtml(g) {
  const keys = ['easy', 'normal', 'hard', 'insane'].filter(k => hasTier(g, k));
  return '<span class="badges">' + keys.map(k =>
    `<span class="badge ${TIER_META[k].cls}">${TIER_META[k].label}</span>`).join('') + '</span>';
}

// ==================== 条件设置 ====================
function markOf(field, value) {
  return state.cond.marks[field][value] || '';
}
function setMark(field, value, mark) {
  const cur = markOf(field, value);
  if (cur === mark) delete state.cond.marks[field][value];
  else state.cond.marks[field][value] = mark;
  state.filters.page = 1;
  // 更新对应 chip 样式
  document.querySelectorAll(`.opt-chip[data-field="${field}"]`).forEach(ch => {
    if (ch.dataset.value === value) {
      const st = markOf(field, value);
      if (st) ch.dataset.state = st; else delete ch.dataset.state;
    }
  });
  render();
}
function chipHtml(field, value) {
  const st = markOf(field, value);
  return `<div class="opt-chip" data-field="${esc(field)}" data-value="${esc(value)}"${st ? ` data-state="${st}"` : ''} title="✓ 必须包含 / ✗ 排除 / △ 至少一个">
    <span class="opt-name">${esc(value)}</span>
    <span class="marks">
      <span class="mark" data-mark="yes" title="必须包含">✓</span>
      <span class="mark" data-mark="no" title="排除">✗</span>
      <span class="mark" data-mark="or" title="所有三角里至少有一个">△</span>
    </span>
  </div>`;
}
function renderSimpleOptions() {
  for (const field of ['platforms', 'genres', 'themes']) {
    const vals = state.payload[field] || [];
    $(`#opt-${field}`).innerHTML = vals.map(v => chipHtml(field, v)).join('');
  }
}
function renderDpOptions(field) {
  const p = state.payload;
  const all = p[field] || [];
  const input = document.querySelector(`.dp-search[data-field="${field}"]`);
  const kw = (input ? input.value : '').trim().toLowerCase();
  const selected = Object.keys(state.cond.marks[field]);
  let list = [];
  if (kw) {
    list = all.filter(v => String(v).toLowerCase().includes(kw)).slice(0, 40);
  } else {
    list = all.slice(0, 24);
  }
  for (const v of selected) if (!list.includes(v)) list.unshift(v);
  const box = $(`#opt-${field}`);
  if (!list.length) {
    box.innerHTML = '<div class="dp-empty">没有匹配的选项</div>';
    return;
  }
  box.innerHTML = list.map(v => chipHtml(field, v)).join('') +
    (!kw && all.length > list.length ? `<div class="dp-empty" style="width:100%">共 ${all.length} 个，输入名称可搜索更多</div>` : '');
}
function activeCondCount() {
  let n = 0;
  for (const k of Object.keys(state.cond.ranges)) {
    if (String(state.cond.ranges[k]).trim() !== '') n++;
  }
  for (const f of OPT_FIELDS) n += Object.keys(state.cond.marks[f]).length;
  return n;
}
function updateCondBadge(candCount) {
  const n = activeCondCount();
  const el = $('#condCount');
  if (!n) { el.style.display = 'none'; el.textContent = ''; return; }
  el.style.display = 'inline-block';
  el.textContent = `已设 ${n} 项条件` + (candCount !== undefined ? ` · 候选 ${candCount} 款` : '');
}
function inRange(val, minS, maxS) {
  if (minS === '' && maxS === '') return true;
  if (val === null || val === undefined || val === '') return false;
  const n = Number(val);
  if (!isFinite(n)) return false;
  if (minS !== '' && n < Number(minS)) return false;
  if (maxS !== '' && n > Number(maxS)) return false;
  return true;
}
function condMatch(g) {
  const r = state.cond.ranges;
  for (const k of RANGE_FIELDS) {
    const meta = RANGE_META[k];
    const mn = r[k + 'Min'], mx = r[k + 'Max'];
    if (String(mn).trim() !== '' || String(mx).trim() !== '') {
      if (!inRange(g[meta.field], String(mn).trim(), String(mx).trim())) return false;
    }
  }
  // 所有字段先检查 ✓ 和 ✗
  for (const f of OPT_FIELDS) {
    const marks = state.cond.marks[f];
    if (!Object.keys(marks).length) continue;
    const vals = new Set(g[f] || []);
    for (const [v, mk] of Object.entries(marks)) {
      if (mk === 'yes' && !vals.has(v)) return false;
      if (mk === 'no' && vals.has(v)) return false;
    }
  }
  // 所有 △ 选项跨字段合并：至少命中一个
  const ors = [];
  for (const f of OPT_FIELDS) {
    for (const [v, mk] of Object.entries(state.cond.marks[f])) {
      if (mk === 'or') ors.push([f, v]);
    }
  }
  if (ors.length) {
    let hit = false;
    for (const [f, v] of ors) {
      if ((g[f] || []).includes(v)) { hit = true; break; }
    }
    if (!hit) return false;
  }
  return true;
}

// ==================== 数据加载 ====================
async function loadData(keepPage) {
  try {
    const res = await fetch('/api/data?t=' + Date.now(), {cache: 'no-store'});
    const data = await res.json();
    state.payload = data;
    state.games = data.games;
    if (!keepPage) state.filters.page = 1;
    renderHeader();
    renderSimpleOptions();
    renderDpOptions('developers');
    renderDpOptions('publishers');
    render();
  } catch (e) {
    $('#resultInfo').textContent = '加载数据失败：' + e;
  }
}

function renderHeader() {
  const p = state.payload;
  const c = p.counts;
  $('#metaInfo').innerHTML = `共 <b>${p.total}</b> 款 · 数据更新于 ${esc(p.data_mtime)}`;
  const defs = [
    ['all', '全部', p.total, ''],
    ['easy', '简单', c.easy, 't-easy'],
    ['normal', '普通', c.normal, 't-normal'],
    ['hard', '困难', c.hard, 't-hard'],
    ['insane', '超难', c.insane, 't-insane']
  ];
  $('#tierChips').innerHTML = defs.map(([k, label, n, cls]) =>
    `<button class="chip ${cls} ${state.filters.diff === k ? 'active' : ''}" data-diff="${k}">
      ${label}<small>${n} 款</small></button>`).join('') +
    `<span class="muted" style="margin-left:6px;font-size:12px">简单=奖项提名；普通=简单+销量&gt;300万或Steam评测≥10000；困难=当前出题池；超难=全部（池子有重叠）</span>`;
  document.querySelectorAll('#tierChips .chip').forEach(btn => {
    btn.onclick = () => { state.filters.diff = btn.dataset.diff; state.filters.page = 1; renderHeader(); render(); };
  });
}

function matches(g) {
  const f = state.filters;
  if (f.diff !== 'all' && !hasTier(g, f.diff)) return false;
  if (f.awardOnly && !g.award_nominee) return false;
  if (f.q) {
    const hay = normSearch([g.name, g.name_en, g.id, ...(g.aliases || []), ...(g.developers || []), ...(g.publishers || []), ...(g.genres || []), ...(g.themes || [])].join(' '));
    for (const tok of f.q.split(/\s+/).map(normSearch).filter(Boolean)) {
      if (!hay.includes(tok)) return false;
    }
  }
  if (!condMatch(g)) return false;
  return true;
}

let _filteredCache = [];
let _filteredDirty = true;

function getFiltered() {
  if (!_filteredDirty) return _filteredCache;
  const list = state.games.filter(matches);
  const f = state.filters;
  const key = f.sort;
  const dir = f.dir === 'asc' ? 1 : -1;
  const val = (g) => {
    if (key === 'name') return (g.name || '').toLowerCase();
    if (key === 'year') return g.year ?? -9999;
    if (key === 'sitelinks') return g.sitelinks ?? -1;
    const v = g[key];
    return (v === null || v === undefined) ? -1 : v;
  };
  list.sort((a, b) => {
    const va = val(a), vb = val(b);
    if (typeof va === 'string' || typeof vb === 'string') {
      return String(va).localeCompare(String(vb), 'zh-CN') * dir;
    }
    if (va === vb) return (a.name || '').localeCompare(b.name || '', 'zh-CN');
    return (va - vb) * dir;
  });
  _filteredCache = list;
  _filteredDirty = false;
  return list;
}

function render() {
  _filteredDirty = true;
  if (!state.payload) return;
  const all = getFiltered();
  const f = state.filters;
  const total = all.length;
  const pages = Math.max(1, Math.ceil(total / f.pageSize));
  if (f.page > pages) f.page = pages;
  const start = (f.page - 1) * f.pageSize;
  const rows = all.slice(start, start + f.pageSize);
  $('#resultInfo').innerHTML = total
    ? `共筛选出 <b>${total}</b> 款，当前显示第 <b>${start + 1}-${Math.min(start + f.pageSize, total)}</b> 条`
    : '没有匹配结果';
  updateCondBadge(total);
  const tbody = $('#tbody');
  tbody.innerHTML = rows.map((g, i) => {
    const steam = (g.steam_pct !== null && g.steam_pct !== undefined)
      ? `${g.steam_pct}%${g.steam_reviews ? `<span class="muted" style="font-size:11px"> · ${g.steam_reviews >= 10000 ? (Math.round(g.steam_reviews / 1000) + 'k') : g.steam_reviews}</span>` : ''}`
      : (g.steam_reviews ? `<span class="muted">评测 ${g.steam_reviews}</span>` : '<span class="muted">—</span>');
    const gp = (g.platforms || []);
    const plats = gp.length > 2 ? `${gp.slice(0, 2).join(' / ')} <span class="muted">+${gp.length - 2}</span>` : (gp.join(' / ') || '—');
    const devpub = [ (g.developers || []).join(' / '), (g.publishers || []).join(' / ') ].filter(Boolean).join(' · ') || '—';
    return `<tr data-idx="${start + i}">
      <td class="name-cell"><div class="cn">${esc(g.name)}</div><div class="en">${esc(g.name_en || '')}</div></td>
      <td>${badgeHtml(g)}</td>
      <td class="mono">${g.year ?? '<span class="muted">—</span>'}</td>
      <td title="${esc(gp.join(' / '))}">${plats}</td>
      <td title="${esc((g.genres || []).join(' / '))}">${esc((g.genres || []).join(' / ') || '—')}</td>
      <td title="${esc((g.themes || []).join(' / '))}">${esc((g.themes || []).join(' / ') || '—')}</td>
      <td class="mono">${g.sales !== null && g.sales !== undefined ? fmtNum(g.sales) : '<span class="muted">—</span>'}</td>
      <td class="mono">${steam}</td>
      <td class="mono">${g.metacritic ?? '<span class="muted">—</span>'}</td>
      <td style="max-width:250px;overflow:hidden;text-overflow:ellipsis" title="${esc(devpub)}">${esc(devpub)}</td>
    </tr>`;
  }).join('');
  $('#emptyBox').style.display = total ? 'none' : 'block';
  tbody.querySelectorAll('tr').forEach(tr => {
    tr.onclick = () => openDetail(all[Number(tr.dataset.idx)]);
  });
  renderPager(total, pages);
  renderSortMarks();
}

function renderSortMarks() {
  document.querySelectorAll('thead th[data-sort]').forEach(th => {
    const k = th.dataset.sort;
    const arrow = th.querySelector('.arrow');
    arrow.textContent = (state.filters.sort === k) ? (state.filters.dir === 'asc' ? '▲' : '▼') : '';
  });
}

function renderPager(total, pages) {
  const cur = state.filters.page;
  const box = $('#pager');
  if (pages <= 1) { box.innerHTML = ''; return; }
  const btn = (p, label, dis) => `<button class="btn" data-p="${p}" ${dis ? 'disabled' : ''}>${label}</button>`;
  let nums = [];
  for (let p = 1; p <= pages; p++) {
    if (p === 1 || p === pages || Math.abs(p - cur) <= 2) nums.push(p);
  }
  nums = [...new Set(nums)].sort((a, b) => a - b);
  let html = btn(cur - 1, '‹ 上一页', cur <= 1);
  let last = 0;
  for (const p of nums) {
    if (p - last > 1) html += '<span class="muted">…</span>';
    html += `<button class="btn ${p === cur ? 'primary' : ''}" data-p="${p}">${p}</button>`;
    last = p;
  }
  html += btn(cur + 1, '下一页 ›', cur >= pages);
  box.innerHTML = html;
  box.querySelectorAll('button[data-p]').forEach(b => {
    b.onclick = () => {
      const p = Number(b.dataset.p);
      if (p >= 1 && p <= pages && p !== cur) {
        state.filters.page = p;
        render();
        document.querySelector('.table-wrap').scrollIntoView({behavior: 'smooth', block: 'start'});
      }
    };
  });
}

function openDetail(g) {
  $('#mName').textContent = g.name;
  $('#mEn').textContent = [g.name_en, g.name_ja, g.id].filter(Boolean).join(' · ');
  const tierOrder = ['easy', 'normal', 'hard', 'insane'];
  $('#mTiers').innerHTML = tierOrder.map(k => {
    const yes = hasTier(g, k);
    const reasons = (g.tier_reasons?.[k] || []);
    return `<div class="tier-item ${yes ? 'yes' : 'no'}">
      <div class="tier-name" style="color:${TIER_META[k].color}">${TIER_META[k].label}</div>
      <div class="tier-why">${yes
        ? (reasons.length ? esc(reasons.join('；')) : '符合该难度条件')
        : (k === 'hard' ? '不在当前出题池（answer=false），但超难/其他满足条件的难度仍会出'
                        : '不在该难度池中')}</div>
    </div>`;
  }).join('');
  const kv = [
    ['年份', g.year ?? '—'],
    ['平台', (g.platforms || []).join(' / ') || '—'],
    ['类型', (g.genres || []).join(' / ') || '—'],
    ['题材', (g.themes || []).join(' / ') || '—'],
    ['销量（百万份）', g.sales !== null && g.sales !== undefined ? fmtNum(g.sales) : '—'],
    ['Steam 好评率', g.steam_pct !== null && g.steam_pct !== undefined ? g.steam_pct + '%' : '—'],
    ['Steam 评测数', g.steam_reviews ?? '—'],
    ['Metacritic', g.metacritic ?? '—'],
    ['开发商', (g.developers || []).join(' / ') || '—'],
    ['发行商', (g.publishers || []).join(' / ') || '—'],
    ['系列', (g.series || []).join(' / ') || '—'],
    ['维基语言链接数', g.sitelinks ?? '—'],
  ];
  $('#mKv').innerHTML = kv.map(([k, v]) =>
    `<div><div class="k">${esc(k)}</div><div class="v">${esc(v)}</div></div>`).join('');
  const alias = g.aliases || [];
  $('#mAlias').innerHTML = `<div class="muted" style="font-size:12px;margin-bottom:4px">别名</div>` +
    (alias.length ? alias.map(a => `<span class="tag">${esc(a)}</span>`).join('') : '<span class="muted">无</span>');
  const awards = g.award_sources || [];
  $('#mAwards').innerHTML = `<div class="muted" style="font-size:12px;margin-bottom:4px">奖项提名</div>` +
    (g.award_nominee
      ? (awards.length ? awards.map(a => `<span class="tag award">${esc(a)}</span>`).join('') : '<span class="tag award">有提名（来源未细分）</span>')
      : '<span class="muted">无提名记录</span>');
  $('#mRaw').textContent = JSON.stringify(g, null, 2);
  $('#mCopy').dataset.name = g.name;
  $('#mask').classList.add('open');
  document.body.style.overflow = 'hidden';
}

function closeModal() {
  $('#mask').classList.remove('open');
  document.body.style.overflow = '';
}

function resetConditions() {
  state.cond = { ranges: emptyRanges(), marks: emptyMarks() };
  for (const k of Object.keys(state.cond.ranges)) {
    const el = document.getElementById('r_' + k);
    if (el) el.value = '';
  }
  document.querySelectorAll('.opt-chip').forEach(ch => { delete ch.dataset.state; });
  document.querySelectorAll('.dp-search').forEach(inp => { inp.value = ''; });
  renderDpOptions('developers');
  renderDpOptions('publishers');
  state.filters.page = 1;
  render();
}

function bind() {
  let timer = null;
  $('#q').addEventListener('input', (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      state.filters.q = e.target.value.trim();
      state.filters.page = 1;
      render();
    }, 120);
  });
  $('#awardOnly').addEventListener('change', (e) => {
    state.filters.awardOnly = e.target.checked; state.filters.page = 1; render();
  });
  $('#sortBy').addEventListener('change', (e) => {
    state.filters.sort = e.target.value; render();
  });
  $('#sortDir').addEventListener('change', (e) => {
    state.filters.dir = e.target.value; render();
  });
  $('#pageSize').addEventListener('change', (e) => {
    state.filters.pageSize = Number(e.target.value); state.filters.page = 1; render();
  });
  // 数值范围输入
  for (const k of RANGE_FIELDS) {
    for (const side of ['Min', 'Max']) {
      const id = 'r_' + k + side;
      const key = k + side;
      const el = document.getElementById(id);
      if (!el) continue;
      el.addEventListener('input', (e) => {
        state.cond.ranges[key] = e.target.value;
        state.filters.page = 1;
        render();
      });
    }
  }
  // 选项点击：✓ / ✗ / △
  $('#condPanel').addEventListener('click', (e) => {
    const mk = e.target.closest('.mark');
    if (!mk) return;
    const chip = mk.closest('.opt-chip');
    if (!chip) return;
    e.stopPropagation();
    setMark(chip.dataset.field, chip.dataset.value, mk.dataset.mark);
  });
  // 开发商 / 发行商搜索
  document.querySelectorAll('.dp-search').forEach(inp => {
    inp.addEventListener('input', () => renderDpOptions(inp.dataset.field));
  });
  $('#btnClearCond').addEventListener('click', resetConditions);
  document.querySelectorAll('thead th[data-sort]').forEach(th => {
    th.addEventListener('click', () => {
      const k = th.dataset.sort;
      if (state.filters.sort === k) {
        state.filters.dir = state.filters.dir === 'asc' ? 'desc' : 'asc';
      } else {
        state.filters.sort = k;
        state.filters.dir = (k === 'name') ? 'asc' : 'desc';
      }
      $('#sortBy').value = state.filters.sort;
      $('#sortDir').value = state.filters.dir;
      render();
    });
  });
  $('#btnReset').addEventListener('click', () => {
    state.filters = { q: '', diff: 'all', awardOnly: false, sort: 'year', dir: 'desc', page: 1, pageSize: 50 };
    state.cond = { ranges: emptyRanges(), marks: emptyMarks() };
    $('#q').value = '';
    $('#awardOnly').checked = false;
    $('#sortBy').value = 'year';
    $('#sortDir').value = 'desc';
    $('#pageSize').value = '50';
    for (const k of Object.keys(state.cond.ranges)) {
      const el = document.getElementById('r_' + k);
      if (el) el.value = '';
    }
    document.querySelectorAll('.dp-search').forEach(inp => { inp.value = ''; });
    renderHeader();
    renderSimpleOptions();
    renderDpOptions('developers');
    renderDpOptions('publishers');
    render();
  });
  $('#btnRefresh').addEventListener('click', () => {
    $('#btnRefresh').disabled = true;
    $('#btnRefresh').textContent = '刷新中…';
    loadData(true).finally(() => {
      $('#btnRefresh').disabled = false;
      $('#btnRefresh').textContent = '刷新数据';
    });
  });
  $('#mClose').addEventListener('click', closeModal);
  $('#mask').addEventListener('click', (e) => { if (e.target === $('#mask')) closeModal(); });
  $('#mCopy').addEventListener('click', async () => {
    const nm = $('#mCopy').dataset.name || '';
    try {
      await navigator.clipboard.writeText(nm);
      $('#mCopy').textContent = '已复制 ✓';
      setTimeout(() => { $('#mCopy').textContent = '复制中文名'; }, 1200);
    } catch (e) {
      $('#mCopy').textContent = '复制失败，请手动选中名称';
    }
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeModal();
    if (e.key === '/' && document.activeElement.tagName !== 'INPUT' && document.activeElement.tagName !== 'SELECT') {
      e.preventDefault(); $('#q').focus();
    }
  });
}

bind();
loadData();
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "GuessQuery/1.0"

    def log_message(self, fmt, *args):
        pass

    def _send(self, status, body, content_type):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            self._send(200, HTML, "text/html; charset=utf-8")
        elif path == "/api/data":
            try:
                payload = _load_payload()
                self._send(200, json.dumps(payload, ensure_ascii=False), "application/json; charset=utf-8")
            except Exception as e:
                self._send(500, json.dumps({"error": str(e)}, ensure_ascii=False),
                           "application/json; charset=utf-8")
        elif path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
        else:
            self._send(404, "not found", "text/plain; charset=utf-8")


def main():
    ap = argparse.ArgumentParser(description="猜游戏题库查询工具")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-open", action="store_true", help="不自动打开浏览器")
    args = ap.parse_args()

    if not os.path.exists(DATA_PATH):
        raise SystemExit(f"找不到题库数据：{DATA_PATH}")

    httpd = None
    for port in range(args.port, args.port + 10):
        try:
            httpd = ThreadingHTTPServer((args.host, port), Handler)
            break
        except OSError:
            continue
    if httpd is None:
        raise SystemExit("端口被占用，请用 --port 指定其它端口")

    url = f"http://{args.host}:{httpd.server_address[1]}/"
    print(f"猜游戏题库查询工具已启动：{url}")
    print(f"读取数据：{DATA_PATH}")
    print("按 Ctrl+C 停止")
    if not args.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
