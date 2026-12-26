/* loaded in <head> before the first paint: the device's theme unless another was chosen; a folded menu stays folded */
(function(d){d.classList.add('js');var g=function(k){try{return localStorage.getItem(k)}catch(e){}},m=matchMedia('(prefers-color-scheme:dark)');
var set=function(){var t=g('vpnadmin-theme'),k=t?t==='dark':m.matches;d.classList.toggle('dark',k);d.classList.toggle('light',!k)};
set();m.addEventListener('change',set);if(g('vpnadmin-rail'))d.classList.add('rail')})(document.documentElement);
