/* Glatt-Kieker: Vorab-Übersicht "Geschwindigkeitskontrollen auf deiner Strecke".
   NUR Planung vor der Abfahrt: kein Ton, kein Push, keine Standortabfrage, keine Annäherungswarnung.
   Daten: data/blitzer-vorab.json (täglich per GitHub-Action: OpenStreetMap/Overpass + Polizei-Brandenburg-RSS). */
(function(){
var D=null,fail=null;
var ANT="https://www.antennebrandenburg.de/service/verkehr/blitzer.html";
var ATLAS="https://www.oberhavel.de/B%C3%BCrgerservice/Auto-und-Verkehr-/Verkehrs%C3%BCberwachung/Messstellen/";
function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function dt(s){var m=/^(\d{4})-(\d\d)-(\d\d)/.exec(s||"");return m?m[3]+"."+m[2]+"."+m[1]:"–"}
function hm(s){if(!s)return"–";var d=new Date(s);return isNaN(d)?"–":dt(d.toISOString())+", "+String(d.getHours()).padStart(2,"0")+":"+String(d.getMinutes()).padStart(2,"0")+" Uhr"}
function ageH(){return D&&D.stand?(Date.now()-new Date(D.stand).getTime())/3600000:null}
var RICHT={N:"Nord",NE:"Nordost",E:"Ost",SE:"Südost",S:"Süd",SW:"Südwest",W:"West",NW:"Nordwest",forward:"in Streckenrichtung",backward:"gegen die Streckenrichtung",both:"beide Richtungen"};
function richt(r){if(!r)return"";if(RICHT[r])return RICHT[r];if(/^\d+$/.test(r)){var a=+r,n=["Nord","Nordost","Ost","Südost","Süd","Südwest","West","Nordwest"];return n[Math.round(a/45)%8]}return String(r)}
function camRow(t){
  var lage="ca. km "+String(t.km).replace(".",",")+" der Strecke"+(t.ort?", bei "+esc(t.ort):"");
  var det=[];det.push(t.limit?"Tempolimit "+esc(t.limit)+" km/h":"Tempolimit im Datensatz nicht angegeben");
  var r=richt(t.richtung);if(r)det.push("Richtung "+esc(r));
  return '<li><span class="vk">📍</span><span><b>Feste Anlage</b> · '+lage+'<br><small class="note">'+det.join(" · ")+'</small></span></li>'}
function polRow(p){return '<li><span class="vk">📰</span><span><a href="'+esc(p.link)+'" target="_blank" rel="noopener noreferrer">'+esc(String(p.titel).replace(/\s+/g," ").trim())+'</a><br><small class="note">'+dt(p.datum)+' · Polizei Brandenburg, '+esc(p.kreis)+'</small></span></li>'}
function draw(){
  var box=document.getElementById("blitzerCard");if(!box)return;
  var head='<h2 class="sec">🚦 Kontrollen auf deiner Strecke</h2>';
  var warn='<p class="vorab"><b>Nur zur Planung vor der Abfahrt</b> – keine Warnung während der Fahrt; Anzeige ohne Gewähr; Messungen können jederzeit und überall stattfinden.</p>';
  if(!D){box.hidden=false;box.innerHTML='<details><summary><b>🚦 Kontrollen auf deiner Strecke</b><span class="note"> · Vorab-Übersicht</span></summary>'+warn+'<p class="note">'+(fail?"Daten gerade nicht erreichbar.":"Lade …")+'</p>'+links()+'</details>';return}
  var o=D.osm||{},t=o.treffer||[],pol=D.polizei||[],a=ageH(),alt=a!=null&&a>72||o.ok===false;
  box.hidden=false;
  box.innerHTML='<details><summary><b>🚦 Kontrollen auf deiner Strecke</b><span class="note"> · Vorab-Übersicht · '+t.length+(t.length===1?" feste Anlage":" feste Anlagen")+(pol.length?" · "+pol.length+" Polizeimeldung"+(pol.length>1?"en":""):"")+'</span></summary>'+warn+
   '<h3 class="vh">Feste Anlagen an der Strecke</h3>'+
   (t.length?'<ul class="vl">'+t.map(camRow).join("")+'</ul>':'<p class="note">Im Kartendatensatz ist an deiner Strecke (±'+(D.puffer_m||300)+' m) keine feste Anlage eingetragen.</p>')+
   '<p class="note">Nur fest eingetragene Anlagen; mobile Messungen sind hier nicht erfasst und der Datensatz kann unvollständig sein.</p>'+
   '<h3 class="vh">Polizei meldet Kontrollen in deiner Region</h3>'+
   (pol.length?'<ul class="vl">'+pol.map(polRow).join("")+'</ul>':'<p class="note">Zurzeit keine passenden Meldungen der Polizei in Oberhavel und Ostprignitz-Ruppin (Meldungen der letzten 60 Tage, nach Stichworten gefiltert).</p>')+
   links()+
   '<p class="note">Stand der Abfrage: '+hm(D.stand)+(alt?' <b class="bl">(veraltet)</b>':"")+' · Strecke '+(D.strecke_km||"?")+' km. Quellen: © OpenStreetMap-Mitwirkende (ODbL), Polizei Brandenburg (Titel und Link). Keine Ortung, kein Ton, keine Mitteilungen.</p></details>';
}
function links(){return '<p class="vlinks"><a href="'+ANT+'" target="_blank" rel="noopener noreferrer">Blitzer-Meldungen bei Antenne Brandenburg</a><br><a href="'+ATLAS+'" target="_blank" rel="noopener noreferrer">Messstellenatlas Landkreis Oberhavel</a></p>'}
function load(){
  fetch("data/blitzer-vorab.json?t="+Math.floor(Date.now()/3600000),{cache:"no-store"}).then(function(r){if(!r.ok)throw new Error("HTTP "+r.status);return r.json()}).then(function(j){D=j;fail=null;if(window.gkLog)window.gkLog("Info","Blitzer-Vorab: "+((j.osm&&j.osm.treffer||[]).length)+" feste Anlage(n), "+((j.polizei||[]).length)+" Polizeimeldung(en), Stand "+(j.stand||"?"));draw()}).catch(function(e){D=null;fail=1;if(window.gkLog)window.gkLog("Info","Blitzer-Vorab-Daten nicht verfügbar: "+(e&&e.message||e));draw()});
}
window.GKBlitzer={load:load,data:function(){return D}};
document.addEventListener("DOMContentLoaded",function(){draw();load()});
})();
