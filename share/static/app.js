document.addEventListener('submit',function(ev){var m=ev.target.getAttribute('data-confirm');
var b=ev.submitter;if(b&&b.getAttribute('data-confirm'))m=b.getAttribute('data-confirm');
if(m&&!window.confirm(m)){ev.preventDefault();return;}
/* double-click guard: a second submit of the same form is ignored */
var f=ev.target;if(f.dataset.busy){ev.preventDefault();return;}f.dataset.busy='1';
if(b){b.classList.add('busy');}setTimeout(function(){delete f.dataset.busy;if(b)b.classList.remove('busy');},8000);});
/* key and site names: capitals, spaces and _ are converted as you type */
document.querySelectorAll('input[data-name]').forEach(function(i){i.addEventListener('input',function(){
var p=i.selectionStart,v=i.value.toLowerCase().replace(/[\s_.]+/g,'-');if(v!==i.value){i.value=v;i.setSelectionRange(p,p);}});});
document.querySelectorAll('input[data-key]').forEach(function(i){i.addEventListener('input',function(){
var p=i.selectionStart,v=i.value.toLowerCase().replace(/[\s.]+/g,'-');if(v!==i.value){i.value=v;i.setSelectionRange(p,p);}});});
if(document.body.getAttribute('data-refresh')){var t0=Date.now(),k='vpnadmin-act';
try{var v=+sessionStorage.getItem(k);if(v&&!performance.getEntriesByType('navigation').some(function(n){return n.type!=='reload'}))t0=v;}catch(e){}
/* human actions only; scroll does not count, the browser scrolls by itself after a reload */
['pointerdown','keydown','touchstart','wheel'].forEach(function(n){addEventListener(n,function(){t0=Date.now()},{passive:true})});
setInterval(function(){try{sessionStorage.setItem(k,t0)}catch(e){}
/* after 25 minutes without human action auto-refresh stops, so an open tab does not keep the session alive forever */
if(Date.now()-t0<1500000&&!document.hidden&&!document.querySelector('input:focus,textarea:focus,details[open],dialog[open]'))location.reload();},15000);}
var all=document.getElementById('all-sites');if(all){var g=function(){document.querySelectorAll('.site-cb')
.forEach(function(c){c.disabled=all.checked;});};all.addEventListener('change',g);g();}
/* 1.8: theme switch, toasts, mobile menu, quick search (⌘K) */
(function(){var d=document,h=d.documentElement,$=function(s,r){return (r||d).querySelector(s)},$$=function(s,r){return [].slice.call((r||d).querySelectorAll(s))};
var th=$('.theme');if(th){var lab=function(){th.setAttribute('aria-pressed',h.classList.contains('dark')?'true':'false')};lab();
th.addEventListener('click',function(){var on=h.classList.toggle('dark');try{localStorage.setItem('vpnadmin-theme',on?'dark':'light')}catch(e){}lab();});}
/* toasts: errors stay until closed, the rest fade out */
var hide=function(t){t.classList.add('out');setTimeout(function(){t.remove()},300)};
$$('.tst').forEach(function(t){var x=$('.tst-x',t);if(x)x.addEventListener('click',function(){hide(t)});
if(!t.classList.contains('bad'))setTimeout(function(){hide(t)},6000);});
/* mobile menu: without JS the link opens it through :target */
var side=$('#side'),bg=$('[data-burger]');if(side&&bg){bg.addEventListener('click',function(ev){ev.preventDefault();side.classList.toggle('open')});
var cl=$('.side-close',side);if(cl)cl.addEventListener('click',function(ev){ev.preventDefault();side.classList.remove('open');if(location.hash==='#side')history.replaceState(null,'',location.pathname+location.search)});
d.addEventListener('click',function(ev){if(side.classList.contains('open')&&!side.contains(ev.target)&&!bg.contains(ev.target))side.classList.remove('open')});}
/* quick search: pages, keys, sites, services, locations, users from /api/search (session cookie) */
var dlg=$('dialog.cmd');if(!dlg||!dlg.showModal)return;var q=$('.cmd-q',dlg),ul=$('.cmd-l',dlg),none=$('.cmd-e',dlg),data=null,cur=0,shown=[];
var norm=function(s){return String(s||'').toLowerCase()};
var draw=function(){var v=norm(q.value).trim();shown=(data||[]).filter(function(x){return !v||norm(x.t+' '+(x.d||'')+' '+x.k).indexOf(v)>=0}).slice(0,40);
cur=Math.min(cur,Math.max(0,shown.length-1));ul.textContent='';
shown.forEach(function(x,i){var li=d.createElement('li');li.setAttribute('role','option');if(i===cur)li.className='act';
var b=d.createElement('span');b.textContent=x.t;li.appendChild(b);if(x.d){var m=d.createElement('em');m.textContent=x.d;li.appendChild(m)}
var k=d.createElement('small');k.textContent=x.k;li.appendChild(k);li.addEventListener('click',function(){location.href=x.u});
li.addEventListener('mousemove',function(){if(cur!==i){cur=i;mark()}});ul.appendChild(li)});none.hidden=shown.length>0||data===null;};
var mark=function(){$$('li',ul).forEach(function(li,i){li.classList.toggle('act',i===cur);if(i===cur)li.scrollIntoView({block:'nearest'})})};
var open=function(){if(dlg.open)return;q.value='';cur=0;dlg.showModal();q.focus();if(side)side.classList.remove('open');
if(data===null){fetch('/api/search',{credentials:'same-origin'}).then(function(r){if(!r.ok)throw r;return r.json()}).then(function(j){data=j;draw()}).catch(function(){data=[];draw()})}else draw();};
$$('[data-cmd]').forEach(function(b){b.addEventListener('click',open)});
d.addEventListener('keydown',function(ev){if((ev.metaKey||ev.ctrlKey)&&(ev.key==='k'||ev.key==='K')){ev.preventDefault();dlg.open?dlg.close():open();}});
q.addEventListener('input',function(){cur=0;draw()});
q.addEventListener('keydown',function(ev){if(ev.key==='ArrowDown'){ev.preventDefault();if(cur<shown.length-1){cur++;mark()}}
else if(ev.key==='ArrowUp'){ev.preventDefault();if(cur>0){cur--;mark()}}
else if(ev.key==='Enter'&&shown[cur]){ev.preventDefault();location.href=shown[cur].u;}});
dlg.addEventListener('click',function(ev){if(ev.target===dlg)dlg.close()});})();
