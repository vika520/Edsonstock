#!/usr/bin/env python
"""STH 成本基础模型 · A 股筹码衰减版（前复权 + 解析均值 + 等权净值篮子）。

模型
----
筹码衰减马尔可夫链（复刻 BTC STH Cost Basis 思路）：
  chips_t(p) = chips_{t-1}(p) × (1 − turnover_t) + new_t(p)
  new_t(p)：当日 [low, high] 三角分布，峰=收盘价（近似 VWAP，已披露）
  解析性质：三角分布均值 μ_t = (low + close + high) / 3；标量衰减 (1−turnover)
           不改变各历史层均价，故只需跟踪最近 max(N)=100 层的 (s0, μ, weight)，
           与 200-bin 离散网格数值等价且速度提升 ~1000×。
  STH_t(N) = 最近 N 日新增筹码层的加权均价
  turnover_t = 原始成交量(股) / 自由流通股本（东财 RPT_VALUEANALYSIS_DET 日频，2018-06 起）

除权处理
--------
采用腾讯前复权日线（qfq）：OHLC 已做送转与分红前复权，而成交量 V 仍为原始未复权手数
（V×100 与东财原始自由流通股本 FREE_SHARES_A 量纲完全一致），既避免除权缺口又杜绝
限售解禁误判为送转。

标的（5 个）
------------
  300750 宁德时代 / 600519 贵州茅台（单股验证）
  hs300top / cybtop / kcbtop：等权 15 只流动性代表股的日收益率链式净值合成（基期=100）

通道与检验
----------
  spread = close − STH(80)；250/500 日滚动均值 ± [0.5,1,1.5,2]σ
  burn-in：前 500 交易日置空不参与通道与检验
  因果检验：spread ≤ mean−2σ 首次进入（20 交易日冷却去重）、其后 20/60 日 vs 全样本基准

用法
----
  python fetch_sth.py --full          # 全量重建（单股 + 3 个篮子，~15-30 秒）
  python fetch_sth.py --incremental   # 每日盘后（单股 + 篮子均全量刷新或保留旧篮子）
"""
import argparse
import datetime as dt
import json
import math
import os
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
OUT = os.path.join(DATA, "sth.json")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
TX_HOSTS = ["web.ifzq.gtimg.cn", "ifzq.gtimg.cn"]
TX_QFQ = "https://{}/appstock/app/fqkline/get?param={},day,{},{},2000,qfq"

BURN_IN = 500
HORIZONS = (60, 80, 100)
MAX_H = max(HORIZONS)
N_MAIN = 80
WINDOWS = (250, 500)
CHANNELS = (0.5, 1.0, 1.5, 2.0)
ENTRY_COOLDOWN = 20  # -2σ 首次进入去重冷却期（交易日），避免重叠样本夸大二项检验显著性

TARGETS = [
    ("300750", "宁德时代"),
    ("600519", "贵州茅台"),
    ("hs300top", "沪深300篮子·等权15只（代理）"),
    ("cybtop", "创业板篮子·等权15只（代理 399006）"),
    ("kcbtop", "科创板篮子·等权15只（代理 科创50）"),
]
BASKET_HS300 = [
    "600519", "300750", "601318", "600036", "000858", "601888", "000333",
    "600900", "603288", "300760", "600276", "601012", "000568", "600030",
    "601166",
]
BASKET_CYB = [
    "300750", "300059", "300760", "300124", "300015", "300274", "300122",
    "300014", "300003", "300347", "300413", "300433", "300529", "300628",
    "300896",
]
BASKET_KCB = [
    "688981", "688041", "688256", "688111", "688008", "688012", "688036",
    "688185", "688126", "688202", "688363", "688599", "688772", "688082",
    "688396",
]

FETCH_WORKERS = 6


def log(msg):
    print("[%s] %s" % (dt.datetime.now().strftime("%H:%M:%S"), msg), flush=True)


def http_get(url, ref="https://gu.qq.com/", retries=3, timeout=22):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": ref})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read().decode("utf-8", errors="ignore")
                if data:
                    return data
        except Exception as e:
            last = e
        time.sleep(0.5 * (i + 1))
    # 回退 curl
    for i in range(2):
        try:
            r = subprocess.run(
                ["curl", "-sS", "-m", str(timeout), "-A", UA, "-H", "Referer: " + ref, url],
                capture_output=True, timeout=timeout + 10)
            if r.returncode == 0 and r.stdout:
                return r.stdout.decode("utf-8", errors="ignore")
        except Exception as e:
            last = e
        time.sleep(0.5 * (i + 1))
    raise RuntimeError("HTTP 失败 %s: %s" % (url[:90], last))


def tx_qfq_daily(code):
    """腾讯前复权日线：OHLC 为前复权价，v 为原始成交量（手×100=股）。
    腾讯 fqkline 单次请求上限约 640 根，按每 2 年分段抓取确保全史无断层。"""
    sym = ("sh" + code) if code.startswith("6") else ("sz" + code)
    today = dt.date.today()
    today_iso = today.isoformat()
    spans = []
    y = 2018
    while y <= today.year:
        y_end = min(y + 1, today.year)
        b = today_iso if y_end == today.year else ("%d-12-31" % y_end)
        spans.append(("%d-01-01" % y, b))
        y += 2
    by_date = {}
    for a, b in spans:
        raw = None
        for host in TX_HOSTS:
            try:
                raw = json.loads(http_get(TX_QFQ.format(host, sym, a, b),
                                          ref="https://gu.qq.com/", retries=2, timeout=20))
                break
            except Exception:
                continue
        if not raw:
            continue
        node = (raw.get("data") or {}).get(sym) or {}
        arr = node.get("qfqday") or node.get("day") or []
        for x in arr:
            try:
                d = str(x[0]).replace("-", "")
                o, c, h, l, v_lots = float(x[1]), float(x[2]), float(x[3]), float(x[4]), float(x[5])
                if c <= 0 or h <= 0 or l <= 0:
                    continue
                by_date[d] = {"d": d, "o": o, "h": h, "l": l, "c": c, "v": v_lots * 100.0}
            except (ValueError, IndexError, TypeError):
                continue
    return [by_date[d] for d in sorted(by_date)]


def em_shares_full(code):
    """东财报表分页全史：[{d(yyyymmdd), close, shares}]，TRADE_DATE 升序；分页失败时抛错。"""
    out, page = [], 1
    total_pages = None
    while True:
        u = ("https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPT_VALUEANALYSIS_DET"
             "&columns=TRADE_DATE,CLOSE_PRICE,FREE_SHARES_A&pageSize=500&pageNumber=%d"
             "&filter=(SECURITY_CODE%%3D%%22%s%%22)&sortColumns=TRADE_DATE&sortTypes=1" % (page, code))
        raw = http_get(u, ref="https://data.eastmoney.com/", retries=3, timeout=25)
        try:
            d = json.loads(raw)
        except ValueError as e:
            raise RuntimeError("东财股本报表 JSON 解析失败 %s p%d: %s" % (code, page, e))
        res = d.get("result") or {}
        if total_pages is None:
            total_pages = int(res.get("pages") or 1)
        rows = res.get("data") or []
        if not rows:
            if page == 1:
                break
            raise RuntimeError("东财股本报表分页中断 %s p%d/%d" % (code, page, total_pages))
        for x in rows:
            dd = (x.get("TRADE_DATE") or "")[:10].replace("-", "")
            fs, cp = x.get("FREE_SHARES_A"), x.get("CLOSE_PRICE")
            if dd and fs and cp:
                out.append({"d": dd, "close": float(cp), "shares": float(fs)})
        if page >= total_pages or len(rows) < 500:
            break
        page += 1
    return out


def build_daily(px_rows, em):
    """对齐前复权日线与东财原始自由流通股本：[date, o,h,l,c,v, shares]，shares 前向填充。"""
    em_map = {x["d"]: x for x in em}
    out, last_shares = [], None
    for b in px_rows:
        e = em_map.get(b["d"])
        if e:
            last_shares = e["shares"]
        if last_shares and last_shares > 0:
            out.append({**b, "shares": last_shares})
    return out


def simulate(daily, burn_in=BURN_IN):
    """筹码衰减（解析三角均值等价实现）。

    每层 (s0, mean_p, weight)：
      - 当日三角分布 [p_lo, p_hi] 峰=c 的解析均价为 (p_lo + c + p_hi) / 3；
      - 每日标量衰减 weight *= (1 - turnover) 不改变单层均价；
      - 超过 MAX_H=100 交易日的旧层不进入任何 STH(60/80/100) 计算，直接淘汰；
      - burn-in 期（前 burn_in 根）输出置 None，避免初始化记忆污染通道与因果检验。
    """
    n = len(daily)
    dates = [b["d"] for b in daily]
    close = [round(b["c"], 4) for b in daily]
    sth = {str(k): [None] * n for k in HORIZONS}
    layers = []  # [(s0, mean_p, weight)]
    eff_burn = burn_in if n > burn_in + 100 else MAX_H
    for i in range(n):
        b = daily[i]
        shares = b["shares"]
        turnover = min(0.95, max(0.0, b["v"] / shares)) if shares > 0 else 0.0
        p_lo, p_hi = min(b["l"], b["h"]), max(b["l"], b["h"])
        c = max(p_lo, min(p_hi, b["c"]))
        mean_p = (p_lo + c + p_hi) / 3.0
        decay = 1.0 - turnover
        kept = []
        for s0, mp, w in layers:
            if i - s0 >= MAX_H:
                continue
            w2 = w * decay
            if w2 > 1e-12:
                kept.append((s0, mp, w2))
        if turnover > 0:
            kept.append((i, mean_p, turnover))
        layers = kept
        if i < eff_burn:
            continue
        for N in HORIZONS:
            tw = tp = 0.0
            for s0, mp, w in layers:
                if i - s0 < N:
                    tw += w
                    tp += w * mp
            sth[str(N)][i] = round(tp / tw, 4) if tw > 0 else None
    return dates, close, sth, eff_burn


def rolling_channel(spread, win):
    n = len(spread)
    mean = [None] * n
    sd = [None] * n
    for i in range(win - 1, n):
        seg = [x for x in spread[i - win + 1:i + 1] if x is not None]
        if len(seg) < win * 0.8:
            continue
        m = sum(seg) / len(seg)
        v = sum((x - m) ** 2 for x in seg) / (len(seg) - 1)
        mean[i], sd[i] = round(m, 4), round(math.sqrt(v), 4)
    out = {"mean": mean, "sd": sd}
    for k in CHANNELS:
        out["m%g" % k] = [None if mean[i] is None else round(mean[i] + k * sd[i], 4) for i in range(n)]
        out["p%g" % k] = [None if mean[i] is None else round(mean[i] - k * sd[i], 4) for i in range(n)]
    return out


def detect_entries(dates, spread, lo2, cooldown=ENTRY_COOLDOWN):
    """首次进入 spread <= lo2 去重，叠加 cooldown 交易日冷却窗口。"""
    entries, prev, last_i = [], False, -10**9
    for i in range(len(dates)):
        hit = spread[i] is not None and lo2[i] is not None and spread[i] <= lo2[i]
        if hit and not prev and (i - last_i >= cooldown):
            entries.append(dates[i])
            last_i = i
        prev = hit
    return entries


def binom_ge(nn, k, p):
    if nn <= 0 or p <= 0 or p >= 1:
        return 1.0
    tot = 0.0
    for i in range(k, nn + 1):
        lc = math.lgamma(nn + 1) - math.lgamma(i + 1) - math.lgamma(nn - i + 1)
        tot += math.exp(lc + i * math.log(p) + (nn - i) * math.log1p(-p))
    return min(1.0, tot)


def causal(entries, dates, closes, horizon, start_idx=0):
    idx_of = {d: i for i, d in enumerate(dates)}
    idxs = sorted(idx_of[d] for d in entries if d in idx_of)
    valid = [i for i in idxs if i >= start_idx and i + horizon < len(closes)
             and closes[i] and closes[i + horizon]]
    if not valid:
        return None
    rets = [(closes[i + horizon] / closes[i] - 1) * 100 for i in valid]
    wins = sum(1 for r in rets if r > 0)
    base = [(closes[i + horizon] / closes[i] - 1) * 100
            for i in range(start_idx, len(closes) - horizon)
            if closes[i] and closes[i + horizon]]
    bw = sum(1 for r in base if r > 0)
    br = bw / len(base) if base else 0.5
    p = binom_ge(len(valid), wins, br)
    return {
        "events": len(valid),
        "winRate": round(100 * wins / len(valid), 2),
        "baseline": round(100 * br, 2),
        "avgRet": round(sum(rets) / len(rets), 2),
        "p": round(p, 4),
        "sig": p < 0.05,
    }


def fetch_stock_sim(mc, burn_in=MAX_H):
    """抓取单只股票（腾讯前复权日线 + 东财流通股本）并计算全周期 STH(60/80/100)。"""
    try:
        px = tx_qfq_daily(mc)
        if len(px) < MAX_H + 150:
            return mc, None, "前复权日线不足（%d）" % len(px)
        em = em_shares_full(mc)
        if not em:
            return mc, None, "无股本报表"
        daily = build_daily(px, em)
        if len(daily) < MAX_H + 100:
            return mc, None, "对齐后不足（%d）" % len(daily)
        dates, close, sth, eff_burn = simulate(daily, burn_in=burn_in)
        return mc, {"dates": dates, "close": close, "sth": sth, "daily": daily, "burn": eff_burn}, None
    except Exception as e:
        return mc, None, "异常 %s" % str(e)[:100]


def assemble_single(code, name, sim):
    dates, close, sth, start_idx = sim["dates"], sim["close"], sim["sth"], sim["burn"]
    # 单股严格执行 BURN_IN=500 掩码
    if start_idx < BURN_IN and len(dates) > BURN_IN + 100:
        for k in HORIZONS:
            arr = sth[str(k)]
            for i in range(BURN_IN):
                arr[i] = None
        start_idx = BURN_IN
    main = sth[str(N_MAIN)]
    spread = [round(close[i] - main[i], 4) if main[i] is not None else None
              for i in range(len(dates))]
    ch = {str(w): rolling_channel(spread, w) for w in WINDOWS}
    entries = detect_entries(dates, spread, ch["250"]["p2"])
    fwd = {}
    for h in (20, 60):
        r = causal(entries, dates, close, h, start_idx=start_idx)
        if r:
            fwd[str(h)] = r
    return {
        "dates": dates, "close": close, "sth": sth, "spread": spread,
        "ch": ch, "entries": entries, "fwd": fwd, "splits": [],
        "startIdx": start_idx, "code": code, "name": name,
    }


def build_basket(basket_key, members, label, stock_cache):
    """等权日收益率链式净值篮子（基期=100）+ 全周期 N=60/80/100 相对成本合成。

    NAV_t = NAV_{t-1} × (1 + mean(close_{i,t}/close_{i,t-1} - 1))
    STH_basket_t[N] = NAV_t × mean(sth_{i,t}[N] / close_{i,t})
    消除新股上市、停牌缺日、除权除息对篮子净值与成本曲线的跳变干扰。
    """
    per = {mc: stock_cache[mc] for mc in members if mc in stock_cache}
    if not per:
        return None
    maps = {}
    for mc, v in per.items():
        cm = dict(zip(v["dates"], v["close"]))
        sm = {str(N): dict(zip(v["dates"], v["sth"][str(N)])) for N in HORIZONS}
        maps[mc] = (cm, sm)
    all_d = sorted({d for v in per.values() for d in v["dates"]})
    thr = max(3, int(len(per) * 0.7))
    dates_b = [d for d in all_d if sum(1 for cm, _ in maps.values() if cm.get(d)) >= thr]
    if len(dates_b) < 260:
        return None

    # 1) 日收益率链式合成等权净值（基期=100）
    nav = [None] * len(dates_b)
    nav[0] = 100.0
    for i in range(1, len(dates_b)):
        d_prev, d_cur = dates_b[i - 1], dates_b[i]
        rets = []
        for cm, _ in maps.values():
            p0, p1 = cm.get(d_prev), cm.get(d_cur)
            if p0 and p1 and p0 > 0:
                rets.append(p1 / p0 - 1.0)
        if rets:
            nav[i] = nav[i - 1] * (1.0 + sum(rets) / len(rets))
        else:
            nav[i] = nav[i - 1]
    closes_b = [round(v, 4) for v in nav]

    # 2) 按成员相对成本比 sth_i[N] / close_i 等权平均，再乘回 NAV，保留 N=60/80/100
    eff_burn = BURN_IN if len(dates_b) > BURN_IN + 250 else MAX_H
    sth_b = {str(N): [None] * len(dates_b) for N in HORIZONS}
    for i, d in enumerate(dates_b):
        if i < eff_burn:
            continue
        for N in HORIZONS:
            sk = str(N)
            ratios = []
            for cm, sm in maps.values():
                c_i = cm.get(d)
                s_i = sm[sk].get(d)
                if c_i and c_i > 0 and s_i is not None:
                    ratios.append(s_i / c_i)
            if len(ratios) >= max(3, int(len(per) * 0.6)):
                sth_b[sk][i] = round(nav[i] * (sum(ratios) / len(ratios)), 4)

    main = sth_b[str(N_MAIN)]
    spread_b = [round(closes_b[i] - main[i], 4) if main[i] is not None else None
                for i in range(len(dates_b))]
    ch = {str(w): rolling_channel(spread_b, w) for w in WINDOWS}
    entries = detect_entries(dates_b, spread_b, ch["250"]["p2"])
    fwd = {}
    for h in (20, 60):
        rr = causal(entries, dates_b, closes_b, h, start_idx=eff_burn)
        if rr:
            fwd[str(h)] = rr
    r = {
        "dates": dates_b, "close": closes_b,
        "sth": sth_b, "spread": spread_b, "ch": ch,
        "entries": entries, "fwd": fwd, "splits": [], "startIdx": eff_burn,
        "code": basket_key, "name": label,
        "members": sorted(per.keys()), "nMembers": len(per),
    }
    log("篮子 %s 完成：%d/%d 成员 / %d 日（burn-in=%d）/ -2σ %d 次 / 60日 p=%s" % (
        basket_key, len(per), len(members), len(dates_b), eff_burn,
        len(entries), (fwd.get("60") or {}).get("p")))
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--incremental", action="store_true",
                    help="盘后模式：解析版全量只需 ~20 秒，现默认全量刷新全部单股与 3 个篮子")
    a = ap.parse_args()
    t0 = time.time()
    log("STH 成本基础模型（腾讯前复权 + 解析均值）· burn-in=%d N=%s 冷却=%d日" %
        (BURN_IN, HORIZONS, ENTRY_COOLDOWN))

    old = {}
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT, encoding="utf-8"))
        except Exception:
            old = {}
    old_targets = old.get("targets") or {}

    # 汇总所有唯一股票代码，一次并发拉取（去重 300750 / 600519 / 300760 等重叠成分）
    unique_codes = sorted(set(["300750", "600519"] + BASKET_HS300 + BASKET_CYB + BASKET_KCB))
    stock_cache = {}
    with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as ex:
        for mc, v, err in ex.map(lambda c: fetch_stock_sim(c, burn_in=MAX_H), unique_codes):
            if v:
                stock_cache[mc] = v
            else:
                log("  成员 %s 跳过：%s" % (mc, err))
    log("唯一股票抓取与模拟完成：%d/%d 只，耗时 %.1fs" % (len(stock_cache), len(unique_codes), time.time() - t0))

    out = {
        "meta": {
            "method": (
                "筹码衰减马尔可夫链 chips_t=chips_(t-1)×(1−turnover)+new；"
                "new=当日[low,high]三角分布(峰=收盘，解析均值=(L+C+H)/3)；"
                "价格取腾讯前复权(qfq)消除送转与分红缺口，turnover=原始成交量÷东财日频自由流通股本"
            ),
            "targets": {c: n for c, n in TARGETS},
            "disclosure": [
                "价格轴采用腾讯前复权(qfq)以消除送转/分红缺口，成交量仍为原始未复权股数，与东财自由流通股本精确匹配换手率",
                "VWAP 用当日 [low,high] 峰=收盘的三角分布解析均价 (L+C+H)/3 近似",
                "有效数据自东财自由流通股本起点 2018-06 起；前 %d 交易日为 burn-in 初始化期（已置空不入通道）" % BURN_IN,
                "篮子为等权 15 只抽样股的日收益率链式净值合成（基期=100），STH(60/80/100) 由各成员相对成本比 sth/close 等权合成，不受新股上市或停牌跳变干扰；非官方市值加权指数复刻",
                "因果检验：spread≤mean−2σ 首次进入（%d 交易日冷却去重）、其后 20/60 日 vs 同起点全样本基准" % ENTRY_COOLDOWN,
            ],
            "N": list(HORIZONS),
            "windows": list(WINDOWS),
            "channels": list(CHANNELS),
            "cooldown": ENTRY_COOLDOWN,
        },
        "targets": {},
    }

    LABELS = {
        "hs300top": "沪深300篮子·等权15只（代理）",
        "cybtop": "创业板篮子·等权15只（代理 399006）",
        "kcbtop": "科创板篮子·等权15只（代理 科创50）",
    }
    BASKETS = {"hs300top": BASKET_HS300, "cybtop": BASKET_CYB, "kcbtop": BASKET_KCB}

    for code, name in TARGETS:
        if code in BASKETS:
            r = build_basket(code, BASKETS[code], LABELS[code], stock_cache)
            if r:
                out["targets"][code] = r
            elif code in old_targets:
                log("篮子 %s 本次计算失败，沿用上一版" % code)
                out["targets"][code] = old_targets[code]
        else:
            sim = stock_cache.get(code)
            if sim and len(sim["dates"]) >= BURN_IN + 150:
                r = assemble_single(code, name, sim)
                out["targets"][code] = r
                log("  %s %s：%d 日（%s~%s，burn-in=%d），-2σ %d 次，20日 p=%s / 60日 p=%s" % (
                    code, name, len(r["dates"]), r["dates"][0], r["dates"][-1], r["startIdx"],
                    len(r["entries"]), (r["fwd"].get("20") or {}).get("p"),
                    (r["fwd"].get("60") or {}).get("p")))
            elif code in old_targets:
                log("  %s 本次计算失败，沿用上一版" % code)
                out["targets"][code] = old_targets[code]

    snap = {}
    for k, t in out["targets"].items():
        i = len(t["dates"]) - 1
        sp, m, sd = t["spread"][i], t["ch"]["250"]["mean"][i], t["ch"]["250"]["sd"][i]
        snap[k] = {
            "asof": t["dates"][i],
            "close": t["close"][i],
            "sth80": t["sth"]["80"][i],
            "spread": sp,
            "mean": m,
            "sd": sd,
            "z": (round((sp - m) / sd, 3) if (sp is not None and m is not None and sd) else None),
            "entries": len(t["entries"]),
            "fwd20": t["fwd"].get("20"),
            "fwd60": t["fwd"].get("60"),
        }
    out["snapshot"] = snap
    old_lb = (old.get("meta") or {}).get("lockedBase")
    if old_lb and old_lb != "?":
        out["meta"]["lockedBase"] = old_lb
    else:
        out["meta"]["lockedBase"] = (out["targets"].get("300750", {}).get("dates") or [None])[0] or ""

    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)
    log("saved %.1f KB（耗时 %.1fs）· z 值: %s" % (
        os.path.getsize(OUT) / 1024, time.time() - t0,
        {k: v.get("z") for k, v in snap.items()}))


if __name__ == "__main__":
    main()
