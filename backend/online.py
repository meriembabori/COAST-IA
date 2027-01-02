"""Public academic demo; server-side credentials and bounded cloud operations."""
import os
import threading
import time
from collections import deque
from starlette.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from . import sharedstore

ONLINE = os.getenv("COAST_ONLINE") == "1" or sharedstore.ENABLED
_lock = threading.Lock()
_buckets = {}
# Protect the project against accidental repeated requests, not a billing guarantee.
_LIMITS = {"jobs": (16, 3600), "layers": (64, 3600), "tiles": (1600, 600),
           "maps": (80, 3600), "reports": (24, 3600), "status": (120, 600),
           "assistant": (12, 3600)}
def category(method,path):
    if path=="/api/status": return "status"
    if method=="POST" and path=="/api/assistant/ask": return "assistant"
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
        # Only production HTTPS (or the same local origin) may initiate a browser POST.
        origin=request.headers.get("origin")
        expected=("https" if sharedstore.ENABLED else request.url.scheme)+"://"+request.headers.get("host","")
        if request.method=="POST" and (request.headers.get("sec-fetch-site")=="cross-site" or (origin and origin.rstrip("/")!=expected.rstrip("/"))):
            return JSONResponse({"detail":"Origine de requête non autorisée."},status_code=403)
        bucket=category(request.method,request.url.path)
        if bucket:
            try:
                allowed=await run_in_threadpool(admit,bucket)
            except Exception:
                return JSONResponse({"detail":"Stockage temporaire non disponible."},status_code=503)
            if not allowed:
                return JSONResponse({"detail":"Limite de calcul de la démonstration atteinte. Réessayez plus tard."},status_code=429,headers={"Retry-After":"600"})
        response=await call_next(request)
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="strict-origin-when-cross-origin"
        response.headers["X-Frame-Options"]="DENY"
        if request.url.path.endswith(".html") or request.url.path=="/":
            response.headers["Cache-Control"]="no-store"
        return response
