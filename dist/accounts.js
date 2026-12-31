(()=>{
'use strict';
const el=id=>document.getElementById(id),dlg=el('authDialog'),form=el('authForm');
let mode='login';
function setTheme(t){document.documentElement.dataset.theme=t;try{localStorage.setItem('coast-ia-theme',t)}catch(_){}el('publicTheme').textContent=t==='dark'?'☀':'☾'}
try{setTheme(localStorage.getItem('coast-ia-theme')||'dark')}catch(_){}
el('publicTheme').onclick=()=>setTheme(document.documentElement.dataset.theme==='dark'?'light':'dark');
function open(m){mode=m;const reg=m==='register';el('authTitle').textContent=reg?'Créer un compte':'Connexion';el('authDescription').textContent=reg?'Votre compte permet de consulter les archives. Un administrateur peut vous attribuer le rôle SIGiste.':'Accédez à votre espace personnel.';el('authNameWrap').hidden=!reg;el('authName').required=reg;el('authPassword').minLength=reg?12:1;el('authPassword').autocomplete=reg?'new-password':'current-password';el('authSwitch').textContent=reg?'Déjà inscrit ? Se connecter':'Pas encore inscrit ? Créer un compte';el('authSubmit').textContent=reg?'Créer mon compte':'Se connecter';el('authMessage').textContent='';el('authPassword').value='';if(!dlg.open)dlg.showModal()}
document.querySelectorAll('[data-auth]').forEach(b=>b.onclick=()=>open(b.dataset.auth));el('authSwitch').onclick=()=>open(mode==='login'?'register':'login');el('authClose').onclick=()=>dlg.close();dlg.addEventListener('close',()=>{el('authPassword').value=''});
form.onsubmit=async e=>{e.preventDefault();const submit=el('authSubmit');submit.disabled=true;el('authMessage').textContent='';try{const body={email:el('authEmail').value,password:el('authPassword').value};if(mode==='register')body.name=el('authName').value;const r=await fetch('/api/auth/'+mode,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const v=await r.json();if(!r.ok)throw Error(typeof v.detail==='string'?v.detail:'Vérifiez les champs.');location.assign('/app')}catch(e){el('authMessage').textContent=e.message}finally{submit.disabled=false;el('authPassword').value=''}};
fetch('/api/auth/me',{cache:'no-store'}).then(r=>r.json()).then(v=>{if(v.user){el('resumeAccount').hidden=false;document.querySelectorAll('[data-auth]').forEach(b=>b.hidden=true)}}).catch(()=>{});
})();
