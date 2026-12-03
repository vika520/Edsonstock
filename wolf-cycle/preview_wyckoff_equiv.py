import json, pathlib
from playwright.sync_api import sync_playwright
from backtest_wyckoff import compute, DEFAULT, cfg_for
ROOT=pathlib.Path(r"C:/Users/Admin/WorkBuddy/2026-11-14-11-50-05")
CHROME=r"C:/Users/Admin/AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe"
w=json.load(open('data/wyckoff.json',encoding='utf-8'))
syms=[s['code'] for s in w['symbols']]
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,executable_path=CHROME,args=["--no-sandbox"])
    pg=b.new_page(viewport={"width":1600,"height":1100})
    errs=[]
    pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto((ROOT/"A股市场结构工作台.html").as_uri()+"#wyckoff",wait_until="load",timeout=180000)
    pg.wait_for_timeout(1500)
    pg.locator('#NAV button[data-v="wyckoff"]').click(); pg.wait_for_timeout(500)
    print("%-14s %-6s %-26s %-26s %s"%("标的","周期","页面判读","复盘引擎","一致"))
    bad=[]; total=0
    tfs=['240','1200','60','30','15']
    for sym in syms:
        for tf in tfs:
            if tf not in w['bars'][sym]: continue
            pg.locator('#wy-sym').select_option(sym)
            pg.locator('#wy-tf button[data-t="%s"]' % tf).click()
            pg.wait_for_timeout(160)
            page_phase=pg.locator('#WY_INFO div[style*="font-size:16px"]').first.inner_text().strip()
            rows=[[x[0].replace('-',''),*x[1:]] for x in w['bars'][sym][tf]]
            eng=compute(rows,cfg_for(tf))
            ok=(page_phase==eng['label'])
            total+=1
            if total<=12 or not ok:
                print("%-14s %-6s %-26s %-26s %s"%(sym[:14],tf,(page_phase or '—')[:24],eng['label'][:24],"✓" if ok else "✗"))
            if not ok: bad.append((sym,tf,page_phase,eng['label']))
    print("对比组合数:",total,"| 不一致数:",len(bad))
    print("ERRORS:",errs or "none")
    assert not errs
    b.close()
assert not bad, bad
print("PAGE-ENGINE EQUIVALENCE PASS")
