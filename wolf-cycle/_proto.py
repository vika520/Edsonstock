# 原型：统一选段 + 区间失效 + 阶段降级（先验证效果，再落地两套代码）
import json
from backtest_wyckoff import precompute_flat, quantile, ma_shift1, DEFAULT, compute

w=json.load(open('data/wyckoff.json',encoding='utf-8'))
CFG=DEFAULT

def segs_of(flat,win,minlen,n):
    """统一选段：全历史连续 flat 段，只留够长的，取最后一段（页面口径）"""
    out=[];p=win
    while p<n:
        if not flat[p]:p+=1;continue
        st=p
        while p<n and flat[p]:p+=1
        en=p-1
        if en-st>=minlen: out.append((st,en))
    return out

def state(rows,st,en,win,n):
    hs=[rows[i][2] for i in range(st,en+1)]; ls=[rows[i][3] for i in range(st,en+1)]
    hi,lo=quantile(hs,0.92),quantile(ls,0.08)
    E=min(n-1,en+max(win,40))
    brk=lo*0.97
    last=rows[-1][4]
    invalid=False; reason=None
    if n-1>en+3 and last<brk:
        invalid=True
        reason="最新收盘 %.2f < 下沿 %.2f×0.97（跌破 %.1f%%）"%(last,lo,100*(brk-last)/lo)
    pos=100*(last-lo)/(hi-lo) if hi>lo else None
    return hi,lo,E,invalid,reason,pos

print("%-14s %-7s %-8s %-8s %-9s %s"%("标的","区间end","上沿","下沿","最新收盘","修复后判读"))
for sym,bars in w['bars'].items():
    rows=[[r[0].replace('-',''),*r[1:]] for r in bars['240']]
    n=len(rows); win=min(CFG['win'],n//3)
    flat,_=precompute_flat(rows,CFG)
    segs=segs_of(flat,win,CFG['minlen'],n)
    old=compute(rows,CFG)                       # 旧引擎结果
    if not segs:
        print("%-14s %-7s %s"%(sym[:14],"—","无够长区间（旧引擎: %s）"%old['label']));continue
    st,en=segs[-1]
    hi,lo,E,invalid,reason,pos=state(rows,st,en,win,n)
    label="X 区间失效" if invalid else old['label']
    print("%-14s %-7s %-8.1f %-8.1f %-9.1f %s | 旧=%s | 分位=%.1f%% | %s"%(
        sym[:14],rows[en][0],hi,lo,rows[-1][4],label,old['label'],pos if pos else 0,
        reason or ""))
