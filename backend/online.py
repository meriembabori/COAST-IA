"""Academic cloud access. The visitor needs a shared demonstration code, never GEE credentials."""
import base64
import binascii
import os
import secrets
import threading
import time
from collections import deque
from starlette.responses import JSONResponse
from . import sharedstore

ONLINE = os.getenv("COAST_ONLINE") == "1" or sharedstore.ENABLED
CODE = os.getenv("COAST_ACCESS_CODE", "")
if ONLINE and len(CODE) < 16:
    raise RuntimeError("COAST_ACCESS_CODE absent ou trop court : configurer un secret avant publication.")
_USERNAME = b"coast"
_lock = threading.Lock()
_buckets = {}
# Protect the project against accidental repeated requests, not a billing guarantee.
_LIMITS = {"jobs": (16, 3600), "layers": (64, 3600), "tiles": (1600, 600),
           "maps": (80, 3600), "reports": (24, 3600)}
def authorized(header, code):
    try:
        scheme, payload = header.split(" ", 1)
        if scheme.lower() != "basic": return False
        raw = base64.b64decode(payload, validate=True)
        user, pwd = raw.split(b":", 1)
        return secrets.compare_digest(user, _USERNAME) and secrets.compare_digest(pwd, code.encode())
    except (ValueError, TypeError, binascii.Error):
        return False

def category(method,path):
    if method=="POST" and path in ("/api/jobs","/api/sentinel/jobs"): return "jobs"
    if path.startswith("/api/layers/"): return "layers"
    if path.startswith("/api/tiles/"): return "tiles"
    if path.startswith("/api/map/") or (path.startswith("/api/sentinel/jobs/") and ("/map/" in path or "/image/" in path)): return "maps"
    if method=="POST" and path in ("/api/report","/api/assistant/ask"): return "reports"
    return None

def admit(bucket, now=None):
    if not bucket:return True
    now=time.monotonic() if now is None else now
    limit,seconds=_LIMITS[bucket]
    if sharedstore.ENABLED:return sharedstore.admit(bucket,limit,seconds)
    with _lock:
        q=_buckets.setdefault(bucket,deque())
        while q and now-q[0]>=seconds:q.popleft()
        if len(q)>=limit:return False
        q.append(now)
        return True

def install(app):
    @app.middleware("http")
    async def guard(request,call_next):
        if not ONLINE:return await call_next(request)
        if request.url.path != "/api/health":
            if not authorized(request.headers.get("authorization",""),CODE):
                return JSONResponse({"detail":"Code de démonstration COAST-IA requis."},status_code=401,headers={"WWW-Authenticate":'Basic realm="COAST-IA", charset="UTF-8"',"Cache-Control":"no-store"})
            try:
                allowed=admit(category(request.method,request.url.path))
            except Exception:
                return JSONResponse({'detail':'Stockage temporaire non disponible.'},status_code=503)
            if not allowed:
                return JSONResponse({"detail":"Limite de calcul de la démonstration atteinte. Réessayez plus tard."},status_code=429,headers={"Retry-After":"600"})
        # Enforce origin on browser state-changing operations (same-origin page).
        origin=request.headers.get("origin")
        if request.method=="POST" and origin:
            if origin.rstrip("/") != ("https://"+request.headers.get("host","")).rstrip("/"):
                return JSONResponse({"detail":"Origine de requête non autorisée."},status_code=403)
        response=await call_next(request)
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="strict-origin-when-cross-origin"
        response.headers["X-Frame-Options"]="DENY"
        if request.url.path.endswith(".html") or request.url.path=="/":
            response.headers["Cache-Control"]="no-store"
        return response
