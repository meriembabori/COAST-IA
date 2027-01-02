'use strict';
const $=id=>document.getElementById(id), fmt=(n,d=2)=>Number(n).toLocaleString('fr-FR',{minimumFractionDigits:d,maximumFractionDigits:d}), signed=n=>(n>0?'+':'')+fmt(n);
const colors={mer:'#78b8d2',land:'#e7e5d6',corridor:'#3d8c80',secteur:'#a59884',erosion:'#da6b28',accretion:'#008c79',old:'#8050b6',recent:'#e4ac22'};
let data, geo, activeTab='dashboard', zoom=1, pan=[0,0], transform, dragging, api='', connected=false, live=null, busy=false;
const canvas=$('mapCanvas'), ctx=canvas.getContext('2d'), initialPeriod='2000-2026', layerState={mer:true,changement:true,trait:true,secteur:true,corridor:true,erosion:true,accretion:true};
function tab(t){activeTab=t;$('assistantSwitch').hidden=t==='sentinel';$('exportShortcut').hidden=t==='sentinel';if(t==='sentinel')$('assistantPanel').hidden=true;document.querySelector('.intro p').textContent=t==='sentinel'?'Saïdia – Moulouya – Ras El Ma, Maroc · Sentinel-2 2022–2026':'Saïdia – Moulouya – Ras El Ma, Maroc · Landsat 2000–2026';document.body.dataset.activeTab=t;document.querySelectorAll('.page').forEach(x=>x.hidden=x.id!==t);document.querySelectorAll('.nav').forEach(x=>x.classList.toggle('on',x.dataset.tab===t));if(t==='dashboard')requestAnimationFrame(draw);if(t==='exports'&&data)renderExports();if(window.plusTab&&data)window.plusTab(t)}
document.querySelectorAll('.nav').forEach(x=>x.addEventListener('click',()=>tab(x.dataset.tab)));$('exportShortcut').onclick=()=>tab('exports');
const getPeriod=()=>$('period').value, hasLive=()=>live&&live.period===getPeriod()&&live.method===$('methodSelect').value&&sameScope(), current=()=>hasLive()?live.stats:data.periods.find(r=>r.Periode===getPeriod());
const studio={base:'satellite',raster:null,rasterRequest:0,roi:[],drawing:false,hover:null,labels:true,opacity:.76,message:'',tileState:{}};
const TILE_BASE={satellite:'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',osm:'https://tile.openstreetmap.org/{z}/{x}/{y}.png'};
const STATIC_LABELS=[['Ras El Ma',-2.431,35.116],['Moulouya',-2.347,35.104],['Marina Saïdia',-2.291,35.091],['Plage Saïdia',-2.235,35.069]];
const merc=([lon,lat])=>[(lon+180)/360,(1-Math.log(Math.tan(Math.PI/4+Math.max(-85,Math.min(85,lat))*Math.PI/360))/Math.PI)/2];
const fromMerc=([x,y])=>[x*360-180,180/Math.PI*Math.atan(Math.sinh(Math.PI*(1-2*y)))];
function projectGeo(p,t=transform){const q=merc(p);return [(q[0]-t.mx)*t.scale+t.w/2+pan[0],(q[1]-t.my)*t.scale+t.h/2+pan[1]]}
function scopeKey(p){return JSON.stringify((p||[]).length>1&&JSON.stringify(p[0])===JSON.stringify(p[p.length-1])?p.slice(0,-1):p||[])}
function sameScope(){return live&&scopeKey(live.roi)===scopeKey(studio.roi)}
function mapMessage(message,type='info'){studio.message=message;const el=$('mapMessage');if(el){el.textContent=message;el.className='mapMessage '+type;el.hidden=!message}}
function setBase(base){studio.base=base;$('tileHint').hidden=true;document.querySelectorAll('[data-base]').forEach(b=>b.classList.toggle('active',b.dataset.base===base));$('baseAttribution').innerHTML=base==='satellite'?'Imagery © Esri, Maxar, Earthstar Geographics, GIS community':base==='osm'?'<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a>':'Fond analytique · GEE';draw()}
function updateTiles(id,template,t){
 const el=$(id);if(!el)return;
 if(!template){el.replaceChildren();return}
 const n=Math.min(18,Math.max(0,Math.round(Math.log2(t.scale/256)))),world=2**n,px=t.scale/world;
 const left=(t.mx-(t.w/2+pan[0])/t.scale)*world,top=(t.my-(t.h/2+pan[1])/t.scale)*world;
 const x0=Math.floor(left),y0=Math.floor(top),x1=Math.ceil(left+t.w/px),y1=Math.ceil(top+t.h/px),wanted=new Set();
 for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++){
  if(y<0||y>=world)continue;const xx=((x%world)+world)%world,key=template+'|'+n+'/'+x+'/'+y;wanted.add(key);
  let img=[...el.children].find(a=>a.dataset.key===key);
  if(img?.dataset.broken){img.remove();img=null} if(!img){img=document.createElement('img');img.alt='';img.draggable=false;img.dataset.key=key;img.referrerPolicy='strict-origin-when-cross-origin';img.src=template.replace('{z}',n).replace('{x}',xx).replace('{y}',y);img.addEventListener('error',()=>{img.dataset.broken='1';if(id==='rasterTiles')$('rasterHint').textContent='Certaines tuiles GEE sont indisponibles. Cliquer sur Charger pour réessayer.';else $('tileHint').hidden=false});img.addEventListener('load',()=>{if(id==='baseTiles')$('tileHint').hidden=true});el.append(img)}
  img.style.cssText='position:absolute;left:'+((x-left)*px)+'px;top:'+((y-top)*px)+'px;width:'+(px+.4)+'px;height:'+(px+.4)+'px;pointer-events:none';
 }
 for(const img of [...el.children])if(!wanted.has(img.dataset.key))img.remove();
}
function draw(){
 if(!data||!geo||activeTab!=='dashboard')return;
 const rect=canvas.getBoundingClientRect();if(!rect.width||!rect.height)return;
 const dpr=Math.min(window.devicePixelRatio||1,2),w=rect.width,h=rect.height;canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
 const b=data.bounds,lo=merc([b[0],b[3]]),hi=merc([b[2],b[1]]),scale=Math.min(Math.max(100,w-58)/(hi[0]-lo[0]),Math.max(100,h-40)/(hi[1]-lo[1]))*zoom;
 transform={scale,mx:(lo[0]+hi[0])/2,my:(lo[1]+hi[1])/2,w,h};
 const project=p=>projectGeo(p);
 updateTiles('baseTiles',TILE_BASE[studio.base],transform);
 updateTiles('rasterTiles',studio.raster?studio.raster.template:null,transform);
 $('rasterTiles').style.opacity=studio.opacity;
 const source=hasLive()?live.geojson:geo,features=source.features,years=getPeriod().split('-').map(Number),year=Number($('year').value);
 function path(g){ctx.beginPath();const polys=g.type==='Polygon'?[g.coordinates]:g.type==='MultiPolygon'?g.coordinates:[];for(const poly of polys)for(const ring of poly){ring.forEach((p,i)=>{const a=project(p);i?ctx.lineTo(...a):ctx.moveTo(...a)});ctx.closePath()}}
 function render(f,fill,stroke,width=1,dash=[]){path(f.geometry);ctx.setLineDash(dash);if(fill){ctx.fillStyle=fill;ctx.fill('evenodd')}if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=width;ctx.stroke()}ctx.setLineDash([])}
 const select=(type,filter=()=>true)=>features.filter(f=>f.properties.type===type&&filter(f.properties));
 const analytical=studio.base==='analytic'&&!studio.raster;
 if(analytical)select('zone').forEach(f=>render(f,'#e7e5d6','#9da8a0',.9));
 else select('zone').forEach(f=>render(f,null,'#e4e8e5a0',.7));
 if(layerState.mer&&!studio.raster)select('mer',p=>p.annee===year).forEach(f=>render(f,analytical?colors.mer:'#57b6d12c','#86d8e0',.8));
 if(layerState.corridor)select('corridor').forEach(f=>render(f,analytical?'#53a79b17':null,analytical?'#238b7d':'#65f0df',1.5,[7,5]));
 if(layerState.secteur)select('secteur').forEach(f=>render(f,null,analytical?'#8b9481':'#e5d3b1',1,[4,4]));
 if(layerState.trait)for(const [i,y] of years.entries())select('trait',p=>p.annee===y).forEach(f=>render(f,i?'#e4ac22':'#b18ae1',i?'#e4ac22':'#b18ae1',1.35));
 if(layerState.changement)select('changement',p=>p.periode===getPeriod()&&(p.classe===2?layerState.erosion:layerState.accretion)).forEach(f=>{let c=f.properties.classe===2?'#f58332':'#10b8a0';render(f,c,c,1.15)});
 if(hasLive()&&live.scope==='polygone')select('roi').forEach(f=>render(f,'#f4d43d18','#f9e25b',2,[5,4]));
 if(studio.roi.length){ctx.beginPath();studio.roi.forEach((p,i)=>{const q=project(p);i?ctx.lineTo(...q):ctx.moveTo(...q)});if(studio.drawing&&studio.hover)ctx.lineTo(...project(studio.hover));if(!studio.drawing||studio.roi.length>=3){ctx.closePath();ctx.fillStyle='#ffdc3f1d';ctx.fill()}ctx.strokeStyle='#ffda44';ctx.setLineDash([6,4]);ctx.lineWidth=2.4;ctx.stroke();ctx.setLineDash([]);for(const p of studio.roi){const q=project(p);ctx.beginPath();ctx.arc(...q,4,0,Math.PI*2);ctx.fillStyle='#ffda44';ctx.fill();ctx.strokeStyle='#143c42';ctx.lineWidth=1;ctx.stroke()}}
 if(studio.labels){ctx.font='600 12px system-ui';ctx.textAlign='center';
  for(const [name,x,y] of STATIC_LABELS){const p=project([x,y]),tw=ctx.measureText(name).width+16;if(p[0]<20||p[0]>w-20||p[1]<25||p[1]>h-32)continue;ctx.fillStyle='#123f47e8';ctx.fillRect(p[0]-tw/2,p[1]-13,tw,24);ctx.fillStyle='#fff';ctx.fillText(name,p[0],p[1]+3)}
  ctx.textAlign='left';
 }
 const lat=fromMerc([transform.mx,transform.my])[1],mpp=40075016.6856*Math.cos(lat*Math.PI/180)/scale,kmTarget=mpp>12?2:mpp>5?1:.5,px=kmTarget*1000/mpp;
 ctx.fillStyle='#ffffffed';ctx.fillRect(12,h-47,px+20,35);ctx.fillStyle='#203b38';ctx.fillRect(22,h-25,px,3);ctx.fillRect(22,h-29,2,8);ctx.fillRect(20+px,h-29,2,8);ctx.font='11px system-ui';ctx.fillText(kmTarget+' km',22,h-32);
}
function unproject(e){const r=canvas.getBoundingClientRect(),t=transform;if(!t)return null;return fromMerc([(e.clientX-r.left-t.w/2-pan[0])/t.scale+t.mx,(e.clientY-r.top-t.h/2-pan[1])/t.scale+t.my])}

function contains(r,p){let c=false;for(let i=0,j=r.length-1;i<r.length;j=i++){const a=r[i],b=r[j];if(((a[1]>p[1])!==(b[1]>p[1]))&&(p[0]<(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0]))c=!c}return c}
function inside(g,p){const polys=g.type==='Polygon'?[g.coordinates]:g.type==='MultiPolygon'?g.coordinates:[];return polys.some(poly=>contains(poly[0],p)&&!poly.slice(1).some(r=>contains(r,p)))}
canvas.addEventListener('pointerdown',e=>{dragging={x:e.clientX,y:e.clientY,origin:pan.slice(),moved:false};canvas.setPointerCapture(e.pointerId);$('mapTip').hidden=true});
canvas.addEventListener('pointermove',e=>{if(studio.drawing){studio.hover=unproject(e);draw()}else if(dragging){let dx=e.clientX-dragging.x,dy=e.clientY-dragging.y;if(Math.abs(dx)+Math.abs(dy)>4)dragging.moved=true;pan=[dragging.origin[0]+dx,dragging.origin[1]+dy];draw()}let p=unproject(e);if(p)$('coords').textContent=p[1].toFixed(5)+'° N · '+Math.abs(p[0]).toFixed(5)+'° O'});
canvas.addEventListener('pointerup',e=>{if(dragging&&!dragging.moved){const p=unproject(e);if(studio.drawing){if(p&&p[0]>=-2.46&&p[0]<=-2.195&&p[1]>=35.04&&p[1]<=35.19){if(studio.roi.length<100)studio.roi.push(p.map(x=>+x.toFixed(7)));$('roiLabel').textContent=studio.roi.length+' sommets · terminer le contour';draw()}else mapMessage('Restez dans la zone d’étude.','warning');dragging=null;return}const fc=(hasLive()?live.geojson:geo).features;const ch=fc.find(f=>f.properties.type==='changement'&&f.properties.periode===getPeriod()&&inside(f.geometry,p));const sec=fc.find(f=>f.properties.type==='secteur'&&inside(f.geometry,p));if(ch||sec){$('mapTip').textContent=(ch?(ch.properties.classe===2?'Transition terre → eau':'Transition eau → terre')+' · ':'')+(sec?sec.properties.Secteur:'')+' · '+getPeriod();$('mapTip').hidden=false}}dragging=null});
canvas.addEventListener('pointercancel',()=>dragging=null);
canvas.addEventListener('wheel',e=>{e.preventDefault();setZoom(zoom*Math.exp(-e.deltaY*.0015))},{passive:false});
function setZoom(v){zoom=Math.max(.85,Math.min(12,v));draw()}$('zoomIn').onclick=()=>setZoom(zoom*1.35);$('zoomOut').onclick=()=>setZoom(zoom/1.35);$('zoomReset').onclick=()=>{zoom=1;pan=[0,0];draw()};
new ResizeObserver(()=>draw()).observe($('map'));document.querySelectorAll('[data-layer]').forEach(x=>x.onchange=()=>{layerState[x.dataset.layer]=x.checked;draw()});
function chart(container, rows, name, currentKey){if(name==='Periode'){periodColumns(container,rows,currentKey);return;}const max=Math.max(...rows.flatMap(r=>[r.Erosion_ha,r.Accretion_ha]),1)*1.12;container.innerHTML='';for(const r of rows){let div=document.createElement('div');div.className='barGroup'+(r[name]===currentKey?' selected':'');const label=document.createElement('span');label.className='barLabel';label.textContent=r[name].replace('Saidia','Saïdia');const pair=document.createElement('div');pair.className='barPair';for(const [k,c] of [['Erosion_ha','e'],['Accretion_ha','a']]){const row=document.createElement('div');row.className='barLine';const bar=document.createElement('i');bar.className=c;bar.style.width=(r[k]/max*86)+'%';const val=document.createElement('span');val.textContent=fmt(r[k],1);row.append(bar,val);pair.append(row)}div.append(label,pair);container.append(div);if(name==='Periode')div.onclick=()=>{$('period').value=r[name];refresh(true)}}let legend=document.createElement('div');legend.className='barLegend';legend.innerHTML='<span><i class="swatch erosion"></i>Érosion apparente</span><span><i class="swatch accretion"></i>Accrétion apparente</span>';container.append(legend)}
function periodColumns(container,rows,currentKey){
 const values=rows.flatMap(r=>[+r.Erosion_ha,+r.Accretion_ha,+r.Bilan_net_ha]),hi=Math.max(1,...values)*1.12,lo=Math.min(0,...values)*1.12,span=hi-lo,zero=100*hi/span;
 container.replaceChildren();const chart=document.createElement('div');chart.className='columnChart';chart.style.setProperty('--zero',zero+'%');const axis=document.createElement('div');axis.className='columnAxis';for(const [v,y] of [[hi,0],[0,zero],[lo,100]]){if(v===lo&&lo===0)continue;const l=document.createElement('span');l.textContent=fmt(v,0);l.style.top=y+'%';axis.append(l)}chart.append(axis);
 for(const row of rows){const group=document.createElement('div');group.className='columnGroup'+(row.Periode===currentKey?' selected':'');const plot=document.createElement('div');plot.className='columnPlot';for(const [key,cls,label] of [['Erosion_ha','e','Érosion'],['Accretion_ha','a','Accrétion'],['Bilan_net_ha','n','Bilan net']]){const v=+row[key],bar=document.createElement('div');bar.className='column '+cls;bar.style.top=(v>=0?zero-100*v/span:zero)+'%';bar.style.height=Math.max(.8,100*Math.abs(v)/span)+'%';bar.title=label+' : '+fmt(v)+' ha';bar.setAttribute('aria-label',bar.title);plot.append(bar)}const caption=document.createElement('button');caption.className='columnCaption';caption.textContent=row.Periode.replace('-','–');caption.onclick=()=>{$('period').value=row.Periode;refresh(true)};group.append(plot,caption);chart.append(group)}
 const legend=document.createElement('div');legend.className='barLegend';legend.innerHTML='<span><i class="swatch erosion"></i>Érosion</span><span><i class="swatch accretion"></i>Accrétion</span><span><i class="swatch netSwatch"></i>Bilan net</span>';container.append(chart,legend)
}
function refresh(resetYear=false){if(!data)return;if(resetYear){$('year').value=getPeriod().split('-')[1];if(studio.raster&&studio.raster.year!==+$('year').value){studio.rasterRequest++;studio.raster=null;$('indexLegend').hidden=true;$('rasterHint').textContent='Année modifiée · rechargez la couche.'}}const r=current(),isLive=hasLive();const validYears=getPeriod().split('-');for(const opt of $('year').options)opt.disabled=!!isLive&&!validYears.includes(opt.value);if(isLive&&!validYears.includes($('year').value))$('year').value=validYears[1];$('erosion').textContent=fmt(r.Erosion_ha);$('accretion').textContent=fmt(r.Accretion_ha);$('net').textContent=signed(r.Bilan_net_ha);$('net').className=r.Bilan_net_ha>=0?'green':'red';$('erRate').textContent=fmt(r.Erosion_ha_an)+' ha/an';$('acRate').textContent=fmt(r.Accretion_ha_an)+' ha/an';$('coverage').textContent=fmt(r.Couverture_pct,2)+' % de couverture commune';$('coverageBar').style.width=Math.min(100,r.Couverture_pct)+'%';$('mapSub').textContent=getPeriod().replace('-','–')+' · '+(isLive?live.method+' (nouveau calcul)':'Random Forest (archive V3)');$('sectorSubtitle').textContent='Transitions '+getPeriod().replace('-','–');const sectors=isLive?live.sectors:data.sectors.filter(x=>x.Periode===getPeriod());const periods=isLive?[r]:data.periods;chart($('periodChart'),periods,'Periode',getPeriod());chart($('sectorChart'),sectors,'Secteur');$('sectorTable').innerHTML='';for(const s of sectors){let tr=document.createElement('tr');for(const v of [s.Secteur.replace('Saidia','Saïdia'),fmt(s.Erosion_ha),fmt(s.Accretion_ha),signed(s.Bilan_net_ha),fmt(s.Surface_valide_ha)]){let td=document.createElement('td');td.textContent=v;tr.append(td)}$('sectorTable').append(tr)}$('runHint').textContent=isLive?'Nouveau calcul reçu depuis le backend. Les exports V3 restent archivés.':$('methodSelect').value!=='Random Forest'?'Les résultats affichés restent ceux de Random Forest jusqu’au recalcul cloud.':'Connectez le backend Python pour recalculer les couches. Les données archivées sont consultables sans compte.';$('mapTip').hidden=true;draw();refreshStudio()}
$('period').onchange=()=>refresh(true);$('year').onchange=draw;$('methodSelect').onchange=()=>refresh();
// Contrôle de référence : RF V3 archivé, NDWI et MNDWI testés dans GEE
// le 22/12/2026 sur les mêmes points réservés. Lignes = références, colonnes = prédictions.
const validationIndices={
 'NDWI':{2000:[[50,0],[0,50]],2010:[[49,1],[0,50]],2018:[[50,0],[0,50]],2026:[[47,3],[0,50]]},
 'MNDWI':{2000:[[50,0],[0,50]],2010:[[49,1],[0,50]],2018:[[50,0],[0,50]],2026:[[50,0],[0,50]]}
};
function metrics(m){
 const [[a,b],[c,d]]=m,n=a+b+c+d,p=(a+d)/n,pe=((a+b)*(a+c)+(c+d)*(b+d))/(n*n);
 const div=(x,y)=>y?100*x/y:null;
 return {n,accuracy:p*100,kappa:pe===1?null:(p-pe)/(1-pe),prodEau:div(a,a+b),prodTerre:div(d,c+d),utilEau:div(a,a+c),utilTerre:div(d,b+d)};
}
function validation(){
 const box=$('validation').querySelector('.content'),methods=['Random Forest','NDWI','MNDWI'];
 const rows=data.validation.flatMap(r=>methods.map(method=>({year:r.Annee,method,source:r.Source,matrix:method==='Random Forest'?r.Matrice:validationIndices[method][r.Annee]}))).map(r=>({...r,...metrics(r.matrix)}));
 const f=(x,d=2)=>x===null?'—':fmt(x,d);
 box.innerHTML='<h2>Comparaison des méthodes : contrôle spatial</h2><p>Points de référence réservés issus de JRC pour 2000/2010 et Dynamic World + Sentinel-2 SCL pour 2018/2026. Accord avec des produits satellitaires, non validation terrain.</p>'+
 '<div class="scroll"><table><thead><tr><th>Méthode</th><th>2000</th><th>2010</th><th>2018</th><th>2026</th><th>Accord global pondéré</th></tr></thead><tbody id="compValid"></tbody></table></div>'+
 '<h3>Contrôle par méthode</h3><div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:12px 0"><label for="validMethod">Méthode</label><select id="validMethod" style="width:auto;min-width:180px"><option>Random Forest</option><option>NDWI</option><option>MNDWI</option></select><button id="validCSV" class="secondary" type="button">Exporter la comparaison CSV</button></div><p id="validMethodDesc"></p>'+
 '<div id="validCards" class="validCards"></div><h3>Matrices de confusion (référence × prédiction)</h3><div id="matrices" class="matrices"></div>'+
 '<h3>Précisions par classe (%)</h3><div class="scroll"><table><thead><tr><th>Année</th><th>Producteur eau</th><th>Producteur terre</th><th>Utilisateur eau</th><th>Utilisateur terre</th><th>Points valides</th><th>Kappa</th></tr></thead><tbody id="byClass"></tbody></table></div>'+
 '<h3>Validation interne — Random Forest uniquement</h3><div class="scroll"><table><thead><tr><th>Année</th><th>Pixels</th><th>Exactitude (%)</th><th>Kappa</th></tr></thead><tbody id="internalTable"></tbody></table></div>'+
 '<p class="warning">Contrôle sur des points à forte confiance, non représentatifs de toutes les limites eau-terre. RF V3 évalué avant nettoyage ; NDWI/MNDWI après nettoyage. Un point de 2018 est masqué pour RF. Le seuil MNDWI a été retenu après examen de ces références : son score ne constitue donc pas une validation indépendante. Les marées et l’incertitude positionnelle ne sont pas évaluées. Les scores ne suffisent pas à identifier la meilleure méthode de suivi côtier.</p>';
 for(const method of methods){const group=rows.filter(r=>r.method===method);const n=group.reduce((s,r)=>s+r.n,0),correct=group.reduce((s,r)=>s+r.matrix[0][0]+r.matrix[1][1],0);const tr=document.createElement('tr');for(const val of [method,...group.map(r=>f(r.accuracy,0)+' % ('+r.n+')'),f(100*correct/n)+' % ('+correct+'/'+n+')']){const td=document.createElement('td');td.textContent=val;tr.append(td)}$('compValid').append(tr)}
 const render=()=>{const method=$('validMethod').value;const descriptions={'Random Forest':'Landsat SR · archive V3 · 100 arbres','NDWI':'Landsat SR · seuil 0 · matrices calculées dans GEE le 22/12/2026','MNDWI':'Landsat TOA · seuil commun 0,10 · matrices calculées dans GEE le 22/12/2026'};$('validMethodDesc').textContent=descriptions[method];
 for(const id of ['validCards','matrices','byClass'])$(id).innerHTML='';
 for(const r of rows.filter(r=>r.method===method)){let card=document.createElement('div');card.className='vcard';card.innerHTML='<h3>'+r.year+'</h3><b>'+f(r.accuracy,0)+' %</b><small>'+r.n+' points valides · Kappa '+f(r.kappa,3)+'</small>';$('validCards').append(card);let m=document.createElement('div');m.className='matrix';m.innerHTML='<b>'+r.year+'</b><table><thead><tr><th>Réf. / préd.</th><th>Eau</th><th>Terre</th></tr></thead><tbody><tr><th>Eau</th><td>'+r.matrix[0][0]+'</td><td>'+r.matrix[0][1]+'</td></tr><tr><th>Terre</th><td>'+r.matrix[1][0]+'</td><td>'+r.matrix[1][1]+'</td></tr></tbody></table><small>'+r.source.replaceAll('_',' ')+'</small>';$('matrices').append(m);let tr=document.createElement('tr');for(const v of [r.year,f(r.prodEau),f(r.prodTerre),f(r.utilEau),f(r.utilTerre),r.n,f(r.kappa,3)]){let td=document.createElement('td');td.textContent=v;tr.append(td)}$('byClass').append(tr)}};
 $('validMethod').onchange=render;render();
 for(const r of data.internal){let tr=document.createElement('tr');for(const v of [r.Annee,r.Pixels_validation,fmt(r.Accuracy),fmt(r.Kappa,3)]){let td=document.createElement('td');td.textContent=v;tr.append(td)}$('internalTable').append(tr)}
 $('validCSV').onclick=()=>{const csv=['Annee;Methode;Eau_Eau;Eau_Terre;Terre_Eau;Terre_Terre;N;Accord_pct;Kappa;Prod_eau;Prod_terre;Util_eau;Util_terre;Source',...rows.map(r=>[r.year,r.method,...r.matrix.flat(),r.n,r.accuracy,r.kappa,r.prodEau,r.prodTerre,r.utilEau,r.utilTerre,r.source].join(';'))].join('\n');const url=URL.createObjectURL(new Blob(['\ufeff'+csv],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='COAST-IA_comparaison_validation.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),3000)};
 // La comparaison des réflectances figure dans les détails scientifiques de la méthodologie.
}

$('viewDownload').onclick=()=>{const cn=document.createElement('canvas');cn.width=canvas.width;cn.height=canvas.height+112;const c=cn.getContext('2d'),d=canvas.width/canvas.clientWidth;c.fillStyle='#e6ece7';c.fillRect(0,0,cn.width,cn.height);if(studio.raster&&api===''){for(const img of $('rasterTiles').children){if(img.complete&&img.naturalWidth){c.globalAlpha=studio.opacity;c.drawImage(img,parseFloat(img.style.left)*d,parseFloat(img.style.top)*d,parseFloat(img.style.width)*d,parseFloat(img.style.height)*d)}}c.globalAlpha=1}c.drawImage(canvas,0,0);c.fillStyle='#fff';c.fillRect(0,canvas.height,cn.width,112);c.fillStyle='#153d43';c.font='bold 17px sans-serif';c.fillText('COAST-IA · '+getPeriod()+' · '+(hasLive()?live.method:'Random Forest / archive'),15,canvas.height+25);c.font='13px sans-serif';c.fillText('Brun-orange : terre → eau | Vert : eau → terre | Violet : initial | Jaune : final',15,canvas.height+49);c.fillText((studio.raster?studio.raster.index+' · '+studio.raster.year+' | ':'')+'Carte analytique GEE, 30 m · Fond tiers non inclus · '+(hasLive()&&live.scope==='polygone'?'polygone':'corridor'),15,canvas.height+73);const a=document.createElement('a');a.download='COAST-IA_'+getPeriod()+'_'+(hasLive()?live.method.replaceAll(' ','_'):'RF_archive')+'_'+(hasLive()&&live.scope==='polygone'?'polygone':'corridor')+'_analytique.png';try{a.href=cn.toDataURL('image/png');a.click()}catch(e){mapMessage('PNG indisponible. Exporter la carte GeoJSON.','warning')}};
async function downloadPlanche(format){
 const period=getPeriod(),actual=hasLive(),job=actual?live.job_id:null;
 const name='COAST-IA_Landsat_'+period+'.'+format;
 try{
  const url=actual?api+'/api/map/'+period+'.'+format+'?job_id='+encodeURIComponent(job):'maps/Carte_'+period+'.'+format;
  const res=await fetch(url);if(!res.ok)throw Error('Planche indisponible.');
  const blob=await res.blob(),href=URL.createObjectURL(blob),a=document.createElement('a');a.href=href;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(href),3000);
 }catch(e){mapMessage(e.message,'warning');alert(e.message)}
}
$('mapDownload').onclick=()=>downloadPlanche('png');
$('mapPdf').onclick=()=>downloadPlanche('pdf');
function openConnect(){ $('connectionResult').textContent=connected?'Moteur Earth Engine connecté.':'Vérifiez la disponibilité du moteur de calcul.';if(!$('connectionDialog').open)$('connectionDialog').showModal()}$('connect').onclick=openConnect;
async function connect(url='',quiet=false){try{if(location.protocol==='file:')throw Error('Ouvrez le site hébergé ou le serveur local pour utiliser le calcul cloud.');const health=await fetch('/api/health',{signal:AbortSignal.timeout(5000),cache:'no-store'});if(!health.ok||!(await health.json()).archive)throw Error('Serveur COAST-IA indisponible.');const res=await fetch('/api/status',{signal:AbortSignal.timeout(25000),cache:'no-store'});if(!res.ok){let detail='Serveur indisponible.';try{const body=await res.json();if(typeof body.detail==='string')detail=body.detail}catch{}throw Error(detail)}const s=await res.json();window.CoastHosted=!!s.hosted;if(!s.ready)throw Error(s.message||'Earth Engine indisponible.');api='';connected=true;$('status').textContent='Cloud connecté';$('connectionResult').textContent='Connexion Earth Engine vérifiée.';return true}catch(e){connected=false;$('status').textContent='Résultats archivés';if(!quiet)$('connectionResult').textContent='Non connecté : '+e.message;return false}}
$('testConnect').onclick=async()=>{const b=$('testConnect');b.disabled=true;$('connectionResult').textContent='Vérification en cours…';try{await connect('')}finally{b.disabled=false}};
$('liveRun').onclick=async()=>{if(busy)return;if(studio.drawing){mapMessage('Terminez le polygone avant le calcul.','warning');return}if(!connected){openConnect();return}busy=true;window.CoastSolutions?.setBusy('landsat',true);$('liveRun').disabled=true;$('liveRun').textContent='Calcul en cours…';const period=getPeriod(),method=$('methodSelect').value,roi=studio.roi.length?studio.roi.map(p=>p.slice()):null;mapMessage('Calcul Earth Engine en cours…','working');try{const res=await fetch(api+'/api/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({period,method,roi})});if(!res.ok){const er=await res.json().catch(()=>({}));throw Error(typeof er.detail==='string'?er.detail:'Impossible de lancer le calcul.')}const {id}=await res.json();for(let i=0;i<180;i++){await new Promise(r=>setTimeout(r,3000));const j=await (await fetch(api+'/api/jobs/'+id)).json();$('runHint').textContent=j.message||j.status;mapMessage(j.message||j.status,'working');if(j.status==='done'){live=j.result;refresh(true);mapMessage('Calcul terminé · '+live.method+' · '+(live.scope==='polygone'?'polygone':'corridor'),'success');if(activeTab==='transects')renderTransects();if(activeTab==='exports')renderExports();break}if(j.status==='error')throw Error(j.message);if(i===179)throw Error('Délai dépassé. Vérifiez le serveur.')}}catch(e){$('runHint').textContent='Calcul non terminé : '+e.message;mapMessage(e.message,'warning')}finally{busy=false;window.CoastSolutions?.setBusy('landsat',false);$('liveRun').disabled=false;$('liveRun').textContent='Relancer dans Earth Engine ↗'}};
// Transects calculés sur les contours GEE en Python ; aucun déplacement interpolé.
let transectArchive=null, transectResult=null;
function initTransects(){
 const nav=document.createElement('button');nav.className='nav';nav.dataset.tab='transects';nav.textContent='Transects';const before=document.querySelector('[data-tab="method"]');before.before(nav);nav.onclick=()=>{tab('transects');$('transectPeriod').value=getPeriod();renderTransects()};
 const page=document.createElement('section');page.id='transects';page.className='page';page.hidden=true;
 page.innerHTML='<div class="panel content"><h2>Déplacements du trait de côte</h2><p>Transects fixes espacés de 250 m, orientés vers la mer. Déplacement net (NSM) et taux entre les deux dates (EPR). Les profils non conformes sont exclus.</p><div style="display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin:16px 0"><label for="transectPeriod">Période</label><select id="transectPeriod" style="width:auto;min-width:140px"><option>2000-2010</option><option>2010-2018</option><option>2018-2026</option><option>2000-2026</option></select><label for="transectSource">Source</label><select id="transectSource" style="width:auto;max-width:100%"><option value="auto">Dernier calcul compatible / archive</option><option value="archive">Archive Random Forest</option></select><button id="transectCSV" class="secondary">CSV</button><button id="transectGeo" class="secondary">GeoJSON</button></div><p id="transectStatus"></p><div id="transectCards" class="validCards"></div><h3>Carte des transects</h3><canvas id="transectMap" style="display:block;position:relative;inset:auto;cursor:default;touch-action:auto;width:100%;height:370px;background:#e7e5d6;border:1px solid #dfe5df;border-radius:6px"></canvas><p><span style="color:#c45645">●</span> Recul ≥ 30 m &nbsp; <span style="color:#137b64">●</span> Avancée ≥ 30 m &nbsp; <span style="color:#706a59">●</span> Variation &lt; 30 m &nbsp; <span style="color:#aaa">●</span> Exclu</p><h3>Déplacement net par transect (m)</h3><canvas id="transectChart" style="display:block;position:relative;inset:auto;cursor:default;touch-action:auto;width:100%;height:240px;background:#f8faf7;border:1px solid #dfe5df;border-radius:6px"></canvas><h3>Résultats par profil</h3><div class="scroll" style="max-height:420px;overflow:auto"><table><thead><tr><th>Profil</th><th>Distance (m)</th><th>Secteur</th><th>NSM (m)</th><th>EPR (m/an)</th><th>Contrôle</th></tr></thead><tbody id="transectRows"></tbody></table></div><p class="warning">Analyse exploratoire : repère métrique local WGS84 (approximation tangente), résolution Landsat 30 m, sans correction des marées ni incertitude positionnelle mesurée. Variations &lt; 30 m non interprétées comme des déplacements fiables. NSM positif vers la mer, négatif vers la terre. Les ports, embouchures et aménagements restent à interpréter ; ne pas confondre avec une mesure de terrain.</p></div>';
 $('validation').after(page);
 $('transectPeriod').onchange=renderTransects;$('transectSource').onchange=renderTransects;
 $('transectCSV').onclick=()=>{if(!transectResult)return;const t=transectResult;const csv=['Profil;Chainage_m;Secteur;NSM_m;EPR_m_an;Statut;Periode;Methode;Source',...t.rows.map(r=>[r.id,r.chainage_m,r.secteur,r.nsm_m??'',r.epr_m_an??'',r.statut,t.period,t.method,t.source].map(x=>'"'+String(x).replaceAll('"','""')+'"').join(';'))].join('\n');downloadTransect('\ufeff'+csv,'COAST-IA_transects_'+t.period+'.csv','text/csv;charset=utf-8')};
 $('transectGeo').onclick=()=>{if(!transectResult)return;const t=transectResult;const fc={type:'FeatureCollection',features:t.rows.map(r=>({type:'Feature',geometry:{type:'LineString',coordinates:r.line},properties:{id:r.id,chainage_m:r.chainage_m,secteur:r.secteur,nsm_m:r.nsm_m,epr_m_an:r.epr_m_an,statut:r.statut,periode:t.period,methode:t.method,source:t.source}}))};downloadTransect(JSON.stringify(fc),'COAST-IA_transects_'+t.period+'.geojson','application/geo+json')};
 const observer=new ResizeObserver(()=>{if(activeTab==='transects'&&transectResult)drawTransects(transectResult)});observer.observe($('transectMap'));observer.observe($('transectChart'));
 fetch('data/transects.json').then(r=>{if(!r.ok)throw Error('Archive indisponible');return r.json()}).then(j=>{transectArchive=j;if(activeTab==='transects')renderTransects();if(activeTab==='exports')renderExports()}).catch(()=>{if(activeTab==='transects')$('transectStatus').textContent='Archive indisponible. Lancez un calcul cloud ou vérifiez le fichier transects.json.'});
}
function downloadTransect(content,name,type){let u=URL.createObjectURL(new Blob([content],{type}));let a=document.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),3000)}
function transectColor(r){return r.nsm_m===null?'#a8aeaa':r.nsm_m<=-30?'#c45645':r.nsm_m>=30?'#137b64':'#77715d'}
function renderTransects(){
 if(!data||!$('transectPeriod'))return;
 const period=$('transectPeriod').value,useLive=$('transectSource').value==='auto'&&live&&live.period===period&&live.transects;
 const scoped=$('transectSource').value==='auto'&&live&&live.period===period&&live.scope==='polygone';if(scoped&&!live.transects){transectResult=null;$('transectStatus').textContent='Transects non calculés pour le polygone. Choisir Archive RF ou recalculer le corridor complet.';$('transectCards').innerHTML='';$('transectRows').innerHTML='';for(const id of ['transectMap','transectChart']){const c=$(id);c.getContext('2d').clearRect(0,0,c.width,c.height)}return}const result=useLive?live.transects:transectArchive?.[period];transectResult=null;
 if(!result){$('transectStatus').textContent='Chargement… ou archive indisponible.';$('transectCards').innerHTML='';$('transectRows').innerHTML='';for(const id of ['transectMap','transectChart']){const c=$(id);c.getContext('2d').clearRect(0,0,c.width,c.height)}return}
 transectResult={...result,method:useLive?live.method:'Random Forest',source:useLive?'Calcul GEE + Python':'Archive V3 + Python',features:(useLive?live.geojson:geo).features};
 const s=result.summary;const t=transectResult;
 $('transectStatus').textContent=t.method+' · '+t.source+' · '+s.total+' profils · '+s.valid+' exploitables · '+s.excluded+' exclus';
 const val=x=>x===null?'—':signed(x)+' m';
 $('transectCards').innerHTML=[['Profils exploitables',s.valid+'/'+s.total],['Recul ≥ 30 m',s.retreat],['Avancée ≥ 30 m',s.advance],['NSM médian',val(s.median_m)]].map(([title,value])=>'<div class="vcard"><h3>'+title+'</h3><b>'+value+'</b></div>').join('');
 $('transectRows').innerHTML='';for(const r of result.rows){const tr=document.createElement('tr');for(const v of [r.id,r.chainage_m,r.secteur,r.nsm_m===null?'—':signed(r.nsm_m),r.epr_m_an===null?'—':signed(r.epr_m_an),r.statut]){const td=document.createElement('td');td.textContent=v;tr.append(td)}$('transectRows').append(tr)}requestAnimationFrame(()=>drawTransects(t));
}
function prepareCanvas(id){const c=$(id),w=c.clientWidth,h=c.clientHeight;if(!w||!h)return null;const d=Math.min(devicePixelRatio||1,2);c.width=w*d;c.height=h*d;const k=c.getContext('2d');k.setTransform(d,0,0,d,0,0);return {k,w,h}}
function drawTransects(t){
 const map=prepareCanvas('transectMap'),chart=prepareCanvas('transectChart');if(!map||!chart)return;
 {const {k,w,h}=map,b=data.bounds,cos=Math.cos(35.115*Math.PI/180),scale=Math.min((w-50)/((b[2]-b[0])*cos),(h-35)/(b[3]-b[1])),cx=(b[0]+b[2])/2,cy=(b[1]+b[3])/2;
 const project=p=>[(p[0]-cx)*cos*scale+w/2,(cy-p[1])*scale+h/2];const line=(ps,color,width)=>{k.beginPath();ps.forEach((p,i)=>{const q=project(p);i?k.lineTo(...q):k.moveTo(...q)});k.strokeStyle=color;k.lineWidth=width;k.stroke()};
 const poly=(g,fill)=>{k.beginPath();const ps=g.type==='Polygon'?[g.coordinates]:g.type==='MultiPolygon'?g.coordinates:[];for(const p of ps)for(const ring of p){ring.forEach((p,i)=>{const q=project(p);i?k.lineTo(...q):k.moveTo(...q)});k.closePath()}k.fillStyle=fill;k.fill('evenodd')};k.fillStyle='#e7e5d6';k.fillRect(0,0,w,h);const y=+t.period.split('-')[1];
 for(const f of t.features)if(f.properties.type==='mer'&&f.properties.annee===y)poly(f.geometry,'#78b8d2');
 for(const r of t.rows){line(r.line,transectColor(r),r.nsm_m===null?.65:1.4);if(r.initial&&r.final){line([r.initial,r.final],transectColor(r),3);const q=project(r.final);k.fillStyle=transectColor(r);k.beginPath();k.arc(...q,2,0,Math.PI*2);k.fill()}}
 k.fillStyle='#203b38';k.font='12px system-ui';k.fillText('N ↑',w-35,20);const px=2/111.32*scale;k.fillRect(15,h-22,px,3);k.fillText('2 km',15,h-28);
 }
 {const {k,w,h}=chart;const v=t.rows.filter(r=>r.nsm_m!==null);const max=Math.max(30,...v.map(r=>Math.abs(r.nsm_m)))*1.1;const x0=52,y0=h/2,width=w-x0-15,scale=(h/2-28)/max,step=width/t.rows.length;k.fillStyle='#f8faf7';k.fillRect(0,0,w,h);k.fillStyle='#dfe5df';k.fillRect(x0,y0-30*scale,width,60*scale);k.strokeStyle='#64736c';k.beginPath();k.moveTo(x0,y0);k.lineTo(w-15,y0);k.stroke();k.fillStyle='#425b52';k.font='11px system-ui';k.fillText('0 m',7,y0+4);k.fillText('+'+max.toFixed(0),7,24);k.fillText('−'+max.toFixed(0),7,h-22);t.rows.forEach((r,i)=>{if(r.nsm_m!==null){const bh=r.nsm_m*scale;k.fillStyle=transectColor(r);k.fillRect(x0+i*step,y0-Math.max(bh,0),Math.max(1,step*.72),Math.max(1,Math.abs(bh)))}if(i%10===0){k.fillStyle='#425b52';k.fillText(r.id,x0+i*step,h-5)}});}
}

// Exports de la sélection affichée : ne jamais étiqueter une archive RF comme NDWI/MNDWI.
function exportContext(){
 const period=getPeriod(),actual=!!hasLive(),method=actual?live.method:'Random Forest',source=actual?'Nouveau calcul GEE + Python':'Archive V3';
 const years=period.split('-').map(Number),stats=current(),sectors=actual?live.sectors:data.sectors.filter(x=>x.Periode===period);
 const f=(actual?live.geojson:geo).features.filter(x=>{const p=x.properties;return ['zone','corridor','secteur','roi'].includes(p.type)||(['mer','trait'].includes(p.type)&&years.includes(p.annee))||(p.type==='changement'&&p.periode===period)});
 return {period,actual,method,source,stats,sectors,features:f,details:actual?live.method_details:null,scope:actual&&live.scope==='polygone'?'Polygone':'Corridor'};
}
function exportName(ctx,type,extension){return 'COAST-IA_'+ctx.period+'_'+ctx.scope+'_'+ctx.method.replaceAll(' ','_')+'_'+(ctx.actual?'cloud':'archive')+'_'+type+'.'+extension}
function csvCell(v){return '"'+String(v??'').replaceAll('"','""')+'"'}
function csvRows(columns,rows){return '\ufeff'+[columns.join(';'),...rows.map(r=>columns.map(c=>csvCell(r[c])).join(';'))].join('\r\n')}
function initExports(){
 const root=$('exports').querySelector('.content'),div=document.createElement('div');div.id='liveExportPanel';div.style.cssText='background:#f8faf7;border:1px solid #cbd9d0;border-radius:8px;padding:16px;margin:12px 0 24px';
 div.innerHTML='<h3 style="margin:0 0 8px">Exporter la sélection active</h3><p id="exportCurrentInfo" aria-live="polite"></p><div style="display:flex;flex-wrap:wrap;gap:8px;margin:12px 0"><button id="exportCurrentStats" class="primary">Bilan CSV</button><button id="exportCurrentSectors" class="secondary">Secteurs CSV</button><button id="exportCurrentGeo" class="secondary">Carte GeoJSON</button><button id="exportCurrentPng" class="secondary">Planche PNG</button><button id="exportCurrentPdf" class="secondary">Planche PDF</button><button id="exportCurrentTransects" class="secondary">Transects CSV</button></div><p id="exportCurrentNote" class="subtle"></p>';
 const links=root.querySelector('.downloads');const archiveHeader=document.createElement('h3');archiveHeader.textContent='Archives cartographiques V3 · Random Forest';root.insertBefore(div,links);root.insertBefore(archiveHeader,links);
 $('exportCurrentStats').onclick=()=>{const c=exportContext(),fields=['Periode','Methode','Source','Zone_calcul','Surface_analyse_ha','Duree_ans','Resolution_m','Eau_inchangee_ha','Terre_inchangee_ha','Erosion_ha','Accretion_ha','Bilan_net_ha','Erosion_ha_an','Accretion_ha_an','Surface_valide_ha','Couverture_pct','Seuil_MNDWI','Donnees_MNDWI'];downloadTransect(csvRows(fields,[{...c.stats,Periode:c.period,Methode:c.method,Source:c.source,Zone_calcul:c.scope}]),exportName(c,'bilan','csv'),'text/csv;charset=utf-8')};
 $('exportCurrentSectors').onclick=()=>{const c=exportContext(),fields=['Periode','Methode','Source','Zone_calcul','Secteur','Erosion_ha','Accretion_ha','Bilan_net_ha','Surface_valide_ha'];downloadTransect(csvRows(fields,c.sectors.map(r=>({...r,Periode:c.period,Methode:c.method,Source:c.source,Zone_calcul:c.scope}))),exportName(c,'secteurs','csv'),'text/csv;charset=utf-8')};
 $('exportCurrentGeo').onclick=()=>{const c=exportContext(),fc={type:'FeatureCollection',coast_ia:{periode:c.period,methode:c.method,source:c.source,details:c.details,scope:c.scope,resolution_m:30},features:c.features.map(f=>({...f,properties:{...f.properties,methode:c.method,source:c.actual?'cloud':'archive_V3'}}))};downloadTransect(JSON.stringify(fc),exportName(c,'carte','geojson'),'application/geo+json')};
 $('exportCurrentPng').onclick=()=>downloadPlanche('png');$('exportCurrentPdf').onclick=()=>downloadPlanche('pdf');
 $('exportCurrentTransects').onclick=()=>{const c=exportContext();const t=c.actual?live.transects:transectArchive?.[c.period];if(!t)return;const fields=['Profil','Chainage_m','Secteur','NSM_m','EPR_m_an','Statut','Periode','Methode','Source'];const rows=t.rows.map(r=>({Profil:r.id,Chainage_m:r.chainage_m,Secteur:r.secteur,NSM_m:r.nsm_m,EPR_m_an:r.epr_m_an,Statut:r.statut,Periode:c.period,Methode:c.method,Source:c.source}));downloadTransect(csvRows(fields,rows),exportName(c,'transects','csv'),'text/csv;charset=utf-8')};
 renderExports();
}
function renderExports(){
 if(!$('exportCurrentInfo')||!data)return;const c=exportContext();
 $('exportCurrentInfo').textContent=c.period+' · '+c.method+' · '+c.source+' · '+c.scope;
 $('exportCurrentNote').textContent=c.actual?'Les exports reprennent les résultats du calcul cloud affiché. Les fichiers d’archive ci-dessous ne sont pas modifiés.':'Les résultats actuels sont ceux de Random Forest V3. Pour exporter NDWI ou MNDWI, lancer d’abord le calcul dans Exploration.';
 $('exportCurrentTransects').disabled=!(c.actual?live.transects:transectArchive?.[c.period]);
}

function refreshStudio(){
 if(!data)return;
 const actual=hasLive(),r=current(),isROI=actual&&live.scope==='polygone',pending=studio.roi.length&&!isROI;
 $('scopeBadge').textContent=isROI?'Polygone · calculé':pending?'Polygone · à calculer':'Corridor côtier';
 const area=isROI&&r.Surface_analyse_ha!=null?fmt(r.Surface_analyse_ha/100)+' km²':'69,30 km²';
 $('coverageValue').textContent=fmt(r.Couverture_pct,2)+' %';$('initialLegend').textContent='Trait '+getPeriod().split('-')[0];$('finalLegend').textContent='Trait '+getPeriod().split('-')[1];const scope=$('scopeBadge');scope.style.background=pending?'#fff2cd':'#e5f3f0';scope.style.color=pending?'#77551a':'#076e5f';
 if(pending){$('mapSub').textContent=getPeriod()+' · '+(actual?live.method:'Random Forest (archive)')+' · aperçu du corridor';$('runHint').textContent='Polygone dessiné : les valeurs globales restent affichées jusqu’au nouveau calcul.'}
 else if(isROI){$('mapSub').textContent=getPeriod()+' · '+live.method+' · polygone calculé';$('runHint').textContent='Résultats limités à l’intersection avec le corridor · '+area;}
 const info=document.querySelector('.sectorInfo');if(info){info.innerHTML='<h3>Zone d’analyse active</h3><p>'+area+'</p><small>'+(isROI?'Intersection polygone × corridor':pending?'Corridor global (polygone en attente)':'Corridor côtier ±1,5 km')+' · Landsat 30 m</small>'}
 if(window.CoastSolutions)window.CoastSolutions.update('landsat',{sensor:'Landsat',period:getPeriod(),method:actual?live.method:'Random Forest',source:actual?'Nouveau calcul GEE':'Archive Random Forest V3',scope:isROI?'Polygone calculé':pending?'Corridor global (polygone en attente)':'Corridor côtier',pending:!!pending,erosion:r.Erosion_ha,accretion:r.Accretion_ha,net:r.Bilan_net_ha,coverage:r.Couverture_pct,valid:r.Surface_valide_ha,sectors:actual?live.sectors:data.sectors.filter(x=>x.Periode===getPeriod())});

 const notice=document.querySelector('.notice');if(notice)notice.innerHTML='<span class="dot"></span><span><b>'+(actual?'Nouveau calcul GEE':'Archive Random Forest V3')+'</b> · '+(isROI?'Polygone calculé':pending?'Le polygone n’est pas encore calculé':'Corridor de référence')+' · '+area+'</span><span class="mini">30 m · UTM 30N</span>';
 if($('assistantPanel')&&!$('assistantPanel').hidden){if(window.plusRefreshAssistant)window.plusRefreshAssistant();else renderAssistant('summary');}
}
async function loadIndex(){
 const index=$('indexSelect').value.trim().toUpperCase(),year=+$('year').value,seq=++studio.rasterRequest;
 studio.raster=null;$('rasterTiles').replaceChildren();$('indexLegend').hidden=true;draw();
 if(!['','RGB','NDVI','NDWI','MNDWI'].includes(index)){$('rasterHint').textContent='Indice non reconnu.';return}
 if(!index){$('loadRaster').disabled=false;$('rasterHint').textContent='Aucune couche d’indice.';mapMessage('');return}
 if(!connected){$('loadRaster').disabled=false;openConnect();$('rasterHint').textContent='Connecter le serveur Python (port 8000), puis recharger la couche.';return}
 $('loadRaster').disabled=true;$('rasterHint').textContent='Calcul de la couche '+index+' '+year+'…';mapMessage('Préparation de la couche '+index+' '+year+'…','working');
 try{
  const res=await fetch(api+'/api/layers/'+year+'/'+encodeURIComponent(index),{cache:'no-store'});
  if(!res.headers.get('content-type')?.includes('application/json'))throw Error('Backend Python requis (port 8000).');
  const j=await res.json();if(!res.ok)throw Error(typeof j.detail==='string'?j.detail:'Échec de la couche GEE.');
  if(!j.id||j.index!==index||Number(j.year)!==year)throw Error('Réponse de couche incorrecte.');
  if(seq!==studio.rasterRequest)return;
  $('rasterTiles').replaceChildren();studio.raster={...j,template:api+'/api/tiles/'+encodeURIComponent(j.id)+'/{z}/{x}/{y}.png'};
  const leg=$('indexLegend');leg.hidden=false;
  leg.replaceChildren();
  const title=document.createElement('b');title.textContent=index+' · '+year;leg.append(title);
  const note=document.createElement('div');note.textContent=j.meaning;leg.append(note);
  if(j.palette){const grad=document.createElement('div');grad.className='gradientLegend';grad.style.background='linear-gradient(to right,'+j.palette.join(',')+')';leg.append(grad);const ranges=document.createElement('div');ranges.className='legendRange';ranges.textContent='−1             0             +1';leg.append(ranges)}
  $('rasterHint').textContent=j.images+' scènes · GEE · '+year+' · '+index;mapMessage('Couche '+index+' '+year+' prête · '+j.images+' scènes','success');draw();
 }catch(e){if(seq===studio.rasterRequest){studio.raster=null;$('indexLegend').hidden=true;$('rasterHint').textContent=e.message;mapMessage('Couche non chargée : '+e.message,'warning');draw()}}
 finally{if(seq===studio.rasterRequest)$('loadRaster').disabled=false}
}
function initStudio(){
 enhanceValidation();enhanceExports();setBase('satellite');
 document.querySelectorAll('[data-base]').forEach(b=>b.onclick=()=>setBase(b.dataset.base));
 $('mapLabels').onchange=e=>{studio.labels=e.target.checked;draw()};
 $('opacity').oninput=e=>{studio.opacity=+e.target.value/100;$('rasterTiles').style.opacity=studio.opacity};
 $('loadRaster').onclick=loadIndex;
 $('indexSelect').onchange=()=>loadIndex();
 const oldYear=$('year').onchange;$('year').onchange=()=>{oldYear?.();if($('indexSelect').value)loadIndex();else draw()};
 const oldPeriod=$('period').onchange;$('period').onchange=()=>{oldPeriod?.();if($('indexSelect').value)loadIndex()};
 $('drawRoi').onclick=()=>{if(busy)return;studio.roi=[];studio.drawing=true;studio.hover=null;$('finishRoi').disabled=false;$('drawRoi').disabled=true;$('roiLabel').textContent='Cliquer sur la carte pour ajouter les sommets.';canvas.style.cursor='crosshair';mapMessage('Tracez au moins trois sommets, puis cliquez sur Terminer.','working');refresh()};
 $('finishRoi').onclick=()=>{if(studio.roi.length<3){mapMessage('Il faut au moins trois sommets.','warning');return}studio.drawing=false;studio.hover=null;$('finishRoi').disabled=true;$('drawRoi').disabled=false;canvas.style.cursor='grab';$('roiLabel').textContent=studio.roi.length+' sommets · prêt pour le calcul';mapMessage('Polygone sélectionné. Calculer dans Earth Engine pour les surfaces locales.');refresh()};
 $('clearRoi').onclick=()=>{if(busy)return;studio.roi=[];studio.drawing=false;studio.hover=null;$('finishRoi').disabled=true;$('drawRoi').disabled=false;canvas.style.cursor='grab';$('roiLabel').textContent='Corridor côtier complet.';mapMessage('Sélection effacée.');refresh()};
 $('assistantSwitch').onclick=()=>{$('assistantPanel').hidden=false;renderAssistant('summary')};$('assistantClose').onclick=()=>{$('assistantPanel').hidden=true};$('assistantLang').onchange=()=>renderAssistant('summary');$('assistantSummary').onclick=()=>renderAssistant('summary');$('assistantAsk').onclick=()=>renderAssistant(questionIntent($('assistantQuestion').value));document.querySelectorAll('[data-question]').forEach(x=>x.onclick=()=>renderAssistant(x.dataset.question));$('assistantCopy').onclick=async()=>{try{await navigator.clipboard.writeText($('assistantAnswer').textContent);$('assistantCopy').textContent='Copié';setTimeout(()=>$('assistantCopy').textContent='Copier',1500)}catch{mapMessage('Sélectionnez le texte pour le copier.','warning')}};
}
function questionIntent(q){
 q=q.toLowerCase().normalize('NFD').replace(/\p{Diacritic}/gu,'');
 if(/ndvi|ndwi|mndwi|random|forest|methode|method|classification|طريقة|منهج/.test(q))return 'method';
 if(/kappa|valid|precision|accuracy|دقة|تحقق/.test(q))return 'validation';
 if(/limite|limit|incert|maree|tide|uncert|حدود|مد/.test(q))return 'limits';
 if(/erosion|accretion|bilan|balance|recul|avance|تآكل|تراكم|تعرية/.test(q))return 'erosion';
 if(/transect|profile|nsm|epr|مقطع/.test(q))return 'transects';
 if(/resume|summary|result|ملخص|نتائج/.test(q))return 'summary';
 return 'unknown';
}
function assistantContext(){
 const c=exportContext(),r=c.stats,locale=$('assistantLang').value,fmtLocal=x=>Number(x).toLocaleString(locale==='ar'?'ar-MA':locale==='en'?'en-US':'fr-FR',{maximumFractionDigits:2,minimumFractionDigits:2});
 return {c,r,locale,e:fmtLocal(r.Erosion_ha),a:fmtLocal(r.Accretion_ha),net:fmtLocal(r.Bilan_net_ha),cov:fmtLocal(r.Couverture_pct),isROI:c.scope==='Polygone',dominant:r.Bilan_net_ha<0?'erosion':r.Bilan_net_ha>0?'accretion':'equal',pending:studio.roi.length&&!hasLive()};
}
function assistantResponse(intent,context){
 const {c,r,locale,e,a,net,cov,isROI,dominant,pending}=context, p=c.period,m=c.method;
 const fscope=isROI?'polygone intersecté avec le corridor':'corridor côtier',escope=isROI?'polygon intersected with the corridor':'coastal corridor',ascope=isROI?'المضلع المتقاطع مع الممر الساحلي':'الممر الساحلي';
 const srcFR=c.actual?'nouveau calcul GEE':'archive Random Forest V3',srcEN=c.actual?'new GEE calculation':'Random Forest V3 archive',srcAR=c.actual?'حساب جديد من GEE':'أرشيف Random Forest V3';
 const FR={
 summary:`Période : ${p} · ${m}\nSource : ${srcFR} · ${fscope}.\n\nÉrosion apparente : ${e} ha.\nAccrétion apparente : ${a} ha.\nBilan net : ${net} ha.\nCouverture commune : ${cov} %.\n\n${dominant==='erosion'?'Le bilan indique une perte nette apparente de terres.':dominant==='accretion'?'Le bilan indique un gain net apparent de terres.':'Le bilan net est nul.'} Les changements représentent des transitions eau–terre détectées, pas une certitude d’érosion naturelle.${pending?' Le polygone tracé n’a pas encore été recalculé : ces chiffres concernent le corridor.':''}`,
 method:'Random Forest classifie eau/terre à partir de neuf bandes et indices (100 arbres). NDWI utilise (vert−NIR)/(vert+NIR), seuil 0 sur SR. MNDWI utilise (vert−SWIR1)/(vert+SWIR1), seuil 0,10 sur TOA. NDVI décrit la végétation et n’est pas une méthode de classification du trait.',
 erosion:`Terre → eau : ${e} ha d’érosion apparente. Eau → terre : ${a} ha d’accrétion apparente. Bilan = accrétion − érosion = ${net} ha pour ${p}, ${m}, ${fscope}. Une valeur négative indique une perte nette apparente.`,
 validation:'Le contrôle compare les classes aux références satellitaires réservées (JRC et Dynamic World + Sentinel-2 SCL). Consulter Validation pour les 12 matrices. Les scores élevés ne constituent pas une validation terrain ; le seuil MNDWI a été choisi après examen des références.',
 limits:'Résolution Landsat 30 m, marée, houle, turbidité, aménagements et embouchures affectent le trait apparent. L’incertitude positionnelle n’est pas mesurée. Les variations de transects inférieures à 30 m ne sont pas interprétées comme fiables.',
 transects:'Les 83 profils sont espacés de 250 m. NSM = déplacement signé entre deux dates. EPR = NSM / durée ; négatif vers la terre, positif vers la mer. Les profils ambigus sont exclus. Le calcul porte sur le corridor complet, pas le polygone personnalisé.',
 unknown:'Je peux répondre sur les calculs actifs, le bilan net, NDVI/NDWI/MNDWI, Random Forest, la validation, les transects et les limites scientifiques. Choisissez une question guidée ou un résumé.'};
 const EN={
 summary:`Period: ${p} · ${m}\nSource: ${srcEN} · ${escope}.\n\nApparent erosion: ${e} ha.\nApparent accretion: ${a} ha.\nNet balance: ${net} ha.\nCommon valid coverage: ${cov}%.\n\n${dominant==='erosion'?'The balance indicates apparent net land loss.':dominant==='accretion'?'The balance indicates apparent net land gain.':'Net balance is zero.'} These water–land transitions are not proof of natural erosion.${pending?' The drawn polygon has not yet been calculated: figures refer to the corridor.':''}`,
 method:'Random Forest classifies water/land using nine bands and indices (100 trees). NDWI = (green−NIR)/(green+NIR) with SR threshold 0. MNDWI = (green−SWIR1)/(green+SWIR1) with TOA threshold 0.10. NDVI describes vegetation, not shoreline classification.',
 erosion:`Land → water: ${e} ha apparent erosion. Water → land: ${a} ha apparent accretion. Net balance = ${net} ha for ${p}, ${m}, ${escope}. Negative means apparent net land loss.`,
 validation:'The holdout comparison uses satellite references (JRC and Dynamic World + Sentinel-2 SCL). See Validation for the 12 matrices. High scores are not field validation; MNDWI threshold selection examined those references.',
 limits:'Landsat resolution (30 m), tide, waves, turbidity, coastal structures and river mouths affect apparent shoreline position. Positional uncertainty is not measured; transect changes below 30 m are not interpreted as reliable.',
 transects:'83 profiles spaced 250 m apart. NSM is signed displacement; EPR is NSM divided by elapsed years. Ambiguous profiles are excluded. Full coastal corridor only.',
 unknown:'I can explain the active results, erosion, accretion, NDVI/NDWI/MNDWI, Random Forest, validation, transects and scientific limitations. Choose an example or summary.'};
 const AR={
 summary:`الفترة: ${p} · ${m}\nالمصدر: ${srcAR} · ${ascope}.\n\nالتعرية الظاهرية: ${e} هكتار.\nالتراكم الظاهري: ${a} هكتار.\nالحصيلة الصافية: ${net} هكتار.\nالتغطية المشتركة الصالحة: ${cov}٪.\n\n${dominant==='erosion'?'تشير الحصيلة إلى فقدان صافٍ ظاهري لليابسة.':dominant==='accretion'?'تشير الحصيلة إلى زيادة صافية ظاهرية لليابسة.':'الحصيلة الصافية تساوي صفراً.'} هذه التحولات بين الماء واليابسة لا تثبت حدوث تعرية طبيعية.${pending?' لم يتم حساب المضلع المرسوم بعد؛ الأرقام تخص الممر الساحلي.':''}`,
 method:'يصنف Random Forest الماء واليابسة باستخدام تسع حزم ومؤشرات و100 شجرة. NDWI يعتمد الأخضر والأشعة تحت الحمراء القريبة بعتبة 0، وMNDWI يعتمد الأخضر وSWIR1 بعتبة 0.10 على انعكاسات TOA. NDVI مؤشر للنبات وليس طريقة لتصنيف خط الساحل.',
 erosion:`اليابسة إلى الماء: ${e} هكتار تعرية ظاهرية. الماء إلى اليابسة: ${a} هكتار تراكم ظاهري. الحصيلة الصافية: ${net} هكتار خلال ${p}، ${m}، ${ascope}. القيمة السالبة تعني فقداناً صافياً ظاهرياً.`,
 validation:'المقارنة تعتمد على مراجع فضائية محجوزة من JRC وDynamic World وSentinel-2 SCL. راجع صفحة التحقق للاطلاع على مصفوفات الالتباس. هذه ليست قياسات ميدانية مستقلة، كما تم اختيار عتبة MNDWI بعد فحص المراجع.',
 limits:'تؤثر دقة Landsat البالغة 30 متراً والمد والجزر والأمواج والعكارة والمنشآت ومصبات الأنهار في موضع خط الساحل الظاهري. لم يتم قياس عدم اليقين المكاني. لا تفسر التغيرات الأقل من 30 متراً على أنها موثوقة.',
 transects:'تم إنشاء 83 مقطعاً بفاصل 250 متراً. NSM هو الإزاحة الصافية، وEPR هو الإزاحة مقسومة على عدد السنوات. تستبعد المقاطع الملتبسة. الحساب للممر الساحلي الكامل فقط.',
 unknown:'يمكنني شرح النتائج النشطة، التعرية والتراكم، المؤشرات، Random Forest، التحقق، المقاطع والحدود العلمية. اختر سؤالاً أو ملخصاً.'};
 return ({fr:FR,en:EN,ar:AR}[locale]||FR)[intent]||FR.unknown;
}
function renderAssistant(intent){if(!data)return;const lang=$('assistantLang').value,el=$('assistantAnswer');el.dir=lang==='ar'?'rtl':'ltr';el.lang=lang;el.textContent=assistantResponse(intent,assistantContext())}

function enhanceValidation(){
 const box=$('validation').querySelector('.content'),table=box.querySelector('.scroll'),panel=document.createElement('div');panel.className='valVisual';
 const methods=['Random Forest','NDWI','MNDWI'],scores=methods.map(method=>({method,values:data.validation.map(r=>({year:r.Annee,...metrics(method==='Random Forest'?r.Matrice:validationIndices[method][r.Annee])}))}));
 const cards=document.createElement('div');cards.className='valKpis';
 for(const row of scores){const n=row.values.reduce((a,r)=>a+r.n,0),good=row.values.reduce((a,r)=>a+r.accuracy*r.n/100,0);const c=document.createElement('div');c.className='vcard';c.innerHTML='<h3>'+row.method+'</h3><b>'+fmt(100*good/n,2)+' %</b><small>'+Math.round(good)+'/'+n+' points · accord pondéré</small>';cards.append(c)}
 panel.append(cards);const chart=document.createElement('div');chart.className='compareChart';chart.innerHTML='<h3>Accord par année</h3><p>Échelle de 95 à 100 % pour rendre les écarts visibles.</p>';
 const palette=['#13685e','#479bb0','#d39634'];
 for(const y of data.years){const line=document.createElement('div');line.className='validationLine';line.innerHTML='<b>'+y+'</b>';for(let i=0;i<scores.length;i++){const r=scores[i].values.find(r=>r.year===y);const g=document.createElement('div');g.className='validationBar';g.innerHTML='<i style="width:'+Math.max(0,(r.accuracy-95)/5)*100+'%;background:'+palette[i]+'"></i><span>'+fmt(r.accuracy,0)+' %</span>';g.title=scores[i].method;line.append(g)}chart.append(line)}
 chart.insertAdjacentHTML('beforeend','<div class="validationLegend"><span>● Random Forest</span><span>● NDWI</span><span>● MNDWI</span></div>');panel.append(chart);table.before(panel);
}
function enhanceExports(){
 const links=$('exports').querySelectorAll('.downloads a');
 for(const link of links){const h=link.getAttribute('href');if(h?.endsWith('.png')){const img=document.createElement('img');img.src=h;img.alt='Aperçu de la carte cartographique archivée';img.loading='lazy';img.className='exportPreview';link.prepend(img)}}
}

(async()=>{try{[data,geo]=await Promise.all(['data/resultats.json','data/cartes.geojson'].map(u=>fetch(u).then(r=>{if(!r.ok)throw Error(u);return r.json()})));validation();initTransects();initExports();initStudio();if(window.initPlus)window.initPlus();refresh(true);if(location.protocol.startsWith('http'))connect('',true)}catch(e){$('mapSub').textContent='Erreur de chargement des données : '+e.message}})();
