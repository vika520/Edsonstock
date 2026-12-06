"""生成全部 20 个栏目 + 单篇 AI 研报 + 单日复盘的轻量化独立分享 HTML 与 share/meta.json。

特点
----
1. 轻量化：每栏独立 HTML 仅注入本栏所需的最小 JSON 切片与 JS 模块，
   体积通常仅 60 KB ~ 600 KB（远低于整站 14 MB，秒开且适配微信/社交平台）。
2. 完整 Open Graph / Twitter Card 元数据：默认指向 https://edson.hk，
   社交平台转发自动带当日真实标题与核心指标摘要。
3. 完整品牌落款与二次分享能力：每页自带 EdsonStock 品牌顶栏（含军蓝/暗黑切换、
   「↗ 分享本栏」按钮与「打开完整工作台 →」）、统一分享弹窗（支持离线 HTML 快照、
   高清海报图与 12 社交平台）及用户指定品牌落款与免责声明。
"""
import html as html_lib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(HERE, "data")
OUT_DIR = os.path.join(ROOT, "share")
TPL_PATH = os.path.join(HERE, "template_workbench.html")

ORIGIN = "https://edson.hk"
BRAND_FOOTER = "EdsonStock 你的股市趋势判断专家 · edson.hk · 作者微信 edsonzj"
BRAND_DISCLAIMER = (
    "以上数据与内容基于公开市场信息自动整理，仅供参考与研究复盘，"
    "不构成任何投资建议或证券买卖依据。"
)

VIEW_TITLES = {
    "wave": ("狼波周期指数", "大盘周期相位 · 因果与事后对照"),
    "wyckoff": ("威科夫吸筹结构", "结构原理图 · 多周期自动标注"),
    "sth": ("STH 成本基础", "筹码衰减 · ±2σ 通道 · 因果检验"),
    "breadth": ("双冰点情绪", "涨跌家数冰沸点 · 事件研究"),
    "flow": ("市场宽度与拥挤度", "ADL · 麦克莱伦 · NH-NL · TRIN · TMT 拥挤度"),
    "sentiment": ("短线情绪与连板", "涨跌停 · 连板高度 · 炸板率"),
    "vix": ("波动率与恐慌指数", "EdsonVIX · Skew · 三品种隐波"),
    "mom": ("散户反向指数", "股吧情绪 · 四板块 · 买卖倾向"),
    "volume": ("放量信号", "事件驱动 · 历史放量回看"),
    "etf": ("ETF 日度申赎", "季度真实申赎 · 日度份额估计"),
    "daily": ("日度全景", "成交额 · 结构 · 月度表格"),
    "derivatives": ("衍生品 / 对冲压力", "基差贴水 · PCR · 会员净多空"),
    "leverage": ("杠杆与真实资金", "两融全历史 · ETF 真实申赎"),
    "rotate": ("板块轮动", "主线 · 退潮 · 拥挤象限"),
    "erp": ("股债利差(ERP)区间", "估值档位 · ±2σ 通道 · 点位换算"),
    "valuation": ("行业估值与预期修正", "PE 横截面 · 业绩预告方向"),
    "events": ("筹码供给与事件", "解禁日历 · 龙虎榜 · 事件提醒"),
    "cross": ("跨市场与宏观", "外盘 · 人民币汇率 · 中债 10Y"),
    "ai_reports": ("Ai 研报", "深度专题 · 跨资产与宏观策略"),
    "review": ("每日复盘", "全栏同源汇总 · 短线与中长线参考"),
}

# 每个常规工作台栏目的最小 JS 与数据切片配置
VIEW_SPEC = {
    "wyckoff":     {"js": ["wb_wyckoff.js"], "data": ["WYCK"], "market": False},
    "sth":         {"js": ["wb_extras.js", "wb_sth.js"], "data": ["STH", "EXTRAS"], "market": False, "extras_keys": []},
    "flow":        {"js": ["wb_flow.js"], "data": ["FLOW", "TMT"], "market": True},
    "sentiment":   {"js": ["wb_extras.js", "wb_sentiment.js"], "data": ["EXTRAS", "HIST"], "market": False, "extras_keys": ["sentiment"], "hist_keys": ["sentiment"]},
    "vix":         {"js": ["wb_extras.js", "wb_vix.js"], "data": ["VIX", "EXTRAS"], "market": False, "extras_keys": []},
    "mom":         {"js": ["wb_extras.js", "wb_mom.js"], "data": ["MOM", "EXTRAS"], "market": False, "extras_keys": []},
    "volume":      {"js": ["wb_volume.js"], "data": [], "market": True},
    "etf":         {"js": ["wb_extras.js", "wb_etf.js"], "data": ["EXTRAS"], "market": True, "etfs": True, "extras_keys": ["etfFlow"]},
    "daily":       {"js": ["wb_daily.js"], "data": [], "market": True, "etfs": True},
    "derivatives": {"js": ["wb_extras.js", "wb_derivatives.js"], "data": ["EXTRAS", "HIST"], "market": False, "extras_keys": ["derivatives"], "hist_keys": []},
    "leverage":    {"js": ["wb_extras.js", "wb_leverage.js"], "data": ["EXTRAS", "HIST"], "market": True, "etfs": True, "extras_keys": ["leverage", "etfFlow"], "hist_keys": []},
    "rotate":      {"js": ["wb_rotate.js"], "data": [], "market": True, "boards": True},
    "erp":         {"js": ["wb_erp.js"], "data": ["ERP"], "market": False},
    "valuation":   {"js": ["wb_extras.js", "wb_valuation.js"], "data": ["EXTRAS", "HIST"], "market": False, "extras_keys": ["valuation"], "hist_keys": ["valuation"]},
    "events":      {"js": ["wb_extras.js", "wb_events.js"], "data": ["EXTRAS", "HIST"], "market": False, "extras_keys": ["events"], "hist_keys": []},
    "cross":       {"js": ["wb_extras.js", "wb_cross.js"], "data": ["EXTRAS", "HIST"], "market": False, "extras_keys": ["cross"], "hist_keys": ["cross"]},
    "ai_reports":  {"js": ["wb_ai_reports.js"], "data": ["AI_REPORTS"], "market": False},
    "review":      {"js": ["wb_review.js"], "data": ["REVIEWS"], "market": False},
}


def load_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def load_json(path, default=None):
    if not os.path.isfile(path):
        return default if default is not None else {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def fmt_date(d):
    s = str(d or "")
    if re.match(r"^\d{8}$", s):
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return s[:10] if s else ""


def safe_json(obj):
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return s.replace("</script", "<\\/script").replace("</Script", "<\\/Script")


def extract_balanced_div(html, marker):
    """按 <div> 嵌套深度精确提取某个 <div ... id="V_xxx"> 完整区块。"""
    start = html.find(marker)
    if start < 0:
        raise RuntimeError(f"模板中未找到区块标记: {marker}")
    open_tag = html.rfind("<div", 0, start)
    if open_tag < 0:
        raise RuntimeError(f"未找到 <div 起点: {marker}")
    depth = 0
    pos = open_tag
    token_re = re.compile(r"<div\b|</div\s*>", re.I)
    for m in token_re.finditer(html, open_tag):
        tok = m.group(0).lower()
        if tok.startswith("</"):
            depth -= 1
            if depth == 0:
                return html[open_tag:m.end()]
        else:
            depth += 1
        pos = m.end()
    raise RuntimeError(f"区块 <div> 未闭合: {marker} (pos={pos})")


def extract_style_block(tpl):
    m = re.search(r"<style>(.*?)</style>", tpl, re.S)
    if not m:
        raise RuntimeError("template_workbench.html 缺少 <style>")
    return m.group(1)


def extract_share_css(tpl):
    s = extract_style_block(tpl)
    i = s.find("/* ---- 分享按钮与统一分享弹窗 ---- */")
    j = s.find("@media(max-width:860px)", i)
    if i < 0 or j < 0:
        raise RuntimeError("template_workbench.html 缺少分享样式区块")
    return s[i:j].strip()


def og_meta_tags(title, desc, canon_url):
    t = html_lib.escape(title, quote=True)
    d = html_lib.escape(desc, quote=True)
    u = html_lib.escape(canon_url, quote=True)
    return "\n".join([
        f'<meta name="description" content="{d}">',
        '<meta property="og:type" content="article">',
        '<meta property="og:site_name" content="EdsonStock 你的股市趋势判断专家">',
        f'<meta property="og:title" content="{t}">',
        f'<meta property="og:description" content="{d}">',
        f'<meta property="og:url" content="{u}">',
        f'<meta property="og:image" content="{ORIGIN}/edsonstock-logo.png">',
        '<meta name="twitter:card" content="summary">',
        f'<meta name="twitter:title" content="{t}">',
        f'<meta name="twitter:description" content="{d}">',
        f'<link rel="canonical" href="{u}">',
    ])


def finalize_brand(html, page_title, meta_html):
    import brand
    out = brand.apply(html)
    # brand.apply 统一把 <title> 写成 EdsonStock；独立分享页改回具体栏目标题并注入 OG 标签
    t_esc = html_lib.escape(page_title, quote=False)
    out = re.sub(r"<title>.*?</title>", f"<title>{t_esc}</title>", out, count=1, flags=re.S)
    out = out.replace("</head>", meta_html + "\n</head>", 1)
    # 独立页位于 /share/ 子目录，字体路径须指向站点根 /fonts/
    out = out.replace('url("fonts/', 'url("/fonts/').replace("url('fonts/", "url('/fonts/")
    return out


def build_view_summaries(asof, w, idx, erp, tmt, vix, sth, mom, extras, reviews, ai_reports):
    """为 20 个栏目生成当日实时摘要（写入 OG description & share/meta.json）。"""
    asof_f = fmt_date(asof)
    descs = {}
    mkt = w.get("market") or []
    px_rows = (idx.get("indices") or {}).get("sh000001", {}).get("rows") or []
    sh_c = px_rows[-1][1] if px_rows else None
    sh_p = px_rows[-2][1] if len(px_rows) >= 2 else None
    sh_chg = ((sh_c / sh_p - 1) * 100) if (sh_c and sh_p) else None
    last_m = mkt[-1] if mkt else None
    amt_y = (last_m[1] / 1e8) if last_m else None
    up_n = last_m[4] if last_m else None
    dn_n = last_m[3] if last_m else None

    mkt_str = ""
    if sh_c is not None and amt_y is not None:
        sgn_s = (f"{sh_chg:+.2f}%" if sh_chg is not None else "")
        mkt_str = f"上证 {sh_c:.2f}（{sgn_s}），两市成交 {amt_y:,.0f} 亿，涨 {up_n} / 跌 {dn_n}。"

    descs["wave"] = f"{asof_f} A股狼波周期相位追踪。{mkt_str} {BRAND_FOOTER}"
    descs["breadth"] = f"{asof_f} A股双冰点与涨跌家数极值监控。{mkt_str} {BRAND_FOOTER}"
    descs["wyckoff"] = f"{asof_f} 上证/深成/创业板/沪深300 威科夫吸筹结构多周期标注。{mkt_str} {BRAND_FOOTER}"

    sth_s = (sth.get("snapshot") or {}).get("sh000001") or {}
    if sth_s.get("ratio") is not None:
        descs["sth"] = (
            f"{asof_f} 短期持有者(STH)成本基础：现价/成本比 {sth_s.get('ratio'):.2f}，"
            f"通道位置 {sth_s.get('zscore', 0):+.2f}σ。{BRAND_FOOTER}"
        )
    else:
        descs["sth"] = f"{asof_f} A股 STH 筹码成本基础与 ±2σ 通道追踪。{BRAND_FOOTER}"

    tmt_s = (tmt.get("snapshot") or {})
    tmt_r = tmt_s.get("ratio")
    descs["flow"] = (
        f"{asof_f} A股市场宽度(ADL/麦克莱伦/NH-NL/TRIN)与 TMT 成交占比"
        + (f" {tmt_r:.2f}%。" if tmt_r is not None else "。")
        + f" {BRAND_FOOTER}"
    )

    es = erp.get("snapshot") or {}
    if es.get("erp") is not None:
        descs["erp"] = (
            f"{asof_f} 沪深300 股债利差 ERP={es.get('erp'):.2f}%（历史分位 {es.get('historyPercentile', 0):.1f}%，"
            f"PE-TTM {es.get('peTtm', 0):.2f}，10Y国债 {es.get('y10', 0):.2f}%）。{BRAND_FOOTER}"
        )
    else:
        descs["erp"] = f"{asof_f} 沪深300 股债利差(ERP) ±2σ 通道与估值点位换算。{BRAND_FOOTER}"

    vs = (vix.get("snapshot") or {}).get("IO") or {}
    if vs.get("vix") is not None:
        descs["vix"] = (
            f"{asof_f} 波动率与恐慌指数 EdsonVIX(IO)={vs.get('vix'):.2f}，"
            f"Skew={vs.get('skew', 0):.2f}。{BRAND_FOOTER}"
        )
    else:
        descs["vix"] = f"{asof_f} A股股指期权隐含波动率 EdsonVIX 与偏度 Skew。{BRAND_FOOTER}"

    ms = mom.get("snapshot") or {}
    if ms.get("index") is not None:
        descs["mom"] = f"{asof_f} 散户反向指数(股吧情绪)={ms.get('index'):.2f}，覆盖四板块情绪读数。{BRAND_FOOTER}"
    else:
        descs["mom"] = f"{asof_f} 散户反向指数与股吧情绪追踪。{BRAND_FOOTER}"

    descs["volume"] = f"{asof_f} 全市场放量事件信号与历史放量回看。{mkt_str} {BRAND_FOOTER}"
    descs["etf"] = f"{asof_f} 宽基 ETF 季度真实申赎与日度份额估计追踪。{mkt_str} {BRAND_FOOTER}"
    descs["daily"] = f"{asof_f} A股日度全景：成交额结构、涨跌分布与月度统计。{mkt_str} {BRAND_FOOTER}"
    descs["rotate"] = f"{asof_f} A股行业/概念/地域板块轮动象限与领涨股 5 日动量。{mkt_str} {BRAND_FOOTER}"
    descs["derivatives"] = f"{asof_f} 中金所股指期货基差贴水、年化基差、期权 PCR 与前 20 会员净多空。{BRAND_FOOTER}"
    descs["leverage"] = f"{asof_f} 全市场融资融券余额、融资净买入与宽基 ETF 真实资金流向。{BRAND_FOOTER}"
    descs["sentiment"] = f"{asof_f} A股短线情绪、涨跌停家数、连板梯队与炸板率追踪。{BRAND_FOOTER}"
    descs["valuation"] = f"{asof_f} 行业 PE-TTM 横截面估值分位与上市公司业绩预告方向统计。{BRAND_FOOTER}"
    descs["events"] = f"{asof_f} A股未来限售解禁日历与当日龙虎榜异动成交明细。{BRAND_FOOTER}"
    descs["cross"] = f"{asof_f} 跨市场外盘涨跌、人民币汇率(USDCNY)与中债 10 年期国债收益率。{BRAND_FOOTER}"

    reps = ai_reports.get("reports") or []
    descs["ai_reports"] = (
        f"EdsonStock Ai 研报专题库（共 {len(reps)} 篇深度报告）："
        + (reps[0].get("title", "") if reps else "")
        + f"。{BRAND_FOOTER}"
    )
    revs = reviews.get("reviews") or []
    descs["review"] = (
        f"{fmt_date(revs[0].get('date'))} A股每日复盘：{revs[0].get('title', '')}。{BRAND_FOOTER}"
        if revs else f"{asof_f} A股全栏同源每日复盘。{BRAND_FOOTER}"
    )
    return descs


def build_wave_or_breadth(v, src_file, view_no, asof, desc, share_css, modal_html, share_js):
    raw = load_text(os.path.join(ROOT, src_file))
    title_cn, sub_cn = VIEW_TITLES[v]
    asof_f = fmt_date(asof)
    page_title = f"VIEW {view_no} {title_cn} · EdsonStock"
    canon_url = f"{ORIGIN}/share/{v}.html"
    wb_url = f"{ORIGIN}/#{v}"

    # 独立页顶栏与页脚样式 + 分享弹窗样式
    solo_css = f"""
/* ---- 独立分享页顶栏与页脚 ---- */
.sh-standalone-bar{{
  position:sticky;top:0;z-index:80;display:flex;align-items:center;gap:12px;flex-wrap:wrap;
  padding:10px 20px;background:var(--chrome,#0C305A);color:var(--paper,#F4F1EA);
  border-bottom:2px solid var(--gold,#f0b429);font-family:var(--font-body,system-ui,sans-serif)}}
.sh-standalone-bar .sh-logo{{height:24px;width:auto;display:block}}
.sh-standalone-bar .sh-vtag{{font-size:11px;font-weight:700;letter-spacing:.14em;color:var(--gold-on-navy,#fdd071)}}
.sh-standalone-bar .sh-vt{{font-size:15px;font-weight:700;color:var(--paper,#F4F1EA)}}
.sh-standalone-bar .sh-sp{{flex:1}}
.sh-standalone-bar .sh-wb-link{{
  color:var(--paper,#F4F1EA);text-decoration:none;font-size:12px;font-weight:600;
  padding:5px 10px;border-radius:4px;border:1px solid rgba(244,241,234,.35)}}
.sh-standalone-bar .sh-wb-link:hover{{border-color:var(--gold,#f0b429);color:var(--gold-on-navy,#fdd071)}}
.sh-standalone-ft{{
  max-width:1360px;margin:24px auto 40px;padding:16px 24px;border-top:1px solid var(--hairline,#D9D2C5);
  font-size:12px;line-height:1.85;color:var(--muted,#5C6570);font-family:var(--font-body,system-ui,sans-serif)}}
.sh-standalone-ft b{{color:var(--ink,#1A2330)}}
.sh-standalone-ft a{{color:var(--link,#0C305A);text-decoration:none}}
{share_css}
"""
    bar_html = (
        '<div class="sh-standalone-bar">'
        '<a href="' + ORIGIN + '/" target="_blank" rel="noopener noreferrer"><img class="sh-logo" src="__LOGO__" alt="EdsonStock"></a>'
        f'<span class="sh-vtag">VIEW {view_no}</span>'
        f'<span class="sh-vt">{html_lib.escape(title_cn)}</span>'
        '<span class="sh-sp"></span>'
        '<div class="theme-switch" role="group" aria-label="主题">'
        '<button type="button" data-theme="paper">军蓝</button>'
        '<button type="button" data-theme="dark">暗黑</button></div>'
        '<button type="button" class="share-btn" id="SHARE_BTN">↗ 分享本栏</button>'
        f'<a class="sh-wb-link" href="{wb_url}">打开完整工作台 →</a>'
        '</div>'
    )
    ft_html = (
        '<footer class="sh-standalone-ft">'
        f'<b>{html_lib.escape(BRAND_FOOTER)}</b><br>'
        f'{html_lib.escape(BRAND_DISCLAIMER)}<br>'
        f'数据截止：{html_lib.escape(asof_f)} · 完整 20 栏工作台：<a href="{wb_url}">{wb_url}</a>'
        '</footer>'
    )
    meta_obj = {
        "viewNo": view_no,
        "baseTitle": title_cn,
        "title": f"EdsonStock · VIEW {view_no} {title_cn}",
        "subtitle": f"数据截止 {asof_f} · {sub_cn}",
        "url": canon_url,
        "asof": asof_f,
        "summary": desc.replace(BRAND_FOOTER, "").strip(),
    }
    boot_share = (
        "<script>\n"
        f"window.EDSON_STANDALONE = true;\n"
        f"window.EDSON_SHARE_VIEW = {json.dumps(v)};\n"
        f"window.EDSON_SHARE_META = {safe_json(meta_obj)};\n"
        "if(typeof esc==='undefined'){window.esc=s=>String(s==null?'':s).replace(/[&<>\"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;'}[c]));}\n"
        "if(typeof dateFmt==='undefined'){window.dateFmt=d=>d?(/^\\d{4}-\\d{2}-\\d{2}/.test(String(d))?String(d).slice(0,10):String(d).slice(0,4)+'-'+String(d).slice(4,6)+'-'+String(d).slice(6,8)):'—';}\n"
        + share_js
        + "\n</script>"
    )

    out = raw.replace("</style>", "\n" + solo_css + "\n</style>", 1)
    out = re.sub(r"(<body[^>]*>)", r"\1\n" + bar_html, out, count=1, flags=re.I)
    out = out.replace("</body>", ft_html + "\n" + modal_html + "\n" + boot_share + "\n</body>", 1)
    out = finalize_brand(out, page_title, og_meta_tags(page_title, desc, canon_url))
    return out, canon_url, page_title


def build_workbench_slice(
    v, view_no, asof, page_title, og_title, desc, canon_url, wb_url, wb_link_label,
    tpl_style, view_html, modal_html, views_cfg, js_modules, json_blocks,
    extra_css="", extra_boot_js="", meta_obj=None
):
    asof_f = fmt_date(asof)
    order = [x for x in views_cfg["order"] if x != "review"] + ["review"]
    groups = views_cfg.get("groups") or []
    fixed = views_cfg.get("fixedNo") or {}

    solo_css = """
html,body{height:auto;min-height:100%}
.main.sh-solo{margin-left:0!important;height:auto!important;min-height:100vh}
.sh-solo .mhead{padding:16px 28px 14px;min-height:0;align-items:center;flex-wrap:wrap;gap:12px}
.sh-solo .mhead .sh-brand{display:flex;align-items:center;gap:14px;min-width:0}
.sh-solo .mhead .sh-brand img{height:28px;width:auto;display:block}
.sh-solo .mhead .sh-sep{width:1px;height:28px;background:color-mix(in srgb,var(--paper) 24%,transparent)}
.sh-solo .mhead h1{font-size:1.55rem;margin:2px 0 0}
.sh-solo .mhead h1::after{margin-top:8px}
.sh-solo .sh-wb-link{
  color:var(--paper);text-decoration:none;font-size:12px;font-weight:600;white-space:nowrap;
  padding:6px 11px;border-radius:4px;border:1px solid color-mix(in srgb,var(--paper) 34%,transparent)}
.sh-solo .sh-wb-link:hover{border-color:var(--gold);color:var(--gold-on-navy)}
.sh-solo .mbody{overflow:visible;flex:1}
.sh-solo .view{position:static!important;display:block!important;overflow:visible!important;
  max-width:1440px;margin:0 auto;padding:24px 28px 36px}
.sh-solo-ft{
  max-width:1440px;margin:0 auto 40px;padding:16px 28px;border-top:1px solid var(--hairline);
  font-size:12px;line-height:1.85;color:var(--muted)}
.sh-solo-ft b{color:var(--ink)}
.sh-solo-ft a{color:var(--link);text-decoration:none}
@media(max-width:720px){
  .sh-solo .mhead{padding:12px 14px}
  .sh-solo .mhead .sh-brand img{height:22px}
  .sh-solo .view{padding:16px 12px 28px}
  .sh-solo-ft{padding:14px 12px}
}
""" + extra_css

    # 隐藏的 #NAV 仅保留当前视图项，让 wb_core.js 的 NAV_META / DATA_VIEW_COUNT 零报错工作
    nav_stubs = "".join(
        f'<button data-v="{k}"><span class="nm">{html_lib.escape(VIEW_TITLES[k][0])}</span>'
        f'<span class="sb">{html_lib.escape(VIEW_TITLES[k][1])}</span></button>'
        for k in order if k in VIEW_TITLES
    )

    data_tags = []
    for tag_id, content in json_blocks.items():
        data_tags.append(f'<script id="{tag_id}" type="application/json">{content}</script>')

    prefix_js = (
        f"window.EDSON_STANDALONE = true;\n"
        f"window.EDSON_SHARE_VIEW = {json.dumps(v)};\n"
        + (f"window.EDSON_SHARE_META = {safe_json(meta_obj)};\n" if meta_obj else "")
        + extra_boot_js
        + f"const PAGE_B64 = {{wave:'', breadth:''}};\n"
        + f"const VIEW_ORDER = {json.dumps(order, ensure_ascii=False)};\n"
        + f"const VIEW_GROUPS = {json.dumps(groups, ensure_ascii=False)};\n"
        + f"const FIXED_NO = {json.dumps(fixed, ensure_ascii=False)};\n"
    )
    js_body = prefix_js + "\n".join(
        f"/* ==== {m} ==== */\n" + load_text(os.path.join(HERE, m))
        for m in js_modules
    )
    js_body += (
        f"\nswitchView({json.dumps(v)});\n"
        f"setTimeout(()=>{{ if(MODS[{json.dumps(v)}]) MODS[{json.dumps(v)}].draw(); }}, 320);\n"
    )

    title_cn = VIEW_TITLES[v][0]
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EdsonStock</title>
<link rel="icon" type="image/svg+xml" href="__MARK__">
<style>
{tpl_style}
{solo_css}
</style>
</head>
<body>
<div id="NAV" style="display:none">{nav_stubs}</div>
<span id="ASOF" style="display:none">{html_lib.escape(asof_f)}</span>
<div class="main sh-solo">
  <div class="mhead">
    <div class="sh-brand">
      <a href="{ORIGIN}/" target="_blank" rel="noopener noreferrer" title="打开 EdsonStock 工作台"><img src="__LOGO__" alt="EdsonStock"></a>
      <span class="sh-sep"></span>
      <div><div class="eyebrow" id="HD_EYEBROW">VIEW {view_no}</div><h1 id="HD_TITLE">{html_lib.escape(title_cn)}</h1></div>
    </div>
    <div class="spacer"></div>
    <div class="theme-switch" role="group" aria-label="主题">
      <button type="button" data-theme="paper">军蓝</button>
      <button type="button" data-theme="dark">暗黑</button>
    </div>
    <button type="button" class="share-btn" id="SHARE_BTN" title="分享本栏独立 HTML、链接与社交海报">↗ 分享本栏</button>
    <a class="sh-wb-link" href="{wb_url}">{html_lib.escape(wb_link_label)}</a>
    <div class="badge" id="HD_DATE">数据截止 {html_lib.escape(asof_f)}</div>
  </div>
  <div class="mbody">
    {view_html}
  </div>
  <footer class="sh-solo-ft">
    <b>{html_lib.escape(BRAND_FOOTER)}</b><br>
    {html_lib.escape(BRAND_DISCLAIMER)}<br>
    数据截止：{html_lib.escape(asof_f)} · 独立页：<a href="{canon_url}">{canon_url}</a> · 完整 20 栏工作台：<a href="{wb_url}">{wb_url}</a>
  </footer>
</div>
<div id="TIP"></div>
<div id="AR_LB" role="dialog" aria-label="图表大图预览"><img src="" alt=""><div class="ar-lb-cap"></div></div>
{modal_html}
{"".join(data_tags)}
<script>
{js_body}
</script>
</body>
</html>"""
    return finalize_brand(html, page_title, og_meta_tags(og_title, desc, canon_url))


def rewrite_report_imgs(rep):
    """在 /share/ 子目录下把相对路径 ai-reports/... 改为站点根 /ai-reports/..."""
    r = json.loads(json.dumps(rep, ensure_ascii=False))
    for b in r.get("blocks") or []:
        if b.get("t") == "img":
            src = str(b.get("src") or "")
            if src and not src.startswith(("http://", "https://", "data:", "/")):
                b["src"] = "/" + src.lstrip("./")
    return r


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    tpl = load_text(TPL_PATH)
    tpl_style = extract_style_block(tpl)
    share_css = extract_share_css(tpl)
    modal_html = (
        extract_balanced_div(tpl, 'id="SH_MODAL"')
        + '\n<button type="button" id="SHARE_FAB" class="sh-fab" aria-label="分享当前栏目" title="分享当前栏目独立 HTML、链接与社交海报">'
        + '<svg viewBox="0 0 24 24" fill="none" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        + '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/>'
        + '<line x1="8.59" y1="13.51" x2="15.42" y2="17.49"/><line x1="15.41" y1="6.51" x2="8.59" y2="10.49"/>'
        + '</svg><span class="sh-fab-tx">分享</span></button>'
        + '\n<div id="SH_TOAST" role="status" aria-live="polite"></div>'
    )
    share_js = load_text(os.path.join(HERE, "wb_share.js"))

    views_cfg = load_json(os.path.join(HERE, "views.json"))
    fixed = views_cfg.get("fixedNo") or {}
    order = [v for v in views_cfg["order"] if v != "review"] + ["review"]

    w = load_json(os.path.join(DATA, "workbench.json"))
    idx = load_json(os.path.join(DATA, "indices.json"))
    board_mom = load_json(os.path.join(DATA, "board_mom.json"))
    erp = load_json(os.path.join(DATA, "erp.json"))
    tmt = load_json(os.path.join(DATA, "tmt.json"))
    vix = load_json(os.path.join(DATA, "vix.json"))
    sth = load_json(os.path.join(DATA, "sth.json"))
    mom = load_json(os.path.join(DATA, "mom.json"))
    extras = load_json(os.path.join(DATA, "extras.json"))
    hist = load_json(os.path.join(DATA, "history.json"))
    reviews = load_json(os.path.join(DATA, "reviews.json"))
    ai_reports = load_json(os.path.join(DATA, "ai_reports.json"), {"meta": {"count": 0}, "reports": []})

    asof = (w.get("meta") or {}).get("asof", "")
    asof_f = fmt_date(asof)
    px_all = {r[0]: r[1] for r in (idx.get("indices") or {}).get("sh000001", {}).get("rows", [])}
    dates = [r[0] for r in w.get("market", [])]
    px_full = {d: px_all[d] for d in dates if d in px_all}

    # 原始 JSON 文本缓存（仅用于无需切片的整块）
    raw_cache = {
        "WYCK": load_text(os.path.join(DATA, "wyckoff.json")),
        "FLOW": load_text(os.path.join(DATA, "flow.json")),
        "ERP": load_text(os.path.join(DATA, "erp.json")),
        "TMT": load_text(os.path.join(DATA, "tmt.json")),
        "VIX": load_text(os.path.join(DATA, "vix.json")),
        "STH": load_text(os.path.join(DATA, "sth.json")),
        "MOM": load_text(os.path.join(DATA, "mom.json")),
        "REVIEWS": load_text(os.path.join(DATA, "reviews.json")),
    }
    # AI 研报图片路径修正版本（用于 /share/ai_reports.html）
    ai_reports_fixed = {
        "meta": ai_reports.get("meta") or {},
        "reports": [rewrite_report_imgs(r) for r in (ai_reports.get("reports") or [])],
    }

    descs = build_view_summaries(asof, w, idx, erp, tmt, vix, sth, mom, extras, reviews, ai_reports)

    # 清理旧的 share/*.html（防止已删除的文章残留）
    for fn in os.listdir(OUT_DIR):
        if fn.endswith(".html"):
            os.remove(os.path.join(OUT_DIR, fn))

    meta_index = {
        "origin": ORIGIN,
        "asof": asof,
        "brandFooter": BRAND_FOOTER,
        "disclaimer": BRAND_DISCLAIMER,
        "pages": {},
    }

    def write_page(slug, content, view, view_no, title, desc, canon_url):
        out_path = os.path.join(OUT_DIR, f"{slug}.html")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(content)
        sz_kb = round(os.path.getsize(out_path) / 1024, 1)
        meta_index["pages"][slug] = {
            "slug": slug,
            "path": f"/share/{slug}.html",
            "url": canon_url,
            "view": view,
            "viewNo": view_no,
            "title": title,
            "description": desc,
            "asof": asof_f,
            "sizeKB": sz_kb,
        }
        return sz_kb

    # 1. wave & breadth（基于已构建单页增强）
    for v, src_file in (("wave", "A股狼波周期指数走势图.html"), ("breadth", "A股双冰点情绪指标.html")):
        vno = fixed.get(v, "01")
        out_html, canon_url, ptitle = build_wave_or_breadth(
            v, src_file, vno, asof, descs[v], share_css, modal_html, share_js
        )
        write_page(v, out_html, v, vno, ptitle, descs[v], canon_url)

    # 2. 其余 18 个栏目（16 数据栏 + ai_reports 全栏 + review 全栏）
    for v in order:
        if v in ("wave", "breadth"):
            continue
        spec = VIEW_SPEC[v]
        vno = fixed.get(v, "00")
        title_cn, _ = VIEW_TITLES[v]
        page_title = f"VIEW {vno} {title_cn} · EdsonStock"
        canon_url = f"{ORIGIN}/share/{v}.html"
        wb_url = f"{ORIGIN}/#{v}"
        view_html = extract_balanced_div(tpl, f'id="V_{v}"')

        # 构造最小 DATA payload
        mkt_rows = w["market"] if spec.get("market") else w["market"][-2:]
        px_slice = px_full if spec.get("market") else {r[0]: px_all[r[0]] for r in mkt_rows if r[0] in px_all}
        data_payload = {
            "meta": w["meta"],
            "asof": asof,
            "market": mkt_rows,
            "px": px_slice,
            "etfs": w["etfs"] if spec.get("etfs") else {},
            "boards": w["boards"] if spec.get("boards") else [],
            "boardMom": board_mom if spec.get("boards") else {},
        }
        json_blocks = {"DATA": safe_json(data_payload)}

        for dk in spec["data"]:
            if dk == "EXTRAS":
                ex_slice = {"meta": extras.get("meta") or {}}
                for ek in spec.get("extras_keys") or []:
                    if ek in extras:
                        ex_slice[ek] = extras[ek]
                json_blocks["EXTRAS"] = safe_json(ex_slice)
            elif dk == "HIST":
                hi_slice = {"meta": hist.get("meta") or {}}
                for hk in spec.get("hist_keys") or []:
                    if hk in hist:
                        hi_slice[hk] = hist[hk]
                json_blocks["HIST"] = safe_json(hi_slice)
            elif dk == "AI_REPORTS":
                json_blocks["AI_REPORTS"] = safe_json(ai_reports_fixed)
            else:
                json_blocks[dk] = raw_cache[dk]

        js_mods = ["wb_core.js"] + spec["js"] + ["wb_share.js"]
        out_html = build_workbench_slice(
            v=v, view_no=vno, asof=asof, page_title=page_title, og_title=page_title,
            desc=descs[v], canon_url=canon_url, wb_url=wb_url, wb_link_label="打开完整工作台 →",
            tpl_style=tpl_style, view_html=view_html, modal_html=modal_html,
            views_cfg=views_cfg, js_modules=js_mods, json_blocks=json_blocks,
        )
        write_page(v, out_html, v, vno, page_title, descs[v], canon_url)

    # 3. 每篇 AI 研报单篇独立分享页：share/report-<id>.html
    ar_view_html = extract_balanced_div(tpl, 'id="V_ai_reports"')
    ar_vno = fixed.get("ai_reports", "19")
    for rep in ai_reports_fixed["reports"]:
        rid = rep.get("id")
        if not rid:
            continue
        slug = f"report-{rid}"
        canon_url = f"{ORIGIN}/share/{slug}.html"
        wb_url = f"{ORIGIN}/#ai_reports/{rid}"
        r_title = rep.get("title") or rid
        page_title = f"{r_title} · Ai 研报 · EdsonStock"
        r_desc = (rep.get("digest") or r_title)[:150] + f" {BRAND_FOOTER}"
        st = rep.get("stats") or {}
        single_db = {"meta": ai_reports_fixed["meta"], "reports": [rep]}
        data_min = {
            "meta": w["meta"], "asof": asof,
            "market": w["market"][-2:],
            "px": {r[0]: px_all[r[0]] for r in w["market"][-2:] if r[0] in px_all},
            "etfs": {}, "boards": [], "boardMom": {},
        }
        solo_ar_css = """
#V_ai_reports .wbar, #V_ai_reports .lead, #V_ai_reports .ar-side-card{display:none!important}
#V_ai_reports .ar-wrap{display:block!important;grid-template-columns:1fr!important}
"""
        meta_obj = {
            "viewNo": ar_vno,
            "baseTitle": "Ai 研报",
            "title": r_title,
            "subtitle": f"Ai 研报 · {rep.get('date', asof_f)} · {rep.get('source', 'Gemini Deep Research')}",
            "url": canon_url,
            "asof": rep.get("date") or asof_f,
            "summary": (rep.get("digest") or "")[:150],
            "kpis": [
                {"k": "专题分类", "v": rep.get("badge") or "深度研报"},
                {"k": "发布日期", "v": rep.get("date") or asof_f},
                {"k": "正文规模", "v": f"{st.get('chars', 0)/10000:.1f}万字" if st.get("chars", 0) >= 10000 else f"{st.get('chars', 0)}字"},
                {"k": "图表 / 表格", "v": f"{st.get('figures', 0)} 图 / {st.get('tables', 0)} 表"},
            ],
        }
        out_html = build_workbench_slice(
            v="ai_reports", view_no=ar_vno, asof=rep.get("date") or asof,
            page_title=page_title, og_title=r_title, desc=r_desc,
            canon_url=canon_url, wb_url=wb_url, wb_link_label="查看全部 AI 研报 →",
            tpl_style=tpl_style, view_html=ar_view_html, modal_html=modal_html,
            views_cfg=views_cfg, js_modules=["wb_core.js", "wb_ai_reports.js", "wb_share.js"],
            json_blocks={"DATA": safe_json(data_min), "AI_REPORTS": safe_json(single_db)},
            extra_css=solo_ar_css,
            extra_boot_js=f"window.EDSON_REPORT_ID = {json.dumps(rid)};\n",
            meta_obj=meta_obj,
        )
        write_page(slug, out_html, "ai_reports", ar_vno, r_title, r_desc, canon_url)

    # 4. 近期每日复盘单日独立分享页：share/review-<date>.html（最多最近 15 篇）
    rv_view_html = extract_balanced_div(tpl, 'id="V_review"')
    rv_vno = fixed.get("review", "20")
    for rev in (reviews.get("reviews") or [])[:15]:
        rdate = rev.get("date")
        if not rdate:
            continue
        slug = f"review-{rdate}"
        canon_url = f"{ORIGIN}/share/{slug}.html"
        wb_url = f"{ORIGIN}/#review/{rdate}"
        dfmt = fmt_date(rdate)
        r_title = f"A股每日复盘（{dfmt}）· {rev.get('title', '')}"
        r_desc = (rev.get("digest") or rev.get("title") or "")[:150] + f" {BRAND_FOOTER}"
        single_rv = {"meta": reviews.get("meta") or {}, "reviews": [rev]}
        data_min = {
            "meta": w["meta"], "asof": rdate,
            "market": w["market"][-2:],
            "px": {r[0]: px_all[r[0]] for r in w["market"][-2:] if r[0] in px_all},
            "etfs": {}, "boards": [], "boardMom": {},
        }
        solo_rv_css = """
#V_review .wbar, #V_review .lead, #V_review .rv-wrap > .card:first-child{display:none!important}
#V_review .rv-wrap{display:block!important;grid-template-columns:1fr!important}
"""
        meta_obj = {
            "viewNo": rv_vno,
            "baseTitle": "每日复盘",
            "title": f"A股每日复盘（{dfmt}）",
            "subtitle": f"{dfmt} {rev.get('weekday', '')} · 全栏同源复盘",
            "url": canon_url,
            "asof": dfmt,
            "summary": (rev.get("title") or rev.get("digest") or "")[:150],
        }
        out_html = build_workbench_slice(
            v="review", view_no=rv_vno, asof=rdate,
            page_title=f"A股每日复盘（{dfmt}）· EdsonStock", og_title=r_title, desc=r_desc,
            canon_url=canon_url, wb_url=wb_url, wb_link_label="查看全部每日复盘 →",
            tpl_style=tpl_style, view_html=rv_view_html, modal_html=modal_html,
            views_cfg=views_cfg, js_modules=["wb_core.js", "wb_review.js", "wb_share.js"],
            json_blocks={"DATA": safe_json(data_min), "REVIEWS": safe_json(single_rv)},
            extra_css=solo_rv_css,
            extra_boot_js=f"window.EDSON_REVIEW_DATE = {json.dumps(rdate)};\n",
            meta_obj=meta_obj,
        )
        write_page(slug, out_html, "review", rv_vno, r_title, r_desc, canon_url)

    meta_path = os.path.join(OUT_DIR, "meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta_index, f, ensure_ascii=False, indent=2)

    sizes = [v["sizeKB"] for v in meta_index["pages"].values()]
    print(
        "build_share_pages OK | %d pages | total %.2f MB | min %.1f KB | max %.1f KB | asof=%s"
        % (len(sizes), sum(sizes) / 1024, min(sizes), max(sizes), asof_f)
    )


if __name__ == "__main__":
    main()
