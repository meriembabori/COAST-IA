/* Module indépendant de Landsat : pas de données de démonstration. */
(()=>{
 let result=null,jobId=null,endpoint='',running=false;
 const el=id=>document.getElementById(id);
 const number=v=>Number(v).toLocaleString('fr-FR',{maximumFractionDigits:2,minimumFractionDigits:2});
 const msg=(m)=>el('s2status').textContent=m;
 function download(blob,name){const u=URL.createObjectURL(blob);const a=document.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),3000)}
 async function json(url,opts){const r=await fetch(url,opts);const j=await r.json().catch(()=>({}));if(!r.ok)throw Error(typeof j.detail==='string'?j.detail:'Service Python indisponible.');return j}
 function route(){return endpoint+'/api/sentinel/jobs/'+encodeURIComponent(jobId)}
 function image(id,kind,key){const im=el(id),hint=im.parentElement.querySelector('.s2imageHint');hint.textContent='Chargement GEE…';im.onload=()=>{hint.textContent=''};im.onerror=()=>{hint.textContent='Image indisponible : vérifiez le serveur GEE et resélectionnez la période.'};im.src=route()+'/image/'+kind+'/'+key+'.png'}
 function addRow(target,values){const tr=document.createElement('tr');values.forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.append(td)});target.append(tr)}
 function kpi(label,value,cls){const d=document.createElement('div');d.className='s2kpi '+cls;const s=document.createElement('span');s.textContent=label;const b=document.createElement('b');b.textContent=value;d.append(s,b);return d}
 function bar(parent,label,value,max,color){const row=document.createElement('div');row.className='s2bar';const l=document.createElement('span');l.textContent=label;const track=document.createElement('div');const fill=document.createElement('i');fill.style.background=color;fill.style.width=(Math.max(0,value)/max*100)+'%';track.append(fill);const n=document.createElement('b');n.textContent=number(value);row.append(l,track,n);parent.append(row)}
 function render(){
  if(!result)return;const period=el('s2period').value,s=result.comparisons.find(r=>r.period===period),[a,b]=period.split('-');
  if(!s)return;
  el('s2comparisonLabel').textContent=period+' · '+result.method+' · '+result.resolution_m+' m · '+result.season;
  el('s2kpis').replaceChildren(kpi('Terre → eau',number(s.land_to_water_ha)+' ha','erosionKpi'),kpi('Eau → terre',number(s.water_to_land_ha)+' ha','accretionKpi'),kpi('Bilan net apparent',number(s.net_ha)+' ha',s.net_ha<0?'erosionKpi':'netKpi'),kpi('Couverture valide commune',number(result.coverage_pct)+' %','coverKpi'));
  el('s2beforeLabel').textContent=a+' · Composite couleur naturelle';el('s2afterLabel').textContent=b+' · Composite couleur naturelle';
  image('s2before','rgb',a);image('s2after','rgb',b);image('s2transition','transition',period);
  const bars=el('s2bars');bars.replaceChildren();const mx=Math.max(1,s.land_to_water_ha,s.water_to_land_ha);bar(bars,'Terre → eau',s.land_to_water_ha,mx,'#d76535');bar(bars,'Eau → terre',s.water_to_land_ha,mx,'#008b72');
  const annual=el('s2annual'),chart=el('s2annualChart');annual.replaceChildren();chart.replaceChildren();
  const max=Math.max(1,...result.annual.map(r=>r.water_ha));
  for(const r of result.annual){addRow(annual,[r.year,r.images,number(r.water_ha),number(r.land_ha)]);bar(chart,String(r.year),r.water_ha,max,'#247eae')}
  const rows=el('s2rows');rows.replaceChildren();for(const r of result.comparisons)addRow(rows,[r.period,number(r.land_to_water_ha),number(r.water_to_land_ha),number(r.net_ha)]);
  window.CoastSolutions?.update('sentinel',{sensor:'Sentinel-2',period,method:result.method,source:'Calcul Sentinel-2 GEE',scope:'Corridor côtier',erosion:s.land_to_water_ha,accretion:s.water_to_land_ha,net:s.net_ha,coverage:result.coverage_pct,valid:result.valid_ha,sectors:[]});
  el('s2results').hidden=false;msg('Calcul '+result.method+' à '+result.resolution_m+' m · '+number(result.valid_ha)+' ha valides communs / '+number(result.corridor_ha)+' ha de corridor.');
 }
 el('s2run').onclick=async()=>{
  if(running)return;running=true;window.CoastSolutions?.clear('sentinel');window.CoastSolutions?.setBusy('sentinel',true);el('s2run').disabled=true;el('s2method').disabled=true;result=null;jobId=null;el('s2results').hidden=true;
  try{
   endpoint=api||'';msg('Vérification de la connexion Earth Engine…');
   const status=await json(endpoint+'/api/status');if(!status.ready)throw Error(status.message||'Earth Engine non connecté.');
   const j=await json(endpoint+'/api/sentinel/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({method:el('s2method').value})});jobId=j.id;
   for(let i=0;i<240;i++){await new Promise(r=>setTimeout(r,3000));const job=await json(route());msg(job.message||job.status);if(job.status==='done'){result=job.result;render();return}if(job.status==='error')throw Error(job.message)}
   throw Error('Délai de suivi dépassé. Le calcul peut continuer sur le serveur.');
  }catch(e){msg('Calcul non terminé : '+e.message+' Aucun chiffre de remplacement n’est affiché.');}finally{running=false;window.CoastSolutions?.setBusy('sentinel',false);el('s2run').disabled=false;el('s2method').disabled=false}
 };
 el('s2period').onchange=render;
 el('s2method').onchange=()=>{window.CoastSolutions?.clear('sentinel');result=null;jobId=null;el('s2results').hidden=true;msg('Méthode modifiée : lancez le calcul pour obtenir les résultats correspondants.')}
 for(const fmt of ['png','pdf'])el('s2'+fmt).onclick=async()=>{if(!result)return;const b=el('s2'+fmt);b.disabled=true;try{const p=el('s2period').value;const r=await fetch(route()+'/map/'+p+'.'+fmt);if(!r.ok){const j=await r.json().catch(()=>({}));throw Error(j.detail||'Export indisponible')}download(await r.blob(),'COAST-IA_Sentinel2_'+result.method+'_'+p+'.'+fmt)}catch(e){msg('Export : '+e.message)}finally{b.disabled=false}};
 el('s2annualCsv').onclick=()=>{if(!result)return;const header=['Annee','Methode','Resolution_m','Scenes','Eau_ha','Terre_ha','Surface_valide_ha','Couverture_pct','Source'];const lines=[header.join(';'),...result.annual.map(r=>[r.year,result.method,result.resolution_m,r.images,r.water_ha,r.land_ha,result.valid_ha,result.coverage_pct,result.dataset].join(';'))];download(new Blob(['\ufeff'+lines.join('\n')],{type:'text/csv;charset=utf-8'}),'COAST-IA_Sentinel2_'+result.method+'_annuel.csv')};
 el('s2csv').onclick=()=>{if(!result)return;const h=['Periode','Methode','Resolution_m','Terre_eau_ha','Eau_terre_ha','Bilan_net_ha','Surface_valide_ha','Couverture_pct','Source'];const lines=[h.join(';'),...result.comparisons.map(r=>[r.period,result.method,result.resolution_m,r.land_to_water_ha,r.water_to_land_ha,r.net_ha,result.valid_ha,result.coverage_pct,result.dataset].join(';'))];download(new Blob(['\ufeff'+lines.join('\n')],{type:'text/csv;charset=utf-8'}),'COAST-IA_Sentinel2_'+result.method+'_bilans.csv')};
})();
