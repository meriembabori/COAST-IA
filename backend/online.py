"""Role-based access: public archived dashboard, authenticated accounts, SIG cloud and admin."""
import os, threading, time
from collections import deque
from starlette.responses import JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool
from . import sharedstore, accounts

ONLINE=os.getenv("COAST_ONLINE")=="1" or sharedstore.ENABLED
_lock=threading.Lock();_buckets={}
_LIMITS={"jobs":(16,3600),"layers":(64,3600),"tiles":(1600,600),"maps":(80,3600),"reports":(24,3600)}
PUBLIC={"/","/index.html","/api/status","/accueil.html","/accounts.css","/accounts.js","/assets/coast-logo.png","/assets/panorama-coast.png","/api/health","/api/auth/me","/api/auth/login","/api/auth/register","/api/auth/logout"}

# Published results only; never expose private training assets or arbitrary static files.
PUBLIC.update({"/global.css","/global.js","/classic.html","/api/global/public","/assets/coast-atmosphere.png"})
PUBLIC.update('/maps/Carte_'+period+'.'+fmt for period in ('2000-2010','2010-2018','2018-2026','2000-2026') for fmt in ('png','pdf'))
PUBLIC.add('/maps/Atlas_COAST_IA.pdf')
PUBLIC.update('/data/'+name for name in ('bilans.csv','cartes.geojson','resultats.json','secteurs.csv','transects.json','validation.csv'))

def category(method,path):
    if method=="POST" and path in ("/api/jobs","/api/sentinel/jobs"):return "jobs"
    if path.startswith("/api/layers/"):return "layers"
    if path=="/api/global/compute":return "jobs"
    if path.startswith("/api/global/tiles/"):return "tiles"
    if path.startswith("/api/tiles/"):return "tiles"
    if path.startswith("/api/map/") or (path.startswith("/api/sentinel/jobs/") and ("/map/" in path or "/image/" in path)):return "maps"
    if method=="POST" and path in ("/api/report","/api/assistant/ask"):return "reports"
    return None

def admit(bucket,now=None):
    if not bucket:return True
    limit,seconds=_LIMITS[bucket]
    if sharedstore.ENABLED:return sharedstore.admit(bucket,limit,seconds)
    now=time.monotonic() if now is None else now
    with _lock:
        q=_buckets.setdefault(bucket,deque())
        while q and now-q[0]>=seconds:q.popleft()
        if len(q)>=limit:return False
        q.append(now);return True

def allowed(role,method,path):
    if path.startswith("/api/admin/"):return role=="admin"
    if path.startswith(("/api/jobs","/api/sentinel/jobs","/api/layers/","/api/tiles/")):return role in ("sig","admin")
    return role in accounts.ROLES

def install(app):
    @app.middleware("http")
    async def guard(request,call_next):
        path=request.url.path
        method=request.method
        # Reject cross-origin mutations; browser requests from the actual deployment use same origin.
        origin=request.headers.get("origin")
        scheme="https" if sharedstore.ENABLED else request.url.scheme
        expected=scheme+"://"+request.headers.get("host","")
        if method in ("POST","PUT","PATCH","DELETE") and (request.headers.get("sec-fetch-site")=="cross-site" or (origin and origin.rstrip("/")!=expected.rstrip("/"))):
            return JSONResponse({"detail":"Origine de requête non autorisée."},403)
        request.state.user=None
        if path not in PUBLIC or path in ("/api/auth/me","/api/status"):
            try:request.state.user=await run_in_threadpool(accounts.user_from_request,request)
            except Exception:return JSONResponse({"detail":"Stockage des comptes indisponible."},503)
        if path not in PUBLIC:
            user=request.state.user
            if not user:
                if path in ("/app","/app/","/index.html"):return RedirectResponse("/",303,headers={"Cache-Control":"no-store"})
                return JSONResponse({"detail":"Connectez-vous pour accéder à cet espace."},401,headers={"Cache-Control":"no-store"})
            if not allowed(user["role"],method,path):return JSONResponse({"detail":"Votre profil ne permet pas cette action."},403)
            if ONLINE:
                try:ok=await run_in_threadpool(admit,category(method,path))
                except Exception:return JSONResponse({"detail":"Stockage temporaire indisponible."},503)
                if not ok:return JSONResponse({"detail":"Limite de calcul atteinte. Réessayez plus tard."},429,headers={"Retry-After":"600"})
        response=await call_next(request)
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="strict-origin-when-cross-origin"
        response.headers["X-Frame-Options"]="DENY"
        if path not in PUBLIC or path in ("/","/index.html","/accueil.html","/api/status") or path.startswith("/api/auth/"):
            response.headers["Cache-Control"]="private, no-store"
        return response
