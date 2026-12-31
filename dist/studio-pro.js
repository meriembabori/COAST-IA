(() => {
 'use strict';
 const el=id=>document.getElementById(id);
 const items=[['dashboard','⌂','Tableau de bord'],['evolution','↗','Évolution temporelle'],['indices','✣','Indices spectraux'],['sentinel','◈','Sentinel-2'],['hotspots','◇','Secteurs'],['validation','✓','Validation'],['transects','⌖','Transects'],['method','◎','Méthodologie'],['exports','⇩','Exports']];
 const make=(tag,cls,txt)=>{const n=document.createElement(tag);n.className=cls||'';n.textContent=txt||'';return n};
 let currentUser=null;
 const roleNames={user:'Utilisateur',sig:'SIGiste',admin:'Administrateur'};
 async function api(path,options={}){
   const res=await fetch('/api/'+path,{...options,cache:'no-store',headers:{'Content-Type':'application/json',...(options.headers||{})}});
   let obj;try{obj=await res.json()}catch(_){throw Error('Le serveur est indisponible.')}
   if(!res.ok)throw Error(typeof obj.detail==='string'?obj.detail:'Requête non autorisée.');
   return obj;
 }
 function showOverview(o){
   const text=(id,value)=>el(id).textContent=value;
   text('adminGee',o.gee_ready?'Connecté':'Indisponible');
   text('adminRedis',o.redis_enabled?(o.redis_ready?'Connecté':'Indisponible'):'Mode local');
   text('adminMode',o.hosted?'Hébergé':'Local');
   text('adminMaintenance',o.maintenance?'Suspendus':'Autorisés');
   text('adminActivity',o.active_job===null?'Non mesurable':o.active_job?'Calcul en cours':'Aucun calcul actif');
   text('adminChecked',new Date(o.checked_at*1000).toLocaleString('fr-FR'));
   el('adminToggle').textContent=o.maintenance?'Réactiver les calculs':'Suspendre les nouveaux calculs';
   el('adminToggle').dataset.next=String(!o.maintenance);
   el('adminToggle').disabled=false;
 }
 async function users(){
   const result=await api('admin/users'),holder=el('studioUserList');holder.replaceChildren();
   el('studioUserCount').textContent=result.users.length+' comptes'+(result.truncated?' (liste limitée à 200)':'');
   for(const u of result.users){
     const row=make('div','studio-user-row'),info=make('div','studio-user-info'),name=make('strong','',u.name),email=make('small','',u.email);info.append(name,email);
     const role=make('select');role.setAttribute('aria-label','Rôle de '+u.name);
     for(const [key,label] of Object.entries(roleNames)){const opt=make('option','',label);opt.value=key;role.append(opt)}role.value=u.role;
     const state=make('select');state.setAttribute('aria-label','État du compte '+u.name);for(const [v,t] of [['true','Actif'],['false','Suspendu']]){const opt=make('option','',t);opt.value=v;state.append(opt)}state.value=String(u.active);
     const save=make('button','secondary','Enregistrer');save.type='button';
     if(u.id===currentUser?.id){role.disabled=state.disabled=save.disabled=true;save.textContent='Mon compte'}
     save.onclick=async()=>{save.disabled=true;try{await api('admin/users/'+u.id,{method:'POST',body:JSON.stringify({role:role.value,active:state.value==='true'})});el('studioAdminError').textContent='Compte mis à jour. Les anciennes sessions ont été invalidées.';await users()}catch(e){el('studioAdminError').textContent=e.message;save.disabled=false}};
     row.append(info,role,state,save);holder.append(row);
   }
 }
 async function refreshAdmin(){
   el('studioAdminError').textContent='';
   const values=await Promise.allSettled([api('admin/overview').then(showOverview),users()]);
   for(const r of values)if(r.status==='rejected')el('studioAdminError').textContent=r.reason.message;
 }
 function createAdmin(){
   const dialog=make('dialog','studio-admin-dialog');dialog.id='studioAdmin';
   dialog.innerHTML='<div class="studio-dialog-head"><h2>Administration</h2><button type="button" id="studioAdminClose" aria-label="Fermer">×</button></div><p>Gérez les profils et les autorisations, puis supervisez les services de calcul.</p><div class="admin-grid"><div><span>Google Earth Engine</span><strong id="adminGee">—</strong></div><div><span>Stockage Redis</span><strong id="adminRedis">—</strong></div><div><span>Environnement</span><strong id="adminMode">—</strong></div><div><span>Nouveaux calculs</span><strong id="adminMaintenance">—</strong></div><div><span>Activité</span><strong id="adminActivity">—</strong></div><div><span>Dernier contrôle</span><strong id="adminChecked">—</strong></div></div><div class="studio-admin-actions"><button id="adminRefresh" class="secondary" type="button">Actualiser</button><button id="adminToggle" class="primary" type="button" disabled>Suspendre les nouveaux calculs</button></div><h3>Comptes et droits</h3><p id="studioUserCount">—</p><p>Les inscriptions créent des comptes Utilisateur. Attribuez le rôle SIGiste aux personnes autorisées à lancer les calculs. Toute modification invalide leurs anciennes sessions.</p><div id="studioUserList"></div><p class="admin-error" id="studioAdminError" role="status"></p>';
   document.body.append(dialog);el('studioAdminClose').onclick=()=>dialog.close();el('adminRefresh').onclick=refreshAdmin;
   el('adminToggle').onclick=async()=>{const button=el('adminToggle');const enabled=button.dataset.next==='true';if(enabled&&!confirm('Suspendre les nouveaux calculs cloud ?'))return;button.disabled=true;try{await api('admin/maintenance',{method:'POST',body:JSON.stringify({enabled})});await refreshAdmin()}catch(e){el('studioAdminError').textContent=e.message;button.disabled=false}};
 }
 function openAdmin(){if(currentUser?.role!=='admin')return;el('studioAdmin').showModal();refreshAdmin()}
 function createProfile(){
   const dialog=make('dialog','studio-admin-dialog');dialog.id='studioProfile';
   dialog.innerHTML='<div class="studio-dialog-head"><h2>Mon compte</h2><button type="button" id="studioProfileClose" aria-label="Fermer">×</button></div><p id="studioProfileName"></p><p id="studioProfileEmail"></p><p id="studioProfileRole"></p><div class="studio-admin-actions"><button class="secondary" id="studioGoHome">Page d’accueil</button><button class="primary" id="studioLogout">Se déconnecter</button></div><h3>Modifier mon mot de passe</h3><form id="studioPasswordForm"><label>Mot de passe actuel<input type="password" id="studioOldPassword" autocomplete="current-password" required maxlength="128"></label><label>Nouveau mot de passe (12 caractères minimum)<input type="password" id="studioNewPassword" autocomplete="new-password" required minlength="12" maxlength="128"></label><button type="submit" class="secondary">Enregistrer le mot de passe</button></form><p id="studioProfileMessage" class="admin-error" role="status"></p>';
   document.body.append(dialog);el('studioProfileClose').onclick=()=>dialog.close();dialog.addEventListener('close',()=>el('studioPasswordForm').reset());el('studioGoHome').onclick=()=>location.assign('/');
   el('studioLogout').onclick=async()=>{try{await api('auth/logout',{method:'POST'});location.replace('/')}catch(e){el('studioProfileMessage').textContent=e.message}};
   el('studioPasswordForm').onsubmit=async e=>{e.preventDefault();try{await api('auth/password',{method:'POST',body:JSON.stringify({current_password:el('studioOldPassword').value,new_password:el('studioNewPassword').value})});el('studioProfileMessage').textContent='Mot de passe modifié.'}catch(e){el('studioProfileMessage').textContent=e.message}finally{e.target.reset()}};
 }
 let loginMode='login';
 function createAuth(){
   const dialog=make('dialog','studio-admin-dialog');dialog.id='studioAuth';
   dialog.innerHTML='<div class="studio-dialog-head"><h2 id="studioAuthTitle">Connexion</h2><button type="button" id="studioAuthClose" aria-label="Fermer">×</button></div><p id="studioAuthReason"></p><form id="studioAuthForm"><label id="studioAuthNameWrap" hidden>Nom complet<input id="studioAuthName" autocomplete="name" minlength="2" maxlength="80"></label><label>Adresse e-mail<input id="studioAuthEmail" type="email" autocomplete="email" maxlength="254" required></label><label>Mot de passe<input id="studioAuthPassword" type="password" autocomplete="current-password" required maxlength="128"></label><p id="studioAuthError" class="admin-error" role="status"></p><div class="studio-admin-actions"><button type="submit" id="studioAuthSubmit" class="primary">Se connecter</button><button type="button" id="studioAuthSwitch" class="secondary">Créer un compte</button></div></form>';
   document.body.append(dialog);
   el('studioAuthClose').onclick=()=>dialog.close();dialog.addEventListener('close',()=>{el('studioAuthPassword').value=''});
   el('studioAuthSwitch').onclick=()=>openAuth(loginMode==='login'?'register':'login');
   el('studioAuthForm').onsubmit=async e=>{e.preventDefault();const submit=el('studioAuthSubmit');submit.disabled=true;el('studioAuthError').textContent='';try{const body={email:el('studioAuthEmail').value,password:el('studioAuthPassword').value};if(loginMode==='register')body.name=el('studioAuthName').value;await api('auth/'+loginMode,{method:'POST',body:JSON.stringify(body)});location.replace('/')}catch(err){el('studioAuthError').textContent=err.message}finally{submit.disabled=false;el('studioAuthPassword').value=''}};
 }
 function openAuth(mode='login',reason=''){
   loginMode=mode;const reg=mode==='register';
   el('studioAuthTitle').textContent=reg?'Créer mon compte':'Se connecter';
   el('studioAuthReason').textContent=reason||(reg?'Créez un compte Utilisateur. Le rôle SIGiste peut ensuite être attribué par l’administrateur.':'Connectez-vous avec votre compte COAST-IA. Pour recalculer dans GEE, le rôle SIGiste ou Administrateur est nécessaire.');
   el('studioAuthNameWrap').hidden=!reg;el('studioAuthName').required=reg;
   el('studioAuthPassword').autocomplete=reg?'new-password':'current-password';el('studioAuthPassword').minLength=reg?12:1;el('studioAuthPassword').value='';
   el('studioAuthSubmit').textContent=reg?'Créer mon compte':'Se connecter';el('studioAuthSwitch').textContent=reg?'Déjà inscrit ? Se connecter':'Créer un compte';el('studioAuthError').textContent='';
   if(!el('studioAuth').open)el('studioAuth').showModal();
 }
 function requireCloud(){
   if(!currentUser){openAuth('login','Pour effectuer ce calcul, connectez-vous ou créez un compte. Les résultats archivés restent consultables sans connexion.');return false}
   if(currentUser.role==='user'){el('studioProfileMessage').textContent='Les nouveaux calculs sont réservés aux SIGistes. Contactez l’administrateur pour obtenir ce rôle.';if(!el('studioProfile').open)el('studioProfile').showModal();return false}
   return true;
 }
 async function loadProfile(adminSide,profileButton,registerSide){
   try{
     const response=await api('auth/me');currentUser=response.user;
     if(!currentUser){
       profileButton.querySelector('.studio-avatar').textContent='V';profileButton.querySelector('.studio-profile-label').textContent='Se connecter';
       document.body.dataset.accountRole='visitor';registerSide.hidden=false;
       if(el('runHint'))el('runHint').textContent='Archives en accès libre. Connectez-vous pour demander un nouveau calcul.';
       return;
     }
     const role=roleNames[currentUser.role]||'Utilisateur';profileButton.querySelector('.studio-avatar').textContent=currentUser.name.trim().slice(0,2).toUpperCase();profileButton.querySelector('.studio-profile-label').textContent=currentUser.name+' · '+role;
     el('studioProfileName').textContent=currentUser.name;el('studioProfileEmail').textContent=currentUser.email;el('studioProfileRole').textContent='Profil : '+role;
     adminSide.hidden=currentUser.role!=='admin';registerSide.hidden=true;
     document.body.dataset.accountRole=currentUser.role;
     if(currentUser.role==='user'&&el('runHint'))el('runHint').textContent='Profil Utilisateur : consultation des archives. Pour lancer un calcul GEE, demandez le rôle SIGiste.';
   }catch(e){profileButton.querySelector('.studio-profile-label').textContent='Se connecter';registerSide.hidden=false;document.body.dataset.accountRole='visitor';el('studioAuthError').textContent=e.message}
 }
 function install(){
   if(document.body.classList.contains('studio-ready'))return;
   const header=document.querySelector('header');
   const rail=make('aside','studio-rail'); rail.setAttribute('aria-label','Navigation latérale COAST-IA');
   rail.append(header.querySelector('.brand'));
   const nav=make('nav','studio-rail-nav');nav.setAttribute('aria-label','Modules');
   for(const [id,icon,label] of items){
      const btn=make('button','studio-navitem');btn.type='button';btn.dataset.studioTab=id;
      btn.append(make('i','',icon),make('span','',label));btn.onclick=()=>{if(document.getElementById(id)&&typeof tab==='function')tab(id);else document.querySelector('header [data-tab="'+id+'"]')?.click()};nav.append(btn);
   }
   rail.append(nav);
   const adminSide=make('button','studio-navitem','');adminSide.type='button';adminSide.append(make('i','','⚙'),make('span','','Administration'));adminSide.hidden=true;adminSide.onclick=openAdmin;nav.append(adminSide);
   const registerSide=make('button','studio-navitem studio-register');registerSide.type='button';registerSide.hidden=true;registerSide.append(make('i','','＋'),make('span','','Créer un compte'));registerSide.onclick=()=>openAuth('register');nav.append(registerSide);
   const foot=make('div','studio-rail-footer');foot.innerHTML='<strong>Observatoire du littoral</strong>Maroc · Saïdia / Moulouya<br>Science géospatiale &amp; IA';rail.append(foot);
   document.body.prepend(rail);
   const adminBtn=make('button','studio-admin-trigger');adminBtn.type='button';adminBtn.title='Mon compte';adminBtn.append(make('span','studio-avatar','•'),make('span','studio-profile-label','Mon compte'));adminBtn.onclick=()=>currentUser?el('studioProfile').showModal():openAuth('login');header.append(adminBtn);
   createAdmin();createProfile();createAuth();loadProfile(adminSide,adminBtn,registerSide);
   // Only a calculation or user-selected action opens the authentication prompt.
   const oldConnect=window.openConnect;
   if(typeof oldConnect==='function')window.openConnect=function(...args){if(requireCloud())return oldConnect.apply(this,args)};
   const cloudButtons=new Set(['liveRun','s2run','idxYearRun','idxAllRun','connect','testConnect']);
   document.addEventListener('click',event=>{
     const control=event.target.closest('button');if(!control)return;
     if(cloudButtons.has(control.id)&&!requireCloud()){event.preventDefault();event.stopImmediatePropagation()}
   },true);
   const updateNav=()=>{const active=document.body.dataset.activeTab;for(const b of nav.querySelectorAll('button')){const same=b.dataset.studioTab===active;b.classList.toggle('on',same);b.setAttribute('aria-current',same?'page':'false')}};
   new MutationObserver(updateNav).observe(document.body,{attributes:true,attributeFilter:['data-active-tab']}); updateNav();
   const details=el('indexSelect')?.closest('details');if(details)details.open=true;
   // Scroll only the parameter list on desktop. Keep calculation available without scrolling the page.
   const controls=document.querySelector('#dashboard .controls');
   if(controls){
      const scroll=make('div','studio-control-scroll');scroll.setAttribute('aria-label','Paramètres et couches de carte');scroll.setAttribute('tabindex','0');
      const footer=make('div','studio-control-footer');
      for(const child of Array.from(controls.children)){
        if(child.tagName==='H2')continue;
        if(child.id==='liveRun'||child.id==='runHint')footer.append(child);
        else scroll.append(child);
      }
      controls.append(scroll,footer);
   }
   const lower=document.querySelector('#dashboard .lower'),table=document.querySelector('#dashboard .tablePanel');
   if(lower&&table)lower.append(table);
   const sector=el('sectorChart');
   if(sector){
     const row=make('div','studio-donut-row');row.innerHTML='<div class="studio-donut empty" role="img" aria-label="Répartition des changements"><span>—</span></div><div class="studio-donut-label"><span><i style="background:#1bb7c1"></i>Accrétion <b>—</b></span><span><i style="background:#e88a3b"></i>Érosion <b>—</b></span><small>Part des transitions uniquement</small></div>';
     sector.before(row);
     const num=id=>Number(el(id)?.textContent.replace(/[\s\u202f]/g,'').replace(',','.'));
     const update=()=>{const a=num('accretion'),e=num('erosion'),total=a+e;const d=row.querySelector('.studio-donut'),labels=row.querySelectorAll('b');if(!Number.isFinite(total)||total<=0||a<0||e<0){d.classList.add('empty');d.firstElementChild.textContent='—';labels.forEach(b=>b.textContent='—');return}const pct=a/total*100;d.classList.remove('empty');d.style.setProperty('--share',pct+'%');d.firstElementChild.textContent=pct.toFixed(0)+' %';labels[0].textContent=pct.toLocaleString('fr-FR',{maximumFractionDigits:1})+' %';labels[1].textContent=(100-pct).toLocaleString('fr-FR',{maximumFractionDigits:1})+' %';d.setAttribute('aria-label','Accrétion '+labels[0].textContent+', érosion '+labels[1].textContent+' des surfaces modifiées')};
     for(const id of ['erosion','accretion'])new MutationObserver(update).observe(el(id),{childList:true,characterData:true,subtree:true}); update();
   }
   document.body.classList.add('studio-ready');
   requestAnimationFrame(()=>{if(typeof draw==='function'&&typeof data!=='undefined'&&data)draw()});
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install,{once:true});else install();
})();
