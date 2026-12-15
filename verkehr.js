/* Glatt-Kieker: Vorab-Anzeige "Unfälle und Sperrungen auf deiner Strecke".
   NUR Anzeige vor der Abfahrt, wie eine Verkehrsmeldung im Radio: kein Ton, kein Push, keine Standortabfrage, keine Live-Warnung.
   Daten: data/verkehr-vorab.json (GitHub-Action: Autobahn-API der Autobahn GmbH + Polizei-Brandenburg-RSS, Ortsabgleich mit OpenStreetMap). */
(function(){
var D=null,fail=null;
function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function dt(s){var m=/^(\d{4})-(\d\d)-(\d\d)/.exec(s||"");return m?m[3]+"."+m[2]+"."+m[1]:"–"}
function dtm(s){var m=/^(\d{4})-(\d\d)-(\d\d)(?:T(\d\d:\d\d))?/.exec(s||"");return m?m[3]+"."+m[2]+"."+m[1]+(m[4]?", "+m[4]+" Uhr":""):"–"}
function hm(s){if(!s)return"–";var d=new Date(s);return isNaN(d)?"–":dt(d.toISOString())+", "+String(d.getHours()).padStart(2,"0")+":"+String(d.getMinutes()).padStart(2,"0")+" Uhr"}
function ageH(){return D&&D.stand?(Date.now()-new Date(D.stand).getTime())/3600000:null}
var ICON={"Unfall":"💥","Stau":"🚗","Sperrung":"⛔","Baustelle (gesperrt)":"⛔","Baustelle":"🚧","Meldung":"⚠️"};
function zeit(m){var z=[];if(m.start){z.push((m.zukunft?"ab ":"seit ")+dtm(m.start.replace(/[+-]\d\d:\d\d$/,"")))}if(m.ende)z.push("bis "+dtm(m.ende));return z.join(" · ")}
function abRow(m,umfeld){
  var lage=umfeld?"ca. "+(Math.round(m.abstand_m/100)/10).toString().replace(".",",")+" km neben der Strecke":"direkt an der Strecke (ca. km "+String(m.km).replace(".",",")+")";
  return '<li><span class="vk">'+(ICON[m.typ]||"⚠️")+'</span><span><b>'+esc(m.typ)+'</b> · '+esc(m.titel||m.strasse)+(m.ort?'<br><small>'+esc(m.ort)+'</small>':'')+'<br><small class="note">'+esc(lage)+(zeit(m)?" · "+esc(zeit(m)):"")+' · <a href="'+esc(m.link||"https://www.autobahn.de/")+'" target="_blank" rel="noopener noreferrer">Quelle: Autobahn GmbH</a></small></span></li>'}
function polRow(p){return '<li><span class="vk">📰</span><span><b>Polizeimeldung</b> · <a href="'+esc(p.link)+'" target="_blank" rel="noopener noreferrer">'+esc(p.titel)+'</a><br><small class="note">'+dt(p.datum)+' · Polizei Brandenburg, '+esc(p.kreis)+'</small></span></li>'}
function draw(){
  var box=document.getElementById("verkehrCard");if(!box)return;
  var head='<b>🚧 Unfälle und Sperrungen auf deiner Strecke</b>';
  var warn='<p class="vorab"><b>Nur zur Planung vor der Abfahrt</b> – keine Warnung während der Fahrt; Anzeige ohne Gewähr, Meldungen können unvollständig oder schon überholt sein.</p>';
  box.hidden=false;
  if(!D){box.innerHTML='<details><summary>'+head+'<span class="note"> · Vorab-Übersicht</span></summary>'+warn+'<p class="note">'+(fail?"Daten gerade nicht erreichbar.":"Lade …")+'</p></details>';return}
  var A=D.autobahn||{},t=A.treffer||[],u=A.umfeld||[],pol=D.polizei||[],a=ageH();
  var alt=(a!=null&&a>12)||A.ok===false||D.polizei_ok===false;
  var n=t.length+pol.length;
  box.innerHTML='<details><summary>'+head+'<span class="note"> · '+(n?n+(n===1?" Meldung":" Meldungen"):"keine Meldungen")+(alt?' · <b class="bl">veraltet</b>':'')+'</span></summary>'+warn+
   '<h3 class="vh">Auf deiner Strecke</h3>'+
   ((t.length||pol.length)?'<ul class="vl">'+t.map(function(m){return abRow(m,false)}).join("")+pol.map(polRow).join("")+'</ul>':'<p class="note">Keine Meldungen. Im Korridor von ±'+(D.puffer_m||500)+' m um deine Strecke liegt zurzeit keine Unfall-, Sperr- oder Baustellenmeldung der Autobahn GmbH, und die Polizei meldet in den letzten '+(D.polizei_tage||3)+' Tagen nichts Passendes zu Orten und Straßen an deiner Strecke.</p>')+
   (u.length?'<h3 class="vh">In der Nähe (bis '+Math.round((D.umfeld_m||5000)/1000)+' km, z. B. Ausweichstrecken)</h3><ul class="vl">'+u.slice(0,6).map(function(m){return abRow(m,true)}).join("")+'</ul>'+(((A.umfeld_gesamt||u.length)>6)?'<p class="note">… und '+((A.umfeld_gesamt||u.length)-6)+' weitere im Umfeld.</p>':''):'')+
   '<p class="note">Die Autobahn-Meldungen decken nur Autobahnen ab; Bundes-, Landes- und Kreisstraßen sind nur über Polizeimeldungen erfasst (nach Stichworten und Ort gefiltert, letzte '+(D.polizei_tage||3)+' Tage). Baustellen auf Landstraßen sind nicht ohne Registrierung abrufbar und fehlen hier.</p>'+
   '<p class="note">Stand der Abfrage: '+hm(D.stand)+(alt?' <b class="bl">(veraltet)</b>':"")+' · Strecke '+(D.strecke_km||"?")+' km. Quellen: Autobahn GmbH des Bundes (Autobahn-App-API, ohne Gewähr), Polizei Brandenburg (nur Titel, Datum, Link), Ortsabgleich © OpenStreetMap-Mitwirkende (ODbL). Keine Ortung, kein Ton, keine Mitteilungen.</p></details>';
}
function load(){
  fetch("data/verkehr-vorab.json?t="+Math.floor(Date.now()/1800000),{cache:"no-store"}).then(function(r){if(!r.ok)throw new Error("HTTP "+r.status);return r.json()}).then(function(j){D=j;fail=null;var A=j.autobahn||{};if(window.gkLog)window.gkLog("Info","Verkehr-Vorab: "+((A.treffer||[]).length)+" Autobahn-Meldung(en) im Korridor, "+((j.polizei||[]).length)+" Polizeimeldung(en), Stand "+(j.stand||"?"));draw()}).catch(function(e){D=null;fail=1;if(window.gkLog)window.gkLog("Info","Verkehr-Vorab-Daten nicht verfügbar: "+(e&&e.message||e));draw()});
}
window.GKVerkehr={load:load,data:function(){return D}};
document.addEventListener("DOMContentLoaded",function(){draw();load()});
})();
