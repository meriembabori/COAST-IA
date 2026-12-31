/* COAST-IA : recommandations conditionnelles locales, aucune API et aucune décision automatique. */
(function (root) {
  'use strict';
  const finite = value => typeof value === 'number' && Number.isFinite(value);
  const fmt = value => finite(value) ? value.toLocaleString('fr-FR',{minimumFractionDigits:2,maximumFractionDigits:2}) : 'Non disponible';
  const signed = value => (value>0?'+':'')+fmt(value);
  const direction = (e,a) => Math.abs(a-e)<0.005 ? 'balance' : e>a ? 'loss' : 'gain';
  const guidance = {
    loss: {title:'Recul apparent dominant',image:'dune',action:'Examiner la protection naturelle du littoral',text:'Vérifier le recul sur des profils et images comparables. Sur les plages, étudier l’état du cordon dunaire, de la végétation et des accès avant d’envisager des mesures de restauration.'},
    gain: {title:'Avancée apparente dominante',image:'estuary',action:'Suivre les dépôts et la dynamique sédimentaire',text:'Vérifier si les gains correspondent à des dépôts, à des variations du niveau d’eau ou à des aménagements. Évaluer les effets sur les habitats et les ouvrages ; ne pas considérer ce bilan comme une sécurité acquise.'},
    balance:{title:'Bilan apparent équilibré',image:'survey',action:'Maintenir une surveillance régulière',text:'Un bilan proche de zéro ne signifie pas absence de changements locaux. Comparer les surfaces opposées et contrôler les secteurs qui concentrent les transitions.'}
  };
  function sectorAdvice(s) {
    const name=s.Secteur || 'Secteur', d=direction(s.Erosion_ha,s.Accretion_ha);
    let site='Contrôler les changements et les profils de terrain avant de choisir des mesures.';
    let image='survey';
    if(/moulouya/i.test(name)){site='Examiner la mobilité de l’embouchure, les apports sédimentaires, les écoulements et les habitats humides.';image='estuary'}
    else if(/marina/i.test(name)){site='Étudier l’évolution près des digues, l’ensablement et les effets possibles des ouvrages sur les secteurs voisins.';image='marina'}
    else if(/plage|ras el ma/i.test(name)){site='Contrôler les profils de plage, les accès et l’état des dunes là où elles existent.';image='dune'}
    return {name,erosion:s.Erosion_ha,accretion:s.Accretion_ha,net:s.Accretion_ha-s.Erosion_ha,direction:guidance[d].title,site,image,changed:s.Erosion_ha+s.Accretion_ha};
  }
  function evaluate(ctx) {
    if(!ctx||!finite(ctx.erosion)||!finite(ctx.accretion)||ctx.erosion<0||ctx.accretion<0||!finite(ctx.coverage)||ctx.coverage<=0||ctx.coverage>100.01||!finite(ctx.valid)||ctx.valid<=0)return null;
    const net=ctx.accretion-ctx.erosion, d=direction(ctx.erosion,ctx.accretion);
    const sectors=(Array.isArray(ctx.sectors)?ctx.sectors:[]).filter(s=>finite(s.Erosion_ha)&&finite(s.Accretion_ha)&&s.Erosion_ha>=0&&s.Accretion_ha>=0&&finite(s.Surface_valide_ha)&&s.Surface_valide_ha>0).map(sectorAdvice).sort((a,b)=>b.changed-a.changed);
    return {context:{...ctx,net},direction:d,main:guidance[d],sectors,check:{title:'Confirmer les changements avant intervention',image:'survey',text:'Comparer les composites, tenir compte des marées, de la houle, de la saison et de la résolution. Vérifier les observations par un contrôle indépendant et, si possible, des mesures de terrain. Faire étudier toute intervention par les spécialistes compétents.'}};
  }
  if(typeof module==='object'&&module.exports){module.exports={evaluate,direction};return}
  const doc=root.document;
  if(!doc)return;
  const results={}, busy={};
  const ids={landsat:'solutionsLandsat',sentinel:'solutionsSentinel'};
  const byId=id=>doc.getElementById(id);
  const dialog=byId('solutionsDialog');
  let selected=null, opener=null;
  function buttonState(key){const b=byId(ids[key]);if(b)b.disabled=!!busy[key]||!results[key]}
  function item(tag,cls,value){const el=doc.createElement(tag);if(cls)el.className=cls;if(value!==undefined)el.textContent=value;return el}
  function image(kind,label){const el=item('div','solutionPhoto photo-'+kind);el.setAttribute('role','img');el.setAttribute('aria-label',label+' — illustration conceptuelle générée, non géolocalisée');return el}
  function card(title,text,kind,extra){const article=item('article','solutionCard');article.append(image(kind,title));const body=item('div','solutionCardBody');body.append(item('h3','',title));if(extra)body.append(item('p','solutionEvidence',extra));body.append(item('p','',text));article.append(body);return article}
  function render(key){
    const model=results[key], content=byId('solutionsContent');content.replaceChildren();
    if(!model)return;
    const c=model.context;
    byId('solutionsContext').textContent=[c.sensor,c.period.replace('-','–'),c.method,c.source,c.scope].filter(Boolean).join(' · ');
    const metrics=item('div','solutionMetrics');
    for(const [label,value,cls] of [['Terre → eau',fmt(c.erosion)+' ha','loss'],['Eau → terre',fmt(c.accretion)+' ha','gain'],['Bilan apparent',signed(c.net)+' ha','net'],['Couverture commune',fmt(c.coverage)+' %','cover']]){const k=item('div','solutionMetric '+cls);k.append(item('span','',label),item('strong','',value));metrics.append(k)}
    content.append(metrics);
    if(c.pending)content.append(item('p','solutionWarning','Le polygone n’est pas encore calculé : ces recommandations concernent le corridor archivé, pas la zone tracée.'));
    content.append(item('p','solutionWarning','Aide à l’analyse uniquement : transitions apparentes, non preuve des causes physiques ni classement de risque. Aucune prescription de travaux.'));
    const main=item('div','solutionMain');main.append(card(model.main.action,model.main.text,model.main.image,model.main.title+' · '+signed(c.net)+' ha'),card(model.check.title,model.check.text,model.check.image,'Contrôle indispensable'));content.append(main);
    if(model.sectors.length){content.append(item('h3','solutionSectionTitle','Secteurs à examiner — surface modifiée décroissante'));const grid=item('div','solutionSectorGrid');for(const s of model.sectors){grid.append(card(s.name+' · '+s.direction,s.site,s.image,'Terre → eau '+fmt(s.erosion)+' ha · Eau → terre '+fmt(s.accretion)+' ha · Bilan '+signed(s.net)+' ha'))}content.append(grid)}
    else content.append(item('p','solutionWarning','Pas de résultats sectoriels dans ce calcul. Les pistes proposées portent uniquement sur le périmètre global ; aucune localisation n’est inventée.'));
    const ref=item('p','solutionFoot','Illustrations générées à titre pédagogique, non issues du calcul. Référence générale : NOAA, Living Shorelines (adaptation aux conditions du site).');const link=item('a','',' Consulter la référence');link.href='https://www.habitatblueprint.noaa.gov/living-shorelines/';link.target='_blank';link.rel='noopener noreferrer';ref.append(link);content.append(ref);
  }
  function open(key){if(!results[key]||busy[key])return;selected=key;opener=byId(ids[key]);render(key);if(!dialog.open)dialog.showModal()}
  for(const key of Object.keys(ids))byId(ids[key])?.addEventListener('click',()=>open(key));
  byId('solutionsClose')?.addEventListener('click',()=>dialog.close());
  dialog?.addEventListener('close',()=>{selected=null;opener?.focus()});
  root.CoastSolutions={
    update(key,ctx){results[key]=evaluate(ctx);buttonState(key);if(selected===key&&dialog.open){if(results[key])render(key);else dialog.close()}},
    clear(key){delete results[key];buttonState(key);if(selected===key&&dialog.open)dialog.close()},
    setBusy(key,value){busy[key]=value;buttonState(key);if(value&&selected===key&&dialog.open)dialog.close()}
  };
})(typeof window!=='undefined'?window:globalThis);
