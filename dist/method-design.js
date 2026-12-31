'use strict';
(() => {
 const byId=id=>document.getElementById(id);
 const cards=[...document.querySelectorAll('.methodCard')];
 const dlg=byId('methodDialog');let pos=0;
 function show(i){
  pos=Math.max(0,Math.min(cards.length-1,i));
  const card=cards[pos];
  byId('methodProgress').textContent='Étape '+(pos+1)+' / '+cards.length;
  byId('methodDialogArt').className='methodArt art'+(pos+1);
  byId('methodDialogTitle').textContent=card.querySelector('h3').textContent.replace(/^\d{2}/,'').trim();
  byId('methodDialogText').textContent=card.querySelector('.methodExplanation').textContent;
  byId('methodPrev').disabled=pos===0;
  byId('methodNext').textContent=pos===cards.length-1?'Terminer':'Suivant →';
  if(!dlg.open)dlg.showModal();
 }
 byId('methodPreview').addEventListener('click',()=>show(0));
 document.querySelectorAll('[data-method-step]').forEach(b=>b.addEventListener('click',()=>show(Number(b.dataset.methodStep))));
 byId('methodClose').addEventListener('click',()=>dlg.close());
 byId('methodPrev').addEventListener('click',()=>show(pos-1));
 byId('methodNext').addEventListener('click',()=>pos===cards.length-1?dlg.close():show(pos+1));
 const details=document.querySelector('.methodMore');let wasOpen=false;
 byId('methodExport').addEventListener('click',()=>{
  wasOpen=details.open;details.open=true;
  window.print();
  details.open=wasOpen;
 });
})();
