
/* ═════════════ 0.8R: settings window, external players, downloads of single tracks,
   queue drag and drop, sleep timer, updates ═════════════ */

/* ───────── settings window ───────── */
const pop=$('pop'),popNav=$('popNav'),popMain=$('popMain');
pop.querySelector('.pop-box').tabIndex=-1;
const popOpen=()=>pop.classList.contains('open');
const curPane=()=>(popNav.querySelector('button.on')||{dataset:{p:'look'}}).dataset.p;
function setPane(p){
  popNav.querySelectorAll('button[data-p]').forEach(b=>b.classList.toggle('on',b.dataset.p===p));
  popMain.querySelectorAll('.pane').forEach(x=>{x.hidden=x.dataset.p!==p});
  popMain.scrollTop=0;
  if(p==='ext')extRender();
  if(p==='upd'){refreshCache();call('upd_status').then(s=>s&&updState(s))}
  if(p==='debug')dbgState();
}
function openPop(o,pane){
  o=!!o;
  if(o){closeMenu();setPane(pane||curPane())}
  pop.classList.toggle('open',o);pop.setAttribute('aria-hidden',o?'false':'true');$('gear').classList.toggle('on',o);
  if(o)setTimeout(()=>pop.querySelector('.pop-box').focus({preventScroll:true}),30);
}
popNav.onclick=e=>{const b=e.target.closest('button[data-p]');if(b&&!b.hidden)setPane(b.dataset.p)};
pop.addEventListener('pointerdown',e=>{if(e.target===pop)openPop(false)});
$('popX').onclick=()=>openPop(false);
$('gear').onclick=()=>openPop(!popOpen());
$('fmtChip').onclick=$('qFmt').onclick=$('qDir').onclick=$('vRes').onclick=$('vFmt').onclick=$('vDir').onclick=()=>openPop(true,'dl');
$('vSnd').onclick=()=>setPref('vid_audio',!P.vid_audio);
$('qMode').onclick=e=>{const b=e.target.closest('button');if(b)setPref('mode',b.dataset.v)};
$('sVres').onclick=e=>{const b=e.target.closest('button');if(b)setPref('vid_res',b.dataset.v)};
$('sVfmt').onclick=e=>{const b=e.target.closest('button');if(b)setPref('vid_fmt',b.dataset.v)};
$('pVidPick').onclick=async()=>{const f=await call('pick_vid_folder');if(f){P.vid_folder=f;applyPrefs();VID.stale=true;if(tab==='vid')vidLoad(true)}};
$('pVidOpen').onclick=$('vidOpenDir').onclick=()=>call('vid_folder_open');
$('updChip').onclick=()=>openPop(true,'upd');

$('themes').innerHTML=THEMES.map(t=>`<button class="th" data-t="${t[0]}" style="--sw:linear-gradient(90deg,${t[2][0]},${t[2][1]},${t[2][2]})"><i></i>${t[1]}</button>`).join('');
$('themes').onclick=e=>{const b=e.target.closest('.th');if(b)setPref('theme',b.dataset.t)};
document.querySelectorAll('.tgl').forEach(t=>t.onclick=()=>setPref(t.dataset.k,!P[t.dataset.k]));
$('sFmt').onclick=e=>{const b=e.target.closest('button');if(b)setPref('fmt',b.dataset.v)};
$('sQ').onclick=e=>{const b=e.target.closest('button');if(b)setPref('q',b.dataset.v)};
$('sNorm').onclick=e=>{const b=e.target.closest('button');if(b)setPref('norm_level',b.dataset.v)};
$('pPick').onclick=async()=>{const f=await call('pick_folder');if(f){P.folder=f;applyPrefs();L.dl.stale=true;if(tab==='dl')refreshLib('dl',true)}};
$('pOpen').onclick=$('dlOpen').onclick=()=>call('open_folder');
$('miniReset').onclick=async()=>{await call('mini_reset');toast('Mini player back to its default place and size.','ok')};
$('pClear').onclick=async()=>{const r=await call('clear_cache');if(r){$('vCache').textContent=r.mb+' MB';toast('Cache cleared.','ok');for(const k of ['dl','my'])V[k].vl.resetImages()}};
async function refreshCache(){const r=await call('cache_info');if(r)$('vCache').textContent=r.mb+' MB'}

// sliders with whole-number steps (crossfade seconds, simultaneous downloads)
function rangeSlider(el,label,key,min,max,fmt){
  const toV=p=>Math.round(min+p*(max-min)),toP=v=>(v-min)/(max-min);
  const show=v=>{label.textContent=fmt(v)};
  const sl=bindSlider(el,{
    input:p=>show(toV(p)),
    change:p=>{const v=toV(p);show(v);sl.set(toP(v));el.setAttribute('aria-valuenow',v);setPref(key,v)},
    key:d=>{const v=clamp((+P[key]||min)+d,min,max);show(v);sl.set(toP(v));setPref(key,v)}
  });
  el.setAttribute('aria-valuemin',min);el.setAttribute('aria-valuemax',max);
  return{sync(){if(sl.dragging)return;const v=clamp(+P[key]||min,min,max);show(v);sl.set(toP(v));el.setAttribute('aria-valuenow',v)}};
}
const rXf=rangeSlider($('skXf'),$('vXf'),'xfade',0,12,v=>v?v+' s':'Off');
const rPar=rangeSlider($('skPar'),$('vPar'),'parallel',1,20,v=>String(v));
function syncSettings(){
  rXf.sync();rPar.sync();mark('sNorm',P.norm_level);
  $('rowNorm').classList.toggle('dis',!P.norm);
  $('tglCloseTray').classList.toggle('dis',!P.tray);
  if(document.activeElement!==$('updUrl'))$('updUrl').value=P.update_url||'';
}
function prefFx(k){               // what a changed setting does at once
  if(k==='norm'||k==='norm_level'){if(cur&&wantAna())getAna(cur.id).then(renorm);renorm()}
  if(k==='gapless'||k==='trim'){if(cur&&wantAna())getAna(cur.id)}
  if(k==='gapless'||k==='xfade'||k==='trim'||k==='repeat'||k==='shuffle')tickPre();
  if(k==='repeat')applyLoop();
  if(k==='tray')setTimeout(trayCheck,1500);
}
async function trayCheck(){
  const ok=await call('tray_ok');if(ok===undefined)return;
  $('tglTray').querySelector('small').textContent=P.tray&&!ok?'The tray icon could not be started on this PC.':'Icon next to the clock with Show, Play / Pause, Previous, Next and Quit';
  $('tglCloseTray').classList.toggle('dis',!P.tray||!ok);
}

/* ───────── updates ───────── */
let UPD={},updPct=0;
function updState(s){
  UPD=s||{};const n=UPD.app_new||null;
  const chip=$('updChip');chip.hidden=!n;if(n)chip.textContent=UPD.ready?'Restart to update':'Update '+n.version;
  $('nbUpd').hidden=!n&&!UPD.engine_new;
  $('vEng').textContent=UPD.engine_new?`${UPD.engine}  ·  ${UPD.engine_new} after restart`:(UPD.engine||P.engine||'—');
  $('vApp').textContent=$('vApp2').textContent=UPD.app||P.version||'—';
  $('pUpd').disabled=UPD.busy==='engine';$('aUpd').disabled=!!UPD.busy;
  const box=$('updBox');let h='';
  if(UPD.busy==='check')h='<span>Looking for a new version…</span>';
  else if(UPD.busy==='download')h=`<span>Downloading Resona ${esc(n?n.version:'')}…</span><div class="pg"><i id="updPg" style="transform:scaleX(${updPct/100})"></i></div>`;
  else if(n)h=`<span><b>Resona ${esc(n.version)}</b> is ${UPD.ready?'ready to install':'available'}. You have ${esc(UPD.app)}.</span>${n.notes?`<span class="ac-note">${esc(String(n.notes).slice(0,300))}</span>`:''}<button class="btn pri" data-act="install">${ico('refresh')}${UPD.ready?'Restart and update':'Download and update'}</button>`;
  box.hidden=!h;box.innerHTML=h;
}
function updProgress(p){updPct=p;const i=$('updPg');if(i)i.style.transform=`scaleX(${p/100})`}
$('updBox').onclick=e=>{if(e.target.closest('[data-act=install]'))call('upd_install')};
$('pUpd').onclick=()=>call('update_engine',false);
$('aUpd').onclick=()=>{if(!P.update_url){toast('Add the update address first.','err');$('updUrl').focus();return}call('upd_check',false)};
$('updUrl').addEventListener('change',async()=>{
  const v=$('updUrl').value.trim();if(v===(P.update_url||''))return;
  const r=await call('set_pref','update_url',v);
  if(r===undefined){$('updUrl').value=P.update_url||'';return}
  P.update_url=r;$('updUrl').value=r;toast(r?'Update address saved.':'Update address removed.','ok');if(r)call('upd_check',false);
});
$('updUrl').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();$('updUrl').blur()}});

/* ───────── external players (SoundCloud / YouTube Music) inside the settings window ───────── */
var EXT={sel:'soundcloud'};
function extRender(){
  const cards=$('setCards'),el=$('setSvc');if(!cards)return;
  cards.innerHTML=cardsHTML(EXT.sel);
  const id=EXT.sel,s=AC.st[id]||{};
  if(s.connected){
    el.dataset.svc=id;
    el.innerHTML=`<div class="ac-conn"><span class="ac-hd">${svcIc(id)}<span class="lb">${esc(svcOf(id).n)}</span></span><h3 class="d">Connected</h3>
      <p>${s.public?'Showing the public profile of':'Signed in as'} <b>${esc(s.user||'you')}</b>. ${s.public?'Only public likes and playlists are visible.':'Your liked music and playlists are in the Accounts tab.'}</p>
      <div class="ac-row"><button class="btn sub" data-act="open">${ico('list')}Open library</button><button class="btn sub" data-act="out">${ico('unlink')}Disconnect</button></div></div>`;
  }else renderSetup(el,id);
}
$('setCards').onclick=e=>{const b=e.target.closest('.ac-card');if(!b)return;EXT.sel=b.dataset.s;AC.adv=false;extRender()};
$('setSvc').onclick=e=>{
  const b=e.target.closest('[data-act]'),id=$('setSvc').dataset.svc;
  if(b&&b.dataset.act==='open'){openPop(false);P.ac_service=id;setPref('ac_service',id);show('ac');if(AC.inited)acSelect(id);return}
  if(b&&b.dataset.act==='out'){const r=b.getBoundingClientRect();acLogout(id,r.left,r.bottom+8);return}
  setupClick(e,$('setSvc'));
};
function acLogout(id,x,y){
  openMenu([{head:`Disconnect ${svcOf(id).n}?`},{label:'Disconnect',icon:'x',danger:true,act:async()=>{
    const r=await call('svc_logout',id);if(!r||!r.ok)return;
    AC.st[id]=r.status;delete AC.colls[id];for(const k of [...AC.pages.keys()])if(k.startsWith(id+'|'))AC.pages.delete(k);
    acCount();acCards();if(AC.sel===id&&tab==='ac')acMain();extRender();toast(svcOf(id).n+' disconnected.','ok')}},{label:'Keep it',icon:'check',act:()=>{}}],x,y);
}

/* ───────── downloading one track from a service ───────── */
const DLST={};            // track id → 'busy' | 'done' (this session)
let dlSig='',dlKeys=new Set();
const nk=s=>String(s||'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
function dlHave(t){
  const sig=L.dl.v+':'+L.dl.rows.length;
  if(sig!==dlSig){dlSig=sig;dlKeys=new Set(L.dl.rows.map(r=>nk(r.title)+'|'+nk(r.artist)))}
  return !!t.artist&&dlKeys.has(nk(t.title)+'|'+nk(t.artist));
}
function dlState(t){return DLST[t.id]||(dlHave(t)?'done':'')}
async function dlTrack(t){
  if(!t||!t.rem)return;
  const st=dlState(t);
  if(st==='busy')return;
  if(st==='done'){toast('Already downloaded: you find it in Downloaded.');return}
  const c=await dlChoose([t]);if(!c)return;
  DLST[t.id]='busy';if(c.mode==='video')DLV[t.id]=1;dlRefresh(true);
  const r=await call('svc_download',t.id,c.mode,c.vopts);
  if(!r||!r.ok){delete DLST[t.id];delete DLV[t.id];dlRefresh(true);if(r)toast(r.error,'err');return}
  toast(r.busy?'Added to the downloads.':(c.mode==='video'?'Downloading the video “':'Downloading “')+t.title+'”…');
}
async function dlMany(list){
  const todo=list.filter(t=>t.rem&&!dlState(t));
  if(!todo.length){toast('Everything in this list is downloaded already.');return}
  const c=await dlChoose(todo);if(!c)return;
  const vid=c.mode==='video',work=vid?todo.filter(t=>t.svc!=='soundcloud'):todo;
  if(!work.length){toast('SoundCloud tracks have no video. Download them as songs.','err');return}
  for(const t of work){DLST[t.id]='busy';if(vid)DLV[t.id]=1}
  dlRefresh(true);show('get');
  let n=0,shown=false;
  for(const t of work){
    const r=await call('svc_download',t.id,c.mode,c.vopts);
    if(!r||!r.ok){delete DLST[t.id];delete DLV[t.id];if(r&&!shown){shown=true;toast(r.error,'err')}}
    else n++;
  }
  dlRefresh(true);
  if(n)toast(`${plural(n,'track','tracks')} added to the downloads.`,'ok');
}
const DLV={};            // ids downloaded as a video in this session: they are not in Downloaded, so the song can still be got
function trackDone(rid,saved){if(saved&&!DLV[rid])DLST[rid]='done';else delete DLST[rid];delete DLV[rid];dlRefresh(true)}
function dlRefresh(lists){        // the Download buttons (side panel, full-screen player) and the rows of the lists
  const t=cur,rem=!!(t&&t.rem),st=rem?dlState(t):'';
  const b=$('sDlBtn'),n=$('nDl');
  b.hidden=!rem;n.hidden=!rem;
  const lab=st==='done'?'Downloaded':st==='busy'?'Downloading…':'Download',icn=st==='done'?'check':st==='busy'?'refresh':'download';
  b.classList.toggle('done',st==='done');b.classList.toggle('busy',st==='busy');
  b.querySelector('span').textContent=lab;b.querySelector('use').setAttribute('href','#i-'+icn);
  n.classList.toggle('on',st==='done');n.classList.toggle('busy',st==='busy');n.classList.add('dl');
  n.querySelector('use').setAttribute('href','#i-'+icn);n.title=st?lab:'Download this track';n.setAttribute('aria-label',n.title);
  if(lists)acVl.refreshVisible()
}
$('sDlBtn').onclick=$('nDl').onclick=()=>{if(cur)dlTrack(cur)};

/* ───────── song or video? (a track of an account) ───────── */
const RES_L=[['best','Best'],['2160','4K'],['1440','1440p'],['1080','1080p'],['720','720p'],['480','480p'],['360','360p']];
function dlChoose(list){
  return new Promise(res=>{
    const allSc=list.every(t=>t.svc==='soundcloud'),someSc=list.some(t=>t.svc==='soundcloud');
    const o={mode:allSc?'music':(P.mode==='video'?'video':'music'),fmt:P.fmt,q:P.q,res:P.vid_res,vf:P.vid_fmt,audio:P.vid_audio};
    const d=document.createElement('div');d.className='dlg ask-d dl-ask';
    const sg=(k,items)=>`<div class="seg" data-k="${k}">${items.map(i=>`<button data-v="${i[0]}">${i[1]}</button>`).join('')}</div>`;
    d.innerHTML=`<section class="pop-box glass ask" role="dialog" aria-modal="true" aria-label="Download"><h3 class="d">${list.length>1?'Download '+plural(list.length,'track','tracks'):'Download'}</h3>
      <div class="dl-opts">
        ${sg('mode',[['music','Song'],['video','Video']])}
        <div class="dl-m" data-m="music"><div class="lb">Format</div>${sg('fmt',[['mp3','MP3'],['m4a','M4A'],['flac','FLAC']])}<div class="lb" data-q>Bitrate (kbps)</div>${sg('q',[['320','320'],['256','256'],['192','192'],['128','128']])}</div>
        <div class="dl-m" data-m="video"><div class="lb">Highest resolution</div>${sg('res',RES_L)}<div class="lb">File type</div>${sg('vf',[['mp4','MP4'],['mkv','MKV'],['webm','WEBM']])}<div class="lb">Sound</div>${sg('audio',[['1','With sound'],['0','Video only']])}
          <p class="note">${someSc&&!allSc?'SoundCloud tracks are skipped in video mode. ':''}Saved in the Video tab.</p></div>
      </div>
      <div class="ask-b"><button class="btn sub" data-a="no">Cancel</button><button class="btn" data-a="ok">Download</button></div></section>`;
    const paint=()=>{
      d.querySelectorAll('.seg').forEach(s=>{const k=s.dataset.k,v=k==='audio'?(o.audio?'1':'0'):String(o[k]);s.querySelectorAll('button').forEach(b=>b.classList.toggle('on',b.dataset.v===v))});
      d.querySelectorAll('.dl-m').forEach(m=>m.hidden=m.dataset.m!==o.mode);
      const q=d.querySelector('[data-k=q]');q.classList.toggle('dis',o.fmt==='flac');d.querySelector('[data-q]').hidden=o.fmt==='flac';q.hidden=o.fmt==='flac';
      if(allSc)d.querySelector('[data-k=mode] [data-v=video]').disabled=true;
    };
    let done=false;
    const fin=v=>{if(done)return;done=true;d.classList.remove('open');setTimeout(()=>d.remove(),320);res(v)};
    d.addEventListener('pointerdown',e=>{if(e.target===d)fin(null)});
    d.addEventListener('click',async e=>{
      const sb=e.target.closest('.seg button');
      if(sb&&!sb.disabled){const k=sb.parentNode.dataset.k,v=sb.dataset.v;o[k]=k==='audio'?v==='1':v;paint();return}
      const b=e.target.closest('[data-a]');if(!b)return;
      if(b.dataset.a!=='ok'){fin(null);return}
      if(o.mode==='video'){
        for(const [k,v] of [['mode','video'],['vid_res',o.res],['vid_fmt',o.vf],['vid_audio',o.audio]])if(P[k]!==v)await setPref(k,v);
        fin({mode:'video',vopts:{res:o.res,fmt:o.vf,audio:o.audio}});
      }else{
        for(const [k,v] of [['mode','music'],['fmt',o.fmt],['q',o.q]])if(P[k]!==v)await setPref(k,v);
        fin({mode:'music',vopts:null});
      }
    });
    d.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();fin(null)}});
    paint();document.body.appendChild(d);
    requestAnimationFrame(()=>{d.classList.add('open');d.querySelector('[data-a=ok]').focus()});
  });
}

/* ───────── the Video tab ───────── */
const VID={items:[],q:'',stale:true,at:0,tok:0,folder:'',thumbs:new Map(),obs:null};
const VSORTS=[['added','Date added'],['name','Name'],['size','Size']];
function vidShown(){
  const q=VID.q.trim().toLowerCase();let l=VID.items.filter(v=>!q||v.name.toLowerCase().includes(q));
  const k=P.vid_sort,dir=P.vid_desc?-1:1;
  l=l.slice().sort((a,b)=>dir*(k==='name'?a.name.localeCompare(b.name,undefined,{numeric:true,sensitivity:'base'}):k==='size'?a.size-b.size:a.mtime-b.mtime));
  return l;
}
function vidCount(){$('cVid').textContent=VID.items.length;if(!VID.at&&tab!=='vid'&&VID.stale)call('vid_list').then(r=>{if(r&&r.ok){VID.items=r.items;VID.at=Date.now();VID.stale=false;$('cVid').textContent=r.items.length}})}
async function vidLoad(force){
  const t=++VID.tok;const r=await call('vid_list');if(t!==VID.tok||!r)return;
  if(r.ok){VID.items=r.items;VID.folder=r.folder||'';VID.at=Date.now();VID.stale=false}
  vidRender();
}
function vidEnter(){if(VID.stale||Date.now()-VID.at>15000)vidLoad();else vidRender()}
function vidRender(){
  const all=VID.items,l=vidShown();
  $('cVid').textContent=all.length;
  $('vidSub').textContent=plural(all.length,'video','videos')+(VID.folder?' · '+shortPath(VID.folder):'');
  $('vidCnt').textContent=VID.q&&all.length?l.length+' / '+all.length:'';
  $('vidSort').querySelector('span').textContent=(VSORTS.find(s=>s[0]===P.vid_sort)||VSORTS[0])[1];
  $('vidDir').querySelector('use').setAttribute('href',P.vid_desc?'#i-desc':'#i-asc');
  $('vidBar').hidden=!all.length;
  const e=$('vidEmpty');e.hidden=!!l.length;
  e.innerHTML=all.length?'No video matches your search.':`${ART_SVG}No videos yet<br>Switch the Download page to <b>Video</b> and paste a link`;
  const g=$('vidGrid');g.innerHTML='';
  if(VID.obs)VID.obs.disconnect();
  VID.obs=('IntersectionObserver' in window)?new IntersectionObserver(es=>{for(const x of es)if(x.isIntersecting){VID.obs.unobserve(x.target);vidThumb(x.target)}},{rootMargin:'300px'}):null;
  for(const v of l){
    const c=document.createElement('div');c.className='vcard';c.tabIndex=0;c.dataset.id=v.id;c.setAttribute('role','button');
    c.innerHTML=`<div class="vth" style="${ph(v.name)}"><img alt=""><span class="vp">${ico('play',1)}</span><span class="vres" hidden></span><span class="vdur" hidden></span>
      <span class="vacts"><button class="sq" data-a="show" aria-label="Show in folder" title="Show in folder">${ico('folder')}</button><button class="sq" data-a="del" aria-label="Delete" title="Delete">${ico('trash')}</button></span></div>
      <b></b><small>${esc(String(v.ext).toUpperCase())} · ${fmtSize(v.size)} · ${fmtDate(v.mtime)}</small>`;
    c.querySelector('b').textContent=v.name;c.querySelector('b').title=v.name;
    g.appendChild(c);
    if(VID.obs)VID.obs.observe(c);else vidThumb(c);
  }
}
async function vidThumb(c){
  const id=c.dataset.id;let r=VID.thumbs.get(id);
  if(!r){r=await call('vid_thumb',id);if(r&&r.ok)VID.thumbs.set(id,r)}
  if(!r||!r.ok||!c.isConnected)return;
  if(r.img){const im=c.querySelector('img');im.onerror=()=>{im.removeAttribute('src');im.classList.remove('on')};im.src=r.img;im.classList.add('on')}
  const dr=c.querySelector('.vdur'),rs=c.querySelector('.vres');
  if(r.dur){dr.textContent=fmtT(r.dur);dr.hidden=false}
  if(r.res){rs.textContent=r.res;rs.hidden=false}
}
$('vidGrid').addEventListener('click',async e=>{
  const c=e.target.closest('.vcard');if(!c)return;const id=c.dataset.id,v=VID.items.find(x=>x.id===id);
  const a=e.target.closest('[data-a]');
  if(a){e.stopPropagation();
    if(a.dataset.a==='show'){call('vid_reveal',id);return}
    const r=a.getBoundingClientRect();
    openMenu([{head:'Delete “'+((v&&v.name)||'video')+'”?'},{label:'Delete the file',icon:'trash',danger:true,act:async()=>{const k=await call('vid_delete',id);if(k&&k.ok){VID.thumbs.delete(id);await vidLoad();toast('Video deleted.','ok')}else if(k)toast(k.error||'Could not delete it.','err')}},{label:'Keep it',icon:'check',act:()=>{}}],r.left-120,r.bottom+8);return}
  const r=await call('vid_open',id);if(r&&!r.ok)toast(r.error||'Could not open the video.','err');
});
$('vidGrid').addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.classList.contains('vcard')){e.preventDefault();e.target.click()}});
$('vidQ').addEventListener('input',()=>{VID.q=$('vidQ').value;vidRender()});
$('vidSort').onclick=()=>{const r=$('vidSort').getBoundingClientRect();
  openMenu([{head:'Sort by'}].concat(VSORTS.map(s=>({label:s[1],on:P.vid_sort===s[0],act:()=>{const same=P.vid_sort===s[0];setPref('vid_sort',s[0]);if(!same)setPref('vid_desc',s[0]!=='name');vidRender()}}))),r.left,r.bottom+8)};
$('vidDir').onclick=()=>{setPref('vid_desc',!P.vid_desc);vidRender()};
$('vidRef').onclick=()=>{VID.thumbs.clear();vidLoad(true)};
$('vidGet').onclick=()=>{if(P.mode!=='video')setPref('mode','video');show('get')};
window.addEventListener('focus',()=>setTimeout(()=>{if(document.hasFocus()&&tab==='vid'&&Date.now()-VID.at>15000)vidLoad()},1500));

/* ───────── queue: drag to reorder ───────── */
(function(){
  const box=$('sQl');let st=null;
  const clear=()=>box.querySelectorAll('.over-top,.over-bot,.dragging').forEach(x=>x.classList.remove('over-top','over-bot','dragging'));
  box.addEventListener('pointerdown',e=>{
    const g=e.target.closest('.grip');if(!g||e.button!==0)return;
    const it=g.closest('.qi');if(!it)return;e.preventDefault();
    st={from:+it.dataset.qi,to:+it.dataset.qi,id:e.pointerId};it.classList.add('dragging');
    try{box.setPointerCapture(e.pointerId)}catch(_){}
  });
  box.addEventListener('pointermove',e=>{
    if(!st)return;const items=[...box.querySelectorAll('.qi.drag-on')];if(!items.length)return;
    box.querySelectorAll('.over-top,.over-bot').forEach(x=>x.classList.remove('over-top','over-bot'));
    let tgt=null;for(const it of items){const r=it.getBoundingClientRect();if(e.clientY<r.top+r.height/2){tgt=it;break}}
    if(tgt){tgt.classList.add('over-top');st.to=+tgt.dataset.qi}
    else{const last=items[items.length-1];last.classList.add('over-bot');st.to=+last.dataset.qi+1}
  });
  const end=ok=>{if(!st)return;const s=st;st=null;try{box.releasePointerCapture(s.id)}catch(_){}clear();if(ok)queueMove(s.from,s.to)};
  box.addEventListener('pointerup',()=>end(true));
  box.addEventListener('pointercancel',()=>end(false));
})();

/* ───────── sleep timer ───────── */
var SLEEP={mode:'',end:0,len:0,iv:0};
function sleepUi(){
  const on=!!SLEEP.mode;
  for(const id of ['bSleep','nSleep'])$(id).classList.toggle('on',on);
  const b=$('bSleepT');b.hidden=!on;
  if(on)b.textContent=SLEEP.mode==='track'?'End':Math.max(1,Math.ceil((SLEEP.end-Date.now())/60000))+'m';
  const tip=!on?'Sleep timer':SLEEP.mode==='track'?'Stops at the end of this track':'Stops in '+Math.max(1,Math.ceil((SLEEP.end-Date.now())/60000))+' min';
  for(const id of ['bSleep','nSleep']){$(id).title=tip;$(id).setAttribute('aria-label',tip)}
}
function sleepClear(quiet){
  clearInterval(SLEEP.iv);SLEEP.iv=0;SLEEP.mode='';MG=1;applyVol();applyLoop();sleepUi();
  if(!quiet)toast('Sleep timer is off.');
}
function sleepSet(mode,min){
  sleepClear(true);SLEEP.mode=mode;SLEEP.len=min||0;
  if(mode==='time')SLEEP.end=Date.now()+min*60000;
  SLEEP.iv=setInterval(sleepTick,500);applyLoop();sleepUi();
  toast(mode==='time'?`Playback stops in ${min<60?min+' minutes':min===60?'1 hour':(min/60)+' hours'}, fading out at the end.`:'Playback stops when this track ends.','ok');
}
function sleepStop(){
  clearInterval(SLEEP.iv);SLEEP.iv=0;SLEEP.mode='';
  pauseNow();MG=1;applyVol();applyLoop();sleepUi();toast('Sleep timer: playback stopped. Good night.','ok');
}
function sleepTick(){
  if(SLEEP.mode!=='time')return;
  const left=SLEEP.end-Date.now();
  if(left<=0){sleepStop();return}
  if(left<=15000){MG=Math.max(0,left/15000);applyVol()}      // the last 15 seconds fade out
  sleepUi();
}
function sleepAtEnd(){            // called when a track ended by itself
  if(SLEEP.mode!=='track')return false;
  clearInterval(SLEEP.iv);SLEEP.iv=0;SLEEP.mode='';applyLoop();pauseNow();
  const n=nextIndex(true);
  if(n>=0){hist.push(qi);qi=n;loadTrack(Q[qi],false,false,0)}else au.currentTime=0;
  sleepUi();toast('Sleep timer: playback stopped. Good night.','ok');return true;
}
function sleepMenu(btn,up){
  const r=btn.getBoundingClientRect(),items=[{head:'Sleep timer'}];
  for(const m of [15,30,45,60,90,120])items.push({label:m<60?m+' minutes':m===60?'1 hour':m%60?Math.floor(m/60)+' h 30 min':(m/60)+' hours',icon:'moon',on:SLEEP.mode==='time'&&SLEEP.len===m,act:()=>sleepSet('time',m)});
  items.push({label:'End of this track',icon:'music',on:SLEEP.mode==='track',act:()=>sleepSet('track')});
  if(SLEEP.mode)items.push({sep:true},{label:'Turn off',icon:'x',act:()=>sleepClear()});
  openMenu(items,r.right,up?r.top-8:r.bottom+8,true);
}
$('bSleep').onclick=e=>sleepMenu(e.currentTarget,true);
$('nSleep').onclick=e=>sleepMenu(e.currentTarget,true);

/* ───────── Debug pane ───────── */
let dbgBusy=false,dbgText='';
async function dbgState(){
  const s=await call('dbg_state');if(!s)return;
  dbgCount(s.errors);$('dbgDir').textContent=shortPath(s.dir);$('dbgDir').title=s.dir;
}
async function dbgCopy(t){
  try{await navigator.clipboard.writeText(t);return true}catch(_){}
  try{const a=$('dbgTxt');a.focus();a.select();const ok=document.execCommand('copy');a.setSelectionRange(0,0);a.blur();return ok}catch(_){return false}
}
async function dbgCollect(){
  if(dbgBusy)return;dbgBusy=true;
  const b=$('dbgGo'),t=b.querySelector('span');b.disabled=true;t.textContent='Collecting…';
  try{
    const r=await call('dbg_report',dbgInfo());
    if(!r||!r.ok){toast('Could not build the report'+(r&&r.error?': '+r.error:'.'),'err');return}
    dbgText=r.text;$('dbgTxt').value=r.text;$('dbgTxt').scrollTop=0;
    const copied=r.copied||await dbgCopy(r.text);
    $('dbgCopy').disabled=$('dbgShow').disabled=false;
    $('dbgNote').textContent=(copied?'Copied to the clipboard and saved as ':'Saved as ')+r.name+' ('+fmtSize(r.bytes)+'). '+(copied?'Paste it in the chat, or send the file.':'Use “Show file” and send that file.')+' Read it below if you like: passwords, tokens, cookies, e-mail addresses and your Windows user name are removed.';
    dbgCount(r.errors);
    toast(copied?'Debug report copied. Paste it in the chat.':'Debug report saved. Use “Show file” to send it.','ok');
  }finally{dbgBusy=false;b.disabled=false;t.textContent='Collect report'}
}
$('dbgGo').onclick=dbgCollect;
$('dbgBtn').onclick=()=>{openPop(true,'debug');dbgCollect()};
$('dbgCopy').onclick=async()=>{toast(await dbgCopy(dbgText)?'Report copied.':'Could not copy. Select the text below and press Ctrl+C.',dbgText?'ok':'err')};
$('dbgShow').onclick=()=>call('dbg_open','file');
$('dbgFolder').onclick=()=>call('dbg_open','folder');
$('dbgClr').onclick=async()=>{await call('dbg_clear');DBG.errs.length=0;dbgCount(0);toast('Captured errors cleared.','ok')};
$('dbgTest').onclick=()=>{dbgPush('test','Test error made with the Debug button. If this line is in the report, collecting works.','Error: test\n    at dbgTest (Debug pane)');toast('Test error added. Press “Collect report”.','ok')};
document.addEventListener('keydown',e=>{if(e.ctrlKey&&e.shiftKey&&!e.altKey&&(e.key==='D'||e.key==='d')){e.preventDefault();openPop(true,'debug');dbgCollect()}});

/* ───────── start-up of the new parts ───────── */
function bootExt(){
  if(P.accounts)acRefreshStatus();
  call('upd_status').then(s=>{if(s)updState(s)});
  setTimeout(trayCheck,3000);
  syncSettings();
}

/* ───────── player bar: folds down when idle (setting "rest_bar") ───────── */
var barTm=0;
function barWake(){
  clearTimeout(barTm);const bar=$('bar');bar.classList.remove('rest');
  if(P.rest_bar&&!bar.classList.contains('off'))barTm=setTimeout(()=>{if(!bar.matches(':hover')&&!document.querySelector('.sk.drag'))bar.classList.add('rest');else barWake()},3500);
}
document.addEventListener('mousemove',e=>{if(!P.rest_bar)return;if($('bar').classList.contains('rest')){if(e.clientY>innerHeight-110)barWake()}else barWake()},{passive:true});
document.addEventListener('keydown',()=>{if(P.rest_bar)barWake()});
document.addEventListener('pointerdown',()=>{if(P.rest_bar)barWake()});

/* ───────── gradient hairlines: a whole number of screen pixels (a fractional width looks jagged on 4K / scaled screens) ───────── */
function snapLw(){const d=devicePixelRatio||1;document.body.style.setProperty('--lw',Math.max(2,Math.round(1.75*d))/d+'px')}
snapLw();window.addEventListener('resize',snapLw);


/* ───────── Windows media controls (SMTC): what is playing, for the flyout / lock screen / Wallpaper Engine / YASB ───────── */
let smtcTm=0;
function smtcPush(){
  const f=api();if(!f||!f.smtc_update||!P.smtc)return;
  clearTimeout(smtcTm);
  if(!cur){try{f.smtc_update(null)}catch(e){}return}
  smtcTm=setTimeout(()=>{try{f.smtc_update({id:cur.id,title:cur.title,artist:cur.artist||'',album:cur.album||'Resona',cover:imgUrl(cur,'c'),dur:isFinite(au.duration)?au.duration:(cur.dur||0),pos:au.currentTime||0,playing:!au.paused})}catch(e){}},60);
}
setInterval(()=>{if(!au.paused)smtcPush()},10000);            // keeps the position in sync
window.smtcCmd=(c,v)=>{
  if(c==='play')playNow();else if(c==='pause')pauseNow();else if(c==='next')next(false);else if(c==='prev')prev();
  else if(c==='stop'){pauseNow();seekTo(0)}else if(c==='seek'&&dur())seekTo(clamp(v/dur(),0,1))};

/* scrolling text: a title or artist that does not fit slides to its end and back */
const MQ=['sT','sA','bT','bA'];
function mqFit(el){
  const s=el.firstElementChild;el.classList.remove('mq');if(!s||!el.clientWidth)return;
  const d=s.scrollWidth-el.clientWidth;
  if(d>4){el.style.setProperty('--mqd',-d+'px');el.style.setProperty('--mqt',Math.max(5,d/24+4)+'s');el.classList.add('mq')}
}
for(const id of MQ){
  const el=$(id),wrap=()=>{
    const c=el.firstElementChild;if(c&&c.className==='mqi'&&el.childNodes.length===1)return;
    const s=document.createElement('span');s.className='mqi';s.textContent=el.textContent;el.replaceChildren(s);mqFit(el)};
  new MutationObserver(wrap).observe(el,{childList:true});
  new ResizeObserver(()=>mqFit(el)).observe(el);wrap();
}
