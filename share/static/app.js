/* The page stays, data changes: links and forms are read in the background, and only what changed is touched (morph);
   forms open in dialogs. Without JS every form is on the page and every link is a plain one. */
var WG={};
(function(){
var d=document,h=d.documentElement,body=d.body,bare=body.classList.contains('bare');
var $=function(s,r){return (r||d).querySelector(s)},$$=function(s,r){return [].slice.call((r||d).querySelectorAll(s))};
var L={};try{L=JSON.parse(body.getAttribute('data-l')||'{}')}catch(e){}
WG.L=L;
var el=function(doc,tag,cls,text){var x=doc.createElement(tag);if(cls)x.className=cls;if(text!=null)x.textContent=text;return x};

/* ---- forms marked data-m become a row with a button and a dialog ---- */
var submits=function(r){return $$('button',r).filter(function(b){return b.type!=='button'})};
var dialog=function(doc,id,title){var g=el(doc,'dialog','mdl');g.id=id;g.setAttribute('aria-label',title);
var hd=el(doc,'div','mdl-h');hd.appendChild(el(doc,'h2','',title));var x=el(doc,'button','mdl-x','×');x.type='button';x.setAttribute('aria-label',L.close);
x.setAttribute('data-close','');hd.appendChild(x);g.appendChild(hd);g.appendChild(el(doc,'div','mdl-b'));return g};
var enhance=function(root){var doc=root.ownerDocument||root;
if(window.PublicKeyCredential&&navigator.credentials)$$('[data-wa-confirm]',root).forEach(function(b){b.hidden=false});
if(matchMedia('(max-width:760px)').matches)$$('details[data-tidy]:not([data-on])',root).forEach(function(x){x.open=false});
if(!window.HTMLDialogElement)return;
$$('[data-m]',root).reverse().forEach(function(s,n){var kind=s.getAttribute('data-m'),form=s.nodeName==='FORM',h2=form?null:$('h2',s);s.removeAttribute('data-m');
var acts=$$('[name=act]',s).map(function(a){return a.value}),subs=submits(s).filter(function(b){return !b.closest('[data-m],dialog')});if(!subs.length&&kind!=='add')return;
var one=subs.length===1?subs[0]:null,label=one?one.textContent.trim():'',title=form?label:h2.childNodes[0].textContent.trim();
var risky=!one&&subs.every(function(b){return b.hasAttribute('data-tone')})&&subs.some(function(b){return b.getAttribute('data-tone')==='bad'});if(!label||label===L.save)label=risky?L.open:L.edit;if(form&&title===L.save)title=$('h2',s.closest('section')).textContent;
var id=s.id||'m-'+(acts[0]||'f'+n),g=dialog(doc,id,title),b=$('.mdl-b',g);
if(form){s.replaceWith(g);b.appendChild(s);g.classList.add('mdl-f')}
else{s.removeAttribute('id');h2.remove();while(s.firstChild)b.appendChild(s.firstChild);
if(kind==='add'){s.replaceWith(g);return}}
var row=el(doc,'div','mrow'),t=el(doc,'div','mrow-t'),o=el(doc,'button','btn',label);
if(!form){t.appendChild(h2);var p=$('.mdl-b>.panel>.pstat,.mdl-b>.panel>p',g);
if(p&&p.textContent.trim())t.appendChild(el(doc,'p','muted small',p.textContent.trim()))}
o.type='button';o.setAttribute('data-variant','outline');o.setAttribute('data-tone',one&&one.getAttribute('data-tone')||(risky?'bad':'warn'));o.setAttribute('data-open',id);
row.appendChild(t);row.appendChild(o);
if(form)g.before(row);else{s.classList.add('msec');s.appendChild(row);s.appendChild(g)}})};

/* ---- morph: make the live tree equal to the fresh one, keeping nodes, focus and what the user is typing ---- */
var KEEP={open:1,'data-dirty':1,'data-busy':1};
var key=function(n){if(n.nodeType!==1)return '';if(n.id)return '#'+n.id;if(n.hasAttribute('data-k'))return n.getAttribute('data-k');var c=n.classList;
if(c.contains('ev')||c.contains('mrow'))return n.textContent;if(n.nodeName==='A'||n.nodeName==='a')return n.getAttribute('href')||'';
if(n.nodeName==='TR'||c.contains('ln')){var a=$('a[href]',n);return a?a.getAttribute('href'):''}return ''};
var flash=function(p){if(!p||!p.closest||!p.closest('.fact b,.pill,.chip,.st,td,.kv dd,.mm,.nav .n')||p.closest('dialog'))return;
p.classList.remove('upd');void p.getBoundingClientRect();p.classList.add('upd')};
d.addEventListener('animationend',function(ev){ev.target.classList.remove('upd','fresh')});
/* things of a list: they come and go visibly */
var ROW='.ev,.ln,.k,tr,.mrow,.diff li,.site,.sy';
var leave=function(n){if(n.nodeType!==1||!n.matches(ROW)||!n.offsetParent){n.remove();return}n.classList.add('gone');n.removeAttribute('id');setTimeout(function(){n.remove()},220)};
var gone=function(n){return n&&n.nodeType===1&&n.classList.contains('gone')};
var words=function(s){return s.replace(/\d+/g,'')};
var morph=function(a,b){
if(a.nodeType!==1){if(a.data!==b.data){var tick=L.ago&&a.data.indexOf(L.ago)>=0&&b.data.indexOf(L.ago)>=0;a.data=b.data;delete a._at;if(!tick)flash(a.parentNode)}return}
/* drawn by map.js: only its data comes from the server */
if(a.hasAttribute('data-own')&&b.hasAttribute('data-own')){if(b.hasAttribute('data-net'))a.setAttribute('data-net',b.getAttribute('data-net'));return}
if(a.dataset&&a.dataset.dirty||a.nodeType===1&&a.hasAttribute('data-lv')&&a.getAttribute('data-lv')===b.getAttribute('data-lv'))return;
if(a._loaded&&b.hasAttribute('data-lazy'))return;
if(a.nodeName==='DIALOG'&&a.open&&$('[data-dirty]',a))return;
/* another page or filter of the log: other rows, nothing to glide */
if(a.hasAttribute('data-set')&&a.getAttribute('data-set')!==b.getAttribute('data-set')){a.replaceWith(d.importNode(b,true));return}
/* a lane of the map keeps its state: taken away and put back, it would start its run anew at every refresh */
var i,at,lane=a.hasAttribute('data-flow')&&['data-flow','data-i'].every(function(k){return a.getAttribute(k)===b.getAttribute(k)});if(!lane){for(i=a.attributes.length-1;i>=0;i--){at=a.attributes[i].name;if(!KEEP[at]&&!b.hasAttribute(at))a.removeAttribute(at)}
for(i=0;i<b.attributes.length;i++){at=b.attributes[i];if(!KEEP[at.name]&&a.getAttribute(at.name)!==at.value)a.setAttribute(at.name,at.value)}}
if(a.hasAttribute('data-chart'))return;
if(a.nodeName==='TEXTAREA'){if(a.defaultValue!==b.defaultValue)a.defaultValue=b.defaultValue;if(a.value!==b.defaultValue)a.value=b.defaultValue;return}
if(a.isEqualNode(b))return;
var cur=a.firstChild;[].slice.call(b.childNodes).forEach(function(n){
while(gone(cur))cur=cur.nextSibling;
var k=key(n),x=cur;
if(k){while(x&&(gone(x)||!(x.nodeName===n.nodeName&&key(x)===k)))x=x.nextSibling}
else if(x&&(x.nodeName!==n.nodeName||key(x)))x=null;
if(!x){var f=d.importNode(n,true);a.insertBefore(f,cur);if(f.nodeType===1&&f.matches(ROW))f.classList.add('fresh');return}
if(x!==cur)a.insertBefore(x,cur);else cur=cur.nextSibling;
morph(x,n)});
while(cur){var nx=cur.nextSibling;if(!(cur.nodeName==='DIALOG'&&cur.open)&&!gone(cur))leave(cur);cur=nx}};

/* ---- notifications: cards; an error and a one-time secret stay until closed, the rest leave by themselves ---- */
var box=$('.toasts');if(!box){box=el(d,'div','toasts');box.setAttribute('role','status');box.setAttribute('aria-live','polite')}
if(!bare)body.appendChild(box);
var LIFE={ok:4000,info:5000,warn:8000},over=false,seen=true;WG.local=[];
var glyph=function(name){var NS='http://www.w3.org/2000/svg',v=d.createElementNS(NS,'svg'),u=d.createElementNS(NS,'use'),any=$('use');v.setAttribute('class','ic');v.setAttribute('aria-hidden','true');
u.setAttribute('href',(any?any.getAttribute('href').split('#')[0]:'/static/icons.svg')+'#'+name);v.appendChild(u);return v};WG.glyph=glyph;
var hide=function(t){if(t._out)return;t._out=true;clearTimeout(t._timer);t.classList.add('out');t.style.marginBottom=-(t.offsetHeight+8)+'px';setTimeout(function(){t.remove()},300)};
/* the clock stops while the pointer is over the cards */
var run1=function(t){if(!t._left||t._out||over)return;t._from=Date.now();clearTimeout(t._timer);t._timer=setTimeout(function(){hide(t)},t._left)};
var arm=function(t,ms){var c=t.classList;ms=ms||(c.contains('bad')||c.contains('keep')||c.contains('run')?0:c.contains('undo')?7000:LIFE[c[1]]||LIFE.info);if(!ms)return;t._left=ms;var m=el(d,'i','tm');m.style.setProperty('--d',ms+'ms');t.appendChild(m);run1(t)};
/* the same message again: one card with a counter, not a pile */
var toast=function(t,ms){var b=$('b',t),x=b?b.parentNode.textContent:'';$$('.tst',box).forEach(function(o){if(!x||o._out||o._x!==x||o.className!==t.className)return;
t._n=(o._n||1)+1;clearTimeout(o._timer);o._out=true;o.remove()});t._x=x;if(t._n)b.appendChild(el(d,'i','cnt','×'+t._n));
box.prepend(t);/* at most six: those that leave by themselves go first, errors last */
var all=$$('.tst:not(.out)',box);while(all.length>6){var o=all.filter(function(x){return x!==t&&x._left}).pop()||all[all.length-1];all.splice(all.indexOf(o),1);clearTimeout(o._timer);o.remove()}arm(t,ms);return t};
box.addEventListener('pointerenter',function(){over=true;$$('.tst',box).forEach(function(t){if(t._left&&!t._out){clearTimeout(t._timer);t._left=Math.max(800,t._left-(Date.now()-t._from))}})});
box.addEventListener('pointerleave',function(){over=false;$$('.tst',box).forEach(run1)});
$$('.tst',box).forEach(function(t){var w=$('span',t);t._x=w?w.textContent:'';arm(t)});
var ICON={ok:'circle-check',bad:'circle-x',warn:'alert-triangle',info:'info-circle'};
/* under the icon: the time, and the date when it was not today; "at" is dd.mm.yyyy hh:mm */
var stampNow=function(){var n=new Date(),z=function(x){return ('0'+x).slice(-2)};return z(n.getDate())+'.'+z(n.getMonth()+1)+'.'+n.getFullYear()+' '+z(n.getHours())+':'+z(n.getMinutes())};
var stamp=function(ico,at){var i=el(d,'div','tst-i'),now=stampNow();at=at||now;i.appendChild(ico);i.appendChild(el(d,'time','',at.slice(11)));
if(at.slice(0,10)!==now.slice(0,10))i.appendChild(el(d,'time','',at.slice(0,5)));i.title=at;return i};
var card=function(cls,text,at){var t=el(d,'div','tst '+cls),k=cls.split(' ')[0],m=/^(.{6,90}?[.!?:])\s+(\S[^]*)$/.exec(text),w=el(d,'span');t.appendChild(stamp(/\brun\b/.test(cls)?el(d,'i','sp'):glyph(ICON[k]||ICON.info),at));
w.appendChild(el(d,'b','',m?m[1]:text));if(m)w.appendChild(d.createTextNode(' '+m[2]));t.appendChild(w);return t};
var say=function(cls,text,ms){var t=card(cls,text),x=el(d,'button','tst-x');x.type='button';x.setAttribute('aria-label',L.close);x.appendChild(glyph('x'));t.appendChild(x);
if(cls==='bad')WG.local.unshift({t:stampNow(),k:'bad',x:text});return toast(t,ms)};WG.say=say;
var takeToasts=function(doc){return $$('.toasts .tst',doc).map(function(t){t.remove();return d.importNode(t,true)})};
var bell=function(on){$$('[data-bell]').forEach(function(b){b.classList.toggle('new',on)})};
/* the bell: the last messages of this session, kept by the server */
var notes=function(){bell(false);read0('/api/notes').then(function(l){var g=dialog(d,'m-notes',L.notes),b=$('.mdl-b',g);g.classList.add('notes');g.setAttribute('data-once','');
l=WG.local.concat(l).slice(0,50);if(!l.length)b.appendChild(el(d,'p','muted',L.nonotes));
l.forEach(function(n){b.appendChild(card(n.k,n.x,n.t))});
body.appendChild(g);g.showModal()}).catch(function(e){say('bad',L.fail)})};
var read0=function(u){return fetch(u,{credentials:'same-origin'}).then(function(r){if(!r.ok||r.redirected)throw r;return r.json()})};

/* ---- progress: a thin bar for what the user started, a pulse on the state dot for background reads ---- */
var bar=el(d,'div','loadbar');body.appendChild(bar);var loads=0;
var busy=function(on){loads=Math.max(0,loads+(on?1:-1));h.classList.toggle('loading',loads>0)};
addEventListener('pageshow',function(){loads=0;h.classList.remove('loading')});

/* ---- reading pages ---- */
var parse=function(t){return new DOMParser().parseFromString(t,'text/html')};
var acted=Date.now();['pointerdown','keydown','touchstart','wheel'].forEach(function(n){addEventListener(n,function(){acted=Date.now()},{passive:true})});
var idle=function(){return Date.now()-acted>60000};WG.idle=idle;
/* the sign-in page, and back here afterwards */
WG.login=function(){return '/login?next='+encodeURIComponent(location.pathname+location.search+location.hash)};
/* X-Refresh: idle = nobody is at the page, so the read must not prolong the session */
var read=function(url,opt){opt=opt||{};opt.credentials='same-origin';opt.headers=Object.assign({'X-Refresh':idle()?'idle':'active'},opt.headers||{});
return fetch(url,opt).then(function(r){if(r.redirected&&new URL(r.url).pathname==='/login'){location.href=WG.login();return new Promise(function(){})}
if(r.ok&&!/^text\/html/.test(r.headers.get('Content-Type')||''))throw new Error('file');
return r.text().then(function(t){if(!r.ok)throw new Error(t.length<300?t:'HTTP '+r.status);return {r:r,url:new URL(r.url),doc:parse(t)}})})};
/* the server keeps messages for the page that waits for them and may answer slow reads from its cache */
var BG=function(){return {headers:{'X-Background':'1'}}};
/* "5 min ago" goes on by itself between the reads */
var AGO=[['s',1],['m',60],['h',3600]].map(function(x){var p=String(L[x[0]]||'').split('{0}');return {re:p.length>1&&new RegExp('(\\d+)'+p[1].replace(/[.*+?^$()|[\]\\]/g,'\\$&')),k:x[1],end:p[1]}}).filter(function(x){return x.re});
var agos=[],clock=function(){agos=[];if(bare||!AGO.length)return;var w=d.createTreeWalker($('.main'),4),n;while(n=w.nextNode())if(n.data.indexOf(L.ago)>=0)agos.push(n)};
setInterval(function(){if(d.hidden)return;var now=Date.now();agos.forEach(function(n){if(n._at===undefined||n._was!==n.data){n._at=undefined;AGO.some(function(a){var m=a.re.exec(n.data);if(m){n._at=now-m[1]*a.k*1000;return true}});if(n._at===undefined)n._at=null}
if(n._at!==null){var s=Math.floor((now-n._at)/1000),t=s<60?AGO[0]:s<3600?AGO[1]:AGO[2];if(t&&s<86400){AGO.some(function(a){if(a.re.test(n.data)){var v=n.data.replace(a.re,Math.floor(s/t.k)+t.end);if(v!==n.data)n.data=v;return true}})}}n._was=n.data})},1000);
var after=function(){sites();ipfs();if(WG.charts)WG.charts();tabs();lists();WG.show();WG.texts();clock();d.dispatchEvent(new Event('wg:live'))};
var menu=function(doc){['.side .brand','.mobilebar .brand','.net','.nav','.tabbar'].forEach(function(q){var a=$(q),b=$(q,doc);if(a&&b)morph(a,b)})};
var apply=function(doc){takeToasts(doc).forEach(function(t){toast(t)});var m=$('.main'),n=$('.main',doc);if(!m||!n||going)return;menu(doc);
var tb=$('.toasts',n);if(tb)tb.remove();enhance(n);morph(m,n);d.title=doc.title;body.className=doc.body.className;after()};

/* ---- the texts of messages: words by a click, the message as it will look ---- */
var filled=function(ta){var f=ta.closest('[data-words]'),m=ta.closest('.card').querySelector('.msg p'),w;if(!f||!m)return;w=JSON.parse(f.getAttribute('data-words'));
var t=ta.value.trim(),g=m.dataset;m.textContent='';if(g.head){m.appendChild(el(d,'b','',g.head));m.append('\n')}
m.append(g.icon+' '+w.time+'  '+t.replace(/\{(\w+)\}/g,function(a,k){return k in w?w[k]:a})+(g.url&&t.indexOf('{link}')<0?'\n    \u21b3 '+g.url:''));m.parentNode.hidden=!t};
WG.texts=function(){$$('textarea[data-text]').forEach(filled);var l=$('.t-list'),o=l&&$('.on',l);if(o&&!l._at){l._at=1;l.scrollTop=o.offsetTop-l.offsetTop-l.clientHeight/2}};
d.addEventListener('input',function(ev){if(ev.target.matches&&ev.target.matches('textarea[data-text]'))filled(ev.target)});
d.addEventListener('click',function(ev){var b=ev.target.closest&&ev.target.closest('[data-word]');if(!b)return;var ta=b.closest('.card').querySelector('textarea');
ta.focus();ta.setRangeText(b.getAttribute('data-word'),ta.selectionStart,ta.selectionEnd,'end');ta.dispatchEvent(new Event('input',{bubbles:true}))});
d.addEventListener('change',function(ev){var x=ev.target;if(x.matches&&x.matches('.t-pick select'))WG.go(new URL('/texts?m='+x.value,location.href))});

/* ---- settings: one section at a time, slow ones are read when first opened ---- */
var secs=function(){return $$('.set-sec')},active=null;
var tabs=function(){var all=secs();if(!all.length)return;var id=location.hash.slice(1),t=id&&d.getElementById(id);
var on=t&&t.closest('.set-sec')||(active&&all.filter(function(s){return s.id===active})[0])||all[0];active=on.id;
all.forEach(function(s){s.classList.toggle('on',s===on)});
$$('.subnav a').forEach(function(a){var c=a.hash==='#'+on.id;a.classList.toggle('on',c);if(c)a.parentNode.scrollLeft=a.offsetLeft-60});
if(on.hasAttribute('data-lazy')&&!on._loaded)part(on)};
var part=function(s,bg){if(s._busy)return Promise.resolve();s._busy=true;var u=new URL(location.href);u.searchParams.set('part',s.id);u.hash='';
return read(u,bg?BG():{}).then(function(x){takeToasts(x.doc).forEach(function(t){toast(t)});var n=$('.set-sec',x.doc);if(n){enhance(x.doc.body);s._loaded=true;morph(s,n);s.classList.add('on');sites();WG.charts()}})
.catch(function(e){if(!s._loaded){s.textContent='';s.appendChild(el(d,'p','note bad',e.message))}throw e}).finally(function(){s._busy=false})};

/* ---- background refresh ---- */
var timer,took=0,run=false,posting=0;
WG.go=function(u){if(u.pathname===location.pathname&&u.search===location.search){if(u.hash){location.hash=u.hash;tabs();fromHash()}}else go(u,true)};
var next=function(){clearTimeout(timer);if(bare||!body.hasAttribute('data-live'))return;
/* with live data the server says when to read; without it a page is read every 15 s, less often on a slow hub */
timer=setTimeout(function(){refresh()},$('.main [data-poll]')?2000:Math.max(live===1?60000:idle()?60000:15000,took*8))};
var refresh=function(force){if(going){next();return Promise.resolve()}if(run||(posting&&!force)||(d.hidden&&!force)){next();return Promise.resolve()}
var pend=$('#acc-pending');if(!force&&pend&&!pend.hidden){next();return Promise.resolve()}
run=true;h.classList.add('sync');var t0=Date.now(),at=location.href,s=$('.set-sec.on');
return (s?part(s,!force):read(location.pathname+location.search,force?{}:BG()).then(function(x){
if(at!==location.href||posting)return;var nv=x.doc.body.getAttribute('data-v');if(nv&&nv!==body.getAttribute('data-v')&&!$('dialog[open]')){location.reload();return}apply(x.doc)}))
.then(function(){h.classList.remove('offline')}).catch(function(){h.classList.add('offline')})
.finally(function(){took=Date.now()-t0;run=false;setTimeout(function(){h.classList.remove('sync')},300);next()})};
WG.refresh=refresh;
d.addEventListener('visibilitychange',function(){if(bare||!body.hasAttribute('data-live'))return;if(d.hidden)unplug();else{plug();refresh()}});

/* ---- live data: one connection for a visible page; numbers change in place, the page is re-read when the hub's data changed ---- */
var src=null,live=0,ver=null,heard=0,tries=0,due=0,P={};WG.live=P;
var unit=function(v){var u=['B','KiB','MiB','GiB','TiB'],i=0;while(v>=1000&&i<4){v/=1024;i++}return (i?v.toFixed(v<10?1:0):Math.round(v))+' '+u[i]+L.ps};
var speed=function(k){if(k!=='*')return P[k]&&[P[k][3],P[k][4]];var a=0,b=0,n=0;Object.keys(P).forEach(function(x){if(x[0]!=='c')return;n++;a+=P[x][3];b+=P[x][4]});return n?[a,b]:null};WG.speed=speed;WG.unit=unit;WG.on=function(){return live===1};
var glue=function(n){return unit(n).replace(' ','\u00a0').replace('/','/\u2060')};
/* ↓ what the hub receives, ↑ what it sends, as in the tables */
WG.show=function(){$$('[data-lv]').forEach(function(e){var k=e.getAttribute('data-lv'),v=live===1&&speed(k),t=v&&(k==='*'||v[0]+v[1]>0)?'↓\u00a0'+glue(v[0])+'  ↑\u00a0'+glue(v[1]):'';if(e.textContent!==t)e.textContent=t})};
var unplug=function(){if(src){src.close();src=null}clearTimeout(due);due=0};
var plug=function(){if(src||bare||d.hidden||!window.EventSource||!body.hasAttribute('data-live'))return;src=new EventSource('/api/live');heard=Date.now();
src.onmessage=function(ev){var j=JSON.parse(ev.data);heard=Date.now();tries=0;if(j.off){if(live!==-1){live=-1;WG.show();next()}return}
var first=live!==1;live=1;h.classList.remove('offline');Object.keys(j.p||{}).forEach(function(k){if(j.p[k])P[k]=j.p[k];else delete P[k]});
if(j.p||first)WG.show();d.dispatchEvent(new Event('wg:tick'));
if(j.v){if(ver&&ver!==j.v&&!due)due=setTimeout(function(){due=0;refresh()},400);ver=j.v}if(first)next()};
src.addEventListener('bye',function(){unplug();d.dispatchEvent(new Event('wg:bye'))});
src.onerror=function(){unplug();if(live!==-1){live=-1;WG.show();next()}setTimeout(plug,Math.min(60000,2000*Math.pow(2,tries++)))}};
d.addEventListener('wg:lost',function(){bare=true;unplug()});
/* the last minute of traffic, and the links of the map: a lane per direction, wider and quicker with more traffic */
var H=WG.hist={},MIN=60,calm=matchMedia('(prefers-reduced-motion:reduce)');
var spark=function(box,q){var top=Math.max.apply(0,q.map(function(p){return Math.max(p[0],p[1])}).concat(2000));
$$('path',box).forEach(function(p,i){p.setAttribute('d',q.map(function(v,j){return (j?'L':'M')+((MIN-q.length+j)*300/(MIN-1)).toFixed(1)+' '+(32-30*v[i]/top).toFixed(1)}).join(''))})};
var lanes=function(tick){$$('.flow').forEach(function(l){var s=live===1&&speed(l.getAttribute('data-flow')),v=s?s[+l.getAttribute('data-i')]:0;
if(v>=1000)l._n=3;else if(tick||!s)l._n=s?(l._n||0)-1:0;l.classList.toggle('on',l._n>0);if(v<1000)return;
var k=Math.min(4,Math.log(v/1000)/Math.LN10);l.style.strokeWidth=(2.5+(l.closest('.msys')?.3:.5)*k).toFixed(1);
if(!calm.matches&&l.getAnimations)l.lastChild.getAnimations().forEach(function(a){if(a.animationName==='flow')a.updatePlaybackRate(.8+.5*k)})})};
var now=function(tick){lanes(tick===true);$$('[data-now]').forEach(function(b){spark(b,H['*']||[])});tip()};
d.addEventListener('wg:tick',function(){Object.keys(P).concat('*').forEach(function(k){var q=H[k]||(H[k]=[]);q.push(speed(k)||[0,0]);if(q.length>MIN)q.shift()});now(true)});
d.addEventListener('wg:live',now);
/* the map does not move while it is scrolled out of sight */
var seen=null,eye=window.IntersectionObserver&&new IntersectionObserver(function(l){h.classList.toggle('map-away',!l[l.length-1].isIntersecting)});
var watch=function(){var m=$('.map-card');if(!eye||m===seen)return;eye.disconnect();h.classList.remove('map-away');seen=m;if(m)eye.observe(m)};d.addEventListener('wg:live',watch);watch();

/* a place on the map that is pointed at: its name, state and live numbers */
var spot=null;
var tip=function(){var m=$('.map'),b=m&&$('.map-tip',m);if(spot&&!spot.isConnected)spot=null;if(!spot||!m){if(b)b.classList.remove('on');return}
if(!b){b=el(d,'div','map-tip');b.setAttribute('aria-hidden','true');b.innerHTML='<b></b><span></span><dl><dt class="t0"></dt><dd></dd><dt class="t1"></dt><dd></dd></dl><svg viewBox="0 0 300 34" preserveAspectRatio="none"><path class="cl c1"/><path class="cl c2"/></svg><small></small>';
$$('dt',b)[0].textContent=L.tohub;$$('dt',b)[1].textContent=L.fromhub;m.appendChild(b)}
var k=spot.getAttribute('data-k'),v=k&&live===1&&speed(k),q=P[k],dd=$$('dd',b),size=function(n){return unit(n).replace(L.ps,'')};
$('b',b).textContent=spot.getAttribute('data-t');$('span',b).textContent=spot.getAttribute('data-s');$('dl',b).hidden=!v;$('svg',b).toggleAttribute('hidden',!v);
if(v){dd[0].textContent=unit(v[0]);dd[1].textContent=unit(v[1]);spark(b,H[k]||[])}
$('small',b).textContent=v&&q?L.total+': ↓ '+size(q[1])+'  ↑ '+size(q[2]):'';
var c=($('.pl,.hubr,.dv,.dt',spot)||spot).getBoundingClientRect(),o=m.getBoundingClientRect(),x=c.left+c.width/2-o.left,y=c.top-o.top-b.offsetHeight-10;
if(c.top-b.offsetHeight<10)y=c.bottom-o.top+10;b.style.left=Math.max(4,Math.min(o.width-b.offsetWidth-4,x-b.offsetWidth/2))+'px';b.style.top=y+'px';b.classList.add('on')};
var point=function(ev){var a=ev.target.closest&&ev.target.closest('.map a[data-t]');if(a!==spot){spot=a;tip()}};
d.addEventListener('pointerover',point);d.addEventListener('focusin',point);d.documentElement.addEventListener('pointerleave',function(){spot=null;tip()});

/* ---- lists: search as you type, tables sorted by a click on a heading; both survive the background refresh ---- */
var ORD={};
var tkey=function(t){return location.pathname+'#'+$$('table[data-sort]').indexOf(t)};
var val=function(tr,i){var c=tr.cells[i],s=c.getAttribute('data-s');return s!==null?+s:c.textContent.trim().toLowerCase()};
var lists=function(){$$('table[data-sort]').forEach(function(t){var o=ORD[tkey(t)],b=t.tBodies[0];if(!b||b.rows.length<2)return;
$$('th',t).forEach(function(x,i){if(!x.textContent)return;x.classList.add('srt');x.tabIndex=0;x.setAttribute('aria-sort',o&&o.i===i?(o.up?'ascending':'descending'):'none')});
if(!o)return;var rows=[].slice.call(b.rows),to=rows.slice().sort(function(p,q){var x=val(p,o.i),y=val(q,o.i),r=typeof x==='number'?x-y:String(x).localeCompare(String(y),'uk',{numeric:true});return o.up?r:-r});
if(to.some(function(r,i){return r!==rows[i]}))to.forEach(function(r){b.appendChild(r)})});
$$('[data-find]').forEach(function(f){var q=f.value.trim().toLowerCase(),l=f.closest('.bar').nextElementSibling,tb=l?$$('tbody',l):[],n=0;if(!l||l.nodeName==='P')return;
[].concat.apply([],(tb.length?tb:[l]).map(function(b){return [].slice.call(b.children)})).forEach(function(k){if(k.classList.contains('nohit'))return;k.hidden=!!q&&k.textContent.toLowerCase().indexOf(q)<0;if(!k.hidden)n++});
$$('.kg',l).forEach(function(g){g.hidden=!$$('tbody tr',g).some(function(r){return !r.hidden})});
var no=$('.nohit',l);if(!n&&!no)l.appendChild(el(d,'p','muted nohit',L.nohit));else if(n&&no)no.remove()})};
var sort=function(x){var t=x.closest('table'),k=tkey(t),o=ORD[k],i=x.cellIndex,b=t.tBodies[0],was=[].slice.call(b.rows).map(function(r){return [r,r.offsetTop]});
ORD[k]={i:i,up:o&&o.i===i?!o.up:true};lists();
/* rows glide to their new places */
if(matchMedia('(prefers-reduced-motion:reduce)').matches||was.length>60)return;was.forEach(function(p){var y=p[1]-p[0].offsetTop;if(y&&p[0].animate)p[0].animate([{transform:'translateY('+y+'px)'},{transform:'none'}],{duration:220,easing:'ease-out'})})};
d.addEventListener('click',function(ev){var x=ev.target.closest('th.srt');if(x)sort(x)});
d.addEventListener('keydown',function(ev){if((ev.key==='Enter'||ev.key===' ')&&ev.target.matches('th.srt')){ev.preventDefault();sort(ev.target)}});
/* a search the server answers is sent when the typing stops, one at a time */
var askT,askSrv=function(f){clearTimeout(askT);askT=setTimeout(function(){if(!f.isConnected)return;if(f.dataset.busy)return askSrv(f);f.requestSubmit()},350)};
d.addEventListener('input',function(ev){if(ev.target.matches('[data-find]'))lists();else if(ev.target.form&&ev.target.form.hasAttribute('data-live'))askSrv(ev.target.form)});lists();
setInterval(function(){if(src&&Date.now()-heard>40000){unplug();plug()}},10000);
addEventListener('pagehide',unplug);addEventListener('pageshow',function(ev){if(ev.persisted)plug()});

/* a link to the same page with another query (range, filter, "show more"): only the data changes */
var soft=function(url,push){busy(true);var lives=push?$$('form[data-live]'):[];lives.forEach(function(f){delete f.dataset.dirty});h.classList.add('soft');var s=$('.set-sec.on');if(push)history.pushState(null,'',url);
return (s?part(s):read(url.pathname+url.search).then(function(x){if(url.pathname+url.search!==location.pathname+location.search)return;apply(x.doc);lives.forEach(function(f){f.reset()})}))
.catch(function(e){say('bad',e.message)}).finally(function(){busy(false);h.classList.remove('soft');next()})};
var at=location.pathname+location.search;
/* another page: the frame stays, the content is swapped; after a third of a second its place shows a skeleton */
var going=0,seq=0;
var swap=function(doc,url,y){var m=$('.main'),n=$('.main',doc);if(!n){location.href=url.href;return}
at=url.pathname+url.search;active=null;$$('body>dialog.mdl').forEach(function(g){g.remove()});menu(doc);
takeToasts(doc).forEach(function(t){toast(t)});var tb=$('.toasts',n);if(tb)tb.remove();enhance(n);
m.replaceChildren.apply(m,[].slice.call(n.childNodes).map(function(c){return d.importNode(c,true)}));
d.title=doc.title;body.className=doc.body.className;var side=$('#side');if(side)side.classList.remove('open');
scrollTo(0,y||0);m.tabIndex=-1;m.focus({preventScroll:true});after();if(WG.access)WG.access();
var h=url.hash.length>1&&d.getElementById(url.hash.slice(1));if(h&&h.nodeName!=='DIALOG'&&!$('.set-sec'))h.scrollIntoView();fromHash()};
var go=function(url,push,y){var p=$('#acc-pending'),w=$('.texts form[data-dirty]');
if(w||p&&!p.hidden){return WG.ask(w?L.unsavedt:L.unsaved,'bad',L.leave).then(function(ok){if(ok){if(w)delete w.dataset.dirty;else p.hidden=true;return go(url,push,y)}
if(w)$('.t-pick').reset();if(!push)history.pushState(null,'',at)})}
var my=++seq;going=my;busy(true);var sk=setTimeout(function(){var m=$('.main');if(going===my&&m){var k=el(d,'div','skel');for(var i=0;i<4;i++)k.appendChild(el(d,'i'));m.replaceChildren(k)}},300);
return read(url.pathname+url.search).then(function(x){if(seq!==my)return;going=0;if(!x.url.hash)x.url.hash=url.hash;
if(push){history.replaceState({y:scrollY},'');history.pushState(null,'',x.url)}swap(x.doc,x.url,y)})
.catch(function(){if(seq===my)location.href=url.href}).finally(function(){clearTimeout(sk);busy(false);next()})};
if('scrollRestoration' in history)history.scrollRestoration='manual';
addEventListener('popstate',function(ev){var u=new URL(location.href),n=u.pathname+u.search;if(n===at)return;
if(at.split('?')[0]===u.pathname){at=n;soft(u)}else go(u,false,ev.state&&ev.state.y)});

/* ---- dialogs ---- */
var show=function(g){if(!g.open){g.showModal();var f=$('.mdl-b input:not([type=hidden]):not([type=checkbox]):not([type=radio]),.mdl-b select,.mdl-b textarea',g);if(f)f.focus()}};
var err=function(g,text){var b=$('.mdl-b',g),n=$('.mdl-err',g);if(!n){n=el(d,'p','note bad mdl-err');n.setAttribute('role','alert');b.prepend(n)}n.textContent=text;n.scrollIntoView({block:'nearest'})};
var shut=function(g){g.close()};
d.addEventListener('close',function(ev){var g=ev.target;if(!g.classList||!g.classList.contains('mdl'))return;
$$('form',g).forEach(function(f){delete f.dataset.dirty;f.reset()});ipfs(g);var n=$('.mdl-err',g);if(n)n.remove();sites();
if(g.hasAttribute('data-once'))g.remove();if(location.hash==='#'+g.id)history.replaceState(null,'',location.pathname+location.search)},true);
/* a dialog that is not part of the page: a QR code, router commands, new backup codes, another page's form */
var result=function(title,nodes){var g=dialog(d,'m-result',title);g.setAttribute('data-once','');var b=$('.mdl-b',g);
nodes.forEach(function(n){b.appendChild(d.importNode(n,true))});body.appendChild(g);ipfs(g);show(g);return g};
WG.box=function(title,node){return result(title,[node])};
var remote=function(url){busy(true);return read(url).then(function(x){var c=$('.content',x.doc);enhance(c);
$$('form',c).forEach(function(f){if(!f.getAttribute('action'))f.setAttribute('action',url)});
var g=result($('h1',x.doc).textContent,[].slice.call(c.children));g.setAttribute('data-remote',url);sites()})
.catch(function(){location.href=url}).finally(function(){busy(false)})};
WG.ask=function(text,tone,label){return new Promise(function(ok){var g=dialog(d,'m-ask',L.sure);g.classList.add('mdl-s');g.setAttribute('data-once','');var b=$('.mdl-b',g);
b.appendChild(el(d,'p','',text));var r=el(d,'div','row'),y=el(d,'button','btn',label||L.go),n=el(d,'button','btn',L.cancel),res=false;
y.type=n.type='button';y.setAttribute('data-tone',tone||'bad');n.setAttribute('data-variant','outline');r.appendChild(y);r.appendChild(n);b.appendChild(r);
y.addEventListener('click',function(){res=true;g.close()});n.addEventListener('click',function(){g.close()});
g.addEventListener('close',function(){ok(res)});body.appendChild(g);g.showModal();n.focus()})};
var fromHash=function(){var g=location.hash.length>1&&d.getElementById(location.hash.slice(1));if(g&&g.nodeName==='DIALOG')show(g)};

/* ---- clicks ---- */
d.addEventListener('click',function(ev){var t=ev.target,x;
if(t.closest('[data-bell]'))return notes();
if((x=t.closest('.tst-x')))return hide(x.closest('.tst'));
if((x=t.closest('[data-close]')))return shut(x.closest('dialog'));
if((x=t.closest('[data-open]'))){var g=d.getElementById(x.getAttribute('data-open'));if(g)show(g);return}
var a=t.closest('a[href]');
if(!a){var tr=t.closest('tr[data-href]');if(tr&&!t.closest('button,input,label')&&!String(getSelection()))go(new URL(tr.getAttribute('data-href'),location.href),true);return}
if(ev.defaultPrevented||ev.button||ev.metaKey||ev.ctrlKey||ev.shiftKey||ev.altKey||bare)return;
var u=new URL(a.getAttribute('href')||'',location.href);if(!/^http/.test(u.protocol)||u.origin!==location.origin||a.closest('.side,.mobilebar')&&u.hash==='#side')return;
if(u.pathname==='/keys/new'&&location.pathname!=='/keys/new'){ev.preventDefault();remote('/keys/new');return}
var tgt=u.hash.length>1&&d.getElementById(u.hash.slice(1));
if(u.pathname===location.pathname){
if(tgt&&tgt.nodeName==='DIALOG'){ev.preventDefault();show(tgt);return}
if(u.search!==location.search){ev.preventDefault();var w=$('.texts form[data-dirty]');
if(w){WG.ask(L.unsavedt,'bad',L.leave).then(function(ok){if(ok){delete w.dataset.dirty;a.click()}});return}
if(a.closest('.t-list'))$$('.t-list a').forEach(function(l){l.classList.toggle('on',l===a)});at=u.pathname+u.search;var up=a.closest('.pager');soft(u,true).then(function(){var l=up&&$('.logt');if(l)l.scrollIntoView({block:'start'})});return}
if(u.hash&&$('.set-sec')){ev.preventDefault();history.pushState(null,'',u);tabs();scrollTo(0,0);next()}
return}
if(a.target==='_blank'||a.hasAttribute('download'))return;ev.preventDefault();go(u,true)});
/* a click on the backdrop closes a dialog, unless something was typed in it */
d.addEventListener('pointerdown',function(ev){var g=ev.target;if(g.nodeName==='DIALOG'&&g.classList.contains('mdl')&&!$('[data-dirty]',g)&&(!g.hasAttribute('data-once')||g.id==='m-notes')){
var r=g.getBoundingClientRect();if(ev.clientX<r.left||ev.clientX>r.right||ev.clientY<r.top||ev.clientY>r.bottom)shut(g)}});
addEventListener('hashchange',function(){tabs();fromHash()});

/* ---- typing: mark the form as being edited; key and site names are converted as you type ---- */
d.addEventListener('input',function(ev){var i=ev.target;if(i.form&&!i.closest('.acc-form,.find'))i.form.dataset.dirty='1';
var re=i.hasAttribute('data-name')?/[\s_.]+/g:i.hasAttribute('data-key')?/[\s.]+/g:null;if(!re)return;
var p=i.selectionStart,v=i.value.toLowerCase().replace(re,'-');if(v!==i.value){i.value=v;i.setSelectionRange(p,p)}});
var sites=function(){$$('#all-sites').forEach(function(a){$$('.site-cb',a.form).forEach(function(c){c.disabled=a.checked})})};
d.addEventListener('change',function(ev){if(ev.target.id==='all-sites')sites()});

/* ---- the number of an address: free, taken or outside the role, seen while typing; the hub checks it again ---- */
var ipfs=function(root,moved){$$('.ipf',root).forEach(function(x){var q;try{q=JSON.parse(x.getAttribute('data-ip'))}catch(e){return}
var f=x.closest('form'),i=$('input',x),pill=$('.pill',x),near=$('.near',x),pick=f&&$('[name=role]:checked',f),guest=f&&$('#k-guest:checked',f);
var r=q.roles[guest?'client':pick?pick.value:q.role]||q.roles[q.role],say=function(t){return t.replace('{0}',r.map(function(s){return s[0]===s[1]?s[0]:s[0]+'-'+s[1]}).join(', '))};
var who=$('[name=name]',f),back=who&&q.last[who.value];
var free=function(n){return r.some(function(s){return n>=s[0]&&n<=s[1]})&&!(n in q.used)&&(!(n in q.held)||n===back)},list=[],n;
r.forEach(function(s){for(n=s[0];n<=s[1]&&list.length<6;n++)if(free(n)&&n!==q.cur)list.push(n)});
if(moved&&!free(+i.value))i.value=q.cur||(list.length?list[0]:'');
var v=+i.value,ok=v>0&&(v===q.cur||free(v)),t=v===q.cur&&v?q.t.cur:ok?q.t.free:v in q.held?q.t.held.replace('{0}',q.held[v].join(', ')):v in q.used?q.t.used.replace('{0}',q.used[v]||'-'):say(q.t.range);
pill.hidden=!i.value;pill.textContent=t;pill.className='pill'+(ok?v===q.cur?'':' ok':' bad');i.setCustomValidity(!i.value||ok?'':t);
$('.hint',x).textContent=say(q.t.hint);near.hidden=!list.length;$$('button',near).forEach(function(b){b.remove()});
list.forEach(function(n){var b=el(d,'button','btn',n);b.type='button';b.setAttribute('data-size','sm');b.setAttribute('data-variant','outline');b.setAttribute('data-num',n);b.setAttribute('aria-pressed',n===v);near.appendChild(b)})})};
d.addEventListener('input',function(ev){if(ev.target.matches('.newkey [name=name]'))ipfs(ev.target.form);if(ev.target.closest('.ipf')){ev.target.value=ev.target.value.replace(/\D/g,'');ipfs(ev.target.form)}});
d.addEventListener('change',function(ev){if(ev.target.matches('[name=role],[name=kind]')&&ev.target.form)ipfs(ev.target.form,true)});
d.addEventListener('click',function(ev){var b=ev.target.closest('.near [data-num]');if(!b)return;var x=b.closest('.ipf'),i=$('input',x);i.value=b.getAttribute('data-num');i.form.dataset.dirty='1';ipfs(i.form);var n=$('[data-num="'+i.value+'"]',x);if(n)n.focus()});

/* ---- a new site: the place starts its address, the hub tries the address while it is typed ---- */
var tryT,tryN=0,tried=function(f){var b=$('[name=backend]',f),h=$('[data-said]',f),q=JSON.parse(f.getAttribute('data-try')),p=$('[name=place]:checked',f),ext=!!p&&p.value==='ext',n=++tryN;
if(!h._was)h._was=h.textContent;clearTimeout(tryT);f.classList.toggle('ext',ext);var tell=function(c,t){h.className='hint '+c;h.textContent=t};tell('',h._was);
if(!(ext?/^https:\/\/[^\s\/]+\.[a-z]{2,}(:\d+)?\/?$/i:/^(https?:\/\/)?\d{1,3}(\.\d{1,3}){3}(:\d{2,5})?\/?$/).test(b.value.trim()))return;
tryT=setTimeout(function(){tell('',q.wait);read0('/api/try?b='+encodeURIComponent(b.value.trim())+(ext?'&ext=1':'')).then(function(r){if(n!==tryN)return;tell(r.err?'bad':r.ok?'good':'bad',r.err||(r.ok?q.ok.replace('{0}',r.ms):q.no))}).catch(function(){if(n===tryN)tell('',h._was)})},500)};
d.addEventListener('input',function(ev){if(ev.target.name==='backend'&&ev.target.form.matches('.newsite'))tried(ev.target.form)});
d.addEventListener('change',function(ev){var i=ev.target,f=i.form;if(i.name!=='place'||!f)return;var b=$('[name=backend]',f),v=b.value,pre=i.getAttribute('data-pre');
if(!v||$$('[name=place]',f).some(function(x){return x.getAttribute('data-pre')===v}))b.value=pre;b.placeholder=pre+(pre.slice(-1)==='.'?'20:80':pre.slice(-1)===':'?'8080':'api.example.com');tried(f);b.focus()});
/* ---- copy ---- */
d.addEventListener('click',function(ev){var b=ev.target.closest('[data-copy]');if(!b||!navigator.clipboard)return;navigator.clipboard.writeText(b.getAttribute('data-copy')).then(function(){var t=b._was||(b._was=b.textContent);b.textContent=b.getAttribute('data-done');clearTimeout(b._t);b._t=setTimeout(function(){b.textContent=t},1600)})});

/* ---- address ranges: the strip and the free numbers follow the typing, the hub checks again ---- */
var ranges=function(f){var q;try{q=JSON.parse(f.getAttribute('data-ranges'))}catch(e){return}
var own={},svg=$('.rng',f);$$('rect',svg).forEach(function(r){r.remove()});
$$('input[type=text]',f).forEach(function(i){var bad='',all=0,free=0,p=i.name;
i.value.replace(/–/g,'-').split(',').forEach(function(s){if(bad)return;var m=/^\s*(\d{1,3})\s*(?:-\s*(\d{1,3})\s*)?$/.exec(s),a=m&&+m[1],b=m&&+(m[2]||m[1]),n;if(!m||b<a){bad=q.t.form;return}
for(n=a;n<=b&&!bad;n++){if(!q.allowed.some(function(x){return n>=x[0]&&n<=x[1]}))bad=q.t.out.replace('{0}',n);else if(own[n])bad=q.t.twice.replace('{0}',n).replace('{1}',q.names[own[n]]);else{own[n]=p;all++;if(q.used.indexOf(n)<0)free++}}
if(!bad){var r=d.createElementNS('http://www.w3.org/2000/svg','rect');r.setAttribute('class','r-'+p);r.setAttribute('x',a-q.lo);r.setAttribute('width',b-a+1);r.setAttribute('height',16);svg.insertBefore(r,svg.firstChild)}});
i.setCustomValidity(bad);i.setAttribute('aria-invalid',!!bad);var h=i.parentNode.querySelector('.hint');h.classList.toggle('bad',!!bad);h.textContent=bad||q.t.free.replace('{0}',free).replace('{1}',all)})};
d.addEventListener('input',function(ev){var f=ev.target.closest('form[data-ranges]');if(f)ranges(f)});

/* ---- submits ---- */
d.addEventListener('submit',function(ev){if(ev.defaultPrevented)return;var f=ev.target,b=ev.submitter;
if(f.hasAttribute('data-wa-reg')&&WG.waReg){ev.preventDefault();WG.waReg(f);return}
var ask=b&&b.getAttribute('data-confirm')||f.getAttribute('data-confirm');
if(ask&&!f.dataset.ok){ev.preventDefault();WG.ask(ask,b&&b.getAttribute('data-tone'),b&&b.textContent.trim()).then(function(y){if(y){f.dataset.ok='1';f.requestSubmit(b)}});return}
delete f.dataset.ok;
/* double-click guard: a second submit of the same form is ignored */
if(f.dataset.busy){ev.preventDefault();return}f.dataset.busy='1';if(b)b.classList.add('busy');var slow,wait;
var done=function(ok){delete f.dataset.busy;clearTimeout(slow);if(wait)hide(wait);if(b){b.classList.remove('busy');if(ok===false){b.classList.remove('shake');void b.offsetWidth;b.classList.add('shake')}}};
/* the check mark on the button, then the dialog closes */
var good=function(then){if(!b||!g)return then();b.classList.remove('busy');b.classList.add('done');setTimeout(function(){b.classList.remove('done');then()},320)};
var fd=new FormData(f);if(b&&b.name)fd.append(b.name,b.value);var q=new URLSearchParams(fd),act=q.get('act'),url=new URL(f.getAttribute('action')||location.href,location.href);
if((f.getAttribute('method')||'get').toLowerCase()!=='post'){if(url.pathname!==location.pathname||bare){return}
ev.preventDefault();[].forEach.call(f.elements,function(i){if(i.name&&!i.value)q.delete(i.name)});if(q.get('n')==='50')q.delete('n');url.search=q;url.hash='';delete f.dataset.dirty;at=url.pathname+url.search;var lv=f.hasAttribute('data-live');if(lv)history.replaceState(null,'',url);soft(url,!lv).finally(done);return}
/* files, sign-in and what restarts the panel go the ordinary way */
if(bare||url.pathname==='/logout'||act==='language'||act==='file'||q.get('fmt')==='wg'){setTimeout(done,act==='file'||q.get('fmt')==='wg'?1500:8000);return}
ev.preventDefault();posting++;busy(true);url.hash='';var g=f.closest('dialog'),fine=true;slow=setTimeout(function(){wait=say('info run',L.working)},2500);
read(url,{method:'POST',body:q}).then(function(x){var doc=x.doc,ts=takeToasts(doc),bad=ts.filter(function(t){return t.classList.contains('bad')});
if(!x.r.redirected){                                   /* the answer itself is the page: codes, QR, commands, a form error */
var c=$('.content',doc),one=$('.note:has(.codes)',c);ts.forEach(function(t){toast(t)});
if(g&&g.hasAttribute('data-remote')){enhance(c);var mb=$('.mdl-b',g);mb.textContent='';$$('form',c).forEach(function(k){k.setAttribute('action',g.getAttribute('data-remote'))});
[].slice.call(c.children).forEach(function(n){mb.appendChild(d.importNode(n,true))});mb.scrollTop=0;sites();return}
if(g)shut(g);delete f.dataset.dirty;result(one?L.codes:$('h1',doc).textContent,one?[one]:[].slice.call($$('.hero p',doc)).concat([].slice.call(c.children)));return}
if(bad.length){if(g)err(g,bad.map(function(t){return $('span',t).textContent}).join(' '));else bad.forEach(function(t){toast(t)});
$$('input[name=code]',f).forEach(function(i){i.value=''});fine=false;return}
delete f.dataset.dirty;
good(function(){if(x.url.pathname!==location.pathname){var to=doc.body.getAttribute('data-at');if(to)x.url.hash=to;ts.forEach(function(t){toast(t)});
history.pushState(null,'',x.url);swap(doc,x.url);return}
if(g&&g.open)shut(g);ts.forEach(function(t){toast(t)});apply(doc);var s=$('.set-sec.on');if(s)part(s)})})
.catch(function(e){if(g&&g.open)err(g,e.message);else say('bad',e.message||L.fail);fine=false})
.finally(function(){posting--;busy(false);done(fine);next()})});

if(!bare){enhance(d.body);tabs();fromHash()}else enhance(d.body);
sites();ipfs();clock();plug();WG.texts();addEventListener('load',function(){next()});
})();
/* the frame: theme, folded menu, phone menu, quick search (⌘K) */
(function(){var d=document,h=d.documentElement,$=function(s,r){return (r||d).querySelector(s)},$$=function(s,r){return [].slice.call((r||d).querySelectorAll(s))};
var side=$('#side'),save=function(k,v){try{v?localStorage.setItem(k,v):localStorage.removeItem(k)}catch(e){}};
/* folded: the names are tooltips */
var tips=function(){var on=h.classList.contains('rail');$$('.nav a').forEach(function(a){if(on)a.title=$('.t',a).textContent;else a.removeAttribute('title')});
$$('.fold').forEach(function(b){b.setAttribute('aria-pressed',on?'true':'false')})};
if(side)tips();
d.addEventListener('click',function(ev){var t=ev.target;
if(t.closest('.theme')){var on=!h.classList.contains('dark'),dev=matchMedia('(prefers-color-scheme:dark)').matches;
h.classList.toggle('dark',on);h.classList.toggle('light',!on);save('vpnadmin-theme',on===dev?'':on?'dark':'light');return}
if(t.closest('.fold')){$('.me').open=false;save('vpnadmin-rail',h.classList.toggle('rail')?'1':'');tips();return}
if(!side)return;
/* the user's menu closes on a click anywhere else */
var me=$('.me[open]');if(me&&!t.closest('.me'))me.open=false;
/* without JS the link opens the menu through :target */
if(t.closest('[data-burger]')){ev.preventDefault();side.classList.toggle('open');return}
if(t.closest('.side-close')){ev.preventDefault();side.classList.remove('open');if(location.hash==='#side')history.replaceState(null,'',location.pathname+location.search);return}
if(side.classList.contains('open')&&!side.contains(t))side.classList.remove('open')},true);
d.addEventListener('keydown',function(ev){var me=ev.key==='Escape'&&$('.me[open]');if(me){me.open=false;$('summary',me).focus()}});
/* quick search: pages, keys, sites, services, locations, users from /api/search (session cookie) */
var dlg=$('dialog.cmd');if(!dlg||!dlg.showModal)return;var q=$('.cmd-q',dlg),ul=$('.cmd-l',dlg),none=$('.cmd-e',dlg),data=null,cur=0,shown=[];
var open1=function(x){dlg.close();WG.go(new URL(x.u,location.href))};
var norm=function(s){return String(s||'').toLowerCase()};
var draw=function(){var v=norm(q.value).trim();shown=(data||[]).filter(function(x){return !v||norm(x.t+' '+(x.d||'')+' '+x.k).indexOf(v)>=0}).slice(0,40);
cur=Math.min(cur,Math.max(0,shown.length-1));ul.textContent='';
shown.forEach(function(x,i){var li=d.createElement('li');li.setAttribute('role','option');if(i===cur)li.className='act';
var b=d.createElement('span');b.textContent=x.t;li.appendChild(b);if(x.d){var m=d.createElement('em');m.textContent=x.d;li.appendChild(m)}
var k=d.createElement('small');k.textContent=x.k;li.appendChild(k);li.addEventListener('click',function(){open1(x)});
li.addEventListener('mousemove',function(){if(cur!==i){cur=i;mark()}});ul.appendChild(li)});none.hidden=shown.length>0||data===null;};
var mark=function(){$$('li',ul).forEach(function(li,i){li.classList.toggle('act',i===cur);if(i===cur)li.scrollIntoView({block:'nearest'})})};
var open=function(){if(dlg.open)return;q.value='';cur=0;data=null;dlg.showModal();q.focus();if(side)side.classList.remove('open');
if(data===null){fetch('/api/search',{credentials:'same-origin'}).then(function(r){if(!r.ok)throw r;return r.json()}).then(function(j){data=j;draw()}).catch(function(){data=[];draw()})}else draw();};
$$('[data-cmd]').forEach(function(b){b.addEventListener('click',open)});
d.addEventListener('keydown',function(ev){if((ev.metaKey||ev.ctrlKey)&&(ev.key==='k'||ev.key==='K')){ev.preventDefault();dlg.open?dlg.close():open();}});
q.addEventListener('input',function(){cur=0;draw()});
q.addEventListener('keydown',function(ev){if(ev.key==='ArrowDown'){ev.preventDefault();if(cur<shown.length-1){cur++;mark()}}
else if(ev.key==='ArrowUp'){ev.preventDefault();if(cur>0){cur--;mark()}}
else if(ev.key==='Enter'&&shown[cur]){ev.preventDefault();open1(shown[cur])}});
dlg.addEventListener('click',function(ev){if(ev.target===dlg)dlg.close()});})();
/* 1.10: passkeys (WebAuthn): sign-in, adding a key, confirming a critical action with a touch.
   Binary fields travel as base64url in ordinary form posts, so CSRF and Origin checks stay the same. */
(function(){var d=document;if(!window.PublicKeyCredential||!navigator.credentials)return;
var b2u=function(b){b=new Uint8Array(b);var s='';for(var i=0;i<b.length;i++)s+=String.fromCharCode(b[i]);
return btoa(s).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'')};
var u2b=function(s){s=s.replace(/-/g,'+').replace(/_/g,'/');while(s.length%4)s+='=';var r=atob(s),b=new Uint8Array(r.length);
for(var i=0;i<r.length;i++)b[i]=r.charCodeAt(i);return b.buffer};
var post=function(url,data){var p=new URLSearchParams();Object.keys(data).forEach(function(k){if(data[k]!=null)p.append(k,data[k])});
return fetch(url,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:p.toString()})
.then(function(r){if(r.redirected){location.href=r.url;return new Promise(function(){})}
return r.json().catch(function(){return {error:'HTTP '+r.status}})})};
var csrf=function(f){var i=(f&&f.querySelector('input[name=csrf]'))||d.querySelector('input[name=csrf]');return i?i.value:''};
var ids=function(l){return (l||[]).map(function(c){return {type:'public-key',id:u2b(c.id)}})};
var get=function(o){var pk={challenge:u2b(o.challenge),rpId:o.rpId,timeout:o.timeout,userVerification:o.userVerification};
if(o.allowCredentials)pk.allowCredentials=ids(o.allowCredentials);return navigator.credentials.get({publicKey:pk})};
var asr=function(c){var r=c.response;return {id:c.id,cdj:b2u(r.clientDataJSON),ad:b2u(r.authenticatorData),sig:b2u(r.signature),
uh:r.userHandle&&r.userHandle.byteLength?b2u(r.userHandle):''}};
var say=function(box,msg){if(box){box.textContent=msg||'';box.hidden=!msg}};
/* a cancelled or timed-out browser prompt is not an error worth a message; InvalidStateError: this device already holds one of the listed keys */
var oops=function(box){return function(e){var n=e&&e.name,l=WG.L||{};say(box,n==='NotAllowedError'?'':n==='InvalidStateError'&&l.wahave||(e&&(e.error||e.message))||'Error')}};
var wl=d.querySelector('[data-wa-login]'),nx=d.querySelector('input[name=next]');
if(wl){wl.hidden=false;var lb=wl.querySelector('[data-wa-login-btn]'),lbox=wl.querySelector('.wa-err');
/* "full": the key is the second factor, login and password go with it */
var full=wl.getAttribute('data-wa-login')==='full',fu=d.getElementById('u'),fp=d.getElementById('p');
lb.addEventListener('click',function(){if(full&&!(fu.reportValidity()&&fp.reportValidity()))return;lb.disabled=true;say(lbox,'');
post('/login/wa/options',{}).then(function(o){if(o.error)throw o;return get(o).then(function(c){var a=asr(c);a.cid=o.cid;
if(nx)a.next=nx.value;if(full){a.user=fu.value;a.password=fp.value}return post('/login/wa',a)})})
.then(function(r){if(r.error)throw r;location.href=r.to||'/'}).catch(oops(lbox)).then(function(){lb.disabled=false})});}
WG.waReg=function(f){var box=f.querySelector('.wa-err');if(f.dataset.busy)return;f.dataset.busy='1';say(box,'');
var code=f.querySelector('input[name=code]');
post('/wa/options',{csrf:csrf(f),kind:'reg',code:code?code.value:''}).then(function(o){if(o.error)throw o;
return navigator.credentials.create({publicKey:{challenge:u2b(o.challenge),rp:o.rp,
user:{id:u2b(o.user.id),name:o.user.name,displayName:o.user.displayName},pubKeyCredParams:o.pubKeyCredParams,timeout:o.timeout,
attestation:o.attestation,authenticatorSelection:o.authenticatorSelection,excludeCredentials:ids(o.excludeCredentials)}})})
.then(function(c){return post('/wa/register',{csrf:csrf(f),name:(f.querySelector('input[name=name]')||{}).value||'',
cdj:b2u(c.response.clientDataJSON),ao:b2u(c.response.attestationObject)})})
.then(function(r){if(r.error)throw r;location.reload()}).catch(oops(box)).then(function(){delete f.dataset.busy;if(code)code.value=''})};
/* "Confirm with a key" next to a code field: a touch counts as a fresh code for a few minutes */
d.addEventListener('click',function(ev){var b=ev.target.closest('[data-wa-confirm]');if(!b||!b.form)return;
var f=b.form,box=f.querySelector('.wa-err');if(!box){box=d.createElement('p');box.className='note bad wa-err';box.hidden=true;
b.parentNode.parentNode.appendChild(box)}b.disabled=true;say(box,'');
post('/wa/options',{csrf:csrf(f),kind:'confirm'}).then(function(o){if(o.error)throw o;return get(o)})
.then(function(c){var a=asr(c);a.csrf=csrf(f);return post('/wa/confirm',a)})
.then(function(r){if(r.to){location.href=WG.login();return}if(r.error)throw r;
[].forEach.call(f.querySelectorAll('input[name=code]'),function(i){i.required=false;i.value='';i.placeholder='✓'});b.classList.add('done');
/* one submit button: send the form right away; several: the user picks the action */
var subs=f.querySelectorAll('button:not([type=button]),input[type=submit]');if(subs.length===1&&f.requestSubmit)f.requestSubmit(subs[0]);})
.catch(oops(box)).then(function(){b.disabled=false})});})();
/* the Access page. Two tables (keys and locations, SSO users) and a check; cells collect changes, the bar at the bottom
   applies them as one JSON batch at /access/apply, which runs `wgctl access apply`. On a phone a table shows one row at a
   time, as a list of switches. Without JS the same tables are a plain form. */
(function(){var ac=null,cur={},small=matchMedia('(max-width:700px)');WG.access=function(){if(ac)ac.abort();var d=document,pend=d.getElementById('acc-pending');if(!pend)return;ac=new AbortController();
var on=function(w,n,f){w.addEventListener(n,f,{signal:ac.signal})};
var $$=function(s,r){return [].slice.call((r||d).querySelectorAll(s))},id=function(x){return d.getElementById(x)},W=JSON.parse(pend.getAttribute('data-w'));
var el=function(n,c,x){var e=d.createElement(n);if(c)e.className=c;if(x!=null)e.textContent=x;return e};
var msg=pend.querySelector('.pending-t'),code=pend.querySelector('input[name=code]'),cw=pend.querySelector('.pend-code'),list=pend.querySelector('.diff'),rst=pend.querySelector('[data-restart]');
var tabs=$$('#acc-tabs [role=tab]'),tb=id('acc-tb'),qi=id('acc-q'),form=d.querySelector('.acc-form'),T=function(){return $$('.matrix')};
var tab=function(){return (tabs.filter(function(a){return a.getAttribute('aria-selected')==='true'})[0]||tabs[0]).getAttribute('data-p').slice(2)};
var url=function(k){var u=new URL(location.href);u.searchParams.set('tab',k);['u','k','s'].forEach(function(x){if(k!=='check')u.searchParams.delete(x)});var q=qi.value.trim();
if(q&&k!=='check')u.searchParams.set('q',q);else u.searchParams.delete('q');return u.pathname+u.search};
tabs.forEach(function(a){a.addEventListener('click',function(ev){ev.preventDefault();var p=a.getAttribute('data-p'),ck=p==='p-check';
tabs.forEach(function(x){x.setAttribute('aria-selected',x===a);x.classList.toggle('on',x===a);id(x.getAttribute('data-p')).hidden=x!==a});
tb.hidden=ck;form.hidden=ck;history.replaceState(null,'',url(p.slice(2)));phone()})});
/* the search works live, like the server does without JS: rows, or columns when no row has the words */
var rowsOf=function(t){return $$('tbody tr[data-q]',t)},heads=function(t){return [].slice.call(t.tHead.rows[0].cells)};
var filt=function(){var q=qi.value.trim().toLowerCase();T().forEach(function(t){
var rows=rowsOf(t),hit=rows.filter(function(r){return !q||r.getAttribute('data-q').indexOf(q)>=0}),cols=null;
if(q&&!hit.length){cols=heads(t).filter(function(h){return h.hasAttribute('data-n')&&h.getAttribute('data-n').indexOf(q)>=0}).map(function(h){return h.cellIndex});if(cols.length)hit=rows;}
rows.forEach(function(r){r.hidden=hit.indexOf(r)<0});
[t.tHead.rows[0]].concat(rows).forEach(function(r){[].slice.call(r.cells).forEach(function(c,i){if(i)c.hidden=!!(cols&&cols.length&&cols.indexOf(i)<0)})});
[].slice.call(t.tBodies).forEach(function(b){b.hidden=!rowsOf(b).some(function(r){return !r.hidden})});
t.closest('.scroll').previousElementSibling.hidden=hit.length>0});phone()};
on(tb,'submit',function(ev){ev.preventDefault();filt()});
on(qi,'input',function(){filt();history.replaceState(null,'',url(tab()))});
/* changes: what differs from data-was */
var was=function(i){return i.getAttribute('data-was')==='1'},flags=function(td){return $$('.uc input',td)},sel=function(td){return td.querySelector('select')};
var cells=function(){return $$('.matrix input[name=on]').filter(function(i){return !i.disabled&&i.checked!==was(i)})};
var grants=function(){return $$('.matrix td.u').filter(function(td){var s=sel(td);return s.value!==s.getAttribute('data-was')||s.value==='own'&&flags(td).some(function(c){return c.checked!==was(c)})})};
var colOf=function(td){return td.closest('table').tHead.rows[0].cells[td.cellIndex]};
var picked=function(td,old){return flags(td).filter(function(c){return old?was(c):c.checked}).map(function(c){return c.value})};
var words=function(td,old){var s=sel(td),v=old?s.getAttribute('data-was'):s.value;return v==='own'?picked(td,old).join(', '):v?W.profile:W.none};
var back=function(td){sel(td).value=sel(td).getAttribute('data-was');flags(td).forEach(function(c){c.checked=was(c)})};
var item=function(sign,label,text,undo){var li=el('li',{'+':'add','−':'rm','↻':'mod'}[sign]),b=el('div'),x=el('button','x','×');
b.appendChild(el('b','',label));b.appendChild(el('br'));b.appendChild(d.createTextNode(text));
x.type='button';x.setAttribute('aria-label',W.undo+': '+label);x.addEventListener('click',function(){undo();draw()});
li.appendChild(el('span','sg',sign));li.appendChild(b);li.appendChild(x);list.appendChild(li)};
var draw=function(){list.textContent='';
/* an application open to everyone who signed in: single users are chosen after that is taken away */
$$('tr[data-star] input[name=on]').forEach(function(star){var i=star.closest('td').cellIndex;$$('tbody tr[data-q]:not([data-star])',star.closest('table')).forEach(function(r){
var c=r.cells[i].querySelector('input[name=on]');if(c){c.disabled=star.checked;if(star.checked)c.checked=was(c)}})});
var cs=cells(),gs=grants(),app=false,sum=[];
var hot=new Set(cs.map(function(i){return i.closest('td')}).concat(gs));
/* a big hub has thousands of cells: only what differs is written, so that a click never lays the whole table out again */
$$('.matrix td.changed').forEach(function(td){if(!hot.has(td))td.classList.remove('changed')});hot.forEach(function(td){td.classList.add('changed')});
$$('.matrix td.u').forEach(function(td){var b=td.querySelector('.ub'),v=sel(td).value,via=b.getAttribute('data-via'),x=v||!via?words(td):via;
if(b.textContent!==x)b.textContent=x;b.classList.toggle('on',!!v);b.classList.toggle('via',!v&&!!via);x=b.getAttribute('data-l')+': '+x;if(b.getAttribute('aria-label')!==x)b.setAttribute('aria-label',x)});
cs.forEach(function(i){if(i.value.indexOf('user|')===0)app=true;var l=i.getAttribute('aria-label'),x=i.checked?W.open:W.close;sum.push(l+': '+x);item(i.checked?'+':'−',l,x,function(){i.checked=was(i)})});
gs.forEach(function(td){var s=sel(td),l=s.getAttribute('aria-label');if(colOf(td).hasAttribute('data-app'))app=true;sum.push(l+': '+words(td));
item(!s.value?'−':s.getAttribute('data-was')?'↻':'+',l,words(td,true)+' → '+words(td),function(){back(td)})});
var n=sum.length;pend.hidden=!n;rst.hidden=!app;msg.hidden=true;id('acc-n').textContent=W.n.replace('{0}',n);
id('acc-sum').textContent=sum.slice(0,2).join('; ')+(n>2?' '+W.more.replace('{0}',n-2):'');
if(!n){cw.hidden=true;code.value='';pend.querySelector('details').open=false}};
on(d,'change',function(ev){if(ev.target.closest('.matrix'))draw()});
/* a phone: the row that is chosen above the list, its cells under the places of the sites */
var phone=function(){$$('.acc-pick,.matrix .cp,.matrix .cl').forEach(function(x){x.remove()});T().forEach(function(t){var rows=rowsOf(t),live=rows.filter(function(r){return !r.hidden}),k=t.id;
rows.forEach(function(r){r.classList.remove('cur')});if(!small.matches||!live.length)return;
var r=live.filter(function(x){return x.getAttribute('data-q')===cur[k]})[0]||live[0];cur[k]=r.getAttribute('data-q');r.classList.add('cur');
var box=el('div','acc-pick'),s=el('select');s.setAttribute('aria-label',W.who);[].slice.call(t.tBodies).forEach(function(b){var g=el('optgroup');g.label=b.getAttribute('data-g');
rowsOf(b).forEach(function(x){if(x.hidden)return;var o=el('option','',x.getAttribute('data-t'));o.value=x.getAttribute('data-q');g.appendChild(o)});if(g.children.length)s.appendChild(g)});
s.value=cur[k];s.addEventListener('change',function(){cur[k]=s.value;phone()});box.appendChild(s);
t.closest('.scroll').before(box);var place=null;
[].slice.call(r.cells).forEach(function(td,i){if(!i||td.hidden)return;var h=heads(t)[i],c=td.querySelector('.cell'),p=h.getAttribute('data-place'),l=el('span','cl'),why=c.getAttribute('data-why')||c.title||(k==='m-keys'&&h.hasAttribute('data-sso')?W.sso:'');
l.appendChild(el('b','',h.getAttribute('data-n')));if(why)l.appendChild(el('small','',why));td.prepend(l);if(p!==place){td.prepend(el('span','cp',p));place=p}})})};
on(small,'change',phone);
/* the window with the groups of one user on one site */
on(d,'click',function(ev){var b=ev.target.closest('.ub');if(!b)return;var td=b.closest('td'),tr=td.closest('tr'),s=sel(td),g=WG.box(b.getAttribute('data-l'),id('g-tpl').content.firstElementChild);
var q=function(x){return g.querySelector(x)},tg=q('.togs'),out=q('code'),ok=q('[data-ok]'),mode=function(){return g.querySelector('input[name=gm]:checked').value},got=function(){return $$('.togs input:checked',g).map(function(i){return i.value})};
flags(td).forEach(function(c){var l=el('label','tog'),i=el('input');i.type='checkbox';i.value=c.value;i.checked=c.checked;l.appendChild(i);l.appendChild(el('span','',c.value));tg.appendChild(l)});
$$('input[name=gm]',g).forEach(function(i){i.checked=i.value===(s.value||'own')});
var show=function(){var m=mode(),x=got(),p=tr.getAttribute('data-prof');q('.gw-g').hidden=m!=='own';q('.gw-r').hidden=!m;ok.disabled=m==='own'&&!x.length;
out.textContent=m==='profile'?p?'Remote-Groups: '+p:W.each:x.length?'Remote-Groups: '+x.join(','):W.nogroup;
q('.gw-a').hidden=!(m==='own'?x.indexOf('admin')>=0:m&&(','+(p||'')+',').indexOf(',admin,')>=0)};
g.addEventListener('change',show);show();
ok.addEventListener('click',function(){var x=got();s.value=mode();if(s.value==='own')flags(td).forEach(function(c){c.checked=x.indexOf(c.value)>=0});g.close();draw();b.focus({preventScroll:true})})});
var batch=function(){var b={},put=function(part,name,k,v){var p=b[part]=b[part]||{},o=p[name]=p[name]||{};(o[k]=o[k]||[]).push(v)};
cells().forEach(function(i){var x=i.value.split('|'),on=i.checked;
if(x[2]!=='s')put(x[2]==='t'?'services':'apps',x[3],on?'add':'rm',x[1]);else put(x[0]==='key'?'keys':'locations',x[1],on?'grant':'deny',x[3]);});
grants().forEach(function(td){var s=sel(td),x=s.name.slice(2).split('|'),sp=b.sites=b.sites||{},o=sp[x[1]]=sp[x[1]]||{};
if(!s.value){(o.revoke=o.revoke||[]).push(x[0]);return}
(o.grant=o.grant||{})[x[0]]=s.value==='own'?{groups:picked(td)}:{role:'profile'}});
return b};
pend.querySelector('[data-undo]').addEventListener('click',function(){$$('.matrix input[name=on]').forEach(function(i){i.checked=was(i)});$$('.matrix td.u').forEach(back);draw()});
/* after saving, the page is read again and every changed cell is compared with what the hub now has */
var wanted=function(){return cells().map(function(i){return {l:i.getAttribute('aria-label'),f:'input',n:'value',k:i.value,v:i.checked?'1':'0'}})
.concat(grants().map(function(td){var s=sel(td);return {l:s.getAttribute('aria-label'),f:'select',n:'name',k:s.name,v:s.value,g:s.value==='own'?picked(td).sort().join():null}}))};
var check=function(want){return fetch('/access',{credentials:'same-origin',cache:'no-store'}).then(function(r){if(!r.ok||r.redirected)throw 0;return r.text()}).then(function(h){
var t=new DOMParser().parseFromString(h,'text/html').querySelector('.acc-form');if(!t)throw 0;
var bad=want.filter(function(w){var x=$$('.matrix '+w.f,t).filter(function(e){return e.getAttribute(w.n)===w.k})[0];if(!x)return w.v!=='0'&&w.v!=='';if((x.getAttribute('data-was')||'')!==w.v)return true;
return w.g!=null&&picked(x.closest('td'),true).sort().join()!==w.g});
if(bad.length)WG.say('bad',WG.L.differs.replace('{0}',bad.map(function(w){return w.l}).join('; ')));else WG.say('ok',WG.L.checked.replace('{0}',want.length))})
.catch(function(){WG.say('warn',WG.L.unchecked)})};
var ap=pend.querySelector('[data-apply]'),fail=function(text){msg.textContent=text;msg.hidden=false;ap.disabled=false;ap.classList.remove('busy')};
ap.addEventListener('click',function(){if(ap.disabled)return;ap.disabled=true;ap.classList.add('busy');msg.hidden=true;var want=wanted();
fetch('/access/apply',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},
body:JSON.stringify({csrf:pend.getAttribute('data-csrf'),batch:batch(),code:code.value.trim()})})
.then(function(r){return r.json()}).then(function(j){if(j.ok){code.value='';return check(want).then(function(){ap.disabled=false;ap.classList.remove('busy');pend.hidden=true;WG.refresh(true)})}
fail(j.error);if(j.need_code){cw.hidden=false;code.focus();}})
.catch(function(){fail(W.fail)});});
pend.addEventListener('submit',function(ev){ev.preventDefault();delete pend.dataset.busy;ap.click();});
on(window,'beforeunload',function(ev){if(!pend.hidden&&!ap.disabled){ev.preventDefault();ev.returnValue='';}});
/* "check access": a new answer on every choice */
on(d,'change',function(ev){var f=ev.target.closest('form[data-auto]');if(f)f.requestSubmit();});
on(d,'wg:live',function(){if(!pend.isConnected){ac.abort();return}phone();draw()});
phone();draw()};WG.access()})();
/* 1.16: the logo of the sign-in page: shrunk here to a PNG of at most 256 px, so the form stays small */
document.addEventListener('change',function(ev){var f=ev.target.closest('form.look');if(!f)return;var own=f.querySelector('[data-own]'),out=f.querySelector('[name=logo_png]');
if(ev.target.name==='logo')own.hidden=ev.target.value!=='own';if(ev.target.type!=='file'||!ev.target.files[0])return;out.value='';
createImageBitmap(ev.target.files[0]).then(function(b){[256,160,96].some(function(max){var k=Math.min(1,max/Math.max(b.width,b.height)),c=document.createElement('canvas');
c.width=Math.max(16,Math.round(b.width*k));c.height=Math.max(16,Math.round(b.height*k));c.getContext('2d').drawImage(b,0,0,c.width,c.height);
out.value=c.toDataURL('image/png').split(',')[1];return out.value.length<42000})}).catch(function(){ev.target.value=''})});
/* 1.14: charts. The server sends the numbers (data-chart); drawing, crosshair, zoom and hiding a series happen here.
   Without JS the page shows the server's SVG instead. */
(function(){var d=document,NS='http://www.w3.org/2000/svg',L=WG.L;
var $$=function(s,r){return [].slice.call((r||d).querySelectorAll(s))};
var s=function(p,tag,at,text){var x=d.createElementNS(NS,tag);Object.keys(at).forEach(function(k){x.setAttribute(k,at[k])});if(text!=null)x.textContent=text;p.appendChild(x);return x};
var n=function(p,tag,cls,text){var x=d.createElement(tag);if(cls)x.className=cls;if(text!=null)x.textContent=text;if(p)p.appendChild(x);return x};
var FMT={bytes:function(v){var u=['B','KiB','MiB','GiB','TiB'],i=0;while(v>=1024&&i<4){v/=1024;i++}return (i?v.toFixed(1):Math.round(v))+' '+u[i]},
ms:function(v){return Math.round(v)+' '+L.ms},pct:function(v){return Math.round(v)+'%'},int:function(v){return String(Math.round(v*10)/10).replace(/\B(?=(\d{3})+$)/g,'\u00a0')},f2:function(v){return v.toFixed(2)}};
var nice=function(v){if(v<=0)return 1;var e=Math.pow(10,Math.floor(Math.log10(v)));return [1,2,2.5,5,10].filter(function(m){return v<=m*e})[0]*e||10*e};
/* seconds between UTC and the hub's time zone, so the axis has round hours and days */
var zone=function(ts,tz){try{var o={};new Intl.DateTimeFormat('en-US',{timeZone:tz,hourCycle:'h23',year:'numeric',month:'numeric',day:'numeric',hour:'numeric',minute:'numeric'}).formatToParts(ts*1000).forEach(function(p){o[p.type]=+p.value});
return Date.UTC(o.year,o.month-1,o.day,o.hour,o.minute)/1000-Math.floor(ts/60)*60}catch(e){return 0}};
var tip=n(d.body,'div','ctip');tip.hidden=true;
var place=function(x,y){tip.hidden=false;var w=tip.offsetWidth,hh=tip.offsetHeight;tip.style.left=Math.max(8,Math.min(innerWidth-w-8,x+14+w>innerWidth?x-w-14:x+14))+'px';tip.style.top=Math.max(8,y-hh-12)+'px'};
var all=[];
var make=function(root){var c={root:root,off:{},zoom:null};
var time=function(ts,long){var o=(long&&!c.data.days)||c.data.range==='24h'?{hour:'2-digit',minute:'2-digit'}:{day:'2-digit',month:'2-digit'};if(long&&!c.data.days){o.day='2-digit';o.month='2-digit'}
try{return new Intl.DateTimeFormat('uk-UA',Object.assign({timeZone:c.data.tz},o)).format(ts*1000)}catch(e){return new Date(ts*1000).toLocaleString()}};
var shift=function(ts){return zone(ts,c.data.tz)};
c.draw=function(soft){var q=c.data,W=root.clientWidth;if(!W)return;c.w=W;var H=190,x0=62,x1=W-8,y0=12,y1=H-26,st=q.step,f=FMT[q.fmt]||String;
var a=c.zoom?c.zoom[0]:q.from,b=c.zoom?c.zoom[1]:q.from+q.n*st,X=function(t){return x0+(t-a)/(b-a)*(x1-x0)};
var ser=q.series.filter(function(z){return !c.off[z.k]}),inb=function(t){return t>=a&&t<b},top=0;
if(q.kind==='bars'){var sum={};ser.forEach(function(z){z.p.forEach(function(p){if(inb(p[0]))sum[p[0]]=(sum[p[0]]||0)+p[1]})});Object.keys(sum).forEach(function(k){top=Math.max(top,sum[k])})}
else ser.forEach(function(z){z.p.forEach(function(p){if(inb(p[0]))top=Math.max(top,p[1])})});
top=nice(top);var Y=function(v){return y1-(y1-y0)*Math.min(v,top)/top};
root.textContent='';var hd=n(root,'div','ch-h');
q.series.forEach(function(z){var e=q.series.length>1?n(hd,'button','ch-k'):n(hd,'span','ch-k');if(q.series.length>1){e.type='button';e.setAttribute('aria-pressed',c.off[z.k]?'false':'true');
e.addEventListener('click',function(){if(!c.off[z.k]&&ser.length<2)return;c.off[z.k]=!c.off[z.k];c.draw()})}
n(e,'i',z.c);n(e,'span','',z.t);var v=z.p.filter(function(p){return inb(p[0])}).map(function(p){return p[1]});
if(v.length){var avg=v.reduce(function(x,y){return x+y},0);n(e,'b','',q.kind==='bars'?f(avg):f(v[v.length-1]));
n(e,'small','',q.kind==='bars'?L.total:L.now+' · '+L.min+' '+f(Math.min.apply(0,v))+' · '+L.avg+' '+f(avg/v.length)+' · '+L.max+' '+f(Math.max.apply(0,v)))}
else n(e,'small','',L.nodata)});
if(c.zoom){var r=n(hd,'button','btn ch-r',L.reset);r.type='button';r.setAttribute('data-variant','outline');r.setAttribute('data-size','sm');r.addEventListener('click',function(){c.zoom=null;c.draw()})}
var v=d.createElementNS(NS,'svg');v.setAttribute('viewBox','0 0 '+W+' '+H);v.setAttribute('class','ch-svg'+(soft?'':' in'));v.setAttribute('tabindex','0');v.setAttribute('role','img');
v.setAttribute('aria-label',q.series.map(function(z){return z.t}).join(', '));root.appendChild(v);
[0,.5,1].forEach(function(k){var y=Y(top*k);s(v,'line',{'class':'gl',x1:x0,x2:x1,y1:y,y2:y});s(v,'text',{'class':'ax',x:x0-8,y:y+4,'text-anchor':'end'},f(top*k))});
var off=shift(a),tk=[300,600,900,1800,3600,7200,10800,14400,21600,43200,86400,172800,432000,604800,1209600,2592000].filter(function(k){return (b-a)/k<=Math.max(2,Math.min(8,W/95))})[0]||5184000;
for(var t=Math.ceil((a+off)/tk)*tk-off;t<b;t+=tk){if(X(t)<x0+14||X(t)>x1-14)continue;s(v,'text',{'class':'ax',x:X(t),y:H-6,'text-anchor':'middle'},time(q.days?t+7200:t,c.zoom&&q.range!=='24h'))}
var bw=(x1-x0)/((b-a)/st),base={};
ser.forEach(function(z){if(q.kind==='bars')z.p.forEach(function(p){if(!inb(p[0])||p[1]<=0)return;var hh=Math.max(1.5,(y1-y0)*p[1]/top),y=(base[p[0]]||y1)-hh;base[p[0]]=y-1;
s(v,'rect',{'class':z.c,x:X(p[0])+.5,y:y,width:Math.max(1,bw-1.5),height:hh,rx:Math.min(3,bw/3)})});
else{var path='',prev=null;z.p.forEach(function(p){if(!inb(p[0]))return;path+=(prev===null||p[0]-prev>2*st?'M':'L')+X(p[0]+st/2).toFixed(1)+' '+Y(p[1]).toFixed(1);prev=p[0]});if(path)s(v,'path',{'class':'cl '+z.c,d:path})}});
var sel=s(v,'rect',{'class':'ch-sel',y:y0,height:y1-y0,x:0,width:0}),line=s(v,'line',{'class':'ch-x',y1:y0,y2:y1,x1:-9,x2:-9}),dots=ser.map(function(z){return s(v,'circle',{'class':'ch-d '+z.c,r:4,cx:-9,cy:-9})});
var at=function(ev){var r=v.getBoundingClientRect();return a+((ev.clientX-r.left)/r.width*W-x0)/(x1-x0)*(b-a)};
var bucket=function(t){return q.from+Math.floor((Math.max(a,Math.min(b-1,t))-q.from)/st)*st};
c.cross=function(t){if(t===null||t<a||t>=b){line.setAttribute('x1',-9);line.setAttribute('x2',-9);dots.forEach(function(o){o.setAttribute('cx',-9)});return}
var x=X(t+st/2);line.setAttribute('x1',x);line.setAttribute('x2',x);
ser.forEach(function(z,i){var p=z.p.filter(function(p){return p[0]===t})[0];dots[i].setAttribute('cx',p&&q.kind!=='bars'?x:-9);if(p)dots[i].setAttribute('cy',Y(p[1]))})};
var hover=function(t,x,y){all.forEach(function(o){if(o.data.from===q.from&&o.data.step===st&&o.cross)o.cross(t)});c.at=t;
tip.textContent='';n(tip,'div','ctip-t',time(q.days?t+43200:t,true)+(q.days>1?' – '+time(t+43200+(q.days-1)*86400):''));ser.forEach(function(z){var p=z.p.filter(function(p){return p[0]===t})[0],r=n(tip,'div','ctip-r');n(r,'i',z.c);n(r,'b','',p?f(p[1]):q.kind==='bars'?f(0):'–');n(r,'span','',z.t)});place(x,y)};
var clear=function(){tip.hidden=true;c.at=null;all.forEach(function(o){if(o.cross)o.cross(null)})};
var from=null;
v.addEventListener('pointerdown',function(ev){if(ev.pointerType==='mouse'&&!ev.button){from=at(ev);v.setPointerCapture(ev.pointerId)}});
v.addEventListener('pointermove',function(ev){var t=at(ev);if(from!==null){var l=Math.max(a,Math.min(from,t)),r=Math.min(b,Math.max(from,t));sel.setAttribute('x',X(l));sel.setAttribute('width',Math.max(0,X(r)-X(l)))}
hover(bucket(t),ev.clientX,ev.clientY)});
v.addEventListener('pointerup',function(ev){if(from===null)return;var t=at(ev),l=bucket(Math.min(from,t)),r=bucket(Math.max(from,t))+st;from=null;sel.setAttribute('width',0);if(r-l>=4*st){c.zoom=[l,r];clear();c.draw()}});
v.addEventListener('pointercancel',function(){from=null;sel.setAttribute('width',0)});
v.addEventListener('dblclick',function(){if(c.zoom){c.zoom=null;c.draw()}});
v.addEventListener('pointerleave',function(){if(from===null)clear()});v.addEventListener('blur',clear);
v.addEventListener('keydown',function(ev){if(ev.key==='Escape'){if(c.zoom){c.zoom=null;c.draw()}clear();return}var k=ev.key==='ArrowLeft'?-1:ev.key==='ArrowRight'?1:0;if(!k)return;ev.preventDefault();
var t=Math.max(a,Math.min(b-st,(c.at==null?bucket(b-1):c.at+k*st))),r=v.getBoundingClientRect();hover(t,r.left+X(t)/W*r.width,r.top+40)});
c.busy=function(){return from!==null||c.at!=null}};
return c};
var ro=window.ResizeObserver?new ResizeObserver(function(es){es.forEach(function(e){var c=e.target._chart;if(c&&Math.abs((c.w||0)-e.target.clientWidth)>1)c.draw(true)})}):null;
WG.charts=function(){$$('[data-chart]').forEach(function(r){var raw=r.getAttribute('data-chart'),c=r._chart;
if(c&&c.raw===raw&&r.firstChild)return;if(!c){c=r._chart=make(r);all.push(c);if(ro)ro.observe(r)}
if(c.busy&&c.busy())return;                           /* do not redraw under the pointer: the next refresh will */
var o=c.data;c.raw=raw;c.data=JSON.parse(raw);if(o&&(o.range!==c.data.range))c.zoom=null;c.draw(!!o&&o.range===c.data.range)});
all=all.filter(function(c){return c.root.isConnected})};
/* availability strips: the same tooltip for every segment */
d.addEventListener('pointerover',function(ev){var x=ev.target.closest&&ev.target.closest('.sc');if(!x)return;var t=x.querySelector('title');if(t){x.setAttribute('data-tip',t.textContent);t.remove()}
tip.textContent='';n(tip,'div','ctip-t',x.getAttribute('data-tip')||'');var r=x.getBoundingClientRect();place(r.left+r.width/2,r.top)});
d.addEventListener('pointerout',function(ev){if(ev.target.closest&&ev.target.closest('.sc'))tip.hidden=true});
WG.charts();})();
/* a redirect to the sign-in page keeps the part after # of the page to return to only in the address */
(function(){var n=document.querySelector('.login input[name=next]'),h=location.hash;if(!n||h.length<2||n.value.indexOf('#')>=0)return;
n.value+=h;[].forEach.call(document.querySelectorAll('.login a.ln-a'),function(a){a.hash=h})})();
/* 1.18: the session ends on the page too, also in a background tab and when the VPN tunnel is gone. The page asks the
   server how long the session has; asking prolongs it only while somebody works here (another tab may do that as well). */
(function(){var d=document,L=WG.L||{};if(!d.body.hasAttribute('data-live'))return;
var end=0,limit=false,fails=0,since=0,busy=false,gone=false,leaving=false,timer,g=null,title='';
var csrf=(d.querySelector('input[name=csrf]')||{}).value||'';
var ask=function(url,opt){var c=new AbortController(),t=setTimeout(function(){c.abort()},8000);
return fetch(url,Object.assign({credentials:'same-origin',cache:'no-store',signal:c.signal},opt)).finally(function(){clearTimeout(t)})};
var out=function(){gone=true;clearTimeout(timer);d.documentElement.classList.add('locked');location.replace(WG.login())};
/* no hub: the data leaves the page now, the sign-in page opens when the tunnel works again */
var lost=function(){if(gone)return;gone=true;d.dispatchEvent(new Event('wg:lost'));clearTimeout(timer);var b=d.body;[].slice.call(d.querySelectorAll('dialog[open]')).forEach(function(x){x.close()});
b.textContent='';b.className='bare';b.removeAttribute('data-live');d.title=L.lost;d.documentElement.classList.remove('locked');
var w=d.createElement('div'),p=d.createElement('div'),h=d.createElement('h2'),q=d.createElement('p');w.className='login';p.className='panel';
h.textContent=L.lost;q.textContent=L.lost2;p.setAttribute('role','alert');var k=d.createElement('button');k.type='button';k.className='btn';k.textContent=L.retry;p.appendChild(h);p.appendChild(q);p.appendChild(k);w.appendChild(p);b.appendChild(w);
/* outside the VPN the hub drops every request, and the browser logs each one as an error: ask rarely, only while the page is
   seen, stop after eight tries; coming back to the tab, a new network and the button ask again */
var n=0,again,asking=false;
var back=function(){if(asking)return;asking=true;clearTimeout(again);k.classList.add('busy');ask('/logout',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({csrf:csrf,why:'tunnel'}).toString()})
.then(function(r){if(r.status>=500)throw r;location.replace(WG.login())}).catch(function(){asking=false;k.classList.remove('busy');if(++n<8&&!d.hidden)again=setTimeout(back,Math.min(60000,1500*Math.pow(2,n)))})};
k.addEventListener('click',back);addEventListener('online',function(){n=0;back()});addEventListener('focus',back);
d.addEventListener('visibilitychange',function(){if(d.hidden)clearTimeout(again);else back()});if(!d.hidden)back()};
var plan=function(ms){clearTimeout(timer);if(!gone)timer=setTimeout(beat,ms)};
var beat=function(stay){if(busy||gone)return;busy=true;clearTimeout(timer);
ask('/api/session',{headers:{'X-Refresh':stay===true||(!d.hidden&&!WG.idle())?'active':'idle'}}).then(function(r){
if(r.status===401){out();return}
if(!r.ok)return;                                     /* the panel restarts: the hub itself is there */
return r.json().then(function(j){limit=j.max<=j.idle;end=Date.now()+Math.min(j.idle,j.max)*1000;d.documentElement.classList.remove('locked')})})
.then(function(){fails=0},function(){if(leaving)return;if(!fails++)since=Date.now();
if((fails>3&&Date.now()-since>15000)||(end&&Date.now()>end))lost()})
.then(function(){busy=false;tick();plan(fails?4000:g?5000:15000)})};
var tick=function(){if(gone||!end)return;var left=Math.ceil((end-Date.now())/1000);
if(left>60){if(g){g.close();g.remove();g=null;d.title=title}return}
if(left<=0){if(!busy)beat();return}
if(!window.HTMLDialogElement)return;
if(!g){title=d.title;g=d.createElement('dialog');g.className='mdl mdl-s';g.setAttribute('aria-label',L.soon);
var h=d.createElement('div'),b=d.createElement('div'),t=d.createElement('h2'),p=d.createElement('p');h.className='mdl-h';b.className='mdl-b';t.textContent=L.soon;
h.appendChild(t);b.appendChild(p);g._p=p;if(!limit){var k=d.createElement('button');k.type='button';k.className='btn';k.textContent=L.stay;
k.addEventListener('click',function(){beat(true)});b.appendChild(k)}
g.addEventListener('cancel',function(ev){ev.preventDefault();if(!limit)beat(true)});g.appendChild(h);g.appendChild(b);d.body.appendChild(g);g.showModal()}
g._p.textContent=(limit?L.limit:L.idle).replace('%s',left);d.title='('+left+') '+title};
setInterval(tick,1000);
/* back to the tab after its time was over: nothing is shown until the server answers */
var see=function(){if(d.hidden||gone)return;if(end&&Date.now()>end)d.documentElement.classList.add('locked');beat()};
d.addEventListener('visibilitychange',see);addEventListener('pageshow',function(ev){leaving=false;if(ev.persisted)see()});
addEventListener('online',function(){beat()});addEventListener('offline',function(){beat()});
d.addEventListener('wg:bye',function(){beat()});addEventListener('pagehide',function(){leaving=true});beat();})();
