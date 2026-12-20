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
/* 2.0: the Access page. Cells, roles and groups collect changes; "Apply" sends one JSON batch to /access/apply,
   which runs `wgctl access apply`. Without JS the same matrices are plain forms. */
(function(){var d=document,pend=d.getElementById('acc-pending');if(!pend)return;
var $$=function(s,r){return [].slice.call((r||d).querySelectorAll(s))},txt=pend.querySelector('.pending-t'),code=pend.querySelector('input.code');
var tabs=$$('#acc-tabs [role=tab]'),tb=d.getElementById('acc-tb'),qi=d.getElementById('acc-q'),au=d.getElementById('acc-auto');
var url=function(tab){var u=new URL(location.href);u.searchParams.set('tab',tab);var q=qi?qi.value.trim():'';
if(q&&tab!=='check')u.searchParams.set('q',q);else u.searchParams.delete('q');return u.pathname+u.search};
tabs.forEach(function(a){a.addEventListener('click',function(ev){ev.preventDefault();var p=a.getAttribute('data-p');
tabs.forEach(function(x){x.setAttribute('aria-selected',x===a?'true':'false');var el=d.getElementById(x.getAttribute('data-p'));if(el)el.hidden=x!==a;});
if(tb)tb.hidden=p==='p-check';history.replaceState(null,'',url(p.slice(2)));});});
/* search and "show automatic rights" work live, like the server does without JS */
var filt=function(){var q=qi?qi.value.trim().toLowerCase():'';$$('table.matrix').forEach(function(t){
var rows=$$('tbody tr',t),hit=rows.filter(function(r){return !q||r.getAttribute('data-q').indexOf(q)>=0});
var cols=null;if(q&&!hit.length){cols=$$('thead th[data-n]',t).filter(function(h){return h.getAttribute('data-n').indexOf(q)>=0}).map(function(h){return h.cellIndex});
if(cols.length)hit=rows;}
rows.forEach(function(r){r.hidden=hit.indexOf(r)<0});
var named=[].slice.call(t.tHead.rows[0].cells).map(function(c){return c.hasAttribute('data-n')});
$$('tr',t).forEach(function(r){[].slice.call(r.cells).forEach(function(c,i){if(named[i])c.hidden=!!(cols&&cols.length&&cols.indexOf(i)<0);});});
var none=t.closest('form').querySelector('.acc-none');if(none)none.hidden=hit.length>0;});};
if(tb)tb.addEventListener('submit',function(ev){ev.preventDefault();filt();});
if(qi)qi.addEventListener('input',function(){filt();history.replaceState(null,'',url((tabs.filter(function(a){return a.getAttribute('aria-selected')==='true'})[0]||{getAttribute:function(){return 'p-keys'}}).getAttribute('data-p').slice(2)));});
if(au)au.addEventListener('change',function(){$$('table.matrix').forEach(function(t){t.classList.toggle('noauto',!au.checked)});});
/* changes: what differs from data-was */
var keyCells=function(){return $$('#m-keys input[name=on]').filter(function(i){return i.checked!==(i.getAttribute('data-was')==='1')})};
var userCells=function(){return $$('#m-users td.u').filter(function(td){var s=td.querySelector('select');
if(s.value===s.getAttribute('data-was')){return s.value&&s.value!=='profile'&&$$('input[type=checkbox]',td).some(function(c){return c.checked!==(c.getAttribute('data-was')==='1')});}
return true;})};
var draw=function(){$$('#m-keys label.cell').forEach(function(l){var i=l.querySelector('input');l.classList.toggle('changed',i.checked!==(i.getAttribute('data-was')==='1'));l.classList.toggle('on',i.checked)});
var uc=userCells();$$('#m-users td.u').forEach(function(td){td.setAttribute('data-role',td.querySelector('select').value);td.classList.toggle('changed',uc.indexOf(td)>=0)});
var n=keyCells().length+uc.length,m=n%10,h=n%100;pend.hidden=!n;
if(n)txt.textContent=pend.getAttribute(m===1&&h!==11?'data-one':m>=2&&m<=4&&(h<12||h>14)?'data-few':'data-many').replace('{0}',n);
if(!n){code.hidden=true;code.value='';}};
d.addEventListener('change',function(ev){if(ev.target.closest('#m-keys,#m-users'))draw();});
var batch=function(){var b={},put=function(part,name,k,v){var p=b[part]=b[part]||{},o=p[name]=p[name]||{};(o[k]=o[k]||[]).push(v)};
keyCells().forEach(function(i){var x=i.value.split('|'),on=i.checked;
if(x[2]==='t')put('services',x[3],on?'add':'rm',x[1]);else put(x[0]==='key'?'keys':'locations',x[1],on?'grant':'deny',x[3]);});
userCells().forEach(function(td){var s=td.querySelector('select'),x=s.name.slice(2).split('|'),who=x[0],site=x[1],r=s.value;
var sp=b.sites=b.sites||{},o=sp[site]=sp[site]||{};
if(!r){if(s.getAttribute('data-was'))(o.revoke=o.revoke||[]).push(who);return;}
var g={role:r};if(r!=='profile')g.groups=$$('input[type=checkbox]',td).filter(function(c){return c.checked}).map(function(c){return c.value});
(o.grant=o.grant||{})[who]=g;});
return b;};
pend.querySelector('[data-undo]').addEventListener('click',function(){$$('#m-keys input[name=on]').forEach(function(i){i.checked=i.getAttribute('data-was')==='1'});
$$('#m-users select').forEach(function(s){s.value=s.getAttribute('data-was')});$$('#m-users .chips input').forEach(function(c){c.checked=c.getAttribute('data-was')==='1'});draw();});
var ap=pend.querySelector('[data-apply]');ap.addEventListener('click',function(){if(ap.disabled)return;ap.disabled=true;ap.classList.add('busy');
fetch('/access/apply',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},
body:JSON.stringify({csrf:pend.getAttribute('data-csrf'),batch:batch(),code:code.value.trim()})})
.then(function(r){return r.json()}).then(function(j){if(j.ok){pend.hidden=true;location.reload();return;}
txt.textContent=j.error;if(j.need_code){code.hidden=false;code.focus();}ap.disabled=false;ap.classList.remove('busy');})
.catch(function(){txt.textContent=pend.getAttribute('data-fail');ap.disabled=false;ap.classList.remove('busy');});});
code.addEventListener('keydown',function(ev){if(ev.key==='Enter'){ev.preventDefault();ap.click();}});
addEventListener('beforeunload',function(ev){if(!pend.hidden&&!ap.disabled){ev.preventDefault();ev.returnValue='';}});
/* "check access": a new answer on every choice */
$$('form[data-auto]').forEach(function(f){f.addEventListener('change',function(){f.requestSubmit?f.requestSubmit():f.submit();});});
draw();})();
