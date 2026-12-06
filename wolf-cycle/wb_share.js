/* ===== 全站栏目详情分享引擎（wb_share.js）=====
   支持全部 20 个栏目（含 iframe 栏、Canvas 图表栏、Ai 研报单篇、每日复盘单篇）：
   1. 在线独立单栏 HTML 详情页链接（https://edson.hk/share/...），支持 OG/Twitter 卡片预览
   2. 客户端所见即所得「离线单文件 HTML 快照」导出（冻结全部 Canvas→PNG + 内联主题/配图）
   3. 原生 Canvas 合成高清品牌海报 PNG（含核心 KPI、主图、内置 QR 二维码、品牌落款）
   4. 主流社交平台聚合：微信/朋友圈/小红书/微博/X/Telegram/QQ/QQ空间/飞书钉钉/LinkedIn/Reddit/系统原生分享
   零第三方依赖、零外部 CDN 请求。
*/
(function(){
'use strict';

const SHARE_ORIGIN = 'https://edson.hk';
const BRAND_FOOTER = 'EdsonStock 你的股市趋势判断专家 · edson.hk · 作者微信 edsonzj';
const BRAND_DISCLAIMER = '以上数据与内容基于公开市场信息自动整理，仅供参考与研究复盘，不构成任何投资建议或证券买卖依据。';

/* =========================================================================
   一、轻量零依赖 ISO/IEC 18004 QR Code 编码器（Byte 模式 · ECC Level M · V1-V10）
   ========================================================================= */
const QR = (function(){
  // Version 1..10, ECC Level M: [totalCodewords, ecPerBlock, numBlocksGroup1, dataPerBlockG1, numBlocksG2, dataPerBlockG2]
  const VER = [
    null,
    [26,  10, 1, 16, 0, 0],   // V1 (21x21)  cap 14B
    [44,  16, 1, 28, 0, 0],   // V2 (25x25)  cap 26B
    [70,  26, 1, 44, 0, 0],   // V3 (29x29)  cap 42B
    [100, 18, 2, 32, 0, 0],   // V4 (33x33)  cap 62B
    [134, 24, 2, 43, 0, 0],   // V5 (37x37)  cap 84B
    [172, 16, 4, 27, 0, 0],   // V6 (41x41)  cap 106B
    [196, 18, 4, 31, 0, 0],   // V7 (45x45)  cap 122B
    [242, 22, 2, 38, 2, 39],  // V8 (49x49)  cap 152B
    [292, 22, 3, 36, 2, 37],  // V9 (53x53)  cap 180B
    [346, 26, 4, 43, 1, 44],  // V10(57x57)  cap 213B
  ];
  const ALIGN = [
    null, [], [6,18], [6,22], [6,26], [6,30], [6,34],
    [6,22,38], [6,24,42], [6,26,46], [6,28,50]
  ];
  // GF(256) with primitive polynomial 0x11d
  const EXP = new Uint8Array(512), LOG = new Uint8Array(256);
  for(let i=0,x=1;i<255;i++){ EXP[i]=x; EXP[i+255]=x; LOG[x]=i; x<<=1; if(x&256) x^=0x11d; }
  function gfMul(a,b){ return (a===0||b===0)?0:EXP[LOG[a]+LOG[b]]; }
  function rsPoly(deg){
    let p = [1];
    for(let i=0;i<deg;i++){
      const nxt = new Array(p.length+1).fill(0);
      const r = EXP[i];
      for(let j=0;j<p.length;j++){ nxt[j]^=p[j]; nxt[j+1]^=gfMul(p[j],r); }
      p = nxt;
    }
    return p;
  }
  function rsEncode(data, ecLen){
    const gen = rsPoly(ecLen);
    const out = new Uint8Array(ecLen);
    for(let i=0;i<data.length;i++){
      const factor = data[i] ^ out[0];
      for(let j=0;j<ecLen-1;j++) out[j] = out[j+1] ^ gfMul(gen[j+1], factor);
      out[ecLen-1] = gfMul(gen[ecLen], factor);
    }
    return out;
  }
  function utf8Bytes(str){
    return Array.from(new TextEncoder().encode(str));
  }
  function formatBits(mask){
    // ECC M = 00 -> 5-bit data = (0 << 3) | mask
    const data = (0 << 3) | mask;
    let rem = data << 10;
    const poly = 0x537;
    for(let i=14;i>=10;i--) if((rem>>i)&1) rem ^= poly << (i-10);
    return ((data << 10) | rem) ^ 0x5412;
  }
  function versionBits(v){
    let rem = v << 12;
    const poly = 0x1f25;
    for(let i=17;i>=12;i--) if((rem>>i)&1) rem ^= poly << (i-12);
    return (v << 12) | rem;
  }
  function encode(text){
    const bytes = utf8Bytes(text);
    let ver = 0;
    for(let v=1;v<=10;v++){
      const info = VER[v];
      const dataCap = info[2]*info[3] + info[4]*info[5];
      const lenBits = v < 10 ? 8 : 16;
      const maxBytes = Math.floor((dataCap*8 - 4 - lenBits)/8);
      if(bytes.length <= maxBytes){ ver = v; break; }
    }
    if(!ver) throw new Error('QR payload too long');
    const info = VER[ver];
    const dataCap = info[2]*info[3] + info[4]*info[5];
    const bits = [];
    const pushBits = (val, n)=>{ for(let i=n-1;i>=0;i--) bits.push((val>>i)&1); };
    pushBits(0b0100, 4); // Byte mode
    pushBits(bytes.length, ver < 10 ? 8 : 16);
    bytes.forEach(b=>pushBits(b, 8));
    const totalDataBits = dataCap * 8;
    for(let i=0;i<4 && bits.length<totalDataBits;i++) bits.push(0);
    while(bits.length % 8) bits.push(0);
    const codewords = [];
    for(let i=0;i<bits.length;i+=8){
      let b=0; for(let j=0;j<8;j++) b=(b<<1)|bits[i+j];
      codewords.push(b);
    }
    let padToggle = 0;
    while(codewords.length < dataCap){
      codewords.push(padToggle ? 0x11 : 0xEC);
      padToggle ^= 1;
    }
    // Split blocks & compute RS ECC
    const blocks = [], ecs = [];
    let offset = 0;
    const groups = [[info[2], info[3]], [info[4], info[5]]];
    groups.forEach(([cnt, len])=>{
      for(let k=0;k<cnt;k++){
        const blk = codewords.slice(offset, offset+len);
        offset += len;
        blocks.push(blk);
        ecs.push(rsEncode(blk, info[1]));
      }
    });
    const stream = [];
    const maxDataLen = Math.max(info[3], info[5]);
    for(let i=0;i<maxDataLen;i++) blocks.forEach(b=>{ if(i<b.length) stream.push(b[i]); });
    for(let i=0;i<info[1];i++) ecs.forEach(e=>stream.push(e[i]));

    const sz = ver * 4 + 17;
    const mat = Array.from({length:sz}, ()=>new Int8Array(sz)); // 0=empty, 1=black, -1=white
    const isFunc = Array.from({length:sz}, ()=>new Uint8Array(sz));
    const setMod = (r,c,dark,fn)=>{
      if(r<0||r>=sz||c<0||c>=sz) return;
      mat[r][c] = dark ? 1 : -1;
      if(fn) isFunc[r][c] = 1;
    };
    const drawFinder = (r0,c0)=>{
      for(let dr=-1;dr<=7;dr++) for(let dc=-1;dc<=7;dc++){
        const r=r0+dr, c=c0+dc;
        if(r<0||r>=sz||c<0||c>=sz) continue;
        const inOuter = dr>=0&&dr<=6&&dc>=0&&dc<=6;
        const dark = inOuter && (dr===0||dr===6||dc===0||dc===6||(dr>=2&&dr<=4&&dc>=2&&dc<=4));
        setMod(r,c,dark,true);
      }
    };
    drawFinder(0,0); drawFinder(0,sz-7); drawFinder(sz-7,0);
    // Alignment patterns
    const al = ALIGN[ver];
    for(let i=0;i<al.length;i++) for(let j=0;j<al.length;j++){
      const r0=al[i], c0=al[j];
      if(isFunc[r0][c0]) continue;
      for(let dr=-2;dr<=2;dr++) for(let dc=-2;dc<=2;dc++){
        const dark = Math.max(Math.abs(dr),Math.abs(dc))!==1;
        setMod(r0+dr, c0+dc, dark, true);
      }
    }
    // Timing patterns
    for(let i=8;i<sz-8;i++){
      if(!isFunc[6][i]) setMod(6,i,i%2===0,true);
      if(!isFunc[i][6]) setMod(i,6,i%2===0,true);
    }
    // Reserve format areas + dark module
    for(let i=0;i<9;i++){
      if(!isFunc[8][i]) setMod(8,i,false,true);
      if(!isFunc[i][8]) setMod(i,8,false,true);
    }
    for(let i=sz-8;i<sz;i++){
      setMod(8,i,false,true);
      setMod(i,8,false,true);
    }
    setMod(sz-8, 8, true, true);
    // Version info for v >= 7
    if(ver >= 7){
      const vb = versionBits(ver);
      for(let i=0;i<18;i++){
        const dark = !!((vb>>i)&1);
        const r = Math.floor(i/3), c = sz - 11 + (i%3);
        setMod(r,c,dark,true);
        setMod(c,r,dark,true);
      }
    }
    // Place data bits
    let bitIdx = 0;
    for(let col=sz-1; col>=1; col-=2){
      if(col===6) col--;
      const upward = (((sz-1-col)>>1)&1)===0;
      for(let step=0;step<sz;step++){
        const r = upward ? (sz-1-step) : step;
        for(let dc=0;dc<2;dc++){
          const c = col - dc;
          if(isFunc[r][c]) continue;
          const byte = stream[bitIdx>>3] || 0;
          const dark = !!((byte >> (7 - (bitIdx & 7))) & 1);
          mat[r][c] = dark ? 1 : -1;
          bitIdx++;
        }
      }
    }
    // Evaluate 8 masks
    const maskFn = [
      (r,c)=>(r+c)%2===0,
      (r,c)=>r%2===0,
      (r,c)=>c%3===0,
      (r,c)=>(r+c)%3===0,
      (r,c)=>(Math.floor(r/2)+Math.floor(c/3))%2===0,
      (r,c)=>((r*c)%2+(r*c)%3)===0,
      (r,c)=>(((r*c)%2+(r*c)%3)%2)===0,
      (r,c)=>(((r+c)%2+(r*c)%3)%2)===0,
    ];
    function applyMask(m){
      const g = mat.map(row=>Int8Array.from(row));
      for(let r=0;r<sz;r++) for(let c=0;c<sz;c++){
        if(!isFunc[r][c] && maskFn[m](r,c)) g[r][c] = -g[r][c];
      }
      const fb = formatBits(m);
      const b = k => ((fb >> k) & 1) ? 1 : -1;
      // ISO/IEC 18004 Fig. 25: Copy 1 (top-left) MSB=14 -> LSB=0
      const h1 = [0,1,2,3,4,5,7,8];
      for(let idx=0;idx<8;idx++) g[8][h1[idx]] = b(14 - idx);
      const v1 = [7,5,4,3,2,1,0];
      for(let idx=0;idx<7;idx++) g[v1[idx]][8] = b(6 - idx);
      // Copy 2 (bottom-left vertical MSB 14..8 + top-right horizontal LSB 7..0)
      for(let idx=0;idx<7;idx++) g[sz - 1 - idx][8] = b(14 - idx);
      for(let idx=0;idx<8;idx++) g[8][sz - 8 + idx] = b(7 - idx);
      g[sz-8][8] = 1;
      return g;
    }
    function penalty(g){
      let p = 0, darkCnt = 0;
      for(let r=0;r<sz;r++){
        let run=1;
        for(let c=0;c<sz;c++){
          if(g[r][c]>0) darkCnt++;
          if(c>0 && g[r][c]===g[r][c-1]){ run++; if(run===5)p+=3; else if(run>5)p+=1; }
          else run=1;
        }
      }
      for(let c=0;c<sz;c++){
        let run=1;
        for(let r=1;r<sz;r++){
          if(g[r][c]===g[r-1][c]){ run++; if(run===5)p+=3; else if(run>5)p+=1; }
          else run=1;
        }
      }
      for(let r=0;r<sz-1;r++) for(let c=0;c<sz-1;c++){
        const v=g[r][c];
        if(v===g[r][c+1]&&v===g[r+1][c]&&v===g[r+1][c+1]) p+=3;
      }
      const ratio = Math.abs(darkCnt*100/(sz*sz) - 50);
      p += Math.floor(ratio/5) * 10;
      return p;
    }
    let bestG = null, bestP = 1e9;
    for(let m=0;m<8;m++){
      const g = applyMask(m);
      const p = penalty(g);
      if(p < bestP){ bestP = p; bestG = g; }
    }
    return {size: sz, modules: bestG};
  }
  function drawToCanvas(canvas, text, sizePx, fg, bg){
    const qr = encode(text);
    const quiet = 4;
    const total = qr.size + quiet * 2;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(sizePx * dpr);
    canvas.height = Math.round(sizePx * dpr);
    canvas.style.width = sizePx + 'px';
    canvas.style.height = sizePx + 'px';
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr,0,0,dpr,0,0);
    ctx.fillStyle = bg || '#ffffff';
    ctx.fillRect(0,0,sizePx,sizePx);
    const cell = sizePx / total;
    ctx.fillStyle = fg || '#081E38';
    for(let r=0;r<qr.size;r++) for(let c=0;c<qr.size;c++){
      if(qr.modules[r][c] > 0){
        ctx.fillRect(
          Math.floor((c+quiet)*cell),
          Math.floor((r+quiet)*cell),
          Math.ceil(cell),
          Math.ceil(cell)
        );
      }
    }
    return qr;
  }
  return {encode, drawToCanvas};
})();

/* =========================================================================
   二、当前栏目上下文提取（标题 / 子状态路由 / 实时 KPI / 摘要文案）
   ========================================================================= */
function activeViewKey(){
  if(window.EDSON_SHARE_VIEW) return window.EDSON_SHARE_VIEW;
  const raw = (location.hash || '').slice(1).split('/')[0].split('?')[0];
  return (typeof HEAD !== 'undefined' && HEAD[raw]) ? raw : 'wave';
}

function getActiveViewEl(v){
  return document.getElementById('V_' + v) || document.querySelector('.view.active');
}

function cleanText(s){
  return String(s || '').replace(/\s+/g, ' ').trim();
}

function extractLiveKpis(v, viewEl){
  const kpis = [];
  if(!viewEl) return kpis;
  // iframe 视图（wave / breadth）：尝试从同源 iframe 文档取关键指标；若本身已是独立页则直接读当前文档
  if(v === 'wave' || v === 'breadth'){
    try{
      const fr = viewEl ? viewEl.querySelector('iframe') : null;
      const doc = (fr && fr.contentDocument) ? fr.contentDocument : (window.EDSON_STANDALONE ? document : null);
      if(doc){
        doc.querySelectorAll('.kpi, .stat, .metric, .card .k').forEach(el=>{
          const k = cleanText((el.querySelector('.k,.lb,.t')||{}).textContent);
          const val = cleanText((el.querySelector('.v,.val,.num')||{}).textContent);
          if(k && val && kpis.length < 6) kpis.push({k, v:val});
        });
      }
    }catch(e){}
    if(!kpis.length && typeof M !== 'undefined' && M.n){
      const i = M.n - 1;
      if(v === 'wave'){
        kpis.push({k:'上证收盘', v:f2(M.px[i])});
        kpis.push({k:'当日涨跌', v:sgn(M.chg[i])+'%'});
        kpis.push({k:'两市成交', v:f0(M.a[i])+' 亿'});
      }else{
        kpis.push({k:'上涨家数', v:f0(M.up[i])});
        kpis.push({k:'下跌家数', v:f0(M.dn[i])});
        kpis.push({k:'成交额', v:f0(M.a[i])+' 亿'});
      }
    }
    return kpis;
  }
  // 常规视图：提取页面内 .kpi 卡片
  viewEl.querySelectorAll('.kpi').forEach(el=>{
    const k = cleanText((el.querySelector('.k')||{}).textContent);
    const val = cleanText((el.querySelector('.v')||{}).textContent);
    const sub = cleanText((el.querySelector('.s')||{}).textContent);
    if(k && val && kpis.length < 6) kpis.push({k, v:val, s:sub});
  });
  return kpis;
}

function getShareContext(){
  const v = activeViewKey();
  const viewEl = getActiveViewEl(v);
  const head = (typeof HEAD !== 'undefined' && HEAD[v]) ? HEAD[v] : ['VIEW', v];
  const meta = window.EDSON_SHARE_META || null;
  const viewNo = (meta && meta.viewNo) || ((typeof VIEW_NO === 'function') ? VIEW_NO(v) : (head[0]||'').replace('VIEW ',''));
  const baseTitle = (meta && meta.baseTitle) || head[1] || v;
  const asof = (meta && meta.asof) || ((typeof D !== 'undefined' && D.asof) ? dateFmt(D.asof) : (document.getElementById('ASOF')||{}).textContent || '');

  let url = (meta && meta.url) || (SHARE_ORIGIN + '/share/' + encodeURIComponent(v) + '.html');
  let title = (meta && meta.title) || ('EdsonStock · VIEW ' + viewNo + ' ' + baseTitle);
  let subtitle = (meta && meta.subtitle) || ('数据截止 ' + asof);
  let summary = (meta && meta.summary) || '';
  let kpis = (meta && Array.isArray(meta.kpis) && meta.kpis.length) ? meta.kpis : extractLiveKpis(v, viewEl);
  let filename = (meta && meta.filename) || ('EdsonStock_' + viewNo + '_' + baseTitle.replace(/[\\/:*?"<>|\s]+/g,'') + '_' + asof.replace(/-/g,''));
  let tags = (meta && Array.isArray(meta.tags) && meta.tags.length) ? meta.tags : ['#A股', '#市场结构', '#EdsonStock', '#' + baseTitle.replace(/[^\u4e00-\u9fa5A-Za-z0-9]/g,'')];

  // 子状态特化：Ai 研报（具体文章）
  if(v === 'ai_reports' && typeof MODS !== 'undefined' && MODS.ai_reports && MODS.ai_reports.current){
    const r = MODS.ai_reports.current();
    if(r && r.id){
      url = SHARE_ORIGIN + '/share/report-' + encodeURIComponent(r.id) + '.html';
      title = r.title;
      subtitle = 'Ai 研报 · ' + (r.date || asof) + ' · ' + (r.source || 'AI Deep Research');
      const st = r.stats || {};
      kpis = [
        {k:'专题分类', v:r.badge || '深度研报'},
        {k:'发布日期', v:r.date || asof},
        {k:'正文规模', v:st.chars ? (st.chars>=10000 ? (st.chars/10000).toFixed(1)+'万字' : st.chars+'字') : '全文'},
        {k:'图表 / 表格', v:(st.figures||0)+' 图 / '+(st.tables||0)+' 表'},
      ];
      summary = cleanText(r.digest || '').slice(0, 150);
      filename = 'EdsonStock_AI研报_' + (r.shortTitle || r.id).replace(/[\\/:*?"<>|\s]+/g,'');
      tags = ['#A股研报', '#AI深度研报', '#EdsonStock'].concat((r.tags||[]).slice(0,2).map(t=>'#'+t.replace(/\s+/g,'')));
    }
  }
  // 子状态特化：每日复盘（具体日期）
  else if(v === 'review' && typeof MODS !== 'undefined' && MODS.review && MODS.review.current){
    const r = MODS.review.current();
    if(r && r.date){
      url = SHARE_ORIGIN + '/share/review-' + encodeURIComponent(r.date) + '.html';
      title = 'A股每日复盘（' + dateFmt(r.date) + '）';
      subtitle = dateFmt(r.date) + ' ' + (r.weekday || '') + ' · ' + (typeof DATA_VIEW_COUNT !== 'undefined' ? DATA_VIEW_COUNT : 18) + ' 栏同源复盘';
      summary = cleanText(r.title || r.digest || '').slice(0, 160);
      filename = 'EdsonStock_每日复盘_' + r.date;
      tags = ['#A股复盘', '#每日复盘', '#市场结构', '#EdsonStock'];
    }
  }
  // 常规数据栏：自动提炼判读结论 + 前 4 个 KPI
  else {
    const decEl = viewEl ? viewEl.querySelector('[id$="_DEC"], #WY_INFO, #ETF_VERDICT') : null;
    const decTxt = decEl ? cleanText(decEl.textContent) : '';
    const kpiLine = kpis.slice(0, 4).map(x => x.k + ' ' + x.v).join(' ｜ ');
    if(kpiLine){
      summary = kpiLine;
    }else if(decTxt){
      summary = decTxt.slice(0, 130);
    }else{
      const lead = viewEl ? cleanText((viewEl.querySelector('.lead')||{}).textContent) : '';
      summary = lead.slice(0, 130);
    }
  }

  const shareText = '【' + title + '】\n' +
    (summary ? summary + '\n' : '') +
    '数据截止：' + asof + ' ｜ ' + BRAND_FOOTER + '\n' +
    '在线查看：' + url;

  const xhsText = '📊 ' + title + '\n\n' +
    (kpis.length ? kpis.slice(0, 6).map(x => '▸ ' + x.k + '：' + x.v).join('\n') + '\n\n' : '') +
    (summary ? '核心观察：' + summary + '\n\n' : '') +
    '📌 ' + BRAND_FOOTER + '\n⚠️ 数据仅供参考，不构成投资建议。\n\n' +
    tags.join(' ');

  return {v, viewNo, baseTitle, asof, url, title, subtitle, summary, kpis, filename, tags, shareText, xhsText, viewEl};
}

/* =========================================================================
   三、客户端实时「所见即所得」离线单文件 HTML 快照导出
   ========================================================================= */
function imgToDataUrl(img){
  try{
    if(!img || !img.complete || !img.naturalWidth) return null;
    const c = document.createElement('canvas');
    c.width = img.naturalWidth;
    c.height = img.naturalHeight;
    c.getContext('2d').drawImage(img, 0, 0);
    return c.toDataURL('image/png');
  }catch(e){ return null; }
}

function collectStyles(doc){
  let css = '';
  Array.from(doc.querySelectorAll('style')).forEach(st=>{ css += st.textContent + '\n'; });
  return css;
}

function buildOfflineHtml(ctx){
  const theme = document.documentElement.getAttribute('data-theme') || 'paper';
  const viewEl = ctx.viewEl;
  const fav = (document.querySelector('link[rel="icon"]')||{}).href || '';
  const logoImg = document.querySelector('.side .logo img.brand');
  const logoSrc = logoImg ? logoImg.getAttribute('src') : '';

  // 1) iframe 视图（wave / breadth）或独立 wave/breadth 页：冻结文档 DOM + Canvas → PNG
  if((ctx.v === 'wave' || ctx.v === 'breadth')){
    const fr = viewEl ? viewEl.querySelector('iframe') : null;
    const idoc = (fr && fr.contentDocument && fr.contentDocument.documentElement)
      ? fr.contentDocument
      : (window.EDSON_STANDALONE ? document : null);
    if(idoc && idoc.documentElement){
      const clone = idoc.documentElement.cloneNode(true);
      const origCvs = Array.from(idoc.querySelectorAll('canvas'));
      const cloneCvs = Array.from(clone.querySelectorAll('canvas'));
      origCvs.forEach((cv, idx)=>{
        try{
          if(!cv.width || !cv.height) return;
          const url = cv.toDataURL('image/png');
          const im = document.createElement('img');
          im.src = url;
          im.style.cssText = 'display:block;width:100%;height:auto;border-radius:4px';
          if(cloneCvs[idx] && cloneCvs[idx].parentNode){
            cloneCvs[idx].parentNode.replaceChild(im, cloneCvs[idx]);
          }
        }catch(e){}
      });
      clone.querySelectorAll('script, #SH_MODAL, #SH_TOAST, #SHARE_FAB, .sh-standalone-bar, .sh-standalone-ft').forEach(s=>s.remove());
      const body = clone.querySelector('body');
      if(body){
        const hdr = document.createElement('div');
        hdr.style.cssText = 'background:#081E38;color:#F4F1EA;padding:12px 20px;display:flex;align-items:center;gap:12px;flex-wrap:wrap;font:500 13px system-ui,sans-serif;border-bottom:2px solid #D4A94E';
        hdr.innerHTML = '<b>'+esc(ctx.title)+'</b><span style="opacity:.75;font-size:12px">'+esc(ctx.subtitle)+'</span>'+
          '<a href="'+esc(ctx.url)+'" target="_blank" style="margin-left:auto;color:#F0C971;text-decoration:none;font-size:12px">打开在线交互版 ↗</a>';
        body.insertBefore(hdr, body.firstChild);
        const ftr = document.createElement('footer');
        ftr.style.cssText = 'margin:24px auto 32px;max-width:1280px;padding:14px 18px;border-top:1px solid rgba(128,128,128,.3);font:12px/1.8 system-ui,sans-serif;opacity:.82';
        ftr.innerHTML = '<b>'+esc(BRAND_FOOTER)+'</b><br>'+esc(BRAND_DISCLAIMER)+' · 在线原址：<a href="'+esc(ctx.url)+'">'+esc(ctx.url)+'</a>';
        body.appendChild(ftr);
      }
      return '<!doctype html>\n<'+'html lang="zh-CN" data-theme="'+esc(theme)+'">\n' + clone.innerHTML + '\n<'+'/html>';
    }
  }

  // 2) 常规工作台视图：克隆 DOM + 冻结所有 Canvas 为 PNG + 图片转内嵌 base64
  const clone = viewEl ? viewEl.cloneNode(true) : document.createElement('div');
  clone.classList.add('active');
  clone.style.display = 'block';

  // AI 研报 / 每日复盘：剔除左侧列表栏，正文全宽单篇导出
  if(ctx.v === 'ai_reports'){
    const sideCard = clone.querySelector('.ar-side-card');
    if(sideCard) sideCard.remove();
    const wrap = clone.querySelector('.ar-wrap');
    if(wrap) wrap.style.display = 'block';
    const wbar = clone.querySelector('.wbar');
    if(wbar) wbar.remove();
  }else if(ctx.v === 'review'){
    const wrap = clone.querySelector('.rv-wrap');
    if(wrap && wrap.children.length > 1){
      wrap.children[0].remove();
      wrap.style.display = 'block';
    }
    const wbar = clone.querySelector('.wbar');
    if(wbar) wbar.remove();
  }

  // 冻结所有 <canvas> → 高清 PNG <img>
  const origCvs = viewEl ? Array.from(viewEl.querySelectorAll('canvas')) : [];
  const cloneCvs = Array.from(clone.querySelectorAll('canvas'));
  origCvs.forEach((cv, idx)=>{
    try{
      if(!cv.width || !cv.height) return;
      const dataUrl = cv.toDataURL('image/png');
      const im = document.createElement('img');
      im.src = dataUrl;
      im.alt = cv.id || 'chart';
      im.style.cssText = 'display:block;width:100%;height:auto;border-radius:4px';
      const target = cloneCvs[idx];
      if(target && target.parentNode){
        // 解除固定高度裁切，让静态 PNG 自然等比展示
        if(target.parentNode.classList && target.parentNode.classList.contains('cv')){
          target.parentNode.style.height = 'auto';
        }
        target.parentNode.replaceChild(im, target);
      }
    }catch(e){}
  });

  // 相对路径配图转内嵌 base64（保证 100% 离线可读）
  const origImgs = viewEl ? Array.from(viewEl.querySelectorAll('img')) : [];
  const cloneImgs = Array.from(clone.querySelectorAll('img'));
  const imgMap = new Map();
  origImgs.forEach(im=>{
    const s = im.getAttribute('src');
    if(s && !s.startsWith('data:')){
      const d = imgToDataUrl(im);
      if(d) imgMap.set(s, d);
    }
  });
  cloneImgs.forEach(im=>{
    const s = im.getAttribute('src');
    if(s && imgMap.has(s)) im.setAttribute('src', imgMap.get(s));
    else if(s && !s.startsWith('data:') && !/^https?:\/\//i.test(s)){
      im.setAttribute('src', SHARE_ORIGIN + '/' + s.replace(/^\/+/, ''));
    }
  });

  // 清理导出后无交互意义的工具条/按钮提示
  clone.querySelectorAll('.sh-inline-btn').forEach(b=>b.remove());

  const styles = collectStyles(document);
  const extraCss = `
    body{margin:0;background:var(--bg);color:var(--ink)}
    .sh-exp-hd{background:var(--chrome,#081E38);color:#F4F1EA;padding:16px 28px;border-bottom:2px solid var(--gold,#D4A94E);
      display:flex;align-items:center;gap:16px;flex-wrap:wrap}
    .sh-exp-hd img{height:26px;width:auto;display:block}
    .sh-exp-hd .t{font-family:var(--font-display,serif);font-size:18px;font-weight:700;color:#F4F1EA}
    .sh-exp-hd .s{font-size:12px;color:#D9D2C5;margin-top:2px}
    .sh-exp-hd a{margin-left:auto;color:#F0C971;text-decoration:none;font-size:12.5px;font-weight:600;
      border:1px solid rgba(240,201,113,.45);padding:5px 12px;border-radius:4px}
    .sh-exp-wrap{max-width:1360px;margin:0 auto;padding:22px 24px 36px}
    .sh-exp-wrap .view{display:block!important;padding:0!important}
    .sh-exp-ft{max-width:1360px;margin:0 auto 36px;padding:16px 24px;border-top:1px solid var(--hairline,#D8D0C2);
      font-size:12px;line-height:1.85;color:var(--muted,#5C6570)}
    .sh-exp-ft b{color:var(--ink)}
    .sh-exp-ft a{color:var(--link,#0F4C81);text-decoration:none}
    @media(max-width:720px){.sh-exp-hd{padding:12px 14px}.sh-exp-wrap{padding:14px 12px 24px}}
  `;
  return '<!doctype html>\n<'+'html lang="zh-CN" data-theme="'+esc(theme)+'">\n<'+'head>\n'+
    '<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n'+
    '<'+'title>'+esc(ctx.title)+' · EdsonStock<'+'/title>\n'+
    (fav ? '<link rel="icon" type="image/svg+xml" href="'+esc(fav)+'">\n' : '')+
    '<'+'style>\n'+styles+'\n'+extraCss+'\n<'+'/style>\n<'+'/head>\n<'+'body>\n'+
    '<header class="sh-exp-hd">'+
      (logoSrc ? '<img src="'+esc(logoSrc)+'" alt="EdsonStock">' : '')+
      '<div><div class="t">'+esc(ctx.title)+'</div><div class="s">'+esc(ctx.subtitle)+' · 离线快照 HTML</div></div>'+
      '<a href="'+esc(ctx.url)+'" target="_blank" rel="noopener noreferrer">打开在线交互版 ↗</a>'+
    '</header>\n'+
    '<main class="sh-exp-wrap">'+clone.outerHTML+'</main>\n'+
    '<footer class="sh-exp-ft"><b>'+esc(BRAND_FOOTER)+'</b><br>'+esc(BRAND_DISCLAIMER)+
      '<br>在线详情页：<a href="'+esc(ctx.url)+'" target="_blank" rel="noopener noreferrer">'+esc(ctx.url)+'</a> · 快照生成于 '+
      esc(new Date().toLocaleString('zh-CN',{hour12:false}))+'</footer>\n'+
    '<'+'/body>\n<'+'/html>';
}

/* =========================================================================
   四、原生 Canvas 高清品牌海报生成器（支持标准长图 & 小红书 3:4 卡片）
   ========================================================================= */
function wrapLines(ctx, text, maxW, maxLines){
  const lines = [];
  let line = '';
  for(const ch of String(text || '')){
    if(ch === '\n'){ lines.push(line); line = ''; continue; }
    const test = line + ch;
    if(ctx.measureText(test).width > maxW && line){
      lines.push(line);
      line = ch;
      if(maxLines && lines.length >= maxLines - 1) break;
    }else{
      line = test;
    }
  }
  if(line) lines.push(line);
  if(maxLines && lines.length > maxLines){
    lines.length = maxLines;
    lines[maxLines-1] = lines[maxLines-1].slice(0, -1) + '…';
  }
  return lines;
}

function collectVisualSnapshots(ctx){
  const out = [];
  const el = ctx.viewEl;
  if(!el) return out;
  if(ctx.v === 'wave' || ctx.v === 'breadth'){
    try{
      const fr = el.querySelector('iframe');
      const doc = fr && fr.contentDocument;
      if(doc){
        doc.querySelectorAll('canvas').forEach(cv=>{
          if(cv.width > 100 && cv.height > 80 && out.length < 1) out.push({el:cv, w:cv.width, h:cv.height});
        });
      }
    }catch(e){}
    return out;
  }
  if(ctx.v === 'ai_reports'){
    el.querySelectorAll('#ar-detail .ar-fig img').forEach(im=>{
      if(im.complete && im.naturalWidth > 120 && out.length < 1){
        out.push({el:im, w:im.naturalWidth, h:im.naturalHeight});
      }
    });
    return out;
  }
  el.querySelectorAll('canvas').forEach(cv=>{
    if(cv.width > 150 && cv.height > 80 && out.length < 2){
      out.push({el:cv, w:cv.width, h:cv.height});
    }
  });
  return out;
}

function renderPosterCanvas(ctx, mode){
  // mode: 'card' (标准长图 1080w) | 'xhs' (小红书 3:4 1080x1440)
  const isDark = (document.documentElement.getAttribute('data-theme') === 'dark');
  const PAL = isDark ? {
    bg:'#091423', card:'#102238', border:'rgba(176,204,228,.22)',
    ink:'#F4F1EA', muted:'#A8BACB', gold:'#F0C971', headBg:'#061326'
  } : {
    bg:'#F4F1EA', card:'#FFFFFF', border:'#DCD4C5',
    ink:'#142132', muted:'#5A6673', gold:'#A67B28', headBg:'#081E38'
  };
  const W = 1080;
  const pad = 48;
  const innerW = W - pad * 2;
  const visuals = collectVisualSnapshots(ctx);
  const showVis = (mode === 'xhs') ? visuals.slice(0, 1) : visuals.slice(0, 2);

  // 先预估总高度
  const tmp = document.createElement('canvas').getContext('2d');
  tmp.font = '700 40px "Noto Serif SC","Songti SC",serif';
  const titleLines = wrapLines(tmp, ctx.title, innerW, 3);
  tmp.font = '400 24px "Noto Sans SC","PingFang SC",sans-serif';
  const sumLines = wrapLines(tmp, ctx.summary || '', innerW - 36, mode === 'xhs' ? 5 : 4);

  const kpis = ctx.kpis.slice(0, 6);
  const kpiCols = kpis.length >= 4 ? 3 : Math.max(1, kpis.length);
  const kpiRows = kpis.length ? Math.ceil(kpis.length / kpiCols) : 0;
  const kpiH = kpiRows ? (kpiRows * 116 + (kpiRows - 1) * 16 + 24) : 0;

  let visTotalH = 0;
  const visBoxes = showVis.map(v=>{
    const maxH = mode === 'xhs' ? 460 : 520;
    const h = Math.min(maxH, Math.round(innerW * (v.h / Math.max(1, v.w))));
    visTotalH += h + 24;
    return {v, h};
  });

  const headH = 128;
  const titleH = titleLines.length * 54 + 44;
  const sumH = sumLines.length ? (sumLines.length * 36 + 46) : 0;
  const footH = 228;
  const calcH = headH + 34 + titleH + sumH + kpiH + visTotalH + 26 + footH;
  const H = (mode === 'xhs') ? Math.max(1440, calcH) : Math.max(820, calcH);

  const canvas = document.createElement('canvas');
  canvas.width = W;
  canvas.height = H;
  const g = canvas.getContext('2d');

  // 背景
  g.fillStyle = PAL.bg;
  g.fillRect(0, 0, W, H);

  // 1) 顶部品牌海军蓝眉栏
  g.fillStyle = PAL.headBg;
  g.fillRect(0, 0, W, headH);
  g.fillStyle = '#D4A94E';
  g.fillRect(0, headH - 4, W, 4);

  g.fillStyle = '#F4F1EA';
  g.font = '700 32px "Noto Serif SC","Songti SC",serif';
  g.textBaseline = 'middle';
  g.fillText('EdsonStock', pad, 48);
  g.fillStyle = '#F0C971';
  g.font = '500 20px "Noto Sans SC","PingFang SC",sans-serif';
  g.fillText('你的股市趋势判断专家', pad + 196, 49);

  g.fillStyle = '#B8C9DB';
  g.font = '500 20px "Noto Sans SC","PingFang SC",sans-serif';
  g.fillText('VIEW ' + ctx.viewNo + ' · ' + ctx.subtitle, pad, 92);

  g.textAlign = 'right';
  g.fillStyle = '#F0C971';
  g.font = '600 20px ui-monospace,Consolas,monospace';
  g.fillText('edson.hk', W - pad, 49);
  g.textAlign = 'left';

  let y = headH + 38;

  // 2) 栏目标题
  g.fillStyle = PAL.ink;
  g.font = '700 40px "Noto Serif SC","Songti SC",serif';
  titleLines.forEach(line=>{
    g.fillText(line, pad, y + 20);
    y += 54;
  });
  y += 14;

  // 3) 摘要卡
  if(sumLines.length){
    const bh = sumLines.length * 36 + 30;
    g.fillStyle = PAL.card;
    g.strokeStyle = PAL.border;
    g.lineWidth = 1.5;
    g.fillRect(pad, y, innerW, bh);
    g.strokeRect(pad, y, innerW, bh);
    g.fillStyle = '#D4A94E';
    g.fillRect(pad, y, 6, bh);
    g.fillStyle = PAL.ink;
    g.font = '400 24px "Noto Sans SC","PingFang SC",sans-serif';
    sumLines.forEach((line, i)=>{
      g.fillText(line, pad + 24, y + 28 + i * 36);
    });
    y += bh + 22;
  }

  // 4) KPI 网格
  if(kpis.length){
    const gap = 16;
    const cw = Math.floor((innerW - gap * (kpiCols - 1)) / kpiCols);
    const ch = 116;
    kpis.forEach((kp, idx)=>{
      const r = Math.floor(idx / kpiCols), c = idx % kpiCols;
      const x0 = pad + c * (cw + gap), y0 = y + r * (ch + gap);
      g.fillStyle = PAL.card;
      g.strokeStyle = PAL.border;
      g.lineWidth = 1.5;
      g.fillRect(x0, y0, cw, ch);
      g.strokeRect(x0, y0, cw, ch);
      g.fillStyle = PAL.muted;
      g.font = '500 20px "Noto Sans SC","PingFang SC",sans-serif';
      g.fillText(kp.k.slice(0, 14), x0 + 18, y0 + 34);
      g.fillStyle = PAL.ink;
      g.font = '700 30px ui-monospace,"Noto Sans SC",sans-serif';
      g.fillText(kp.v.slice(0, 16), x0 + 18, y0 + 78);
    });
    y += kpiRows * ch + (kpiRows - 1) * gap + 26;
  }

  // 5) 主图表截图
  visBoxes.forEach(({v, h})=>{
    g.fillStyle = isDark ? '#081E38' : '#FFFFFF';
    g.strokeStyle = PAL.border;
    g.lineWidth = 1.5;
    g.fillRect(pad, y, innerW, h);
    g.strokeRect(pad, y, innerW, h);
    try{
      // 等比居中绘制
      const scale = Math.min((innerW - 12) / v.w, (h - 12) / v.h);
      const dw = v.w * scale, dh = v.h * scale;
      const dx = pad + (innerW - dw) / 2, dy = y + (h - dh) / 2;
      g.drawImage(v.el, dx, dy, dw, dh);
    }catch(e){}
    y += h + 24;
  });

  // 6) 底部品牌落款 + 扫码二维码
  const fy = H - footH;
  g.fillStyle = PAL.headBg;
  g.fillRect(0, fy, W, footH);
  g.fillStyle = '#D4A94E';
  g.fillRect(0, fy, W, 3);

  // 右侧二维码白底卡片
  const qrSize = 156;
  const qrX = W - pad - qrSize - 14;
  const qrY = fy + Math.round((footH - qrSize - 16) / 2);
  g.fillStyle = '#FFFFFF';
  g.fillRect(qrX - 8, qrY - 8, qrSize + 16, qrSize + 16);
  const qrCv = document.createElement('canvas');
  try{
    QR.drawToCanvas(qrCv, ctx.url, qrSize, '#081E38', '#FFFFFF');
    g.drawImage(qrCv, qrX, qrY, qrSize, qrSize);
  }catch(e){}

  // 左侧品牌与免责文案
  const textMaxW = qrX - pad - 36;
  g.fillStyle = '#F0C971';
  g.font = '700 24px "Noto Sans SC","PingFang SC",sans-serif';
  g.fillText('扫码查看在线交互原页 · 每日盘后自动更新', pad, fy + 52);

  g.fillStyle = '#F4F1EA';
  g.font = '600 22px "Noto Sans SC","PingFang SC",sans-serif';
  const brandLines = wrapLines(g, BRAND_FOOTER, textMaxW, 2);
  brandLines.forEach((ln, i)=> g.fillText(ln, pad, fy + 96 + i * 32));

  g.fillStyle = '#9FB2C6';
  g.font = '400 18px "Noto Sans SC","PingFang SC",sans-serif';
  const discLines = wrapLines(g, '免责声明：' + BRAND_DISCLAIMER, textMaxW, 2);
  discLines.forEach((ln, i)=> g.fillText(ln, pad, fy + 160 + i * 26));

  return canvas;
}

/* =========================================================================
   五、分享弹窗 UI 与 10+ 社交平台交互
   ========================================================================= */
let curCtx = null;
let curTab = 'link';      // 'link' | 'html' | 'poster'
let posterMode = 'card';  // 'card' | 'xhs'
let lastPosterCanvas = null;

function toast(msg){
  const el = document.getElementById('SH_TOAST');
  if(!el) return;
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(el._t);
  el._t = setTimeout(()=>el.classList.remove('show'), 2600);
}

async function copyText(text, okMsg){
  try{
    if(navigator.clipboard && navigator.clipboard.writeText){
      await navigator.clipboard.writeText(text);
    }else{
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.cssText = 'position:fixed;left:-9999px;top:0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      ta.remove();
    }
    toast(okMsg || '已复制到剪贴板');
    return true;
  }catch(e){
    toast('复制失败，请手动选中复制');
    return false;
  }
}

function downloadBlob(blob, filename){
  const u = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = u;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  setTimeout(()=>{ URL.revokeObjectURL(u); a.remove(); }, 1500);
}

async function shareFileOrDownload(blob, filename, title, text){
  try{
    const file = new File([blob], filename, {type: blob.type});
    if(navigator.canShare && navigator.canShare({files:[file]})){
      await navigator.share({files:[file], title, text});
      toast('已调用系统分享面板');
      return;
    }
  }catch(e){
    if(e && e.name === 'AbortError') return;
  }
  downloadBlob(blob, filename);
  toast('已导出：' + filename);
}

function openPlatform(key){
  if(!curCtx) return;
  const noteEl = document.getElementById('SH_NOTE');
  const note = (noteEl && noteEl.value.trim()) ? noteEl.value.trim() : curCtx.summary;
  const url = curCtx.url;
  const title = curCtx.title;
  const full = '【' + title + '】' + (note ? ' ' + note : '') + ' · ' + BRAND_FOOTER;
  const eUrl = encodeURIComponent(url);
  const eTitle = encodeURIComponent(full);
  const eSum = encodeURIComponent(note || curCtx.subtitle);

  if(key === 'wechat'){
    const box = document.getElementById('SH_QR_BOX');
    if(box){
      box.classList.add('open');
      const cv = document.getElementById('SH_QR_CV');
      if(cv) QR.drawToCanvas(cv, url, 172, '#081E38', '#ffffff');
    }
    copyText(curCtx.shareText, '已展开微信二维码，并复制分享摘要与链接');
    return;
  }
  if(key === 'moments'){
    posterMode = 'card';
    switchTab('poster');
    toast('已生成朋友圈高清海报，保存图片即可发圈');
    return;
  }
  if(key === 'xhs'){
    posterMode = 'xhs';
    switchTab('poster');
    copyText(curCtx.xhsText, '已生成小红书 3:4 竖版卡片并复制带标签正文');
    return;
  }
  if(key === 'weibo'){
    window.open('https://service.weibo.com/share/share.php?url=' + eUrl + '&title=' + eTitle, '_blank', 'noopener,noreferrer,width=680,height=520');
    return;
  }
  if(key === 'x'){
    const tw = encodeURIComponent(title + (note ? ' — ' + note.slice(0, 90) : '') + ' ' + curCtx.tags.slice(0, 3).join(' '));
    window.open('https://twitter.com/intent/tweet?text=' + tw + '&url=' + eUrl, '_blank', 'noopener,noreferrer,width=640,height=480');
    return;
  }
  if(key === 'telegram'){
    window.open('https://t.me/share/url?url=' + eUrl + '&text=' + encodeURIComponent(title + (note ? '\n' + note : '')), '_blank', 'noopener,noreferrer,width=640,height=520');
    return;
  }
  if(key === 'qq'){
    window.open('https://connect.qq.com/widget/shareqq/index.html?url=' + eUrl + '&title=' + encodeURIComponent(title) + '&summary=' + eSum + '&site=EdsonStock', '_blank', 'noopener,noreferrer,width=720,height=560');
    return;
  }
  if(key === 'qzone'){
    window.open('https://sns.qzone.qq.com/cgi-bin/qzshare/cgi_qzshare_onekey?url=' + eUrl + '&title=' + encodeURIComponent(title) + '&summary=' + eSum, '_blank', 'noopener,noreferrer,width=720,height=560');
    return;
  }
  if(key === 'feishu'){
    copyText(curCtx.shareText, '已复制飞书 / 钉钉 / 企微群聊卡片摘要，直接粘贴发送');
    return;
  }
  if(key === 'linkedin'){
    window.open('https://www.linkedin.com/sharing/share-offsite/?url=' + eUrl, '_blank', 'noopener,noreferrer,width=680,height=560');
    return;
  }
  if(key === 'reddit'){
    window.open('https://www.reddit.com/submit?url=' + eUrl + '&title=' + encodeURIComponent(title), '_blank', 'noopener,noreferrer,width=760,height=600');
    return;
  }
  if(key === 'native'){
    if(navigator.share){
      navigator.share({title, text: note + '\n' + BRAND_FOOTER, url}).catch(()=>{});
    }else{
      copyText(curCtx.shareText, '当前浏览器不支持系统分享，已复制完整文案与链接');
    }
    return;
  }
}

function renderPosterPreview(){
  if(!curCtx) return;
  const wrap = document.getElementById('SH_POSTER_PRE');
  if(!wrap) return;
  document.querySelectorAll('#SH_PMODE button').forEach(b=>{
    b.classList.toggle('on', b.dataset.m === posterMode);
  });
  const noteEl = document.getElementById('SH_NOTE');
  const ctx = Object.assign({}, curCtx, {summary: (noteEl && noteEl.value.trim()) || curCtx.summary});
  lastPosterCanvas = renderPosterCanvas(ctx, posterMode);
  wrap.innerHTML = '';
  const im = document.createElement('img');
  im.src = lastPosterCanvas.toDataURL('image/png');
  im.alt = '分享海报预览';
  wrap.appendChild(im);
}

function switchTab(tab){
  curTab = tab;
  document.querySelectorAll('#SH_TABS button').forEach(b=>{
    b.classList.toggle('on', b.dataset.t === tab);
  });
  document.querySelectorAll('.sh-pane').forEach(p=>{
    p.classList.toggle('on', p.dataset.p === tab);
  });
  if(tab === 'poster'){
    requestAnimationFrame(renderPosterPreview);
  }
}

function openShareModal(){
  curCtx = getShareContext();
  const modal = document.getElementById('SH_MODAL');
  if(!modal) return;
  const set = (id, v)=>{ const el = document.getElementById(id); if(el) el.textContent = v; };
  set('SH_TITLE', curCtx.title);
  set('SH_SUB', 'VIEW ' + curCtx.viewNo + ' · ' + curCtx.subtitle);
  const urlInp = document.getElementById('SH_URL');
  if(urlInp) urlInp.value = curCtx.url;
  const noteEl = document.getElementById('SH_NOTE');
  if(noteEl) noteEl.value = curCtx.summary || '';
  const kpiWrap = document.getElementById('SH_KPIS');
  if(kpiWrap){
    kpiWrap.innerHTML = curCtx.kpis.slice(0, 4).map(x=>
      '<span class="sh-chip"><i>'+esc(x.k)+'</i><b>'+esc(x.v)+'</b></span>'
    ).join('');
  }
  const qrCv = document.getElementById('SH_QR_CV');
  if(qrCv){
    try{ QR.drawToCanvas(qrCv, curCtx.url, 172, '#081E38', '#ffffff'); }catch(e){}
  }
  const qrBox = document.getElementById('SH_QR_BOX');
  if(qrBox) qrBox.classList.remove('open');
  switchTab('link');
  modal.classList.add('open');
  document.body.style.overflow = 'hidden';
}

function closeShareModal(){
  const modal = document.getElementById('SH_MODAL');
  if(modal) modal.classList.remove('open');
  document.body.style.overflow = '';
}

function bindEvents(){
  ['SHARE_BTN', 'SHARE_FAB'].forEach(id=>{
    const el = document.getElementById(id);
    if(el) el.addEventListener('click', openShareModal);
  });
  const modal = document.getElementById('SH_MODAL');
  if(!modal) return;
  modal.addEventListener('click', e=>{ if(e.target === modal) closeShareModal(); });
  const closeBtn = document.getElementById('SH_CLOSE');
  if(closeBtn) closeBtn.addEventListener('click', closeShareModal);
  document.addEventListener('keydown', e=>{
    if(e.key === 'Escape' && modal.classList.contains('open')) closeShareModal();
  });

  document.querySelectorAll('#SH_TABS button').forEach(b=>{
    b.addEventListener('click', ()=>switchTab(b.dataset.t));
  });
  document.querySelectorAll('#SH_PLATFORMS button').forEach(b=>{
    b.addEventListener('click', ()=>openPlatform(b.dataset.k));
  });
  document.querySelectorAll('#SH_PMODE button').forEach(b=>{
    b.addEventListener('click', ()=>{ posterMode = b.dataset.m; renderPosterPreview(); });
  });

  const copyUrlBtn = document.getElementById('SH_COPY_URL');
  if(copyUrlBtn) copyUrlBtn.addEventListener('click', ()=> curCtx && copyText(curCtx.url, '已复制本栏独立链接'));

  const copyAllBtn = document.getElementById('SH_COPY_ALL');
  if(copyAllBtn) copyAllBtn.addEventListener('click', ()=>{
    if(!curCtx) return;
    const note = (document.getElementById('SH_NOTE')||{}).value || curCtx.summary;
    const txt = '【' + curCtx.title + '】\n' + (note ? note + '\n' : '') +
      '数据截止：' + curCtx.asof + ' ｜ ' + BRAND_FOOTER + '\n在线查看：' + curCtx.url;
    copyText(txt, '已复制标题、核心摘要与链接');
  });

  const openPageBtn = document.getElementById('SH_OPEN_PAGE');
  if(openPageBtn) openPageBtn.addEventListener('click', ()=>{
    if(curCtx) window.open(curCtx.url, '_blank', 'noopener,noreferrer');
  });

  // 离线 HTML 快照导出 / 分享 / 复制源码
  const dlHtmlBtn = document.getElementById('SH_DL_HTML');
  if(dlHtmlBtn) dlHtmlBtn.addEventListener('click', ()=>{
    if(!curCtx) return;
    const html = buildOfflineHtml(curCtx);
    const blob = new Blob(['\uFEFF' + html], {type:'text/html;charset=utf-8'});
    downloadBlob(blob, curCtx.filename + '.html');
    toast('已导出离线单文件 HTML（含高清图表与品牌落款）');
  });

  const shareHtmlBtn = document.getElementById('SH_SHARE_HTML');
  if(shareHtmlBtn) shareHtmlBtn.addEventListener('click', ()=>{
    if(!curCtx) return;
    const html = buildOfflineHtml(curCtx);
    const blob = new Blob(['\uFEFF' + html], {type:'text/html;charset=utf-8'});
    shareFileOrDownload(blob, curCtx.filename + '.html', curCtx.title, curCtx.shareText);
  });

  const copyHtmlBtn = document.getElementById('SH_COPY_HTML');
  if(copyHtmlBtn) copyHtmlBtn.addEventListener('click', ()=>{
    if(!curCtx) return;
    const html = buildOfflineHtml(curCtx);
    copyText(html, '已复制本栏完整独立 HTML 源码（' + Math.round(html.length/1024) + ' KB）');
  });

  // 高清海报下载 / 分享 / 复制小红书文案
  const dlPngBtn = document.getElementById('SH_DL_PNG');
  if(dlPngBtn) dlPngBtn.addEventListener('click', ()=>{
    if(!curCtx) return;
    if(!lastPosterCanvas) renderPosterPreview();
    lastPosterCanvas.toBlob(blob=>{
      if(blob){
        downloadBlob(blob, curCtx.filename + (posterMode==='xhs'?'_小红书':'_海报') + '.png');
        toast('已保存高清海报 PNG');
      }
    }, 'image/png');
  });

  const sharePngBtn = document.getElementById('SH_SHARE_PNG');
  if(sharePngBtn) sharePngBtn.addEventListener('click', ()=>{
    if(!curCtx) return;
    if(!lastPosterCanvas) renderPosterPreview();
    lastPosterCanvas.toBlob(blob=>{
      if(blob) shareFileOrDownload(blob, curCtx.filename + '.png', curCtx.title, curCtx.shareText);
    }, 'image/png');
  });

  const copyXhsBtn = document.getElementById('SH_COPY_XHS');
  if(copyXhsBtn) copyXhsBtn.addEventListener('click', ()=> curCtx && copyText(curCtx.xhsText, '已复制小红书图文正文与话题标签'));
}

// 暴露全局钩子，供文章内「分享本文」按钮及独立页调用
window.EDSON_SHARE = {
  open: openShareModal,
  close: closeShareModal,
  getContext: getShareContext,
  buildOfflineHtml: ()=>buildOfflineHtml(getShareContext()),
  renderPoster: (mode)=>renderPosterCanvas(getShareContext(), mode || 'card'),
  QR: QR,
};

bindEvents();
})();
