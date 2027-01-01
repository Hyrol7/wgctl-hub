/* The map of networks on the overview: who is in which network, what the rules allow and how much goes along them.
   The server gives the data (data-net) and does every change; here it is only drawn. Without networks nothing runs. */
(function(){
var d=document,h=d.documentElement,$=function(s,r){return (r||d).querySelector(s)},$$=function(s,r){return [].slice.call((r||d).querySelectorAll(s))};
if(!window.WG||!WG.speed)return;
var M=null,raw='',W={},box=null,low=null,week=null,day=null,asked={};
var view='net',per=0,nets=[],sel='',rule=0,mode='',to='',q='',flt='all',full=false,open=false,port='';
try{var was=JSON.parse(localStorage.getItem('vpnadmin-map')||'{}');if(was.v==='orb')view='orb';if(was.p===1)per=1}catch(e){}
var esc=function(s){return String(s).replace(/[&<>"']/g,function(c){return '&#'+c.charCodeAt(0)+';'})};
var put=function(s,a,b){return s.replace('{0}',function(){return a}).replace('{1}',function(){return b})};
var phone=matchMedia('(max-width:760px)'),cut=function(t,n){return t.length<=n?t:t.slice(0,n-1)+'…'};
var base=function(w){return w.split('/')[0]},has=function(o,k){return Object.prototype.hasOwnProperty.call(o,k)};
var nets_=function(k){return M.nets.filter(function(n){return n.m.indexOf(k)>=0})},netOf=function(n){return M.nets.filter(function(x){return x.n===n})[0]};
/* a colour for each network; from the sixth on they are told apart by name alone */
var tint=function(r){if(r.n!==r.m)return 'nx';var i=M.nets.indexOf(netOf(r.n));return i<5?'n'+(i+1):'n0'},hue=function(n){return tint({n:n,m:n})};
var nm=function(w){if(w==='*')return W.every;var b=base(w),n=M.nodes[b];if(!n)return w;if(w===b)return n.t;var v=n.devs.filter(function(x){return x[0]===w})[0];return v?v[1]:w};

/* ---- traffic: bytes a second now, or the sum of a day or a week ---- */
var store=function(){return per===2?week:M.tr},of=function(r){if(per){var x=(store()||{rules:{}}).rules||{};x=x[r.id];return x?x.a+x.b:0}
var s=!r.off&&WG.on()&&WG.speed('r/'+r.id);return s?s[0]+s[1]:0};
var total=function(l){return l.reduce(function(a,r){return a+of(r)},0)};
var words=function(v){if(!per)return WG.on()?WG.unit(v):'-';if(per===2&&!week)return '…';return WG.unit(v).replace(WG.L.ps,'')};
var ofNet=function(n){return M.rules.filter(function(r){return r.n===n&&r.m===n})},joins=function(){return M.rules.filter(function(r){return r.n!==r.m})};
/* the lines of the charts, and all of a week, come only when somebody looks at them */
var readMore=function(){var k=per;if(!k||Date.now()-(asked[k]||0)<120000)return;asked[k]=Date.now();
fetch('/api/traffic?r='+(k===2?'7d':'24h'),{credentials:'same-origin'}).then(function(r){if(!r.ok||r.redirected)throw r;return r.json()}).then(function(v){if(!v)throw v;if(k===2)week=v;else day=v;if(M)draw()})
.catch(function(){asked[k]=0;if(k===2&&per===2&&!week){per=1;draw();WG.say('bad',W.fail)}})};

/* ---- what is shown ---- */
var about=function(r,k){return base(r.f)===k||base(r.t)===k||r.f==='*'&&inNet(k,r.n)||r.t==='*'&&inNet(k,r.m)},inNet=function(k,n){var x=netOf(n);return !!x&&x.m.indexOf(k)>=0};
var shown=function(){return M.rules.filter(function(r){return sel?about(r,sel):!nets.length||nets.indexOf(r.n)>=0||nets.indexOf(r.m)>=0||nets.indexOf('*')>=0&&r.n!==r.m})};
var fits=function(k){var n=M.nodes[k];return (!q||(n.t+' '+n.s+' '+k).toLowerCase().indexOf(q)>=0)&&(flt==='all'||flt==='on'&&n.on||flt==='warn'&&n.w.length>0||flt==='none'&&!nets_(k).length)};
/* one arrow for all rules between the same two places */
var edges=function(l){var o={},out=[];l.forEach(function(r){var a=r.f==='*'?'*'+r.n:base(r.f),b=r.t==='*'?'*'+r.m:base(r.t);if(a===b&&r.n===r.m)return;
var k=[a,b].sort().join('|')+'|'+[r.n,r.m].sort().join('|'),x=o[k];if(!x){x=o[k]={a:a,b:b,an:r.n,bn:r.m,c:tint(r),l:[],fw:0,bk:0,off:1};out.push(x)}
x.l.push(r);if(!r.off)x.off=0;if(r.b)x.fw=x.bk=1;else if(a===x.a)x.fw=1;else x.bk=1});return out};
var NS='http://www.w3.org/2000/svg',COL=['n0','n1','n2','n3','n4','n5','nx'];
var defs=function(){return '<defs>'+COL.map(function(c){return '<marker id="nm-'+c+'" class="'+c+'" viewBox="0 0 8 8" refX="7" refY="4" markerUnits="userSpaceOnUse" markerWidth="13" markerHeight="13" orient="auto-start-reverse"><path d="M0 0L8 4L0 8z"/></marker>'}).join('')+'</defs>'};
var clip=function(x,y,tx,ty,bw,bh){var dx=tx-x,dy=ty-y,f=Math.min((bw/2+6)/Math.max(Math.abs(dx),.001),(bh/2+6)/Math.max(Math.abs(dy),.001),1);return [x+dx*f,y+dy*f]};
/* an arrow from box a to box b ([x, y, width, height]) bent towards c */
var arrow=function(x,a,b,c,named){var s=clip(a[0],a[1],c[0],c[1],a[2],a[3]),e=clip(b[0],b[1],c[0],c[1],b[2],b[3]),r=function(v){return Math.round(v)},D='M'+r(s[0])+' '+r(s[1])+'Q'+r(c[0])+' '+r(c[1])+' '+r(e[0])+' '+r(e[1]);
var ids=x.l.map(function(z){return z.id}).join(' '),on=x.l.some(function(z){return z.id===rule}),sum=x.l.filter(function(z){return !z.al}).map(function(z){return z.id}).join(' '),m=[(s[0]+2*c[0]+e[0])/4,(s[1]+2*c[1]+e[1])/4];
return '<g class="'+(x.off?'paus':'')+'"><path class="ar '+x.c+(on?' pk':'')+'" d="'+D+'" data-e="'+sum+'"'+(x.fw?' marker-end="url(#nm-'+x.c+')"':'')+(x.bk?' marker-start="url(#nm-'+x.c+')"':'')+'/>'+
(named&&sum?'<text class="lb" x="'+r(m[0])+'" y="'+r(m[1]+(Math.abs(s[1]-e[1])<20?-9:4))+'" data-sum="'+sum+'"></text>':'')+
'<path class="ht2" d="'+D+'" data-r="'+ids+'" tabindex="0" role="button" aria-label="'+esc(x.l.map(line).join('; '))+'"/></g>'};
var line=function(r){return nm(r.f)+' '+(r.b?'↔':'→')+' '+nm(r.t)+': '+r.p};
var place=function(k,x,y,bw,bh,lit,net){var n=M.nodes[k],P=phone.matches,dim=!fits(k)||lit&&!lit[k]&&!(mode&&!to),many=nets_(k).length>1;
return '<g class="nn'+(dim?' dim':'')+(n.on?'':' off')+(k===sel||k===to?' pick':'')+'" tabindex="0" role="button" aria-label="'+esc(n.t+', '+(n.on?W.on:W.off)+(n.w.length?', '+n.w.join(', '):''))+'" data-n="'+esc(k)+'">'+
'<rect class="'+(n.k==='l'?'lo':'ky')+'" x="'+(x-bw/2)+'" y="'+(y-bh/2)+'" width="'+bw+'" height="'+bh+'" rx="12"/><text x="'+x+'" y="'+(y-2)+'">'+esc(cut(n.t,P?12:15))+'</text><text class="s" x="'+x+'" y="'+(y+14)+'">'+esc(cut(n.on?n.s||W.on:W.off,P?15:20))+'</text>'+
(many?nets_(k).slice(0,5).map(function(z,i){return '<circle class="md '+hue(z.n)+'" cx="'+(x+bw/2-4-i*12)+'" cy="'+(y-bh/2+3)+'" r="6.5"/>'}).join(''):'')+
(n.w.length?'<circle class="wn" cx="'+(x-bw/2+5)+'" cy="'+(y-bh/2+3)+'" r="9"/><text class="wt" x="'+(x-bw/2+5)+'" y="'+(y-bh/2+7)+'">!</text>':'')+'</g>'};
/* who stays bright; null: everybody */
var bright=function(l){if(!sel&&!nets.length)return null;var o={};if(sel)o[sel]=1;if(to)o[to]=1;nets.forEach(function(n){var x=netOf(n);if(x)x.m.forEach(function(k){o[k]=1})});
l.forEach(function(r){[r.f,r.t].forEach(function(w,i){if(w!=='*')o[base(w)]=1;else if(!sel)netOf(i?r.m:r.n).m.forEach(function(k){o[k]=1})})});return o};

var islands=function(){var P=phone.matches,W0=P?400:1144,IW=P?384:556,bw=P?108:138,bh=46,X={},s='',l=shown(),lit=bright(l),y=P?8:10,row=0;
var busy={};M.rules.forEach(function(r){busy[base(r.f)]=busy[base(r.t)]=1});
var rows=function(ks,x0,y0,wi,c,net){ks.forEach(function(k,i){var w=Math.floor(i/c),n=Math.min(c,ks.length-w*c);X[net+'|'+k]=[x0+wi*(i%c+.5)/n,y0+w*72,bw,bh,k]});return Math.ceil(ks.length/c)};
/* a big network shows those with rules first; the rest are one line of text */
var few=function(ks,max){if(ks.length<=max)return [ks,0];var a=ks.slice().sort(function(x,z){var v=function(k){return (k===sel||k===to?-9:0)+(q&&fits(k)?-6:0)+(busy[k]?-3:0)+(M.nodes[k].w.length?-2:0)+(M.nodes[k].on?-1:0)};return v(x)-v(z)}).slice(0,max);return [a,ks.length-max]};
var list=M.nets.filter(function(n){return !nets.length||sel||nets.indexOf('*')>=0||nets.indexOf(n.n)>=0||l.some(function(r){return r.n===n.n||r.m===n.n})});
list.forEach(function(n,i){var x=P?8:10+i%2*(IW+12),c=P?3:n.m.length>9?4:3,one=function(t){return n.m.filter(function(k){return M.nodes[k].k===t})};if(c===4)bw=128;else bw=P?108:138;
var L=few(one('l'),c*3),K=few(one('c'),c*4),all=M.rules.some(function(r){return r.f==='*'&&r.n===n.n||r.t==='*'&&r.m===n.n}),y0=y+(P?80:84),a=rows(L[0],x,y0,IW,c,n.n),y1=y0+a*72;
if(all){X[n.n+'|*'+n.n]=[x+IW/2,y1+(a?28:0),150,30,''];y1+=a?76:58}else if(a&&K[0].length)y1+=34;
var b=rows(K[0],x,y1,IW,c,n.n),hh=y1-y+b*72-(b?22:all?36:a?56:30),more=L[1]+K[1];if(more)hh+=26;
s+='<g class="ih '+hue(n.n)+(n.p?' paus':'')+(nets.length&&nets.indexOf(n.n)<0&&!sel?' dim':'')+'" data-g="'+esc(n.n)+'"><rect class="isl" x="'+x+'" y="'+y+'" width="'+IW+'" height="'+hh+'" rx="18"/><text class="it" x="'+(x+18)+'" y="'+(y+29)+'">'+esc(cut(n.t,P?22:34))+'</text><text class="is" x="'+(x+IW-18)+'" y="'+(y+29)+'"'+(n.p?'>'+esc(W.paused):' data-gs="'+esc(n.n)+'">')+'</text>'+
(more?'<text class="is" x="'+(x+IW-18)+'" y="'+(y+hh-12)+'">'+esc(put(W.more,more))+'</text>':'')+'</g>';
if(all)s+='<g class="ev1 '+hue(n.n)+(n.p?' paus':'')+'"><rect x="'+(x+IW/2-75)+'" y="'+(X[n.n+'|*'+n.n][1]-15)+'" width="150" height="30" rx="15"/><text x="'+(x+IW/2)+'" y="'+(X[n.n+'|*'+n.n][1]+5)+'">'+esc(W.every)+'</text></g>';
row=Math.max(row,hh);if(P||i%2){y+=row+14;row=0}});if(row)y+=row+14;
var out=Object.keys(M.nodes).filter(function(k){return !nets_(k).length});bw=P?108:138;
if(out.length&&(!nets.length||sel)){var c=P?3:7,o=few(out,P?9:14),hh=52+Math.ceil(o[0].length/c)*60+(o[1]?20:0);s+='<rect class="of" x="'+(P?8:10)+'" y="'+y+'" width="'+(P?384:1124)+'" height="'+hh+'" rx="16"/><text class="hd" x="'+(P?24:28)+'" y="'+(y+24)+'">'+esc(W.outside)+'</text>';
o[0].forEach(function(k,i){X['|'+k]=[P?8+384*(i%3+.5)/3:10+1124*(i%7+.5)/7,y+64+Math.floor(i/c)*60,bw,bh,k]});if(o[1])s+='<text class="is" x="'+(P?376:1116)+'" y="'+(y+hh-10)+'">'+esc(put(W.more,o[1]))+'</text>';y+=hh+10}
var E=edges(l),n=E.length,named=n<=(P?14:30);if(n>80&&!sel)E=E.sort(function(a,b){return total(b.l)-total(a.l)}).slice(0,80);
E.forEach(function(x){var a=X[x.an+'|'+x.a],b=X[x.bn+'|'+x.b];if(!a||!b)return;var c=[(a[0]+b[0])/2,(a[1]+b[1])/2],w=Math.abs(a[0]-b[0]);
/* in one row with others between them: go under those; in one column: beside */
if(Math.abs(a[1]-b[1])<8&&w>IW/3)c[1]+=x.an===x.bn?64:84;else if(w<8&&Math.abs(a[1]-b[1])>150)c[0]+=bw*1.3;s+=arrow(x,a,b,c,named)});
Object.keys(X).forEach(function(k){var v=X[k];if(v[4])s+=place(v[4],v[0],v[1],v[2],v[3],lit,k.split('|')[0])});
return '<svg class="ov" viewBox="0 0 '+W0+' '+Math.round(y)+'" role="group" aria-label="'+esc(W.map)+'">'+defs()+s+'</svg>'+(n>80&&!sel?'<p class="hint">'+esc(put(W.some,80,n))+'</p>':'')};

/* ---- the same arrows over the map with the hub ---- */
/* there is no place for "everyone" there: an arrow for each member instead */
var each=function(l){var out=[];l.forEach(function(r){var s=function(w,n){return w==='*'?netOf(n).m:[w]},a=s(r.f,r.n),b=s(r.t,r.m);if(a.length*b.length===1)return out.push(r);
a.forEach(function(x){b.forEach(function(y){if(base(x)!==base(y)&&(!sel||base(x)===sel||base(y)===sel)&&out.length<200)out.push(Object.assign({},r,{f:x,t:y,al:1}))})})});return out};
var orbit=function(){$$('.map>svg,.msys>svg').forEach(function(svg){var old=$('.ovl',svg);if(old)old.remove();var l=shown(),mini=!!svg.closest('.msys'),hub=$('.hubc',svg);svg.classList.toggle('soft',!!(sel||nets.length));
if(!hub)return;var hx=+hub.getAttribute('cx'),hy=+hub.getAttribute('cy'),at={};
$$('a[href^="/c/"],a[href^="/l/"]',svg).forEach(function(a){var k=a.getAttribute('href').slice(3);if(!has(M.nodes,k)||at[k])return;var m=$('.pl',a)||$('.dv',a),b;if(!m)return;
if(m.nodeName==='rect')b=[+m.getAttribute('x')+m.getAttribute('width')/2,+m.getAttribute('y')+m.getAttribute('height')/2,+m.getAttribute('width'),+m.getAttribute('height')];
else{var t=/translate\(([-\d.]+) ([-\d.]+)\)/.exec(m.parentNode.getAttribute('transform')||'');if(!t)return;b=[+t[1],+t[2],mini?20:34,mini?20:34]}at[k]=b});
$$('.nsel,.nlit',svg).forEach(function(x){x.classList.remove('nsel','nlit')});var lit=bright(l)||{};$$('a[href^="/c/"],a[href^="/l/"]',svg).forEach(function(a){if(has(lit,a.getAttribute('href').slice(3)))a.classList.add('nlit')});if(sel)$$('a[href="/c/'+sel+'"],a[href="/l/'+sel+'"]',svg).forEach(function(a){a.classList.add('nsel')});
var one=rule&&M.rules.filter(function(r){return r.id===rule}),E=edges(each(sel||nets.length?l:one||[])).slice(0,80),g=d.createElementNS(NS,'g'),need=mini?56:92;g.setAttribute('class','ovl ov');
g.innerHTML=defs()+E.map(function(x){var a=at[x.a],b=at[x.b];if(!a||!b)return '';var mx=(a[0]+b[0])/2,my=(a[1]+b[1])/2,dx=mx-hx,dy=my-hy,n=Math.hypot(dx,dy)||1,c=n<need?[hx+(n<2?0:dx/n)*need*1.5,hy+(n<2?1:dy/n)*need*1.5]:[mx,my];return arrow(x,a,b,c,!mini&&E.length<=30)}).join('');svg.appendChild(g)})};

/* ---- the panel under the map ---- */
var btn=function(a,t,tone,more){return '<button type="button" class="btn" data-a="'+a+'" '+(tone?'data-tone="'+tone+'"':'data-variant="outline"')+(more||'')+'>'+esc(t)+'</button>'};
var bars=function(l,max){if(!l.length)return '<p class="muted">'+esc(M.rules.length?W.nodirect:W.norules)+'</p>';l=l.slice().sort(function(a,b){return of(b)-of(a)||a.id-b.id});
return '<div class="tbr">'+l.slice(0,max||8).map(function(r){return '<button type="button" class="brr '+tint(r)+'" data-r="'+r.id+'"><span>'+esc(nm(r.f)+' '+(r.b?'↔':'→')+' '+nm(r.t))+'<small>'+esc(r.p+(r.u?', '+put(W.until,r.u):''))+'</small></span><span class="bx"><u data-bar="'+r.id+'"></u></span><em data-sum="'+r.id+'"></em></button>'}).join('')+'</div>'+
(l.length>(max||8)?btn('more',put(W.more,l.length-(max||8))):'')};
var chart=function(l,c){return '<svg class="nch '+c+'" viewBox="0 0 470 70" preserveAspectRatio="none" role="img" aria-label="'+esc(W.traffic)+'" data-c="'+l.map(function(r){return r.id}).join(' ')+'"><path/></svg><p class="muted small">'+esc(W.last[per])+'</p>'};
var opts=function(a,v){return a.map(function(x){return '<option value="'+esc(x[0])+'"'+(x[0]===v?' selected':'')+'>'+esc(x[1])+'</option>'}).join('')};
var field=function(n,t,a,v){return '<label><span>'+esc(t)+'</span><select name="'+n+'">'+opts(a,v)+'</select></label>'};
var form=function(act,o,t,tone,ask){return '<form method="post" action="/"'+(ask?' data-confirm="'+esc(ask)+'"':'')+'><input type="hidden" name="csrf" value="'+esc(M.csrf)+'"><input type="hidden" name="act" value="'+act+'">'+Object.keys(o).map(function(k){return '<input type="hidden" name="'+k+'" value="'+esc(o[k])+'">'}).join('')+'<button class="btn" '+(tone?'data-tone="'+tone+'"':'data-variant="outline"')+'>'+esc(t)+'</button></form>'};
var sides=function(k,net){var n=M.nodes[k];return [[net+':'+k,n.t+(n.k==='l'?' ('+W.whole+')':'')]].concat(n.devs.map(function(x){return [net+':'+x[0],x[1]]}))};
var pair=function(){var a=nets_(sel),b=nets_(to),both=a.filter(function(x){return b.indexOf(x)>=0});return both.length?[both[0],both[0]]:a.length&&b.length?[a[0],b[0]]:null};
var joiner=function(k){return M.nets.slice(0,12).map(function(n){return form('join',{net:n.n,m:k},n.t,'add')}).join('')};
var adding=function(){var p=pair(),t='<h3>'+esc(put(W.newrule,M.nodes[sel].t,M.nodes[to].t))+'</h3>';
if(!p){var who=nets_(sel).length?to:sel;return t+'<p>'+esc(put(W.nonet,M.nodes[who].t))+'</p><div class="nrw">'+joiner(who)+btn('x',W.cancel)+'</div>'}
var pre=M.ports.filter(function(x){return x[0]===port}).length||!port;
return t+'<p class="muted">'+esc(p[0]===p[1]?put(W.same,p[0].t):W.cross)+'</p><form method="post" action="/" class="nadd"><input type="hidden" name="csrf" value="'+esc(M.csrf)+'"><input type="hidden" name="act" value="rule">'+
field('src',W.from,sides(sel,p[0].n),p[0].n+':'+(portf||sel))+field('dst',W.to,sides(to,p[1].n),p[1].n+':'+(portt||to))+field('p',W.port,M.ports.concat([['',W.other]]),pre?port||'ssh':'')+
'<label class="oth"'+(pre?' hidden':'')+'><span>'+esc(W.other)+'</span><input type="text" name="ports" maxlength="200" autocomplete="off" placeholder="5432, 53/udp" value="'+(pre?'':esc(port))+'"></label>'+
field('both',W.way,[['',W.way1],['1',W.way2]],'')+field('term',W.term,M.terms,'')+'<div class="nrw"><button class="btn" data-tone="add">'+esc(W.add)+'</button>'+btn('x',W.cancel)+'</div></form>'},portf='',portt='';
/* the answer by the same rules the firewall got; what is off now does not count */
var allowed=function(){return M.rules.filter(function(r){if(r.off)return false;var a=function(w,k,n){return w==='*'?inNet(k,n):base(w)===k};return a(r.f,sel,r.n)&&a(r.t,to,r.m)||r.b&&a(r.t,sel,r.m)&&a(r.f,to,r.n)})};
var panel=function(){var n;
if(mode==='add'&&to)return adding();
if(mode==='chk'&&to){var l=allowed();return '<h3>'+esc(M.nodes[sel].t+' → '+M.nodes[to].t)+'</h3><div class="note '+(l.length&&M.ready?'ok':'bad')+'"><b>'+esc(l.length?put(W.yes,l.map(function(r){return r.p+(base(r.f)!==r.f&&r.f!=='*'||base(r.t)!==r.t&&r.t!=='*'?' ('+nm(r.f)+' '+(r.b?'↔':'→')+' '+nm(r.t)+')':'')}).join(', ')):W.no)+'</b> '+esc(!M.ready?W.notready:l.length?W.yessub:W.nosub)+'</div><div class="nrw">'+(l.length?'':btn('add2',W.add,'add'))+btn('x',W.done)+'</div>'}
var r=rule&&M.rules.filter(function(x){return x.id===rule})[0];
if(r){var x=(store()||{rules:{}}).rules||{};x=x[r.id]||{};return '<h3>'+esc(nm(r.f)+' '+(r.b?'↔':'→')+' '+nm(r.t))+'</h3><p>'+esc(r.p+(r.u?', '+put(W.until,r.u):'')+'. '+(r.n===r.m?put(W.netof,netOf(r.n).t):put(W.joinof,netOf(r.n).t,netOf(r.m).t))+'. '+W.traffic)+': <b data-sum="'+r.id+'"></b></p>'+
(r.off?'<p class="muted">'+esc(W.pausedsub)+'</p>':chart([r],tint(r)))+(M.tr.rules?'<p class="muted small">'+esc(x.used?put(W.lastuse,x.used):W.never)+'</p>':'')+
'<div class="nrw">'+form('turn',{id:r.id,both:r.b?'':1},r.b?W.one:W.both)+form('rule_rm',{id:r.id},W.del,'bad',W.sure)+btn('x',W.close)+'</div>'}
if(sel){n=M.nodes[sel];var mine=nets_(sel);return '<h3>'+esc(n.t)+'</h3><p class="muted">'+esc([n.s,n.on?W.on:W.off].concat(mine.length?mine.map(function(x){return put(W.innet,x.t)}):[W.none.toLowerCase()]).filter(Boolean).join(', '))+'</p>'+(n.w.length?'<div class="note warn">'+esc(n.w.join('. '))+'</div>':'')+
(n.sites.length?'<p>'+esc(put(W.opens,n.sites==='*'?W.allsites:n.sites.join(', ')))+'</p>':'')+bars(shown(),open?99:8)+
(mode==='join'?'<div class="nrw">'+joiner(sel)+btn('x',W.cancel)+'</div>':'<div class="nrw">'+(mine.length?btn('add',W.add,'add')+btn('chk',W.check):btn('join',W.join,'add'))+'<a class="btn" data-variant="outline" href="/'+n.k+'/'+esc(sel)+'">'+esc(W.page)+'</a>'+btn('x',W.close)+'</div>')}
if(nets.length===1&&nets[0]!=='*'){n=netOf(nets[0]);return '<h3>'+esc(n.t)+'</h3>'+(n.p?'<div class="note warn">'+esc(W.pausedsub)+'</div>':chart(ofNet(n.n),hue(n.n)))+bars(shown(),open?99:8)+
'<div class="nrw">'+(n.p?form('resume',{net:n.n},W.resume,'add'):ofNet(n.n).length?form('pause',{net:n.n},W.pause,'bad',W.surep):'')+'<a class="btn" data-variant="outline" href="/n/'+esc(n.n)+'">'+esc(W.netpage)+'</a>'+btn('x',W.close)+'</div>'}
var s='<h3>'+esc(W.top)+'</h3>'+bars(shown(),open?99:6);if(nets.length)return s;
var un=M.rules.filter(function(r){return r.idle>=30&&!r.off});if(un.length)s+='<h3>'+esc(W.unused)+'</h3>'+un.slice(0,5).map(function(r){return '<div class="ntp"><div>'+esc(line(r))+'<small>'+esc(put(W.idle,r.idle))+'</small></div><button type="button" class="btn" data-variant="outline" data-r="'+r.id+'">'+esc(W.look)+'</button></div>'}).join('')+(un.length>5?'<p class="muted small">'+esc(put(W.more,un.length-5))+'</p>':'');
var den=tries();if(den.length)s+='<h3>'+esc(W.denied)+'</h3>'+den.slice(0,open?30:5).map(function(x,i){return '<div class="ntp"><div>'+esc((x.from?nm(x.from):x.src)+' → '+(x.to?nm(x.to)+(M.nodes[x.to]&&M.nodes[x.to].k==='l'&&x.dst?' ('+x.dst+')':''):x.dst)+': '+x.ports.slice(0,4).map(short).join(', ')+(x.ports.length>4?', '+put(W.more,x.ports.length-4):''))+'<small>'+esc(put(W.tries,x.n,x.last))+'</small></div>'+
(has(M.nodes,base(x.from))&&has(M.nodes,base(x.to))&&base(x.from)!==base(x.to)?'<button type="button" class="btn" data-variant="outline" data-den="'+i+'">'+esc(W.allow)+'</button>':'')+'</div>'}).join('')+(den.length>5&&!open?btn('more',put(W.more,den.length-5)):'');return s};
var short=function(p){return {'tcp/22':'SSH','tcp/3389':'RDP','udp/3389':'RDP','icmp':'ping'}[p]||(p.slice(0,4)==='tcp/'?p.slice(4):p.slice(0,4)==='udp/'?p.slice(4)+'/udp':p)};
/* one line for who and whom: a scan of ports must not fill the page */
var tries=function(){var o={},out=[];(M.tr.denied||[]).forEach(function(x){var k=(x.from||x.src)+'|'+(x.to||x.dst),v=o[k];if(!v){v=o[k]={from:x.from,to:x.to,src:x.src,dst:x.dst,ports:[],n:0,last:x.last};out.push(v)}v.ports.push(x.port);v.n+=x.n});return out};

/* ---- the parts and the numbers in them ---- */
var seg=function(k,a,c,t){return '<div class="nsg" role="group" aria-label="'+esc(t)+'">'+a.map(function(x){return '<button type="button" data-'+k+'="'+x[0]+'" aria-pressed="'+(x[0]===c)+'">'+esc(x[1])+'</button>'}).join('')+'</div>'};
var top_=function(){var c=function(g,cls,t,sum,sub,p){return '<button type="button" class="'+cls+'" data-g="'+esc(g)+'" aria-pressed="'+(nets.indexOf(g)>=0)+'"><b><i></i>'+esc(t)+'</b><big'+(p?'>'+esc(W.paused):' data-gs="'+esc(g)+'">')+'</big><small>'+esc(sub)+'</small></button>'};
return '<div class="ntl">'+seg('v',[['net',W.nets],['orb',W.orb]],view,W.view)+seg('p',[[0,W.now],[1,W.day],[2,W.week]],per,W.period)+'</div><div class="ncs'+(M.nets.length>8?' lot':'')+'">'+M.nets.map(function(n){return c(n.n,hue(n.n),n.t,0,put(W.members,n.m.length,ofNet(n.n).length),n.p)}).join('')+
(M.nets.length>1||joins().length?c('*','nx',W.between,0,put(W.nrules,joins().length)):'')+'</div>'+(M.ready?'':'<div class="note warn">'+esc(W.notready)+'</div>')+
'<div class="ntl"><input type="search" class="nq" maxlength="60" autocomplete="off" placeholder="'+esc(W.find)+'" aria-label="'+esc(W.find)+'"><select class="nf" aria-label="'+esc(W.show)+'">'+opts([['all',W.all],['on',W.online],['warn',W.warn],['none',W.none]],flt)+'</select>'+btn('full',full?W.fold:W.full)+'</div>'};
var set=function(e,s){if(!e||e._s===s)return false;
/* the same button keeps the focus after it is drawn again */
var f=d.activeElement,k=f&&e.contains(f)&&['data-n','data-g','data-r','data-v','data-p','data-a'].filter(function(a){return f.hasAttribute(a)})[0],v=k&&f.getAttribute(k),tag=f&&f.nodeName;
e._s=s;e.innerHTML=s;if(k)$$('['+k+']',e).some(function(x){if(x.nodeName.toLowerCase()===tag.toLowerCase()&&x.getAttribute(k)===v){x.focus({preventScroll:true});return true}});return true};
var byIds=function(s){var o={};M.rules.forEach(function(r){o[r.id]=r});return String(s).split(' ').map(function(i){return o[i]}).filter(Boolean)};
var text=function(e,t){if(e.textContent!==t)e.textContent=t};
var tick=function(){if(!M||!box||!box.isConnected)return;var card=box.closest('.card'),m=1;M.rules.forEach(function(r){m=Math.max(m,of(r))});
$$('[data-sum]',card).forEach(function(e){var v=total(byIds(e.getAttribute('data-sum')));text(e,e.nodeName==='text'&&!per&&!v?'':words(v))});
$$('[data-gs]',card).forEach(function(e){var g=e.getAttribute('data-gs');text(e,words(total(g==='*'?joins():ofNet(g))))});
$$('[data-bar]',card).forEach(function(e){e.style.width=100*total(byIds(e.getAttribute('data-bar')))/m+'%'});
$$('[data-e]',card).forEach(function(e){var v=total(byIds(e.getAttribute('data-e')));e.style.strokeWidth=(v?2+6*Math.sqrt(Math.min(1,v/m)):1.5)+(e.classList.contains('pk')?2:0);e.classList.toggle('go',!per&&v>0);e.classList.toggle('idle',!v)});
$$('[data-c]',card).forEach(function(e){var l=byIds(e.getAttribute('data-c')),n=60,a=[],i;if(per){var s=per===2?week:day,k=s&&s.rules?Math.round((s.to-s.from)/s.step):48;n=Math.max(2,k);for(i=0;i<n;i++)a.push(0);if(s&&s.rules)l.forEach(function(r){((s.rules[r.id]||{}).pts||[]).forEach(function(p){if(p[0]<n)a[p[0]]+=p[1]+p[2]})})}
else{for(i=0;i<n;i++)a.push(0);l.forEach(function(r){var z=WG.hist['r/'+r.id]||[];z.forEach(function(p,j){a[n-z.length+j]+=p[0]+p[1]})})}
var t=Math.max.apply(0,a.concat(1));e.firstChild.setAttribute('d',a.map(function(v,i){return (i?'L':'M')+(i*470/(n-1)).toFixed(1)+' '+(66-60*v/t).toFixed(1)}).join(''))})};
var draw=function(){if(!M)return;if(sel&&!has(M.nodes,sel))sel=mode=to='';if(to&&!has(M.nodes,to))to=mode='';if(rule&&!M.rules.some(function(r){return r.id===rule}))rule=0;nets=nets.filter(function(n){return n==='*'||netOf(n)});
readMore();h.classList.toggle('nview',view==='net');h.classList.toggle('nfull',full);
if(!box.firstChild){box.innerHTML='<div></div><div class="nhint" role="status"></div><div class="nsv"></div>'}
var c=box.children;if(set(c[0],top_())){var i=$('.nq',box);i.value=q}
text(c[1],mode&&!to&&mode!=='join'?put(mode==='add'?W.pickadd:W.pickchk,M.nodes[sel].t):'');c[1].hidden=!c[1].textContent;
set(c[2],view==='net'?islands():'');if(view!=='net')orbit();set(low,panel());tick()};
var load=function(){var b=$('.nmx[data-net]');if(!b){if(M){M=null;box=null;raw='';full=false}h.classList.remove('nview','nfull');return}
var s=b.getAttribute('data-net');if(s!==raw||b!==box){var old=M&&JSON.stringify(M.rules);M=JSON.parse(s);W=M.w;raw=s;if(old&&old!==JSON.stringify(M.rules)&&mode==='add'){mode=to=port=portf=portt=''}if(mode==='join'&&nets_(sel).length)mode=''}
box=b;low=$('.nmp');draw()};

/* ---- what the admin does ---- */
var reset=function(){sel=to=mode=port=portf=portt='';rule=0;open=false};
var save=function(){try{localStorage.setItem('vpnadmin-map',JSON.stringify({v:view,p:Math.min(per,1)}))}catch(e){}};
var act=function(ev){if(!M||!ev.target.closest)return;var t=ev.target,card=t.closest('.map-card');if(!card||!box||!card.contains(box))return;
var link=view==='orb'&&t.closest('.map a[href],.msys>svg a[href]'),x,v;
/* on the map with the hub a plain click selects; its page is one button away, and a click with a key held goes there */
if(link){v=link.getAttribute('href');if(ev.ctrlKey||ev.metaKey||ev.shiftKey||ev.button||!/^\/[cl]\//.test(v)||!has(M.nodes,v.slice(3)))return;ev.preventDefault();ev.stopPropagation();pick(v.slice(3));return draw()}
if(!(x=t.closest('button,.nn,.ht2,.ih'))||x.type==='submit'||!(box.contains(x)||low&&low.contains(x)||x.closest('.ovl')))return;
var a=function(k){return x.getAttribute('data-'+k)};
if(a('v'))view=a('v'),save();else if(a('p')!==null)per=+a('p'),save();
else if(a('g')!==null){v=a('g');var was=nets.indexOf(v);reset();if(was>=0)nets.splice(was,1);else nets.push(v)}
else if(a('den')!==null){var z=tries()[+a('den')];reset();nets=[];sel=base(z.from);to=base(z.to);mode='add';portf=z.from;portt=z.to;port=z.ports.length>1&&z.ports.length<4?z.ports.map(function(p){return p==='icmp'?'ping':p.slice(0,4)==='udp/'?p.slice(4)+'/udp':p.slice(4)}).join(', '):{'tcp/22':'ssh','tcp/3389':'rdp','udp/3389':'rdp','tcp/445':'files',icmp:'ping'}[z.ports[0]]||short(z.ports[0])}
else if(a('n')!==null)pick(a('n'));
else if(a('r')!==null){v=a('r').split(' ').map(Number);mode=to='';if(v.length>1&&rule&&v.indexOf(rule)>=0)rule=v[(v.indexOf(rule)+1)%v.length];else rule=v[0]}
else if(a('a')==='x'){if(mode==='join'||mode&&!to)mode='';else if(rule&&!mode)rule=0;else if(mode){mode=to=port=portf=portt=''}else if(sel)reset();else nets=[];open=false}
else if(a('a')==='full')full=!full;else if(a('a')==='more')open=true;else if(a('a')==='add'||a('a')==='chk'||a('a')==='join'){mode=a('a');to=''}else if(a('a')==='add2')mode='add';else return;
draw();if(a('den')!==null&&low)low.scrollIntoView({block:'nearest'})};
var pick=function(k){if((mode==='add'||mode==='chk')&&!to){if(k!==sel)to=k;return}var same=k===sel&&!rule;reset();if(!same)sel=k};
d.addEventListener('click',act,true);
d.addEventListener('keydown',function(ev){if(!M)return;var t=ev.target;if((ev.key==='Enter'||ev.key===' ')&&t.matches&&t.matches('.nn,.ht2')){ev.preventDefault();act(ev)}
if(ev.key==='Escape'&&!$('dialog[open]')&&(full||sel||rule||nets.length)){if(sel||rule||nets.length){reset();nets=[]}else full=false;draw()}});
d.addEventListener('input',function(ev){if(M&&ev.target.matches('.nq')){q=ev.target.value.trim().toLowerCase();if(view==='net')draw()}});
d.addEventListener('change',function(ev){var t=ev.target;if(!M||!t.matches)return;if(t.matches('.nf')){flt=t.value;draw()}if(t.matches('.nadd [name=p]')){var o=$('.oth',t.form);o.hidden=!!t.value;if(!t.value)$('input',o).focus();else $('input',o).value=''}});
/* the order by traffic follows the traffic, but not under the pointer or the focus */
var beat=0;d.addEventListener('wg:tick',function(){tick();if(M&&!per&&++beat%5===0&&!mode&&!low.matches(':hover')&&!low.contains(d.activeElement))set(low,panel())&&tick()});
d.addEventListener('wg:live',load);phone.addEventListener('change',draw);load();
})();
