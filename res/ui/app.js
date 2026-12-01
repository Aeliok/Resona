
'use strict';
/* ───────── helpers ───────── */
const $=id=>document.getElementById(id);
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const api=()=>window.pywebview&&window.pywebview.api;
const ico=(n,f,c)=>`<svg class="i${f?' f':''}${c?' '+c:''}"><use href="#i-${n}"/></svg>`;
const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const fmtT=s=>{s=Math.max(0,Math.floor(s||0));return Math.floor(s/60)+':'+String(s%60).padStart(2,'0')};
const fmtSize=b=>b>=1073741824?(b/1073741824).toFixed(2)+' GB':b>=1048576?(b/1048576).toFixed(1)+' MB':Math.max(1,Math.round(b/1024))+' KB';
const plural=(n,a,b)=>n+' '+(n===1?a:b);
const hue=s=>{let h=0;for(let i=0;i<s.length&&i<40;i++)h=(h*31+s.charCodeAt(i))%360;return h};
const shortPath=p=>String(p||'').split(/[\\/]/).filter(Boolean).slice(-2).join('/');
const fmtDate=ts=>{if(!ts)return '—';const d=new Date(ts*1000);return d.toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'})};
let tmr;
function toast(t,k){const e=$('toast');e.textContent=t;e.className='toast glass show '+(k||'');clearTimeout(tmr);tmr=setTimeout(()=>e.classList.remove('show'),k==='err'?7000:4200)}
async function call(k,...a){
  const t0=performance.now();
  try{const f=api();if(!f)return undefined;const r=await f[k](...a);dbgAct(k,t0,1);return r}
  catch(e){dbgAct(k,t0,0);dbgPush('api · '+k,(e&&e.message)||e,e&&e.stack);toast(String((e&&e.message)||e),'err');return undefined}}

/* ───────── Debug: what goes wrong in the page is kept (and sent to Python) for the Debug report ───────── */
const DBG={errs:[],acts:[],n:0};
const DBG_QUIET={mini_push:1,mini_boot:1,dbg_note:1,dbg_state:1};
function dbgAct(k,t0,ok){if(DBG_QUIET[k])return;DBG.acts.push([Date.now(),k,Math.round(performance.now()-t0),ok]);if(DBG.acts.length>80)DBG.acts.shift()}
function dbgCount(n){
  DBG.n=n|0;const b=$('dbgBdg');
  if(b){b.hidden=!DBG.n;b.textContent=DBG.n>99?'99+':String(DBG.n)}
  const nb=$('nbDbg');if(nb)nb.hidden=!DBG.n;
  const s=$('dbgSum');if(s){s.classList.toggle('bad',DBG.n>0);$('dbgSumT').textContent=DBG.n?plural(DBG.n,'error','errors')+' captured since Resona started.':'No errors captured since Resona started.';$('dbgN').textContent=DBG.n}
}
function dbgSend(e){
  const f=api();if(!f||!f.dbg_note)return false;
  e.sent=1;
  try{Promise.resolve(f.dbg_note(e.src,e.msg,e.stack,e.lv)).then(n=>{if(typeof n==='number')dbgCount(n)},()=>{e.sent=0})}catch(_){e.sent=0}
  return !!e.sent;
}
function dbgPush(src,msg,stack,lv){
  try{
    msg=String(msg==null?'':msg).slice(0,600);stack=String(stack||'').slice(0,2400);
    if(/ResizeObserver loop/.test(msg))return;
    const last=DBG.errs[DBG.errs.length-1];
    if(last&&last.src===src&&last.msg===msg){last.n++;return}
    const e={t:Date.now(),src,msg,stack,lv:lv==='warn'?'warn':'error',n:1,sent:0};
    DBG.errs.push(e);if(DBG.errs.length>60)DBG.errs.shift();
    if(!dbgSend(e)&&e.lv==='error')dbgCount(DBG.n+1);
  }catch(_){}
}
function dbgFlush(){for(const e of DBG.errs)if(!e.sent)dbgSend(e)}
window.addEventListener('error',e=>{dbgPush('error',(e.message||'Script error')+' @ '+String(e.filename||'').split('/').pop()+':'+e.lineno+':'+e.colno,e.error&&e.error.stack)});
window.addEventListener('unhandledrejection',e=>{const r=e.reason;dbgPush('promise',(r&&r.message)||String(r),r&&(r.stack||r.name))});
(()=>{const ce=console.error;console.error=function(){
  try{dbgPush('console',[].map.call(arguments,x=>x instanceof Error?(x.stack||x.message):(x&&typeof x==='object')?JSON.stringify(x):String(x)).join(' '))}catch(_){}
  return ce.apply(console,arguments)}})();
function dbgInfo(){
  const now=Date.now();
  const rows=[...document.querySelectorAll('#list .row')].slice(-15).map(r=>({t:(r.querySelector('b')||{}).textContent||'',s:(r.querySelector('.st')||{}).textContent||''}));
  return {w:innerWidth,h:innerHeight,dpr:+(devicePixelRatio||1).toFixed(2),ua:navigator.userAgent,tab,theme:P.theme,
    playing:!!(au&&!au.paused&&au.src),qlen:Q.length,
    acts:DBG.acts.slice(-40).map(a=>[Math.round((a[0]-now)/1000),a[1],a[2],a[3]]),queue:rows,
    late:DBG.errs.filter(e=>!e.sent).map(e=>({t:e.t,src:e.src,msg:e.msg,stack:e.stack,n:e.n}))}}

/* ───────── themes ───────── */
const THEMES=[['resona','Resona',['#5CF2FF','#FF5CD0','#FFB04D']],['violet','Violet',['#7C5CFF','#B49CFF','#E4DBFF']],['cyan','Cyan',['#12C4FF','#5CF2FF','#C4FBFF']],
  ['ember','Ember',['#FFB04D','#FF6A3D','#FF4FB8']],['acid','Acid',['#C6FF3D','#5CF2A0','#5CF2FF']],['mono','Mono',['#FFFFFF','#A8A8A8','#EDEDED']],
  ['sunset','Sunset',['#FF8A3D','#FF3D81','#7A3DFF']],['ocean','Ocean',['#00E0FF','#2F7BFF','#6A3BF0']],['sakura','Sakura',['#FFB3D1','#FF7AB6','#FFE0EE']],
  ['emerald','Emerald',['#00F5A0','#00C2C7','#9BFFD6']],['gold','Gold',['#FFE27A','#FFB21E','#FF7A1A']],['crimson','Crimson',['#FF3D5A','#FF1F8E','#FF8A5C']],
  ['ice','Ice',['#C8F1FF','#8FD3FF','#F2FBFF']],['aurora','Aurora',['#5CFFB8','#5C9DFF','#C45CFF']],['neon','Neon',['#FF2BD6','#7A2BFF','#2BE0FF']],
  ['lava','Lava',['#FF5A1F','#FF2D2D','#FFC21F']],
  ['amber','Amber',['#FCA311','#FFC24D','#E58A00']],['lime','Lime',['#CCFF33','#E5FF8A','#9ED600']],['citrus','Citrus',['#FCA311','#CCFF33','#FCA311']],
  ['navy','Navy',['#5BA3EA','#2F78C4','#1D5599']],['cobalt','Cobalt',['#4DA6FF','#0A84F0','#00549E']],['marine','Marine',['#FCA311','#E8EEF8','#3F8FE0']],
  ['auto','Cover',['#5CF2FF','#FF5CD0','#FFB04D']]];
const SORTS=[['added','Date added',0],['modified','Last modified',0],['title','Title',1],['artist','Artist',1],['album','Album',1],['year','Year',0],['dur','Duration',0],['size','File size',0],['br','Bitrate',0],['plays','Most played',0],['recent','Recently played',0]];
const SORT_LABEL=Object.fromEntries(SORTS.map(s=>[s[0],s[1]]));
const SORT_ASC=Object.fromEntries(SORTS.map(s=>[s[0],!!s[2]]));

/* ───────── state ───────── */
let P={fmt:'mp3',q:'320',square:true,theme:'resona',motion:true,blur:true,mini:true,sidebar:true,round_cov:false,rest_bar:false,smtc:true,open_when_done:false,volume:.8,shuffle:false,repeat:'off',view:'grid',my_view:'list',
  folder:'',music_dirs:[],ac_rev:false,dl_sort:'added',dl_desc:true,my_sort:'added',my_desc:true,default_music:'',ac_view:'list',ac_service:'soundcloud',accounts:false,
  mode:'music',vid_res:'1080',vid_fmt:'mp4',vid_audio:true,vid_folder:'',vid_sort:'added',vid_desc:true,
  xfade:0,gapless:true,trim:true,norm:false,norm_level:'normal',parallel:3,tray:true,close_tray:false,auto_ytdlp:true,auto_app:true,update_url:''};
let miniVis=false,miniTick=0,MEDIA='',muted=false,tab='get',curAuto=null;
const AUS=[$('audio'),new Audio()];let au=AUS[0];   // two players: while one plays, the other already holds the next track
const mark=(id,v)=>document.querySelectorAll('#'+id+' button').forEach(b=>b.classList.toggle('on',b.dataset.v===String(v)));
function applyPrefs(){
  const b=document.body;b.dataset.theme=P.theme;b.dataset.motion=P.motion?'on':'off';b.dataset.blur=P.blur?'on':'off';b.dataset.side=P.sidebar?'on':'off';b.dataset.round=P.round_cov?'on':'off';b.dataset.rest=P.rest_bar?'on':'off';if(!P.rest_bar)barWake();
  if(P.theme!=='auto'){for(const k of ['--c1','--c2','--c3'])b.style.removeProperty(k)}else autoTheme();
  document.querySelectorAll('.th').forEach(t=>t.classList.toggle('on',t.dataset.t===P.theme));
  document.querySelectorAll('.tgl').forEach(t=>t.setAttribute('aria-checked',P[t.dataset.k]?'true':'false'));
  mark('sFmt',P.fmt);mark('sQ',P.q);mark('acViewSeg',P.ac_view);$('sQ').classList.toggle('dis',P.fmt==='flac');
  $('pFolder').textContent=P.folder||'—';$('pFolder').title=P.folder||'';
  const f=P.fmt.toUpperCase()+' · '+(P.fmt==='flac'?'LOSSLESS':P.q+'K');$('fmtChip').textContent=f;$('qFmt').textContent=f+(P.square?' · 1:1':'');
  $('qDir').textContent=P.folder?'→ '+shortPath(P.folder):'—';
  if(!$('links').dataset.ph)$('links').dataset.ph=$('links').placeholder;
  mark('qMode',P.mode);$('compose').dataset.mode=P.mode;
  mark('sVres',P.vid_res);mark('sVfmt',P.vid_fmt);
  $('vRes').textContent=P.vid_res==='best'?'Best quality':P.vid_res==='2160'?'Up to 4K':'Up to '+P.vid_res+'p';
  $('vFmt').textContent=String(P.vid_fmt).toUpperCase();$('vSnd').textContent=P.vid_audio?'With sound':'No sound';
  $('vDir').textContent=P.vid_folder?'→ '+shortPath(P.vid_folder):'—';
  $('pVidFolder').textContent=P.vid_folder||'—';$('pVidFolder').title=P.vid_folder||'';
  $('goEm').textContent=P.mode==='video'?'Watch.':'Listen.';
  $('links').placeholder=P.mode==='video'?'Paste video links: YouTube, Vimeo, Behance, TikTok, X…':$('links').dataset.ph||$('links').placeholder;
  $('goSub').textContent=P.mode==='video'?'Any site with a video: YouTube, Vimeo, Behance, TikTok, X and many more. Videos go to the Video tab.':'YouTube, SoundCloud and Spotify, playlists included. The cover art stays inside the file.';
  for(const id of ['bShuf','nShuf'])$(id).classList.toggle('on',P.shuffle);
  for(const id of ['bRep','nRep']){$(id).classList.toggle('on',P.repeat!=='off');$(id).dataset.r=P.repeat}
  $('bSide').classList.toggle('on',P.sidebar);
  applyVol();volIcon();
  for(const k of ['dl','my'])V[k]&&V[k].syncBar();
  if(window.syncSettings)syncSettings();
  placeInd();pushMini();
}
async function setPref(k,v){
  P[k]=v;applyPrefs();prefFx(k);
  if(k==='view')V.dl.setMode(v);if(k==='my_view')V.my.setMode(v);if(k==='ac_view')acVl.setMode(v);
  if(k==='sidebar'){renderSide();requestAnimationFrame(()=>{V.dl.vl.relayout();V.my.vl.relayout();acVl.relayout()});setTimeout(()=>{V.dl.vl.relayout();V.my.vl.relayout();acVl.relayout();wfRedraw()},650)}
  const r=await call('set_pref',k,v);if(r!==undefined&&k!=='music_dirs')P[k]=r;
  if(k==='smtc'&&P.smtc)smtcPush();
}

/* ───────── auto theme (colours taken from the cover) ───────── */
function rgb2hsl(r,g,b){r/=255;g/=255;b/=255;const mx=Math.max(r,g,b),mn=Math.min(r,g,b);let h=0,s=0;const l=(mx+mn)/2;
  if(mx!==mn){const d=mx-mn;s=l>.5?d/(2-mx-mn):d/(mx+mn);h=mx===r?(g-b)/d+(g<b?6:0):mx===g?(b-r)/d+2:(r-g)/d+4;h*=60}return[h,s,l]}
const hsl=(h,s,l)=>`hsl(${Math.round((h%360+360)%360)} ${Math.round(s*100)}% ${Math.round(l*100)}%)`;
function tintOf(img){
  try{const c=document.createElement('canvas');c.width=c.height=8;const x=c.getContext('2d',{willReadFrequently:true});x.drawImage(img,0,0,8,8);
    const d=x.getImageData(0,0,8,8).data;let r=0,g=0,b=0,w=0;
    for(let i=0;i<d.length;i+=4){const R=d[i],G=d[i+1],B=d[i+2],mx=Math.max(R,G,B),mn=Math.min(R,G,B),s=(mx-mn)/(mx||1),k=.1+s*s*(mx/255);r+=R*k;g+=G*k;b+=B*k;w+=k}
    r/=w;g/=w;b/=w;const m=Math.max(r,g,b)||1,k=Math.min(230/m,3);return[Math.round(Math.min(255,r*k)),Math.round(Math.min(255,g*k)),Math.round(Math.min(255,b*k))]}catch(e){return null}
}
function autoTheme(){
  const b=document.body;
  if(P.theme!=='auto')return;
  const t=curAuto;
  if(!t){b.style.setProperty('--c1','#5CF2FF');b.style.setProperty('--c2','#FF5CD0');b.style.setProperty('--c3','#FFB04D');return}
  const [h,s,l]=rgb2hsl(...t),S=clamp(s,.55,1),L=clamp(l,.55,.68);
  b.style.setProperty('--c1',hsl(h,S,L));b.style.setProperty('--c2',hsl(h+32,S,clamp(L+.02,.5,.7)));b.style.setProperty('--c3',hsl(h+64,S,clamp(L+.12,.6,.8)));
}
function themeColors(){
  if(P.theme==='auto'&&curAuto){const [h,s,l]=rgb2hsl(...curAuto),S=clamp(s,.55,1),L=clamp(l,.55,.68);return[hsl(h,S,L),hsl(h+32,S,clamp(L+.02,.5,.7)),hsl(h+64,S,clamp(L+.12,.6,.8))]}
  const t=THEMES.find(x=>x[0]===P.theme)||THEMES[0];return t[2];
}

/* ───────── sliders ───────── */
function bindSlider(el,o){
  let drag=false;
  const ratio=e=>{const r=el.getBoundingClientRect();return clamp((e.clientX-r.left)/r.width,0,1)};
  const setp=p=>el.style.setProperty('--p',p);
  el.addEventListener('pointerdown',e=>{if(e.button!==0)return;drag=true;el.classList.add('drag');try{el.setPointerCapture(e.pointerId)}catch(_){}const p=ratio(e);setp(p);o.input&&o.input(p)});
  el.addEventListener('pointermove',e=>{if(drag){const p=ratio(e);setp(p);o.input&&o.input(p)}if(o.hover)o.hover(ratio(e))});
  el.addEventListener('pointerup',e=>{if(!drag)return;drag=false;el.classList.remove('drag');const p=ratio(e);setp(p);o.change&&o.change(p)});
  el.addEventListener('pointercancel',()=>{drag=false;el.classList.remove('drag')});
  el.addEventListener('keydown',e=>{const d={ArrowRight:1,ArrowUp:1,ArrowLeft:-1,ArrowDown:-1}[e.key];if(!d||!o.key)return;e.preventDefault();e.stopPropagation();o.key(d)});
  return{set:p=>{if(!drag)setp(p)},get dragging(){return drag}};
}

/* ───────── menus (context menu + sort menu + folder list) ───────── */
const menuEl=$('menu');let menuItems=[];
function closeMenu(){menuEl.classList.remove('open')}
function openMenu(items,x,y,anchorRight){
  menuItems=items;
  menuEl.innerHTML=items.map((it,i)=>{
    if(it.sep)return '<div class="msep"></div>';
    if(it.head)return `<div class="mh">${esc(it.head)}</div>`;
    if(it.dir!==undefined)return `<div class="fdir${it.missing?' miss':''}"><span title="${esc(it.dir)}">${esc(it.dir)}</span><button class="sq sm" data-i="${i}" aria-label="Remove">${ico('x')}</button></div>`;
    return `<button class="mi${it.on?' on':''}${it.danger?' danger':''}" data-i="${i}" role="menuitem">${it.icon?ico(it.icon):''}<span class="k">${esc(it.label)}</span>${it.on?'<span class="x">'+ico('check')+'</span>':''}${it.hint?'<span class="x">'+esc(it.hint)+'</span>':''}</button>`;
  }).join('');
  menuEl.style.left='0px';menuEl.style.top='0px';menuEl.classList.add('open');
  const w=menuEl.offsetWidth,h=menuEl.offsetHeight,W=innerWidth,H=innerHeight;
  let left=anchorRight?x-w:x,top=y;
  if(left+w>W-8)left=W-w-8;if(left<8)left=8;if(top+h>H-8)top=Math.max(8,y-h-(anchorRight?0:8));
  menuEl.style.left=left+'px';menuEl.style.top=top+'px';
}
menuEl.addEventListener('click',e=>{const b=e.target.closest('[data-i]');if(!b)return;const it=menuItems[+b.dataset.i];if(!it)return;if(it.keep!==true){closeMenu();b.blur()}it.act&&it.act()});
document.addEventListener('pointerdown',e=>{if(menuEl.classList.contains('open')&&!menuEl.contains(e.target))closeMenu()},true);
window.addEventListener('blur',closeMenu);
document.addEventListener('contextmenu',e=>{if(!/INPUT|TEXTAREA/.test(e.target.tagName))e.preventDefault()});

/* settings window: see ext.js */

/* ───────── tabs ───────── */
function placeInd(){const t=document.querySelector('.tab.on');if(!t)return;const i=$('ind');i.style.width=t.offsetWidth+'px';i.style.transform=`translateX(${t.offsetLeft}px)`}
function show(v){
  if(v===tab&&!$('v-'+v).hidden)return;
  tab=v;
  for(const k of ['get','dl','my','ac','vid']){const s=$('v-'+k);s.hidden=k!==v;s.classList.remove('in')}
  void $('v-'+v).offsetWidth;$('v-'+v).classList.add('in');
  document.querySelectorAll('.tab').forEach(t=>t.classList.toggle('on',t.dataset.view===v));placeInd();
  if(v==='dl'||v==='my'){const l=L[v];V[v].enter();if(!l.scanned||l.stale||Date.now()-l.at>20000)refreshLib(v,true)}
  if(v==='ac')acEnter();
  if(v==='vid')vidEnter();
}
document.querySelectorAll('.tab').forEach(t=>t.onclick=()=>show(t.dataset.view));
window.addEventListener('resize',()=>{if(!innerWidth)return;placeInd();wfRedraw()});
if(document.fonts&&document.fonts.ready)document.fonts.ready.then(()=>{placeInd();wfRedraw()});
// back to the window: refresh the library only after the first frames are on screen
window.addEventListener('focus',()=>setTimeout(()=>{if(document.hasFocus()&&(tab==='dl'||tab==='my')&&Date.now()-L[tab].at>20000)refreshLib(tab,true)},1500));

/* ───────── download tab ───────── */
const ART_SVG=`<svg class="art" viewBox="0 0 96 56" fill="currentColor"><rect x="4" y="22" width="8" height="34"/><rect x="24" y="8" width="8" height="48"/><rect x="44" y="26" width="8" height="30"/><rect x="64" y="4" width="8" height="52"/><rect x="84" y="30" width="8" height="26"/></svg>`;
const EMPTY_Q=`<div class="empty" id="empty">${ART_SVG}The queue is empty<br>Paste a link to begin</div>`;
let busy=false,total=0,ok=0,ko=0,savedAt=0;
const lines=()=>$('links').value.split('\n').map(x=>x.trim()).filter(Boolean);
$('links').addEventListener('input',()=>{
  const v=$('links').value.toLowerCase(),n=(v.match(/https?:\/\//g)||[]).length;$('count').textContent=plural(n,'link','links');
  document.querySelectorAll('.srcs i').forEach(c=>c.classList.toggle('hit',c.dataset.s==='youtube'?/youtu\.?be/.test(v):c.dataset.s==='x'?/\/\/(www\.)?(x|twitter)\.com/.test(v):c.dataset.s==='more'?false:v.includes(c.dataset.s)));
});
function setStat(t,b){$('stat').textContent=t;$('led').classList.toggle('busy',!!b)}
function summary(){$('sum').textContent=total?`${ok+ko} / ${total}${ok?' · '+ok+' ok':''}${ko?' · '+plural(ko,'error','errors'):''}`:'';if(busy)setStat('Downloading '+(ok+ko)+'/'+total,true)}
function beginBurst(waiting){      // a new round of downloads starts: the queue list starts again from empty
  busy=true;total=ok=ko=0;summary();setStat(waiting?'Reading links':'Downloading',true);
  $('goT').textContent='Add more';$('stop').hidden=false;$('stop').disabled=false;$('stop').textContent='Cancel';
  $('list').innerHTML=waiting?`<div class="empty" id="empty">Reading the links…</div>`:'';
}
async function go(){
  const l=lines();if(!l.length){toast('Paste at least one link.','err');return}
  const r=await call('start',l,P.mode);if(!r)return;if(!r.ok){toast(r.error,'err');return}
  if(!busy)beginBurst(true);
  else{toast('Added to the downloads.');$('links').value='';$('links').dispatchEvent(new Event('input'))}
}
$('go').onclick=go;
$('stop').onclick=()=>{call('cancel');$('stop').disabled=true;$('stop').textContent='Cancelling…'};
$('clear').onclick=()=>{if(busy)return;$('list').innerHTML=EMPTY_Q;total=ok=ko=0;summary();setStat('Ready')};
$('list').innerHTML=EMPTY_Q;
const row=i=>$('r'+i);
const ph=s=>`--h:${hue(String(s||''))}`;
window.ui={
  phase(t){const e=$('empty');if(e)e.textContent=t},
  add(i,l){if(!busy)beginBurst(false);$('empty')?.remove();total++;summary();
    $('list').insertAdjacentHTML('beforeend',`<div class="row" id="r${i}"><div class="cov" style="${ph(l)}">${ico('music')}</div><div class="meta"><b></b><small></small><div class="st">Queued</div><div class="pg"><i></i></div></div></div>`);
    const r=row(i);r.querySelector('b').textContent=l;r.querySelector('b').title=l},
  active(i){const r=row(i);if(!r)return;const first=!document.querySelector('.row.active');
    r.classList.add('active');r.querySelector('.st').textContent='Preparing…';if(first)r.scrollIntoView({block:'nearest',behavior:P.motion?'smooth':'auto'})},
  progress(i,p,sp){const r=row(i);if(!r)return;r.querySelector('.pg i').style.transform=`scaleX(${p/100})`;r.querySelector('.st').textContent='Downloading… '+p+'%'+(sp?'  ·  '+sp:'')},
  progressMany(items){for(const a of items)window.ui.progress(a[0],a[1],a[2])},
  note(i,t){const r=row(i);if(r)r.querySelector('.st').textContent=t},
  state(i,good,t){const r=row(i);if(!r)return;r.classList.remove('active');r.classList.add(good?'ok':'err');
    r.querySelector('.st').innerHTML=ico(good?'check':'x')+'<span></span>';r.querySelector('.st span').textContent=t;good?ok++:ko++;summary()},
  meta(i,title,artist){const r=row(i);if(!r)return;r.querySelector('b').textContent=title;r.querySelector('b').title=title;r.querySelector('small').textContent=artist||''},
  cover(i,id){const r=row(i);if(!r)return;const c=r.querySelector('.cov'),t=r.querySelector('b').textContent;
    c.innerHTML=`${ico('music')}<img alt="" class="in" src="${MEDIA}/t/${esc(id)}" onerror="this.remove()">`;c.setAttribute('style',ph(t));
    r.insertAdjacentHTML('beforeend',`<button class="rplay" aria-label="Play" title="Play">${ico('play',1)}</button>`);
    r.querySelector('.rplay').onclick=async()=>{if(!L.dl.map.has(id))await refreshLib('dl',true);const t=L.dl.map.get(id);if(t){const li=V.dl.list.includes(t)?V.dl.list:L.dl.rows;playRow(t,li)}}},
  toast(t,k){if(/^Saved:/.test(t))savedAt=Date.now();if(k==='err')dbgPush('shown to you',t,'','warn');toast(t,k)},
  dbgCount(n){dbgCount(n)},
  svcDone(id,st,err){acDone(id,st,err)},
  svcMode(id,m){if(AC.busy[id]){AC.mode[id]=m;setupAll(id)}},
  trackDone(rid,saved){trackDone(rid,saved)},
  vidAdded(name){VID.stale=true;if(tab==='vid')vidLoad(true);else vidCount()},
  updState(st){updState(st)},
  updProgress(p){updProgress(p)},
  done(d,f,cancelled,folder){busy=false;if(folder)P.folder=folder;applyPrefs();
    $('goT').textContent='Download';$('stop').hidden=true;$('empty')?.remove();
    setStat(cancelled?'Cancelled':'Finished · '+d,false);refreshLib('dl',true);
    if(d===1&&!f&&!cancelled&&Date.now()-savedAt<3000)return;
    toast(cancelled?'Download cancelled.':f?`Finished: ${d} done, ${plural(f,'error','errors')}.`:`Done! ${plural(d,'track','tracks')} downloaded.`,f&&!d?'err':'ok')},
  miniCmd(c){
    if(c==='toggle')togglePlay();else if(c==='prev')prev();else if(c==='next')next(false);else if(c==='fav'){if(cur)toggleFav(cur.id)}
    else if(c.startsWith('seek:')){const p=parseFloat(c.slice(5));if(isFinite(p))seekTo(clamp(p,0,1))}
    else if(c==='mute'){muted=!muted;applyVol();volIcon()}
    else if(c.startsWith('vol')){const p=parseFloat(c.slice(c.indexOf(':')+1));if(isFinite(p))setVol(clamp(p,0,1),c[3]==='s')}
  },
  miniVisible(v){miniVis=!!v;if(miniVis){pushMini(true);startMiniTick()}else stopMiniTick()}
};

/* ───────── library data ───────── */
class Lib{
  constructor(kind){this.kind=kind;this.rows=[];this.map=new Map();this.v=0;this.gen=0;this.scan=false;this.done=0;this.total=0;this.dirs=[];this.loaded=false;this.scanned=false;this.stale=false;this.at=0;this.token=0;this.missing=[]}
  apply(r){
    if(r.full){this.rows=[];this.map=new Map()}
    this.gen=r.gen;this.v=r.v;this.scan=!!r.scan;this.done=r.done||0;this.total=r.total||0;this.dirs=r.dirs||[];
    const rs=r.rows;
    for(let i=0;i<rs.length;i++){
      const a=rs[i],o={id:a[0],title:a[1],artist:a[2],album:a[3],ext:a[4],dur:a[5],size:a[6],mtime:a[7],ctime:a[8],year:a[9],genre:a[10],br:a[11],sr:a[12],fav:a[13],pc:a[14],lp:a[15],dir:a[16]};
      o.s=(o.title+' '+o.artist+' '+o.album).toLowerCase();o.h=hue(o.title);
      const old=this.map.get(o.id);
      if(old){o.n=old.n;this.rows[o.n]=o}else{o.n=this.rows.length;this.rows.push(o)}
      this.map.set(o.id,o);
    }
    this.loaded=true;this.at=Date.now();
  }
}
const L={dl:new Lib('dl'),my:new Lib('my')};
async function pull(k){
  const l=L[k];
  try{const r=await fetch(`${MEDIA}/lib/${k}?since=${l.v}&gen=${l.gen}`,{cache:'no-store'});if(!r.ok)return false;l.apply(await r.json());return true}catch(e){return false}
}
async function refreshLib(k,rescan,quiet){
  const l=L[k],tok=++l.token;
  if(rescan){const r=await call('scan',k);if(r&&r.ok){l.missing=r.missing||[]}else if(r===undefined)return;l.scanned=true}
  l.stale=false;
  for(let n=0;n<4000;n++){
    if(tok!==l.token)return;
    if(!(await pull(k)))break;
    onLibData(k);
    if(!l.scan)break;
    await sleep(550);
  }
  if(tok===l.token)onLibData(k,true);
}
function onLibData(k,final){
  const l=L[k];$('c'+(k==='dl'?'Dl':'My')).textContent=l.rows.length;
  V[k].dataChanged(final);
}

/* ───────── virtual list ───────── */
const GAP=20,MINW=176,LROW=80;
class VList{
  constructor(scroller,box,kind){
    this.sc=scroller;this.box=box;this.kind=kind;this.items=[];this.mode='grid';this.nodes=new Map();this.pool=[];this.cols=1;this.cw=0;this.ch=0;this.stride=0;this.W=0;
    this.first=-1;this.last=-1;this.raf=0;this.lastTop=0;this.idle=0;this.animate=false;this.noCover=new Set();this.tok=0;
    scroller.addEventListener('scroll',()=>{if(!this.raf)this.raf=requestAnimationFrame(()=>{this.raf=0;this.tick()})},{passive:true});
    if(window.ResizeObserver)new ResizeObserver(()=>{if(this.sc.hidden)return;this.relayout()}).observe(box);
    box.addEventListener('click',e=>this.click(e));
    box.addEventListener('contextmenu',e=>{const c=e.target.closest('.card');if(c&&c._row){e.preventDefault();ctxMenu(c._row,e.clientX,e.clientY,this.kind)}});
  }
  setItems(items,opts){this.items=items;this.animate=!!(opts&&opts.animate);this.layout(true);this.tick(true)}
  setMode(m){this.mode=m;this.box.classList.toggle('list',m==='list');this.layout(true);this.tick(true)}
  relayout(){const w=this.box.clientWidth;if(!w)return;if(Math.abs(w-this.W)<1&&this.stride)return;this.layout(false);this.tick(true)}
  layout(force){
    const w=this.box.clientWidth||this.W;if(!w)return;this.W=w;
    const n=this.items.length;
    if(this.mode==='list'){this.cols=1;this.cw=w;this.ch=LROW;this.stride=LROW;this.box.classList.toggle('narrow',w<720);}
    else{this.cols=Math.max(1,Math.floor((w+GAP)/(MINW+GAP)));this.cw=Math.floor((w-GAP*(this.cols-1))/this.cols);this.ch=this.cw+70;this.stride=this.ch+GAP}
    const rows=Math.ceil(n/this.cols);this.box.style.height=Math.max(0,rows*this.stride-(this.mode==='list'?0:GAP))+'px';
    for(const [i,el] of this.nodes){this.place(el,i)}
    this.first=this.last=-1;
  }
  place(el,i){
    const c=i%this.cols,r=(i-c)/this.cols,x=this.mode==='list'?0:c*(this.cw+GAP),y=r*this.stride;
    if(el._w!==this.cw||el._m!==this.mode){el.style.width=this.cw+'px';el.style.height=this.ch+'px';el._w=this.cw;el._m=this.mode}
    el.style.translate=x+'px '+y+'px';
  }
  make(){
    const el=document.createElement('div');el.className='card';
    el.innerHTML=`<div class="art ring"><div class="cov">${ico('music')}<img alt="" decoding="async"></div><button class="dlb" data-act="dl" aria-label="Download">${ico('download')}</button><button class="pbtn" data-act="play" aria-label="Play">${ico('play',1,'i-pl')}${ico('pause',1,'i-pa')}</button><div class="eq"><i></i><i></i><i></i></div><button class="heart" data-act="fav" aria-label="Favorite">${ico('heart')}</button></div><div class="txt"><b class="t ell"></b><span class="a ell"></span></div><span class="al ell"></span><span class="lx"></span><span class="ld"></span><button class="heart lheart" data-act="fav" aria-label="Favorite">${ico('heart')}</button><button class="dlb ldl" data-act="dl" aria-label="Download">${ico('download')}</button>`;
    const q=s=>el.querySelector(s);
    el._t=q('.t');el._a=q('.a');el._al=q('.al');el._lx=q('.lx');el._ld=q('.ld');el._img=q('img');el._h1=q('.art .heart');el._h2=q('.lheart');el._d1=q('.art .dlb');el._d2=q('.ldl');
    el._img.onload=()=>{el._img.classList.add('in')};
    el._img.onerror=()=>{if(el._row)this.noCover.add(el._row.id);el._img.removeAttribute('src')};
    el.addEventListener('animationend',e=>{if(e.target===el)el.classList.remove('enter')});
    return el;
  }
  fill(el,t,i){
    el._row=t;el._i=i;
    if(el._tt!==t.title){el._tt=t.title;el._t.textContent=t.title;el._t.title=t.title}
    const a=t.artist||'—';if(el._aa!==a){el._aa=a;el._a.textContent=a}
    if(el._alb!==t.album){el._alb=t.album;el._al.textContent=t.album||'—'}
    if(el._ex!==t.ext){el._ex=t.ext;el._lx.textContent=t.ext}
    const d=t.dur?fmtT(t.dur):'';if(el._dd!==d){el._dd=d;el._ld.textContent=d}
    el.style.setProperty('--h',t.h);
    const f=!!t.fav;if(el._f!==f){el._f=f;el._h1.classList.toggle('on',f);el._h2.classList.toggle('on',f)}
    const pl=cur&&cur.id===t.id;if(el._p!==pl){el._p=pl;el.classList.toggle('playing',pl)}
    const gone=!!t.missing;if(el._gone!==gone){el._gone=gone;el.classList.toggle('gone',gone)}
    const ds=t.rem?dlState(t):'';
    if(el._ds!==ds){el._ds=ds;for(const b of [el._d1,el._d2]){b.className='dlb'+(b===el._d2?' ldl':'')+(ds?' '+ds:'');
      b.innerHTML=ico(ds==='busy'?'refresh':ds==='done'?'check':'download');b.title=ds==='done'?'Downloaded':ds==='busy'?'Downloading…':'Download'}}
    if(el._imgFor!==t.id){el._imgFor=t.id;el._img.classList.remove('in','nf');el._img.removeAttribute('src');el._need=true}
  }
  loadImg(el){
    if(!el._need||!MEDIA)return;el._need=false;const t=el._row;if(!t||this.noCover.has(t.id))return;
    const u=imgUrl(t,'t');if(!u)return;const im=el._img;im.src=u;
    if(im.complete&&im.naturalWidth){im.classList.add('nf','in')}
  }
  loadVisible(){for(const [,el] of this.nodes)this.loadImg(el)}
  tick(force){
    if(this.sc.hidden||!this.stride)return;
    const top=this.sc.scrollTop-this.box.offsetTop,H=this.sc.clientHeight;
    const dy=Math.abs(this.sc.scrollTop-this.lastTop);this.lastTop=this.sc.scrollTop;
    const over=this.mode==='list'?6:1;
    const r0=Math.max(0,Math.floor(top/this.stride)-over),r1=Math.floor((top+H)/this.stride)+over;
    const i0=r0*this.cols,i1=Math.min(this.items.length-1,(r1+1)*this.cols-1);
    if(force||i0!==this.first||i1!==this.last){
      this.first=i0;this.last=i1;
      for(const [i,el] of this.nodes){if(i<i0||i>i1){this.nodes.delete(i);el.style.display='none';el.classList.remove('enter');el._img.removeAttribute('src');el._imgFor=null;this.pool.push(el)}}
      const frag=[];
      for(let i=i0;i<=i1;i++){
        let el=this.nodes.get(i);const t=this.items[i];
        if(!el){el=this.pool.pop();if(!el){el=this.make();frag.push(el)}this.nodes.set(i,el);el.style.display=''}
        else if(el._row===t&&!force){continue}
        this.fill(el,t,i);this.place(el,i);
        if(this.animate&&!el.classList.contains('enter')&&i-i0<40){el.style.setProperty('--i',Math.min(12,Math.floor((i-i0)/this.cols)));el.classList.remove('enter');void el.offsetWidth;el.classList.add('enter')}
      }
      for(const el of frag)this.box.appendChild(el);
      this.animate=false;
    }
    clearTimeout(this.idle);
    if(dy<44||force)this.loadVisible();else this.idle=setTimeout(()=>this.loadVisible(),90);
  }
  refreshVisible(){for(const [i,el] of this.nodes){el._row&&this.fill(el,this.items[i]||el._row,i)}this.loadVisible()}
  resetImages(){this.noCover.clear();for(const [,el] of this.nodes){el._imgFor=null}this.refreshVisible()}
  click(e){
    const c=e.target.closest('.card');if(!c||!c._row)return;const t=c._row;
    const act=e.target.closest('[data-act]');
    if(act&&act.dataset.act==='fav'){e.stopPropagation();if(!t.missing)toggleFav(t.id);return}
    if(act&&act.dataset.act==='dl'){e.stopPropagation();dlTrack(t);return}
    if(t.missing){toast('This file is not on the disk any more.','err');return}
    if(cur&&cur.id===t.id){togglePlay();return}
    playRow(t,this.items.some(x=>x.missing)?this.items.filter(x=>!x.missing):this.items);
  }
  scrollToRow(i){const r=Math.floor(i/this.cols),y=this.box.offsetTop+r*this.stride;this.sc.scrollTop=Math.max(0,y-this.sc.clientHeight/2+this.stride/2)}
}

/* ───────── library views (Downloaded / My Music) ───────── */
class View{
  constructor(kind){
    this.kind=kind;this.sc=$('v-'+kind);this.bar=$(kind==='dl'?'dlBar':'myBar');this.vbox=$('vb-'+kind);this.empty=$(kind==='dl'?'dlEmpty':'myEmpty');
    this.scope='all';this.q='';this.fmts=new Set();this.dirIdx=-1;this.list=[];this.vl=new VList(this.sc,this.vbox,kind);this.entered=false;this.pendingAnim=false;
    const b=this.bar,r=s=>b.querySelector(`[data-role=${s}]`);
    this.eScope=r('scope');this.eQ=r('q');this.eSort=r('sort');this.eDir=r('dir');this.eView=r('view');this.eFmts=r('fmts');this.eDirF=r('dirf');
    this.eScope.onclick=e=>{const x=e.target.closest('button');if(x){this.scope=x.dataset.v;this.rebuild(true,true)}};
    let qt;this.eQ.oninput=()=>{clearTimeout(qt);qt=setTimeout(()=>{this.q=this.eQ.value.trim().toLowerCase();this.rebuild(true)},110)};
    this.eSort.onclick=e=>{e.stopPropagation();const r=this.eSort.getBoundingClientRect();
      openMenu([{head:'Sort by'}].concat(SORTS.map(s=>({label:s[1],on:this.sortKey===s[0],act:()=>{const same=this.sortKey===s[0];setPref(this.kind+'_sort',s[0]);if(!same)setPref(this.kind+'_desc',!SORT_ASC[s[0]]);this.rebuild(true,true)}}))),r.left,r.bottom+8)};
    this.eDir.onclick=()=>{setPref(this.kind+'_desc',!this.desc);this.rebuild(true,true)};
    this.eView.onclick=e=>{const x=e.target.closest('button');if(x)setPref(this.kind==='dl'?'view':'my_view',x.dataset.v)};
    if(this.eFmts)this.eFmts.onclick=e=>{const x=e.target.closest('.fc');if(!x)return;const f=x.dataset.f;this.fmts.has(f)?this.fmts.delete(f):this.fmts.add(f);this.rebuild(true,true)};
    if(this.eDirF)this.eDirF.onclick=e=>{e.stopPropagation();const l=L[this.kind],r=this.eDirF.getBoundingClientRect();
      openMenu([{label:'All folders',on:this.dirIdx<0,act:()=>{this.dirIdx=-1;this.rebuild(true,true)}}].concat(l.dirs.map((d,i)=>({label:shortPath(d)||d,icon:'folder',on:this.dirIdx===i,act:()=>{this.dirIdx=i;this.rebuild(true,true)}}))),r.left,r.bottom+8)};
    this.vl.setMode(this.mode);
    if(kind==='my'){
      $('myPlay').onclick=()=>this.playAll(false);$('myShuf').onclick=()=>this.playAll(true);
      $('myFolders').onclick=e=>{e.stopPropagation();this.foldersMenu($('myFolders'))};
      $('myScan').onclick=()=>{refreshLib('my',true);toast('Scanning your folders…')};
    }
  }
  get mode(){return this.kind==='dl'?P.view:P.my_view}
  get sortKey(){return this.kind==='dl'?P.dl_sort:P.my_sort}
  get desc(){return this.kind==='dl'?P.dl_desc:P.my_desc}
  setMode(m){this.vl.setMode(m);this.syncBar()}
  syncBar(){
    const m=this.mode;this.eView.querySelectorAll('button').forEach(b=>b.classList.toggle('on',b.dataset.v===m));
    this.eScope.querySelectorAll('button').forEach(b=>b.classList.toggle('on',b.dataset.v===this.scope));
    this.eSort.querySelector('span').textContent=SORT_LABEL[this.sortKey]||'Sort';
    this.eDir.innerHTML=ico(this.desc?'desc':'asc');this.eDir.title=this.desc?'Descending':'Ascending';
  }
  enter(){this.syncBar();this.entered=true;this.pendingAnim=true;this.vl.relayout();this.renderSub();this.renderEmpty();if(this.list.length){this.pendingAnim=false;this.vl.setItems(this.list,{animate:true})}}
  dataChanged(final){
    const l=L[this.kind];
    this.buildChips();this.buildFolderBtn();
    this.rebuild(false);
    if(final)renderSide();
    const sb=$(this.kind==='dl'?'dlScan':'myScanBar');sb.classList.toggle('on',l.scan);sb.firstElementChild.style.transform=`scaleX(${l.total?l.done/l.total:0})`;
    if(this.kind==='my'){$('myFoldersT').textContent=l.dirs.length>1?plural(l.dirs.length,'folder','folders'):'Folders'}
  }
  buildChips(){
    if(!this.eFmts)return;const l=L[this.kind],c={};for(const t of l.rows)c[t.ext]=(c[t.ext]||0)+1;
    const ks=Object.keys(c).sort((a,b)=>c[b]-c[a]);
    const sig=ks.join(',');if(sig===this._sig){this.eFmts.querySelectorAll('.fc').forEach(b=>b.classList.toggle('on',this.fmts.has(b.dataset.f)));return}
    this._sig=sig;this.eFmts.innerHTML=ks.length>1?ks.map(k=>`<button class="fc${this.fmts.has(k)?' on':''}" data-f="${esc(k)}">${esc(k)}</button>`).join(''):'';
  }
  buildFolderBtn(){if(!this.eDirF)return;const l=L[this.kind];this.eDirF.hidden=l.dirs.length<2;if(this.dirIdx>=l.dirs.length)this.dirIdx=-1;
    this.eDirF.querySelector('span').textContent=this.dirIdx<0?'All folders':(shortPath(l.dirs[this.dirIdx])||'Folder')}
  rebuild(top,anim){
    const l=L[this.kind];let a=l.rows;
    const sc=this.scope==='fav',q=this.q,fm=this.fmts,di=this.dirIdx;
    if(sc||q||fm.size||di>=0)a=a.filter(t=>(!sc||t.fav)&&(!q||t.s.includes(q))&&(!fm.size||fm.has(t.ext))&&(di<0||t.dir===di));
    else a=a.slice();
    const k=this.sortKey,dir=this.desc?-1:1;
    const col=SORT_COLLATOR;
    const cmp=({
      added:(x,y)=>x.ctime-y.ctime,modified:(x,y)=>x.mtime-y.mtime,title:(x,y)=>col.compare(x.title,y.title),artist:(x,y)=>col.compare(x.artist||'￿',y.artist||'￿')||col.compare(x.album,y.album)||col.compare(x.title,y.title),
      album:(x,y)=>col.compare(x.album||'￿',y.album||'￿')||(x.title<y.title?-1:1),year:(x,y)=>x.year-y.year,dur:(x,y)=>x.dur-y.dur,size:(x,y)=>x.size-y.size,br:(x,y)=>x.br-y.br,
      plays:(x,y)=>x.pc-y.pc||x.lp-y.lp,recent:(x,y)=>x.lp-y.lp
    })[k]||((x,y)=>0);
    a.sort((x,y)=>(cmp(x,y)||(x.title<y.title?-1:x.title>y.title?1:0))*dir);
    this.list=a;this.syncBar();
    this.renderSub();
    if(!this.sc.hidden||this.entered){
      const an=!!a.length&&(this.pendingAnim||!!anim);if(a.length)this.pendingAnim=false;
      if(top){const lim=this.vbox.offsetTop-58-this.bar.offsetHeight;if(this.sc.scrollTop>lim)this.sc.scrollTop=Math.max(0,lim)}
      this.vl.setItems(a,{animate:an});
    }
    this.renderEmpty();
  }
  renderSub(){
    const l=L[this.kind],all=l.rows.length,n=this.list.length,fav=l.rows.reduce((s,t)=>s+(t.fav?1:0),0);
    const dur=this.list.reduce((s,t)=>s+t.dur,0);
    let s=n===all?plural(all,'track','tracks'):`${n} of ${plural(all,'track','tracks')}`;
    if(all){s+=' · '+plural(fav,'favorite','favorites');if(dur>60){const h=Math.floor(dur/3600),m=Math.round(dur%3600/60);s+=' · '+(h?h+' h ':'')+m+' min'}}
    if(l.scan)s+=` · reading tags ${l.done}/${l.total}`;
    $(this.kind==='dl'?'dlSub':'mySub').textContent=s;
    if(this.kind==='my'){$('myPlay').disabled=$('myShuf').disabled=!n}
  }
  renderEmpty(){
    const l=L[this.kind],e=this.empty,n=this.list.length;e.hidden=n>0;
    if(n)return;
    if(this.kind==='my'&&!P.music_dirs.length){
      e.innerHTML=ART_SVG+`Add the folders where your music lives<br>Resona scans them, subfolders included<div class="two" style="margin-top:6px"><button class="btn pri" id="eAdd">${ico('plus')}Add folder</button>${P.default_music?`<button class="btn sub" id="eDef">${ico('folder')}Use Music</button>`:''}</div>`;
      $('eAdd').onclick=()=>addFolder();const d=$('eDef');if(d)d.onclick=()=>addFolder(P.default_music);return;
    }
    if(!l.loaded){e.innerHTML=ART_SVG+'Loading…';return}
    e.innerHTML=ART_SVG+(l.rows.length?'No results<br>Try a different search or filter':this.scope==='fav'?'No favorites yet':this.kind==='dl'?'Nothing downloaded yet<br>Songs you download with Resona show up here':'No audio files found<br>in your folders');
  }
  playAll(shuffle){
    if(!this.list.length)return;
    if(shuffle!==P.shuffle)setPref('shuffle',shuffle);
    const t=shuffle?this.list[Math.floor(Math.random()*this.list.length)]:this.list[0];playRow(t,this.list);
  }
  foldersMenu(anchor){
    const l=L.my,r=anchor.getBoundingClientRect(),items=[{head:'Music folders'}];
    for(const d of P.music_dirs)items.push({dir:d,missing:l.missing.includes(d),keep:true,act:async()=>{closeMenu();const v=await call('remove_music_folder',d);if(Array.isArray(v)){P.music_dirs=v;refreshLib('my',true)}}});
    if(!P.music_dirs.length)items.push({head:'None yet'});
    items.push({sep:true},{label:'Add folder…',icon:'plus',act:()=>addFolder()});
    if(P.default_music&&!P.music_dirs.includes(P.default_music))items.push({label:'Add Music folder',icon:'folder',act:()=>addFolder(P.default_music)});
    openMenu(items,r.left,r.bottom+8);
  }
}
const SORT_COLLATOR=new Intl.Collator(undefined,{numeric:true,sensitivity:'base'});
async function addFolder(path){
  const v=await call('add_music_folder',path);if(!Array.isArray(v))return;P.music_dirs=v;
  if(tab!=='my')show('my');refreshLib('my',true);
}
const V={dl:new View('dl'),my:new View('my')};

/* ───────── context menu ───────── */
function ctxMenu(t,x,y,kind){
  if(t.missing)return openMenu([{head:'File not found'}],x,y);
  const here=cur&&cur.id===t.id,playing=here&&!au.paused;
  const list=kind==='ac'?acVl.items:V[kind].list;
  const items=[
    {label:playing?'Pause':'Play',icon:playing?'pause':'play',act:()=>{if(here)togglePlay();else playRow(t,list)}},
    {label:'Play next',icon:'queue',act:()=>queueNext(t)},
    {label:'Add to queue',icon:'plus',act:()=>queueAdd(t)},
    {sep:true},
    {label:t.fav?'Remove from favorites':'Add to favorites',icon:'heart',on:!!t.fav,act:()=>toggleFav(t.id)}
  ];
  if(t.rem)items.push({label:dlState(t)==='done'?'Downloaded':'Download',icon:'download',act:()=>dlTrack(t)},{label:'Open on '+svcOf(t.svc).n,icon:'ext',act:()=>call('svc_open',t.id)});
  else items.push({label:'Show in folder',icon:'folder',act:()=>call('reveal',t.id)});
  if(kind==='dl')items.push({sep:true},{label:'Remove from this list',icon:'x',act:()=>removeFromDl([t.id])});
  openMenu(items,x,y);
}

/* ───────── the Downloaded list (only what Resona downloaded; the files stay on disk) ───────── */
async function removeFromDl(ids){
  for(const id of ids)await call('dl_remove',id);
  await refreshLib('dl',true);toast(ids.length>1?'List cleared. The files are still on disk.':'Removed from the list. The file is still on disk.','ok');
}
$('dlClear').onclick=e=>{
  const n=L.dl.rows.length;if(!n){toast('The list is already empty.');return}
  const r=e.currentTarget.getBoundingClientRect();
  openMenu([{head:`Clear ${plural(n,'track','tracks')} from this list?`},{label:'Clear list',icon:'x',danger:true,act:async()=>{const k=await call('dl_clear');await refreshLib('dl',true);toast(k+' removed from the list. The files are still on disk.','ok')}},{label:'Keep it',icon:'check',act:()=>{}}],r.left-120,r.bottom+8);
};

/* ───────── accounts: SoundCloud / YouTube Music ───────── */
const SVC={soundcloud:{n:'SoundCloud',c:'#FF5500',i:'SC'},ytmusic:{n:'YouTube Music',c:'#FF2D55',i:'YM'}};
const SVC_IDS=['soundcloud','ytmusic'];
const svcOf=id=>SVC[id]||{n:String(id),c:'#888',i:'?'};
const svcIc=id=>`<i class="ac-ic sv" style="--b:${svcOf(id).c}">${SVC[id]?ico('s-'+id):'?'}</i>`;
const imgUrl=(t,k)=>t.rem?(t.cv?`${MEDIA}/i/${t.cv}?s=${k==='t'?'t':'c'}`:''):`${MEDIA}/${k}/${t.id}`;
const AC={fail:{},st:{},sel:'soundcloud',colls:{},colSel:{},pages:new Map(),rows:[],map:new Map(),list:[],q:'',tok:0,loading:false,total:0,err:'',busy:{},mode:{},inited:false,adv:false};
const acVl=new VList($('v-ac'),$('vb-ac'),'ac');
$('vb-ac').classList.add('noext');
function acCount(){const n=Object.values(AC.st).filter(s=>s.connected).length,e=$('cAc');e.textContent=n;e.hidden=!n}
async function acRefreshStatus(){const r=await call('svc_list');if(r&&r.ok){AC.st={};for(const s of r.items)AC.st[s.id]=s}acCards();acCount();extRender()}
function cardsHTML(sel){
  return SVC_IDS.map(id=>{
    const s=AC.st[id]||{},v=svcOf(id),k=s.connected?'ok':s.expired?'exp':'';
    const sub=s.connected?(s.public?'Public profile · '+(s.user||'you'):'Signed in as '+(s.user||'you')):s.expired?'Session expired':'Not connected';
    return `<button class="ac-card box${sel===id?' on':''} ${k}" data-s="${id}">${svcIc(id)}<span class="ac-tx"><b class="d">${esc(v.n)}</b><span class="ell">${esc(sub)}</span></span><i class="ac-dot"></i></button>`}).join('');
}
function acCards(){$('acCards').innerHTML=cardsHTML(AC.sel)}
$('acCards').onclick=e=>{const b=e.target.closest('.ac-card');if(b)acSelect(b.dataset.s)};
async function acEnter(){
  if(!AC.inited){AC.inited=true;AC.sel=SVC[P.ac_service]?P.ac_service:'soundcloud';await acRefreshStatus();acMain();return}
  acVl.relayout();acVl.setItems(AC.list,{animate:true});acRefreshStatus();
}
function acSelect(id){
  if(AC.sel===id&&!($('acSetup').hidden&&$('acLib').hidden))return;
  AC.sel=id;AC.adv=false;if(P.ac_service!==id)setPref('ac_service',id);acCards();acMain();
}
function acMain(){
  const s=AC.st[AC.sel]||{},on=!!s.connected;
  $('acSetup').hidden=on;$('acLib').hidden=!on;
  for(const id of ['acPlay','acShuf','acDl','acRef','acOut'])$(id).hidden=!on;
  $('acFind').placeholder='Search '+svcOf(AC.sel).n+'…';
  $('acSub').textContent=on?`${svcOf(AC.sel).n}${s.user?' · '+s.user:''}`:'Connect your music services';
  if(on)acOpenLib(AC.sel);else{AC.tok++;acSetup(AC.sel)}
}
/* --- sign-in panels (shared by the Accounts page and Settings > External players) --- */
const acSetupEl=$('acSetup');
function renderSetup(el,id){
  const s=AC.st[id]||{},v=svcOf(id),wait=!!AC.busy[id];
  const spin=`<svg class="i"><use href="#i-refresh"/></svg>`;
  let head,txt,steps='',form='';
  el.dataset.svc=id;
  const bad=AC.fail[id]?`<p class="ac-note" style="color:var(--err);margin-bottom:10px">${esc(AC.fail[id])}</p>`:'';
  const exp=bad||(s.expired?`<p class="ac-note" style="color:var(--err);margin-bottom:10px">Your ${esc(v.n)} session expired. Sign in again.</p>`:'');
  const adv=(ph,what,help)=>`<button class="txt-btn" data-act="adv" style="align-self:flex-start">${AC.adv?'Hide':'Not connecting? Paste '+what+' instead'}</button>${AC.adv?`<textarea class="ac-in js-paste" spellcheck="false" placeholder="${ph}"></textarea><button class="btn sub" data-act="manual">Use this</button><p class="ac-note">${help}</p>`:''}`;
  {
    const sc=id==='soundcloud',nm=sc?'SoundCloud':'YouTube Music',mode=AC.mode[id]||'';
    head='Connect your '+nm;
    txt=sc?'Sign in on the SoundCloud website in a window of Resona. Resona then reads your likes and playlists and plays them in its own player.'
          :'Sign in with your Google account in a window of Resona. Resona then reads your liked music and playlists and plays them in its own player.';
    steps=`<ol><li><span>Press <b>Sign in</b>: the official ${sc?'SoundCloud':'Google'} login page opens in a window of Resona.</span></li><li><span>Sign in as usual. Resona notices it by itself and brings you back here.</span></li></ol>`;
    const hint=wait&&mode==='app'?`<p class="ac-note" style="color:var(--fg)">Sign in in the window that opened. It closes by itself when you are in; Resona then finishes the sign-in, which takes a few seconds.</p>`
      :mode==='manual'?`<p class="ac-note" style="color:var(--fg)">Your browser is open on the login page. Resona cannot read the sign-in from this browser by itself: sign in there, then paste it below.</p>`
      :wait&&(mode==='plain'||mode==='plain-auto')?`<p class="ac-note" style="color:var(--fg)">${mode==='plain-auto'?'Google did not accept the first window, so Resona opened a normal browser window. ':''}Sign in in the window that opened. ${sc?'When you are signed in, close that window yourself.':'When '+nm+' shows, the window closes by itself (you can also close it yourself).'} Resona then finishes the sign-in, which takes a few seconds.</p>`
      :wait&&mode==='browser'?`<p class="ac-note" style="color:var(--fg)">Sign in in your browser. Resona is watching for it.</p>`
      :wait?`<p class="ac-note" style="color:var(--fg)">Finish signing in in the browser window that just opened. It closes by itself when you are in.</p>`:'';
    const note=`<p class="ac-note">Your password is typed on the official page, never in Resona. Only the session is kept, encrypted for your Windows user. This works like the ${nm} website, so it is unofficial and may need a fix if the service changes.</p>`;
    const advH=sc?adv('Paste your profile link (soundcloud.com/your-name) or the oauth_token value','a link or token','Easiest: paste your profile link, for example <b>soundcloud.com/your-name</b>. Resona then shows your public likes and playlists. For private ones paste the <b>oauth_token</b> cookie instead: in your browser press F12, open Application, Cookies, soundcloud.com, and copy the value of oauth_token.')
      :adv('Paste the cookie text of a music.youtube.com request','cookies','Open music.youtube.com in your browser while signed in, press F12, open Network, reload the page, click a request named <b>browse</b> and copy the whole <b>cookie</b> value from Request Headers.');
    form=`${exp}<button class="ac-go${wait?' wait':''}" data-act="connect" ${wait?'disabled':''}>${wait?spin+'Waiting for your browser…':(AC.fail[id]?'Try again':'Sign in with '+(sc?'SoundCloud':'Google'))}</button>
      ${wait?'<button class="txt-btn" data-act="cancel" style="align-self:center">Cancel</button>':''}${hint}${mode!=='plain'&&mode!=='plain-auto'?'<button class="txt-btn" data-act="plain" style="align-self:flex-start">Google says the browser is not secure or trusted? Use a normal browser window</button>':''}${AC.adv?advH+note:note+advH}`;
  }
  el.innerHTML=`<div><span class="ac-hd">${svcIc(id)}<span class="lb">${esc(v.n)}</span></span><h3 class="d">${head}</h3><p>${txt}</p>${steps}</div><div class="ac-form">${form}</div>`;
}
function acSetup(id){renderSetup(acSetupEl,id)}
function setupAll(id){            // redraws every visible sign-in panel of this service
  if(acSetupEl.dataset.svc===id&&!acSetupEl.hidden)renderSetup(acSetupEl,id);
  if(window.EXT&&EXT.sel===id)extRender();
}
async function setupClick(e,el){
  const b=e.target.closest('[data-act]');if(!b)return;const id=el.dataset.svc;if(!id)return;
  const q=c=>el.querySelector(c);
  switch(b.dataset.act){
    case 'adv':AC.adv=!AC.adv;setupAll(id);break;
    case 'cancel':call('svc_cancel',id);AC.busy[id]=false;AC.fail[id]='';setupAll(id);break;
    case 'manual':{const t=q('.js-paste').value.trim();if(!t)return;const r=await call('svc_login_manual',id,t);
      if(r&&r.ok){acDone(id,r.status,null)}else toast(r?r.error:'Could not sign in.','err');break}
    case 'connect':await startLogin(id);break;
    case 'plain':await startLogin(id,true);break;
  }
}
async function startLogin(id,plain){
  AC.busy[id]=true;AC.fail[id]='';AC.mode[id]=plain?'plain':'';setupAll(id);
  const r=await call('svc_login',id,!!plain);
  if(!r||!r.ok){AC.busy[id]=false;setupAll(id);toast(r?r.error:'Could not start the sign-in.','err')}
  else{AC.mode[id]=r.mode||'';if(r.mode==='manual'){AC.busy[id]=false;AC.adv=true}setupAll(id)}
}
acSetupEl.onclick=e=>setupClick(e,acSetupEl);
function acDone(id,st,err){
  AC.busy[id]=false;
  if(err){AC.fail[id]=err;toast(err,'err');setupAll(id);return}
  AC.fail[id]='';AC.st[id]=st;delete AC.colls[id];for(const k of [...AC.pages.keys()])if(k.startsWith(id+'|'))AC.pages.delete(k);
  acCount();toast(svcOf(id).n+' connected.','ok');
  if(tab==='ac'){AC.sel=id;if(P.ac_service!==id)setPref('ac_service',id);acCards();acMain()}else acCards();
  if(id==='ytmusic')setTimeout(()=>acPickAccount(id,Math.max(20,innerWidth/2-140),140,true),900);
  extRender();
}
/* --- the library of the selected service --- */
const curColl=()=>(AC.colls[AC.sel]||[]).find(c=>c.id===AC.colSel[AC.sel]);
function acCollLabel(){const c=curColl();$('acCollT').textContent=c?c.title:'Choose a list'}
function acFail(id,r){
  AC.loading=false;
  if(r&&r.auth){AC.st[id]={...(AC.st[id]||{}),connected:false,expired:true};acCards();acCount();if(AC.sel===id)acMain();toast(r.error,'err');return}
  AC.err=r?r.error:'Something went wrong. Try again.';acApply();toast(AC.err,'err');
}
async function acOpenLib(id){
  AC.err='';AC.rows=[];AC.map=new Map();AC.list=[];AC.total=0;$('v-ac').scrollTop=0;
  let cs=AC.colls[id];
  if(!cs){
    const tok=++AC.tok;AC.loading=true;acApply(true);
    const r=await call('svc_collections',id);if(tok!==AC.tok||AC.sel!==id)return;
    if(!r||!r.ok){acFail(id,r);return}
    cs=AC.colls[id]=r.items;
  }
  const c=cs.find(x=>x.id===AC.colSel[id])||cs[0];
  if(!c){AC.loading=false;acApply(true);return}
  AC.colSel[id]=c.id;acCollLabel();acLoad(id,c.id);
}
async function acLoad(id,coll,force){
  const key=id+'|'+coll,tok=++AC.tok,hit=AC.pages.get(key);
  AC.err='';
  if(hit&&!force&&Date.now()-hit.at<600000){AC.rows=hit.rows;AC.map=hit.map;AC.total=hit.rows.length;AC.loading=false;acApply(true);return}
  AC.rows=[];AC.map=new Map();AC.total=0;AC.loading=true;acApply(true);
  let off=0,first=true;
  while(off!=null){
    const r=await call('svc_tracks',id,coll,off);
    if(tok!==AC.tok)return;
    if(!r||!r.ok){acFail(id,r);return}
    for(const t of r.tracks)acAdd(t);
    if(r.total)AC.total=r.total;
    off=r.next;acApply(first);first=false;
  }
  if(tok!==AC.tok)return;
  AC.loading=false;AC.total=AC.rows.length;AC.pages.set(key,{rows:AC.rows,map:AC.map,at:Date.now()});acApply();acWarmTop();
}
function acWarmTop(){const ids=AC.list.filter(t=>t.rem).slice(0,4).map(t=>t.id);if(ids.length)call('svc_warm',ids)}
function acAdd(t){
  if(AC.map.has(t.id))return;
  const v=svcOf(t.svc);
  Object.assign(t,{rem:1,ext:v.i,size:0,mtime:0,ctime:0,year:0,genre:'',br:0,sr:0,pc:0,lp:0,dir:-1});
  t.s=(t.title+' '+t.artist+' '+t.album).toLowerCase();t.h=hue(t.title);t.n=AC.rows.length;
  AC.rows.push(t);AC.map.set(t.id,t);
}
function acApply(top){
  const q=AC.q;AC.list=q?AC.rows.filter(t=>t.s.includes(q)):AC.rows.slice();
  if(P.ac_rev)AC.list.reverse();
  $('acRev').classList.toggle('on',!!P.ac_rev);
  acVl.setItems(AC.list,{animate:!!top});
  const n=AC.rows.length,m=AC.list.length,dur=AC.list.reduce((s,t)=>s+(t.dur||0),0);
  let txt=q?`${m} of ${plural(n,'track','tracks')}`:plural(n,'track','tracks');
  if(n&&dur>60){const h=Math.floor(dur/3600),mi=Math.round(dur%3600/60);txt+=' · '+(h?h+' h ':'')+mi+' min'}
  if(AC.loading)txt+=AC.total>n?` · loading ${n}/${AC.total}`:' · loading…';
  $('acCnt').textContent=n||AC.loading?txt:'';
  const sb=$('acScan');sb.classList.toggle('on',AC.loading);sb.firstElementChild.style.transform=`scaleX(${AC.total>n?n/AC.total:.35})`;
  for(const id of ['acPlay','acShuf','acDl'])$(id).disabled=!m;
  const e=$('acEmpty'),none=!m;e.hidden=!none;
  if(none)e.innerHTML=ART_SVG+(AC.err?esc(AC.err):AC.loading?'Loading…':q?'No results<br>Try a different search':'This list is empty');
}
let acQt;$('acQ').oninput=()=>{clearTimeout(acQt);acQt=setTimeout(()=>{AC.q=$('acQ').value.trim().toLowerCase();acApply(true)},110)};
function acFindGo(){
  const q=$('acFind').value.trim(),id=AC.sel;if(!q)return;
  const col={id:'search:'+q,title:'Search: '+q,count:0,kind:'search'};
  AC.colls[id]=(AC.colls[id]||[]).filter(c=>c.kind!=='search').concat(col);
  AC.colSel[id]=col.id;AC.q='';$('acQ').value='';acCollLabel();$('v-ac').scrollTop=0;acLoad(id,col.id,true);
}
$('acFindGo').onclick=acFindGo;
$('acFind').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();acFindGo()}};
$('acRev').onclick=()=>{setPref('ac_rev',!P.ac_rev);acApply(true);toast(P.ac_rev?'Order reversed.':'Original order.','ok')};
$('acViewSeg').onclick=e=>{const x=e.target.closest('button');if(x)setPref('ac_view',x.dataset.v)};
$('acColl').onclick=e=>{
  e.stopPropagation();const cs=AC.colls[AC.sel]||[];if(!cs.length)return;
  const r=$('acColl').getBoundingClientRect(),items=[];let last='';
  for(const c of cs){
    if(c.kind==='search')continue;
    if(c.kind!==last&&c.kind!=='liked')items.push({head:c.kind==='liked playlist'?'Liked playlists':'Playlists'});
    last=c.kind;
    items.push({label:c.title,icon:c.kind==='liked'?'heart':'disc',on:c.id===AC.colSel[AC.sel],hint:c.count?String(c.count):'',act:()=>{
      AC.colSel[AC.sel]=c.id;AC.q='';$('acQ').value='';acCollLabel();$('v-ac').scrollTop=0;acLoad(AC.sel,c.id)}});
  }
  openMenu(items,r.left,r.bottom+8);
};
function acPlayAll(sh){const l=AC.list;if(!l.length)return;if(sh!==P.shuffle)setPref('shuffle',sh);playRow(sh?l[Math.floor(Math.random()*l.length)]:l[0],l)}
$('acPlay').onclick=()=>acPlayAll(false);$('acShuf').onclick=()=>acPlayAll(true);
$('acRef').onclick=()=>{delete AC.colls[AC.sel];for(const k of [...AC.pages.keys()])if(k.startsWith(AC.sel+'|'))AC.pages.delete(k);acOpenLib(AC.sel);toast('Reloading from '+svcOf(AC.sel).n+'…')};
$('acDl').onclick=e=>{
  const l=AC.list,r=e.currentTarget.getBoundingClientRect();if(!l.length)return;
  openMenu([{head:plural(l.length,'track','tracks')+(l.length>300?' · downloads take a while':'')},
    {label:'Download all',icon:'download',act:()=>dlMany(l)},
    {label:'Cancel',icon:'x',act:()=>{}}],r.left-60,r.bottom+8);
};
$('acOut').onclick=e=>{
  const id=AC.sel,r=e.currentTarget.getBoundingClientRect();
  openMenu([...(id==='ytmusic'?[{head:'Google account'},{label:'Switch Google account',icon:'refresh',act:()=>acPickAccount(id,r.left-110,r.bottom+8)}]:[]),{head:`Disconnect ${svcOf(id).n}?`},{label:'Disconnect',icon:'x',danger:true,act:async()=>{
    const x=await call('svc_logout',id);if(!x||!x.ok)return;
    AC.st[id]=x.status;delete AC.colls[id];for(const k of [...AC.pages.keys()])if(k.startsWith(id+'|'))AC.pages.delete(k);
    acCount();acCards();acMain();toast(svcOf(id).n+' disconnected.','ok')}},{label:'Keep it',icon:'check',act:()=>{}}],r.left-110,r.bottom+8);
};

async function acPickAccount(id,x,y,auto){
  const r=await call('svc_accounts',id);
  if(!r||!r.ok){if(!auto)toast(r?r.error:'Could not read the accounts.','err');return}
  if(r.items.length<2){if(!auto)toast('Only one Google account is in this sign-in. To use another: Disconnect, sign out of the one you do not want in your browser (or add the other one), then sign in again.','ok');return}
  openMenu([{head:auto?'Several Google accounts found. Which one do you want to use?':'Choose the Google account'},...r.items.map(a=>({label:a.name+(a.handle?' · '+a.handle:'')+(a.current?'  (in use)':''),icon:a.current?'check':'refresh',
    act:async()=>{if(a.current)return;
      const q=await call('svc_pick_account',id,a.index);
      if(!q||!q.ok){toast(q?q.error:'Could not switch.','err');return}
      AC.st[id]=q.status;delete AC.colls[id];for(const k of [...AC.pages.keys()])if(k.startsWith(id+'|'))AC.pages.delete(k);
      acCount();acCards();acMain();toast('Now using '+a.name+'.','ok')}})),{label:'Cancel',icon:'x',act:()=>{}}],x,y);
}

/* ───────── favorites ───────── */
async function toggleFav(id){
  const on=await call('toggle_fav',id);if(on===undefined||on===null)return;
  for(const k of ['dl','my']){const t=L[k].map.get(id);if(t)t.fav=on?1:0}
  for(const pg of AC.pages.values()){const t=pg.map.get(id);if(t)t.fav=on?1:0}
  const at=AC.map.get(id);if(at)at.fav=on?1:0;acVl.refreshVisible();
  if(cur&&cur.id===id)cur.fav=on?1:0;
  for(const k of ['dl','my']){const v=V[k];if(v.scope==='fav')v.rebuild(false);else{v.vl.refreshVisible();v.renderSub()}}
  renderNow();pushMini();
  const hs=document.querySelectorAll('.heart');for(const h of hs){h.classList.remove('pop')}
  for(const id2 of ['bFav','nFav','sFav']){const h=$(id2);if(h){void h.offsetWidth;h.classList.toggle('pop',!!on)}}
}

/* ───────── player ───────── */
let Q=[],qi=-1,cur=null,hist=[],shufNext=-1,counted=false,lastT='',lastD='',raf=0,coverFor=null;
const dur=()=>isFinite(au.duration)&&au.duration>0?au.duration:((cur||{}).dur||0);
function playRow(t,list){
  const l=list&&list.length?list:[t];Q=l.slice();qi=Q.findIndex(x=>x.id===t.id);if(qi<0){Q=[t];qi=0}hist=[];loadTrack(Q[qi],true);
}
function pickShuf(){shufNext=-1;if(Q.length>1){let n;do{n=Math.floor(Math.random()*Q.length)}while(n===qi);shufNext=n}}
/* ── audio engine: two players, the next track is loaded in advance; gapless, crossfade, loudness ── */
let pre=null,xf=null,LAT=.06,fadeTimer=0,tickTimer=0,MG=1;
const srcOf=t=>t.rem?`${MEDIA}/s/${t.id}`:`${MEDIA}/a/${t.id}`;
const ANA=new Map(),NORM_DB={quiet:-18,normal:-14,loud:-11};
function getAna(id){          // loudness and silence of a local track, measured once by ffmpeg
  if(!MEDIA)return Promise.resolve(null);
  let p=ANA.get(id);
  if(!p){if(ANA.size>600)ANA.delete(ANA.keys().next().value);
    p=fetch(`${MEDIA}/x/${id}`).then(r=>r.ok?r.json():null).catch(()=>null).then(a=>{p.v=a||false;return a});ANA.set(id,p)}
  return p;
}
const anaOf=t=>{if(!t||t.rem)return null;const p=ANA.get(t.id);return p&&p.v||null};
const wantAna=()=>P.norm||(P.gapless&&P.trim);
// loudness: loud tracks are turned down to the chosen level; quiet ones are never boosted (no clipping)
const normFor=t=>{const a=anaOf(t);if(!P.norm||!a||a.lufs==null)return 1;return clamp(Math.pow(10,((NORM_DB[P.norm_level]||-14)-a.lufs)/20),.05,1)};
function setEl(a){a.volume=clamp(P.volume*MG*(a._n==null?1:a._n)*(a._g==null?1:a._g),0,1);a.muted=muted}
function applyVol(){for(const a of AUS)setEl(a)}
function rampN(a,v){
  const from=a._n==null?1:a._n;clearInterval(a._rn);
  if(Math.abs(from-v)<.01){a._n=v;setEl(a);return}
  const t0=performance.now();
  a._rn=setInterval(()=>{const p=Math.min(1,(performance.now()-t0)/400);a._n=from+(v-from)*p;setEl(a);if(p>=1)clearInterval(a._rn)},30);
}
function renorm(){for(const a of AUS)if(a._t)rampN(a,normFor(a._t))}
const idle=()=>AUS[0]===au?AUS[1]:AUS[0];
function reset(a){        // empties a player
  clearInterval(a._rn);a._rt=(a._rt||0)+1;a.pause();a._g=1;a._n=1;a._t=null;a._seek=0;a._pt=0;a.loop=false;
  if(a.getAttribute('src')){a.removeAttribute('src');try{a.load()}catch(e){}}
  if(pre&&pre.el===a)pre=null;
}
function retire(a,ms){    // lets a player fade out and empties it
  if(!ms||a.paused){reset(a);return}
  const tok=a._rt=(a._rt||0)+1,t0=performance.now(),g0=a._g==null?1:a._g;
  const step=()=>{if(a._rt!==tok)return;const p=(performance.now()-t0)/ms;if(p>=1){reset(a);return}a._g=g0*(1-p);setEl(a);setTimeout(step,25)};step();
}
function prepare(n){      // loads Q[n] on the idle player so that it can start at once
  const t=Q[n];if(!t||!MEDIA)return;const el=idle();
  if(pre&&pre.el===el&&pre.id===t.id&&!el.error)return;
  if(xf||!el.paused)return;                       // the other player is still fading out
  reset(el);el._t=t;el.preload='auto';el.src=srcOf(t);pre={el,id:t.id};
  if(wantAna())getAna(t.id);
}
function dropPre(){if(pre){const a=pre.el;if(a!==au)reset(a);pre=null}}
function tickPre(){       // keeps the next track of the queue loaded
  if(!cur||!MEDIA)return;
  const n=nextIndex(true);
  if(n<0||(!P.gapless&&!P.xfade)||P.repeat==='one'){dropPre();return}
  const t=Q[n];if(pre&&pre.id===t.id&&!pre.el.error)return;
  if(t.rem||cur.rem){const d=dur();if(!d||d-au.currentTime>40)return}      // streamed tracks: only shortly before the end
  prepare(n);
}
function xfFor(a,b){      // crossfade length for a→b, 0 = gapless
  const X=P.xfade||0;if(!X)return 0;let m=X;const da=dur(),db=(b&&b.dur)||0;
  if(da)m=Math.min(m,da*.4);if(db)m=Math.min(m,db*.4);return m>=.5?m:0;
}
function tick(){          // starts the next track slightly before this one ends
  if(!cur||au.paused||xf||(!P.gapless&&!P.xfade)||P.repeat==='one'||SLEEP.mode==='track')return;
  const d=dur();if(!d)return;
  const n=nextIndex(true);if(n<0||!pre||pre.id!==Q[n].id)return;
  const el=pre.el;if(el.readyState<3||el.error)return;
  const tail=P.trim?((anaOf(cur)||{}).tail||0):0,X=xfFor(cur,Q[n]);
  if(au.currentTime>=d-tail-X-LAT&&au.currentTime>1){hist.push(qi);if(hist.length>200)hist.shift();qi=n;loadTrack(Q[qi],true,true,X)}
}
function startFade(old,el,X,pos){
  endFade();xf={old,el,X,pos:pos||0};clearInterval(fadeTimer);fadeTimer=setInterval(fadeStep,30);fadeStep();
}
function fadeStep(){
  if(!xf){clearInterval(fadeTimer);return}
  const{old,el,X,pos}=xf,p=clamp(((el.currentTime||0)-pos)/X,0,1);
  el._g=Math.sin(p*Math.PI/2);old._g=Math.cos(p*Math.PI/2);setEl(el);setEl(old);
  if(p>=1||old.ended)endFade();
}
function endFade(){
  if(!xf)return;const old=xf.old;xf=null;clearInterval(fadeTimer);
  if(au._g!=null){au._g=1;setEl(au)}reset(old);
}
function playNow(){const r=au.play();if(r&&r.catch)r.catch(()=>{});if(xf&&!xf.old.ended){const o=xf.old.play();if(o&&o.catch)o.catch(()=>{})}}
function pauseNow(){au.pause();if(xf)xf.old.pause()}
const loopOn=()=>P.repeat==='one'&&!(window.SLEEP&&SLEEP.mode==='track');
function applyLoop(){for(const a of AUS)a.loop=a===au&&loopOn()}
function loadTrack(t,play,auto,X){
  endFade();
  const old=au,wasPlaying=!!cur&&!old.paused&&!old.ended&&!!old.getAttribute('src');
  let el=null,pr=false;
  if(pre&&pre.id===t.id&&pre.el!==old&&!pre.el.error){el=pre.el;pr=true}
  if(!el){el=idle();reset(el);el.src=srcOf(t)}
  pre=null;
  el._t=t;el._g=1;el._n=normFor(t);el.loop=loopOn();
  const lead=auto&&P.gapless&&P.trim?((anaOf(t)||{}).lead||0):0;
  if(lead>.05){if(el.readyState>=1){try{el.currentTime=lead}catch(e){}}else el._seek=lead}
  const fade=!!(wasPlaying&&auto&&X>0&&play);
  if(fade)el._g=0;
  setEl(el);au=el;cur=t;
  if(play){                                       // the first thing to do: start the sound; the screen follows
    if(pr)el._pt=performance.now();
    const r=el.play();if(r&&r.catch)r.catch(e=>{if(e&&e.name!=='AbortError')toast('Cannot play this file: '+(e.message||e),'err')});
  }
  if(fade)startFade(old,el,X,lead);
  else if(old!==el&&old.getAttribute('src')){
    if(!wasPlaying)reset(old);
    else if(auto){const o=old;setTimeout(()=>{if(o!==au&&!xf)reset(o)},1500)}    // gapless: it plays its last moments
    else retire(old,140)                                                       // you skipped: short fade, no click
  }
  lastT=lastD='';counted=false;
  if(P.shuffle)pickShuf();
  setTimeout(warmNext,t.rem?2500:300);
  renderNow();paint();
  waveFor=null;waveData=null;if(npOpen())ensureWave();else wfRedraw();
  mediaInfo(t);
  for(const k of ['dl','my'])V[k].vl.refreshVisible();
  acVl.refreshVisible();
  renderSide();pushMini();
  if(wantAna())getAna(t.id).then(()=>{if(cur===t)rampN(el,normFor(t))});
  setTimeout(tickPre,t.rem?3000:350);
}
let hovT=0;const hovDone=new Set();
document.addEventListener('mouseover',e=>{
  const c=e.target.closest&&e.target.closest('.card');if(!c||!c._row||!c._row.rem)return;
  const id=c._row.id;if(hovDone.has(id))return;clearTimeout(hovT);
  hovT=setTimeout(()=>{if(hovDone.size>300)hovDone.clear();hovDone.add(id);call('svc_warm',[id])},280)});
function warmNext(){const n=nextIndex();if(n<0)return;const t=Q[n];if(t&&t.rem&&t!==cur)call('svc_warm',[t.id])}
function renderNow(){
  const t=cur;$('bar').classList.toggle('off',!MEDIA||!t);if(P.rest_bar)barWake();
  dlRefresh();
  if(!t){return}
  $('bT').textContent=$('npT').textContent=t.title;$('bA').textContent=$('npA').textContent=t.artist||'—';$('npFmt').textContent=t.rem?svcOf(t.svc).n.toUpperCase():(t.ext||'').toUpperCase()+(t.br?' · '+t.br+' kbps':'');
  const f=!!t.fav;for(const id of ['bFav','nFav','sFav'])$(id).classList.toggle('on',f);
  if(coverFor!==t.id){coverFor=t.id;
    for(const [el,u] of [[$('bCov'),'t'],[$('npCov'),'c'],[$('sCov'),'c']]){
      el.style.setProperty('--h',hue(t.title));el.querySelectorAll('img').forEach(i=>i.remove());
      const im=new Image();im.alt='';im.decoding='async';im.onerror=()=>im.remove();
      im.onload=()=>{im.classList.add('in');if(el===$('npCov')){const c=tintOf(im);if(coverFor===t.id){curAuto=c;np.style.setProperty('--cv',c?`rgb(${c})`:'var(--c2)');if(P.theme==='auto'){autoTheme();pushMini()}}}};
      const src=imgUrl(t,u);if(src){im.src=src;el.insertBefore(im,el.querySelector('.xp'))}}
    const bg=imgUrl(t,'c');const bgu=bg?'url("'+bg.replace(/"/g,'%22')+'")':'none';$('sBg').style.setProperty('--bg',bgu);$('npBg').style.backgroundImage=bgu;
    curAuto=null;np.style.setProperty('--cv','var(--c2)');if(P.theme==='auto')autoTheme();
  }
}
function togglePlay(){if(!cur){const v=V[tab==='my'?'my':'dl'],f=v.list[0]||L.dl.rows[0]||L.my.rows[0];if(f)playRow(f,v.list.length?v.list:[f]);return}au.paused?playNow():pauseNow()}
function nextIndex(auto){
  if(!Q.length)return -1;
  if(P.shuffle&&Q.length>1)return shufNext>=0?shufNext:(pickShuf(),shufNext);
  let n=qi+1;if(n>=Q.length){if(P.repeat==='all')n=0;else return -1}return n;
}
function next(auto){
  if(!Q.length)return;if(auto&&sleepAtEnd())return;
  if(auto&&P.repeat==='one'){au.currentTime=0;playNow();return}
  const n=nextIndex(auto);if(n<0){pauseNow();au.currentTime=0;paint();return}
  hist.push(qi);if(hist.length>200)hist.shift();qi=n;loadTrack(Q[qi],true,!!auto,0);
}
function prev(){
  if(!Q.length)return;if(au.currentTime>3){au.currentTime=0;return}
  let n;if(hist.length)n=hist.pop();else{n=qi-1;if(n<0)n=(P.repeat==='all')?Q.length-1:0}
  qi=n;loadTrack(Q[qi],true);
}
function queueNext(t){if(!Q.length){playRow(t,[t]);return}Q.splice(qi+1,0,t);if(P.shuffle)pickShuf();renderSide();tickPre();toast('Playing next: '+t.title)}
function queueMove(from,to){      // upcoming tracks only (indexes after the one playing)
  if(from<=qi||to<=qi||from===to||from>=Q.length||to>Q.length)return;
  const [x]=Q.splice(from,1);Q.splice(to>from?to-1:to,0,x);renderSide();tickPre();
}
function queueDrop(i){if(i<=qi||i>=Q.length)return;Q.splice(i,1);if(P.shuffle)pickShuf();renderSide();tickPre()}
function queueAdd(t){if(!Q.length){playRow(t,[t]);return}Q.push(t);renderSide();tickPre();toast('Added to the queue')}
for(const [a,b] of [['bPlay','nPlay'],['bNext','nNext'],['bPrev','nPrev']]){const f=a==='bPlay'?togglePlay:a==='bNext'?()=>next(false):prev;$(a).onclick=$(b).onclick=f}
$('bShuf').onclick=$('nShuf').onclick=()=>{setPref('shuffle',!P.shuffle);if(P.shuffle)pickShuf();else shufNext=-1;renderSide();tickPre()};
$('bRep').onclick=$('nRep').onclick=()=>{setPref('repeat',{off:'all',all:'one',one:'off'}[P.repeat]);applyLoop();renderSide();tickPre()};
$('bFav').onclick=$('nFav').onclick=$('sFav').onclick=()=>{if(cur)toggleFav(cur.id)};
let failRun=0,lastCT=0;
function bindAudio(a){
  const on=(ev,f)=>a.addEventListener(ev,e=>{if(a===au)f(e)});
  a.addEventListener('playing',()=>{if(a._pt){const l=(performance.now()-a._pt)/1000;a._pt=0;if(l>0&&l<.6)LAT=clamp(LAT*.6+l*.4,.02,.3)}});
  a.addEventListener('loadedmetadata',()=>{if(a._seek){try{a.currentTime=a._seek}catch(e){}a._seek=0}});
  on('play',()=>{smtcPush();document.body.dataset.play='on';$('npState').textContent='Playing';cancelAnimationFrame(raf);loop();pushMini();if(!tickTimer)tickTimer=setInterval(tick,40)});
  on('pause',()=>{smtcPush();document.body.dataset.play='off';$('npState').textContent='Paused';paint();pushMini();clearInterval(tickTimer);tickTimer=0});
  on('ended',()=>next(true));
  on('loadstart',()=>{if(cur&&cur.rem){document.body.dataset.buf='on';$('npState').textContent='Loading…'}});
  on('playing',()=>{failRun=0;delete document.body.dataset.buf;$('npState').textContent='Playing'});
  on('error',()=>{
    const t=cur;if(!t||!a.getAttribute('src'))return;delete document.body.dataset.buf;
    if(!t.rem){toast('This file cannot be played.','err');return}
    call('svc_error',t.id).then(m=>{
      if(cur!==t)return;toast(m||'This track cannot be played right now.','err');
      if(++failRun<=3&&Q.length>1)setTimeout(()=>{if(cur===t)next(true)},1500);
    });
  });
  on('loadedmetadata',()=>{lastD='';paint()});
  on('seeked',()=>{paint();pushMini()});
  on('timeupdate',()=>{
    if(au.paused)paint();
    const ct=au.currentTime;if(ct+2<lastCT&&P.repeat==='one')counted=false;lastCT=ct;     // the track started again
    if(!counted&&cur&&ct>=Math.min(30,(dur()||60)*.5)){counted=true;const t=cur;call('played',t.id).then(n=>{if(typeof n==='number'){for(const k of ['dl','my']){const r=L[k].map.get(t.id);if(r){r.pc=n;r.lp=Math.floor(Date.now()/1000)}}}})}
    tickPre();
  });
}
AUS.forEach(a=>{a.preload='auto';bindAudio(a)});
const skBar=bindSlider($('skBar'),{input:p=>scrub(p),change:p=>seekTo(p),key:d=>au.currentTime=clamp(au.currentTime+d*5,0,dur()||1e9)});
const wfS=bindSlider($('wf'),{input:p=>scrub(p),change:p=>seekTo(p),hover:p=>{const w=$('wf').clientWidth;$('wfTip').style.left=p*w+'px';$('wfCur').style.left=p*w+'px';$('wfTip').textContent=fmtT(p*dur())},key:d=>au.currentTime=clamp(au.currentTime+d*5,0,dur()||1e9)});
function scrub(p){const ts=fmtT(p*dur());$('tCur').textContent=$('npCur').textContent=ts;lastT=ts;skBar.set(p);wfS.set(p);$('wf').style.setProperty('--p',p)}
function seekTo(p){if(dur()){au.currentTime=p*dur();pushMini();smtcPush()}}
function paint(){
  const d=dur(),t=au.currentTime||0,p=d?clamp(t/d,0,1):0;
  if(!skBar.dragging)skBar.set(p);if(!wfS.dragging)$('wf').style.setProperty('--p',p);
  if(!skBar.dragging&&!wfS.dragging){const ts=fmtT(t);if(ts!==lastT){lastT=ts;$('tCur').textContent=$('npCur').textContent=ts}}
  const ds=fmtT(d);if(ds!==lastD){lastD=ds;$('tDur').textContent=$('npDur').textContent=ds}
}
function loop(){paint();if(!au.paused)raf=requestAnimationFrame(loop)}
const skVol=bindSlider($('skVol'),{input:v=>setVol(v,false),change:v=>setVol(v,true),key:d=>setVol(clamp(P.volume+d*.05,0,1),true)});
const skVol2=bindSlider($('skVol2'),{input:v=>setVol(v,false),change:v=>setVol(v,true),key:d=>setVol(clamp(P.volume+d*.05,0,1),true)});
function setVol(v,save){P.volume=v;muted=false;applyVol();skVol.set(v);skVol2.set(v);volIcon();if(save)call('set_pref','volume',v)}
function volIcon(){if(miniVis)pushMini(true);const n=muted||P.volume===0?'mute':'vol';$('volI').innerHTML=$('nVolI').innerHTML=`<use href="#i-${n}"/>`;skVol.set(muted?0:P.volume);skVol2.set(muted?0:P.volume)}
$('bMute').onclick=$('nMute').onclick=()=>{muted=!muted;applyVol();volIcon()};

/* ───────── waveform (real data from ffmpeg) ───────── */
let waveFor=null,waveBusy=null,waveData=null,wk=1,wraf=0;
async function ensureWave(){
  const id=cur&&cur.id;if(!id||!MEDIA)return;if(waveFor===id&&(waveData||waveBusy===id||cur.rem))return wfRedraw();
  waveFor=id;waveData=null;wk=0;wfRedraw();
  if(cur.rem){wk=1;wfRedraw();return}
  waveBusy=id;
  for(let n=0;n<4&&waveFor===id&&!waveData;n++){      // the first try can fail while ffmpeg is busy: try again a few times
    try{const r=await fetch(`${MEDIA}/w/${id}`);if(!r.ok)throw 0;const d=await r.json();if(waveFor!==id||!Array.isArray(d))break;waveData=d;growWave()}
    catch(e){await new Promise(f=>setTimeout(f,1500*(n+1)))}
  }
  if(waveBusy===id)waveBusy=null;
  if(waveFor===id&&!waveData){wk=1;wfRedraw()}
}
function growWave(){
  cancelAnimationFrame(wraf);if(!P.motion){wk=1;wfRedraw();return}
  const t0=performance.now();const step=t=>{wk=clamp((t-t0)/900,0,1);wfRedraw();if(wk<1)wraf=requestAnimationFrame(step)};wraf=requestAnimationFrame(step);
}
function wfRedraw(){
  const box=$('wf');const W=box.clientWidth,H=box.clientHeight;if(!W||!H||!npOpen())return;
  const dpr=Math.min(devicePixelRatio||1,2);
  for(const [cv,col,refl] of [[$('wfB'),'rgba(255,255,255,.2)','rgba(255,255,255,.07)'],[$('wfF'),'#fff','rgba(255,255,255,.3)']]){
    if(cv.width!==Math.round(W*dpr)||cv.height!==Math.round(H*dpr)){cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr)}
    const x=cv.getContext('2d');x.setTransform(dpr,0,0,dpr,0,0);x.clearRect(0,0,W,H);
    const src=waveData||null,N=Math.max(24,Math.min(src?src.length:160,Math.floor(W/5.5))),slot=W/N,bw=Math.max(1,Math.round(slot*.58*dpr)/dpr),base=H*.66;
    for(let i=0;i<N;i++){
      let v=.16;if(src){const a0=Math.floor(i*src.length/N),a1=Math.max(a0+1,Math.floor((i+1)*src.length/N));let m=0;for(let j=a0;j<a1;j++)m=Math.max(m,src[j]);v=m/100}
      const e=clamp(wk*1.7-i/N*.7,0,1),k=1-Math.pow(1-e,3),h=Math.max(1.5,v*base*.96*k),px=Math.round((i*slot+(slot-bw)/2)*dpr)/dpr;
      x.fillStyle=col;x.fillRect(px,base-h,bw,h);x.fillStyle=refl;x.fillRect(px,base+2,bw,h*.4);
    }
  }
}
if(window.ResizeObserver)new ResizeObserver(()=>{if(npOpen())wfRedraw()}).observe($('wf'));

/* ───────── full-screen player (the cover flies up from the bar) ───────── */
const np=$('np');let npAnim=null;
const npOpen=()=>np.classList.contains('open');
function flipTo(from,to){const dx=from.left-to.left,dy=from.top-to.top,s=from.width/to.width;return[{transform:`translate(${dx}px,${dy}px) scale(${s})`},{transform:'none'}]}
function openNP(){
  if(!cur||npOpen())return;
  if(npAnim){npAnim.cancel();npAnim=null}
  closeMenu();np.classList.add('open');np.setAttribute('aria-hidden','false');openPop(false);
  const a=$('bCov').getBoundingClientRect(),b=$('npCov').getBoundingClientRect();
  if(P.motion&&b.width&&a.width){npAnim=$('npCov').animate(flipTo(a,b),{duration:640,easing:'cubic-bezier(.22,1,.36,1)'});npAnim.onfinish=()=>{npAnim=null}}
  $('bCov').style.visibility='hidden';ensureWave();wfRedraw();np.focus({preventScroll:true});
}
function closeNP(){
  if(!npOpen())return;
  const a=$('bCov').getBoundingClientRect(),b=$('npCov').getBoundingClientRect();
  np.classList.remove('open');np.setAttribute('aria-hidden','true');if(document.activeElement&&document.activeElement.blur)document.activeElement.blur();
  const done=()=>{if(npOpen())return;$('bCov').style.visibility='';$('npCov').getAnimations().forEach(x=>x.cancel());npAnim=null};
  if(P.motion&&b.width&&a.width){if(npAnim)npAnim.cancel();npAnim=$('npCov').animate(flipTo(a,b).reverse(),{duration:460,easing:'cubic-bezier(.65,0,.35,1)',fill:'forwards'});npAnim.onfinish=done;setTimeout(done,520)}else done();
}
$('bInfo').onclick=openNP;$('bOpen').onclick=openNP;$('npClose').onclick=closeNP;$('sCov').onclick=openNP;
$('bInfo').addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();e.stopPropagation();openNP()}});
$('bSide').onclick=$('sideClose').onclick=()=>setPref('sidebar',!P.sidebar);
function mediaInfo(t){
  smtcPush();
  try{if(!('mediaSession' in navigator))return;
    navigator.mediaSession.metadata=new MediaMetadata({title:t.title,artist:t.artist||'',album:t.album||'Resona',artwork:imgUrl(t,'c')?[{src:imgUrl(t,'c'),sizes:'600x600',type:'image/jpeg'}]:[]});
    [['play',playNow],['pause',pauseNow],['previoustrack',prev],['nexttrack',()=>next(false)]].forEach(([a,f])=>navigator.mediaSession.setActionHandler(a,f))}catch(e){}
}

/* ───────── sidebar: now playing ───────── */
let qAll=false;
function qItem(t,idx,extra,drag){const u=imgUrl(t,'t');return `<div class="qi${drag?' drag-on':''}" role="button" tabindex="0" data-id="${esc(t.id)}" data-qi="${idx}" ${extra||''}><div class="cov" style="${ph(t.title)}">${ico('music')}${u?`<img alt="" class="in" src="${esc(u)}" onerror="this.remove()">`:''}</div><div style="min-width:0"><b class="ell">${esc(t.title)}</b><span class="ell">${esc(t.artist||'—')}</span></div>${drag?`<span class="rm" data-act="rm" title="Remove from the queue">${ico('x')}</span><span class="grip" title="Drag to reorder">${ico('grip')}</span>`:''}</div>`}
function renderSide(){
  if(!P.sidebar)return;
  const idle=!cur;$('sideIdle').hidden=!idle;$('sideBody').hidden=idle;if(idle)return;
  const t=cur;
  $('sT').textContent=t.title;$('sA').textContent=t.artist||'—';$('sFav').classList.toggle('on',!!t.fav);
  const kv=t.rem?[['Source',svcOf(t.svc).n],['Duration',t.dur?fmtT(t.dur):'—'],['Album',t.album||'—']]:[['Format',(t.ext||'').toUpperCase()+(t.br?' · '+t.br+' kbps':'')],['Duration',t.dur?fmtT(t.dur):'—'],['Album',t.album||'—'],['Year',t.year||'—'],['Genre',t.genre||'—'],['Sample rate',t.sr?(t.sr/1000).toFixed(1)+' kHz':'—'],['Size',fmtSize(t.size)],['Added',fmtDate(t.ctime)],['Plays',t.pc||0]];
  $('sDl').innerHTML=kv.filter(x=>x[1]!=='—').map(([k,v])=>`<div class="kv2"><span>${k}</span><b title="${esc(v)}">${esc(v)}</b></div>`).join('');
  // next in queue
  let ups=[];
  if(P.shuffle&&Q.length>1){const n=nextIndex();if(n>=0)ups=[[Q[n],n]]}
  else{const lim=qAll?40:4;for(let i=qi+1;i<Q.length&&ups.length<lim;i++)ups.push([Q[i],i]);if(P.repeat==='all'&&ups.length<lim)for(let i=0;i<qi&&ups.length<lim;i++)ups.push([Q[i],i])}
  $('sQl').innerHTML=ups.length?ups.map(([x,i])=>qItem(x,i,'',i>qi&&!P.shuffle)).join(''):'<div class="sp-empty">Nothing queued after this track.</div>';
  $('sQAll').hidden=P.shuffle||Q.length-qi-1<=4;$('sQAll').textContent=qAll?'Show less':'Show all';
  dlRefresh();
  // more from the artist
  $('sReveal').innerHTML=ico(t.rem?'ext':'folder')+(t.rem?'Open on '+svcOf(t.svc).n:'Show in folder');
  const art=t.artist,pool=t.rem?AC.rows:L.my.map.has(t.id)||!L.dl.map.has(t.id)?L.my.rows:L.dl.rows;
  let more=[];if(art){for(const x of pool){if(x.artist===art&&x.id!==t.id){more.push(x);if(more.length>=5)break}}}
  $('sMore').hidden=!more.length;$('sMoreT').textContent='More from '+(art||'this artist');
  $('sMl').innerHTML=more.map(x=>qItem(x,-1,'data-more="1"')).join('');
  $('sMl')._list=more;
}
$('sQAll').onclick=()=>{qAll=!qAll;renderSide()};
$('sQl').onclick=e=>{const b=e.target.closest('.qi');if(!b)return;const i=+b.dataset.qi;
  if(e.target.closest('.rm')){queueDrop(i);return}
  if(e.target.closest('.grip'))return;
  if(i>=0&&Q[i]){hist.push(qi);qi=i;loadTrack(Q[qi],true)}};
$('sQl').addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.classList.contains('qi')){e.preventDefault();e.target.click()}});
$('sMl').onclick=e=>{const b=e.target.closest('.qi');if(!b)return;const t=(L.my.map.get(b.dataset.id)||L.dl.map.get(b.dataset.id)||AC.map.get(b.dataset.id));if(t)playRow(t,$('sMl')._list)};
$('sReveal').onclick=()=>{if(cur)call(cur.rem?'svc_open':'reveal',cur.id)};

/* ───────── mini player ───────── */
function miniState(){
  const c=themeColors();
  return{has:!!cur,title:cur?cur.title:'',artist:cur?cur.artist:'',playing:!au.paused,pos:au.currentTime||0,dur:dur(),fav:!!(cur&&cur.fav),
    vol:muted?0:P.volume,    cover:cur&&MEDIA&&imgUrl(cur,'t')?imgUrl(cur,'t'):'',c1:c[0],c2:c[1],c3:c[2],motion:P.motion,theme:P.theme,t:Date.now()};
}
let lastMini=0,miniT=0;
function pushMini(force){
  const f=api();if(!f||!f.mini_push)return;
  const now=performance.now();
  if(!force&&now-lastMini<120){if(!miniT)miniT=setTimeout(()=>{miniT=0;pushMini(true)},140);return}
  lastMini=now;try{f.mini_push(miniState())}catch(e){}
}
function startMiniTick(){stopMiniTick();miniTick=setInterval(()=>{if(miniVis&&!au.paused)pushMini(true)},1000)}
function stopMiniTick(){clearInterval(miniTick);miniTick=0}

/* ───────── keyboard ───────── */
document.addEventListener('click',e=>{const b=e.target.closest('button,.b-info');if(b&&e.detail>0&&b.id!=='npClose')b.blur()});
document.addEventListener('keydown',e=>{
  const typing=/INPUT|TEXTAREA/.test(e.target.tagName);
  if(e.ctrlKey&&e.key==='Enter'){go();return}
  if(e.ctrlKey&&(e.key==='f'||e.key==='F')){const v=V[tab];if(v){e.preventDefault();v.eQ.focus();v.eQ.select()}else if(tab==='ac'&&!$('acLib').hidden){e.preventDefault();$('acQ').focus();$('acQ').select()}else if(tab==='pl'&&!$('plLib').hidden){e.preventDefault();$('plQ').focus();$('plQ').select()}return}
  if(e.key==='Escape'){if(menuEl.classList.contains('open'))closeMenu();else if(npOpen())closeNP();else if(popOpen())openPop(false);else if(typing)e.target.blur();return}
  if(typing||e.ctrlKey||e.altKey||e.metaKey)return;
  if(e.code==='Space'&&!/BUTTON/.test(e.target.tagName)&&e.target.getAttribute('role')!=='slider'){e.preventDefault();togglePlay()}
  else if(e.key==='m'||e.key==='M'){muted=!muted;applyVol();volIcon()}
  else if((e.key==='ArrowRight'||e.key==='ArrowLeft')&&e.target.getAttribute('role')!=='slider'&&cur){au.currentTime=clamp(au.currentTime+(e.key==='ArrowRight'?5:-5),0,dur()||1e9)}
});

/* ───────── boot ───────── */
async function boot(){
  const b=await call('boot');
  if(b){Object.assign(P,b);MEDIA=b.media||'';dbgCount(b.dbg||0);dbgFlush();
    $('vEng').textContent=b.engine;$('vApp').textContent=$('vApp2').textContent=b.version;
    $('dFF').className=b.ffmpeg?'ok':'';$('dDeno').className=b.deno?'ok':'';
    $('tglMini').hidden=!b.mini_ok;$('miniReset').hidden=!b.mini_ok;$('tAc').hidden=!b.accounts;document.querySelector('#popNav [data-p=ext]').hidden=!b.accounts;
    const miss=[!b.ffmpeg&&'FFmpeg',!b.deno&&'Deno'].filter(Boolean);
    if(miss.length)toast('Missing: '+miss.join(', ')+'. Restart Resona to install it.','err')}
  V.dl.vl.setMode(P.view);V.my.vl.setMode(P.my_view);acVl.setMode(P.ac_view);
  applyPrefs();$('bar').classList.toggle('off',true);
  refreshLib('dl',true);vidCount();if(P.music_dirs.length)refreshLib('my',true);
  bootExt();
}
window.addEventListener('pywebviewready',boot);

