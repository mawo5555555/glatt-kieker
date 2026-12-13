/* Glatt-Kieker: Bahn-Indiz + Plan B (DB OpenBoards über öffentliche JSON der Energie-App-Action; kein Schlüssel im Browser) */
(function(){
var URLD="https://mawo5555555.github.io/Energieversorgung/data/bahn-pendel.json",D=null,loading=false,fail=null,sel=0,lastW=0,lastF=null;
function ls(k,v){try{if(v===undefined)return localStorage.getItem(k);localStorage.setItem(k,v)}catch(e){return null}}
function url(){return ls("gk_bahn_url")||URLD}
function hm(s){if(!s)return"–";var d=new Date(s);return String(d.getHours()).padStart(2,"0")+":"+String(d.getMinutes()).padStart(2,"0")}
function ageMin(){return D?(Date.now()-new Date(D.stand).getTime())/60000:null}
function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
/* Zählung über alle Bahnhöfe: Ausfälle, Verspätungen ≥ 10 min */
function count(){var A=0,V=0,w=[];if(!D)return{A:0,V:0,w:w};D.stationen.forEach(function(s){var a=0,v=0;s.abf.forEach(function(r){if(r.aus)a++;else if((r.v||0)>=10)v++});A+=a;V+=v;if(a||v)w.push(s.name)});return{A:A,V:V,w:w}}
/* Indiz: nur bei Frostnähe, gewichtet (stark +10 Punkte, schwach +5), Text mit Begründung */
function evidence(fmin){
  if(!D)return null;var a=ageMin();if(a==null||a>60)return null;
  var c=count(),stark=c.A>=2||(c.A>=1&&c.V>=2)||c.V>=4,schwach=!stark&&(c.A>=1||c.V>=2);
  if(!stark&&!schwach)return {lv:0,bump:0,text:"Bahn: Züge an der Strecke fahren unauffällig."};
  var frost=fmin!=null&&fmin<=1.5,t=[];
  if(c.A)t.push(c.A+(c.A===1?" Ausfall":" Ausfälle"));if(c.V)t.push(c.V+(c.V===1?" Zug":" Züge")+" ≥ 10 min verspätet");
  var base="Bahn: "+t.join(", ")+" ("+c.w.join(", ")+").";
  if(!frost)return {lv:1,bump:0,text:base+" Ohne Frost (Tiefstwert "+(fmin==null?"?":Math.round(fmin)+" °")+") kein Glätte-Indiz, vermutlich andere Ursache."};
  return {lv:stark?2:1,bump:stark?10:5,text:base+" Bei "+Math.round(fmin)+" ° ein "+(stark?"deutliches":"leichtes")+" zusätzliches Indiz für Glätte (+"+(stark?10:5)+" %-Punkte), kann aber andere Ursachen haben."};
}
function row(r){
  var late=(r.v||0)>=5,t=r.aus?'<s>'+hm(r.soll)+'</s>':hm(r.soll)+(late?' <b class="bl">'+hm(r.ist)+'</b>':'');
  return '<li class="'+(r.aus?"bx":"")+'"><span class="bt">'+t+'</span><span class="bn">'+esc(r.l||"Zug")+'</span><span class="bz">'+(r.aus?'<b class="bx2">fällt aus</b> · ':"")+esc(/^\d+$/.test(r.z||"")?"":r.z||"")+(r.m&&r.m.length?' <small class="note">('+esc(r.m[0])+')</small>':"")+'</span><span class="bg">'+(r.g?"Gl. "+esc(r.g):"")+'</span></li>'}
function draw(){
  var box=document.getElementById("bahnCard");if(!box)return;
  if(!D){box.hidden=!fail;if(fail)box.innerHTML='<h2 class="sec">🚆 Bahn · Plan B</h2><p class="note">'+esc(fail)+'</p>';return}
  box.hidden=false;var a=Math.round(ageMin()),old=a>60,st=D.stationen;if(sel>=st.length)sel=0;
  var now=Date.now()-5*60000,list=st[sel].abf.filter(function(r){return r.aus||!r.soll||new Date(r.ist||r.soll).getTime()>=now}).slice(0,6);
  var chips=st.map(function(s,i){return '<button type="button" class="bc'+(i===sel?" on":"")+'" data-i="'+i+'">'+esc(s.name)+(s.aus?' <i class="bb">'+s.aus+'</i>':"")+'</button>'}).join("");
  var ev=evidence(lastF);
  box.innerHTML='<details'+(lastW>=1?" open":"")+'><summary><b>🚆 Straße glatt? Nächste Züge</b><span class="note"> · Stand '+hm(D.stand)+' Uhr'+(old?" (veraltet)":"")+'</span></summary>'+
    (ev?'<p class="bev l'+ev.lv+'">'+esc(ev.text)+'</p>':"")+'<div class="bcs">'+chips+'</div>'+
    (list.length?'<ul class="bl2">'+list.map(row).join("")+'</ul>':'<p class="note">Keine Abfahrten in den nächsten 2½ Stunden gemeldet.</p>')+
    (st[sel].stoerungen&&st[sel].stoerungen.length?'<p class="note">Störung: '+esc(st[sel].stoerungen[0])+'</p>':"")+
    '<p class="note">Quelle: DB OpenBoards, alle 15 Min. Soll-/Prognosezeit, Gleis laut DB. Keine Gewähr.</p></details>';
  [].forEach.call(box.querySelectorAll(".bc"),function(b){b.addEventListener("click",function(e){e.preventDefault();sel=+b.getAttribute("data-i");draw()})});
}
function load(){
  if(loading)return;loading=true;
  fetch(url()+(/^https?:/.test(url())&&url().indexOf("?")<0?"?t="+Math.floor(Date.now()/60000):""),{cache:"no-store"}).then(function(r){if(!r.ok)throw new Error("HTTP "+r.status);return r.json()}).then(function(j){D=j;fail=null;loading=false;draw();if(window.gkBahnChanged)window.gkBahnChanged()}).catch(function(e){loading=false;D=null;fail=null;if(window.gkLog)window.gkLog("Info","Bahn-Daten nicht verfügbar: "+(e&&e.message||e));draw()});
}
window.GKBahn={load:load,evidence:evidence,update:function(w,fmin){lastW=w;lastF=fmin;draw()},data:function(){return D}};
document.addEventListener("DOMContentLoaded",function(){load();setInterval(load,10*60000)});
})();
