/* ===== 19 Ai 研报：文章列表 + 全文详情（含图表放大、表格与参考文献） =====
   数据来自 import_ai_report.py 生成的 data/ai_reports.json，纯 DOM 渲染，无 canvas。
   支持列表检索、摘要导读去重、双列目录跳转、配图点击放大、参考文献折叠。
*/
(function(){
const elData = document.getElementById('AI_REPORTS');
const DB = elData ? JSON.parse(elData.textContent) : {meta:{}, reports:[]};
const ALL = DB.reports || [];
const _initHashRep = (location.hash||'').startsWith('#ai_reports/') ? decodeURIComponent(location.hash.slice('#ai_reports/'.length)) : '';
const _wantId = window.EDSON_REPORT_ID || _initHashRep;
let selId = (_wantId && ALL.some(r=>r.id===_wantId)) ? _wantId : (ALL.length ? ALL[0].id : null);
let query = '';

function safeHref(u){
  if(!u) return '';
  const s = String(u).trim();
  return /^https?:\/\//i.test(s) ? s : '';
}
function renderRuns(runs){
  return (runs || []).map(r=>{
    let t = esc(r.text || '').replace(/\n/g, '<br>');
    if(r.sup) t = '<sup class="ar-sup">'+t+'</sup>';
    if(r.i) t = '<em>'+t+'</em>';
    if(r.b) t = '<strong>'+t+'</strong>';
    const h = safeHref(r.href);
    if(h) t = '<a href="'+esc(h)+'" target="_blank" rel="noopener noreferrer">'+t+'</a>';
    return t;
  }).join('');
}
function fmtChars(n){
  if(!n) return '—';
  return n >= 10000 ? (n/10000).toFixed(1)+'万字' : f0(n)+'字';
}
function filtered(){
  const q = query.trim().toLowerCase();
  if(!q) return ALL;
  return ALL.filter(r=>{
    const hay = [r.title, r.shortTitle, r.badge, r.digest, (r.tags||[]).join(' '), r.date].join(' ').toLowerCase();
    return hay.indexOf(q) >= 0;
  });
}
function thumb(r){
  return '<div class="rv-thumb ar-thumb" title="'+esc(r.date)+' · '+esc(r.badge||'研报')+'">'+
    '<div class="ym">'+esc(r.yearMonth || (r.date||'').slice(0,7).replace('-','.'))+'</div>'+
    '<div class="dd" style="color:var(--gold-on-navy)">'+esc(r.dayNum || (r.date||'').slice(8,10))+'</div>'+
    '<div class="ar-tb">'+esc(r.badge || '研报')+'</div></div>';
}
function openLightbox(src, alt){
  const lb = $('#AR_LB');
  if(!lb) return;
  lb.querySelector('img').src = src;
  lb.querySelector('img').alt = alt || '';
  lb.querySelector('.ar-lb-cap').textContent = alt || '';
  lb.classList.add('open');
}
function closeLightbox(){
  const lb = $('#AR_LB');
  if(lb) lb.classList.remove('open');
}
function renderList(){
  const list = filtered();
  $('#ar-count').textContent = '共 '+ALL.length+' 篇深度研报 · 列表 + 全文阅读';
  $('#ar-count2').textContent = (list.length === ALL.length ? ALL.length : list.length+'/'+ALL.length)+' 篇';
  if(!ALL.length){
    $('#ar-list').innerHTML = '<div style="color:var(--dim2);font-size:12px;padding:14px 4px;line-height:1.8">暂无 AI 研报。</div>';
    return;
  }
  if(!list.length){
    $('#ar-list').innerHTML = '<div style="color:var(--dim2);font-size:12px;padding:14px 4px;line-height:1.8">未找到匹配「'+esc(query)+'」的研报。</div>';
    return;
  }
  if(!list.some(r=>r.id===selId)) selId = list[0].id;
  $('#ar-list').innerHTML = list.map(r=>{
    const st = r.stats || {};
    const tags = r.tags || [];
    return '<div class="rv-item'+(r.id===selId?' on':'')+'" data-id="'+esc(r.id)+'">'+thumb(r)+
      '<div style="min-width:0;flex:1">'+
        '<div class="rv-t">'+esc(r.title)+'</div>'+
        '<div class="rv-d">'+esc(r.date)+' · '+esc(fmtChars(st.chars))+
          (st.figures ? ' · '+st.figures+'图' : '')+
          (st.tables ? ' · '+st.tables+'表' : '')+'</div>'+
        '<div class="rv-tags">'+tags.slice(0,3).map(t=>'<span>'+esc(t)+'</span>').join('')+
          (tags.length>3 ? '<span>+'+(tags.length-3)+'</span>' : '')+'</div>'+
      '</div></div>';
  }).join('')+
  '<div class="rv-next"><div class="d">ARCHIVE · 持续收录</div>'+
    '<div class="t">AI 深度专题研报库</div>'+
    '<div class="s">跨资产关联 · 宏观流动性 · 市场微结构<br>点击左侧条目即刻切换全文与配图</div></div>';

  $$('#ar-list .rv-item').forEach(el=>el.addEventListener('click',()=>{
    selId = el.dataset.id;
    renderList();
    renderDetail();
    const pane = $('#V_ai_reports');
    if(pane) pane.scrollTo({top:0, behavior:'smooth'});
  }));
}
function renderBlock(b){
  if(b.t === 'h2') return '<h2 id="ar-'+esc(b.id)+'">'+esc(b.text)+'</h2>';
  if(b.t === 'h3') return '<h3 id="ar-'+esc(b.id)+'">'+esc(b.text)+'</h3>';
  if(b.t === 'h4') return '<h4>'+esc(b.text)+'</h4>';
  if(b.t === 'p') return '<p>'+renderRuns(b.runs)+'</p>';
  if(b.t === 'ul' || b.t === 'ol'){
    const tag = b.t;
    return '<'+tag+'>'+(b.items||[]).map(it=>'<li>'+renderRuns(it)+'</li>').join('')+'</'+tag+'>';
  }
  if(b.t === 'table'){
    const hdr = (b.headers||[]).map(c=>'<th class="l">'+esc(c).replace(/\n/g,'<br>')+'</th>').join('');
    const rows = (b.rows||[]).map(row=>
      '<tr>'+row.map(c=>'<td class="l">'+esc(c).replace(/\n/g,'<br>')+'</td>').join('')+'</tr>'
    ).join('');
    return '<div class="tw ar-tw"><table><thead><tr>'+hdr+'</tr></thead><tbody>'+rows+'</tbody></table></div>';
  }
  if(b.t === 'img'){
    return '<figure class="ar-fig"><img src="'+esc(b.src)+'" alt="'+esc(b.alt||'研报配图')+'" loading="lazy" data-zoom="1">'+
      '<figcaption>'+esc(b.alt||'研报图表')+' · 点击查看大图</figcaption></figure>';
  }
  return '';
}
function renderDetail(){
  const r = ALL.find(x=>x.id===selId) || ALL[0];
  if(!r){
    $('#ar-meta').textContent = '—';
    $('#ar-detail').innerHTML = '<div class="hint">暂无正文</div>';
    return;
  }
  const st = r.stats || {};
  $('#ar-meta').textContent = esc(r.date)+' · '+esc(r.source || 'AI Research')+
    ' · '+fmtChars(st.chars)+(st.figures?' · '+st.figures+' 图':'')+(st.tables?' · '+st.tables+' 表':'');

  const blocks = r.blocks || [];
  // 提取文首连续导语段（首个表格/图表/H2 之前）作为「核心摘要」，避免与正文首段重复
  let leadEnd = 0;
  while(leadEnd < blocks.length && blocks[leadEnd].t === 'p') leadEnd++;
  const leadBlocks = blocks.slice(0, leadEnd);
  const bodyBlocks = blocks.slice(leadEnd);

  let h = '';
  h += '<header class="ar-header">';
  h += '<h2 class="ar-h1">'+esc(r.title)+'</h2>';
  h += '<div class="ar-meta-bar">';
  h += '<span class="tag real">'+esc(r.badge || '深度研报')+'</span>';
  h += '<span class="tag">'+esc(r.source || 'Gemini Deep Research')+'</span>';
  if(r.asof) h += '<span class="tag">数据截至 '+esc(dateFmt(r.asof))+'</span>';
  h += '<span class="tag">'+esc(fmtChars(st.chars))+'</span>';
  if(st.tables) h += '<span class="tag">'+st.tables+' 张数据表</span>';
  if(st.figures) h += '<span class="tag">'+st.figures+' 张图表</span>';
  if(st.refs) h += '<span class="tag">'+st.refs+' 条引用</span>';
  const su = safeHref(r.sourceUrl);
  if(su){
    h += '<a class="ar-ext" href="'+esc(su)+'" target="_blank" rel="noopener noreferrer">查看原文 ↗</a>';
  }
  h += '<button type="button" class="sh-inline-btn" onclick="window.EDSON_SHARE&&window.EDSON_SHARE.open()">↗ 分享本文</button>';
  h += '</div></header>';

  if(leadBlocks.length){
    h += '<div class="ar-exec"><div class="ar-sum-lbl">核心摘要 · EXECUTIVE SUMMARY</div>'+
      leadBlocks.map(b=>'<p>'+renderRuns(b.runs)+'</p>').join('')+'</div>';
  }else if(r.digest){
    h += '<div class="ar-exec"><div class="ar-sum-lbl">核心摘要 · EXECUTIVE SUMMARY</div><p>'+esc(r.digest)+'</p></div>';
  }

  const toc = (r.toc || []).filter(t=>t.level===2);
  if(toc.length){
    h += '<nav class="ar-toc" aria-label="研报目录"><div class="ar-toc-hd">目录导航</div><div class="ar-toc-grid">'+
      toc.map((t,i)=>'<button type="button" class="ar-toc-btn" data-target="ar-'+esc(t.id)+'">'+
        '<span class="ar-toc-no">'+String(i+1).padStart(2,'0')+'</span>'+
        '<span class="ar-toc-tx">'+esc(t.text)+'</span></button>').join('')+
      '</div></nav>';
  }

  h += '<article class="ar-body">';
  bodyBlocks.forEach(b=>{ h += renderBlock(b); });
  h += '</article>';

  const refs = r.references || [];
  if(refs.length){
    h += '<details class="ar-refs"><summary>引用的著作与数据来源（共 '+refs.length+' 条，点击展开）</summary><ol>';
    refs.forEach(rf=>{
      const href = safeHref(rf.href);
      if(href){
        h += '<li><a href="'+esc(href)+'" target="_blank" rel="noopener noreferrer">'+esc(rf.text || href)+'</a></li>';
      }else{
        h += '<li>'+esc(rf.text || '')+'</li>';
      }
    });
    h += '</ol></details>';
  }

  $('#ar-detail').innerHTML = h;

  $$('#ar-detail .ar-toc-btn').forEach(btn=>btn.addEventListener('click',()=>{
    const target = document.getElementById(btn.dataset.target);
    if(target) target.scrollIntoView({behavior:'smooth', block:'start'});
  }));
  $$('#ar-detail img[data-zoom="1"]').forEach(img=>img.addEventListener('click',()=>{
    openLightbox(img.getAttribute('src'), img.getAttribute('alt'));
  }));
}
function renderCaveat(){
  const el = $('#AR_CAVEAT');
  if(!el) return;
  el.innerHTML = '<b>Ai 研报说明与免责</b><ul>'+
    '<li>本栏目收录基于公开资料与量化检验生成的深度专题研报，采用「文章列表 + 全文」阅读模式，完整保留原文数据表、配图与参考文献。</li>'+
    '<li>专题研报中的观点与数据口径均对应报告标注的截止日期，与本工作台每日盘后自动更新的实时数据栏目相互独立。</li>'+
    '<li><b>所有研报内容仅供参考与研究复盘，不构成任何投资建议或证券买卖依据。</b></li></ul>';
}
function draw(){ renderList(); renderDetail(); }
function init(){
  const qEl = $('#ar-q');
  if(qEl){
    qEl.addEventListener('input', ()=>{ query = qEl.value || ''; renderList(); renderDetail(); });
  }
  const lb = $('#AR_LB');
  if(lb){
    lb.addEventListener('click', closeLightbox);
    document.addEventListener('keydown', e=>{ if(e.key==='Escape') closeLightbox(); });
  }
  renderCaveat();
  MODS.ai_reports = {
    draw,
    current: () => ALL.find(x=>x.id===selId) || ALL[0] || null,
    select: id => { if(ALL.some(x=>x.id===id)){ selId = id; draw(); } },
  };
  draw();
}
init();
})();
