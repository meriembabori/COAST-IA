"""Administrator supervision and temporary maintenance, with role checks."""
import threading
import time
from fastapi import APIRouter, HTTPException, Response, Request
from pydantic import BaseModel
from . import engine, online, sharedstore, accounts

router = APIRouter(prefix="/api/admin")
_local_lock = threading.Lock()
_local_maintenance = False
_KEY = sharedstore.PREFIX + "maintenance"

def is_maintenance():
    if sharedstore.ENABLED:
        return sharedstore.command("GET", _KEY) == "1"
    with _local_lock:
        return _local_maintenance

def require_available():
    try:
        maintenance = is_maintenance()
    except Exception:
        raise HTTPException(503, "Impossible de vérifier l'état de maintenance.")
    if maintenance:
        raise HTTPException(503, "Les nouveaux calculs sont temporairement suspendus par le responsable COAST-IA.")

@router.get("/overview")
def overview(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    accounts.require(request,("admin",))
    ready = sharedstore.ready() if sharedstore.ENABLED else None
    try:
        maintenance = is_maintenance()
        active_job = bool(sharedstore.command("EXISTS", sharedstore.PREFIX + "lock")) if sharedstore.ENABLED else None
    except Exception:
        raise HTTPException(503, "Le stockage de supervision est indisponible.")
    try:
        gee_ready = bool(engine.status().get("ready"))
    except Exception:
        gee_ready = False
    return dict(gee_ready=gee_ready, redis_enabled=sharedstore.ENABLED, redis_ready=ready,
                hosted=online.ONLINE, maintenance=maintenance, active_job=active_job,
                checked_at=int(time.time()))

class MaintenanceRequest(BaseModel):
    enabled: bool

@router.post("/maintenance")
def maintenance(req: MaintenanceRequest, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    accounts.require(request,("admin",))
    global _local_maintenance
    if sharedstore.ENABLED:
        try:
            if req.enabled:
                sharedstore.command("SET", _KEY, "1")
            else:
                sharedstore.command("DEL", _KEY)
        except Exception:
            raise HTTPException(503, "Impossible de modifier l'état de maintenance.")
    else:
        with _local_lock:
            _local_maintenance = req.enabled
    return {"maintenance": req.enabled}
