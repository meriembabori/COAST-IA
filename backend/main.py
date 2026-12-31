"""API Python et service statique. Ne publie pas les échantillons privés."""
import os, uuid, time, threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from typing import Literal
from fastapi import FastAPI, HTTPException, Response, Request as HTTPRequest
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from . import engine, rasters, assistant_ai, sentinel, online, sharedstore
from .results import dataset,hotspots
from . import admin, accounts, global_api
from .roi import validate_roi
app=FastAPI(title='COAST-IA',version='4.0',docs_url=None,redoc_url=None,openapi_url=None)
online.install(app)
app.include_router(accounts.router)
app.include_router(admin.router)
app.include_router(global_api.router)
jobs={}; s2jobs={}; lock=threading.Lock(); pool=ThreadPoolExecutor(max_workers=1)
class Request(BaseModel):
    period: Literal['2000-2010','2010-2018','2018-2026','2000-2026']
    method: Literal['Random Forest','NDWI','MNDWI']='Random Forest'
    roi: list[list[float]] | None=None

def engine_status():
    if sharedstore.ENABLED and not sharedstore.ready():
        return {'ready':False,'message':'Stockage Redis non configuré. Contacter le responsable COAST-IA.','hosted':True}
    value=engine.status()
    if online.ONLINE:
        return {'ready':value['ready'],'message': 'Moteur Earth Engine connecté.' if value['ready'] else 'Moteur GEE momentanément indisponible : contacter le responsable COAST-IA.', 'hosted':True}
    return value|{'hosted':False}

@app.get('/api/status')
def status(http:HTTPRequest):
    actor=getattr(http.state,'user',None)
    if not actor:return {'ready':False,'message':'Connectez-vous ou créez un compte pour effectuer de nouveaux calculs.', 'hosted':True}
    if 'compute' not in global_api.rights(actor):return {'ready':False,'message':'Calcul cloud réservé aux SIGistes et administrateurs. Archives disponibles.', 'hosted':True}
    return engine_status()

@app.get('/api/health')
def health(): return {'status':'ok','archive':True}

@app.post('/api/jobs',status_code=202)
def start(req:Request,http:HTTPRequest):
    owner=accounts.require(http,('sig','admin'))['id']
    admin.require_available()
    try:validate_roi(req.roi)
    except ValueError as e:raise HTTPException(422,str(e))
    s=engine_status()
    if not s['ready']: raise HTTPException(503,s['message'])
    if sharedstore.ENABLED:
        token=sharedstore.acquire()
        if not token:raise HTTPException(429,'Un calcul est déjà en cours.')
        ident=uuid.uuid4().hex
        try:
            result=engine.run(req.period,req.method,roi=req.roi);result['job_id']=ident
            sharedstore.save('landsat:'+ident,dict(status='done',result=result,message='Calcul terminé.',owner=owner))
            return {'id':ident}
        except Exception as e:
            raise HTTPException(503,'Calcul GEE non terminé : '+str(e)[:350])
        finally:
            try:sharedstore.release(token)
            except Exception:pass
    with lock:
        if any(j['status'] in ('queued','running') for j in list(jobs.values())+list(s2jobs.values())): raise HTTPException(429,'Un calcul est déjà en cours.')
        for key,j in list(jobs.items()):
            if time.time()-j['created']>3600: jobs.pop(key)
        ident=uuid.uuid4().hex; jobs[ident]={'status':'queued','message':'En attente','created':time.time(),'owner':owner}
    def work():
        try:
            jobs[ident].update(status='running')
            result=engine.run(req.period,req.method,lambda message:jobs[ident].update(message=message),roi=req.roi)
            result['job_id']=ident
            jobs[ident].update(status='done',result=result,message='Calcul terminé.')
        except Exception as e: jobs[ident].update(status='error',message=str(e)[:500])
    pool.submit(work);return {'id':ident}

def own(j, http):
    actor=accounts.require(http,('sig','admin'))
    if not j or (actor['role']!='admin' and j.get('owner')!=actor['id']):
        raise HTTPException(404,'Calcul introuvable ou expiré.')
    return j

def visible_job(j):
    return {k:v for k,v in j.items() if k not in ('owner','bundle')}

@app.get('/api/jobs/{ident}')
def job(ident:str,http:HTTPRequest):
    j=sharedstore.load('landsat:'+ident) if sharedstore.ENABLED else jobs.get(ident)
    return visible_job(own(j,http))

@app.get('/api/layers/{year}/{index}')
def layer(year:int,index:str):
    admin.require_available()
    index=index.strip().upper()
    if index not in rasters.LAYERS:raise HTTPException(422,'Indice inconnu : RGB, NDVI, NDWI ou MNDWI.')
    try:return rasters.create_layer(year,index)
    except ValueError as e:raise HTTPException(422,str(e)[:350])
    except Exception as e:raise HTTPException(503,f'{index} {year} : {str(e)[:300]}')

@app.get('/api/tiles/{ident}/{z}/{x}/{y}.png')
def raster_tile(ident:str,z:int,x:int,y:int):
    try:return Response(rasters.tile(ident,z,x,y),media_type='image/png',headers={'Cache-Control':'private, max-age=600'})
    except KeyError:raise HTTPException(404,'Couche expirée : recharger.')
    except Exception as e:raise HTTPException(502,str(e)[:200])

def get_live(job_id,http):
    if job_id is None:return None
    j=sharedstore.load('landsat:'+job_id) if sharedstore.ENABLED else jobs.get(job_id)
    j=own(j,http)
    if j.get('status')!='done':raise HTTPException(404,'Le calcul a expiré. Le relancer ou choisir les archives.')
    return j['result']

class ReportRequest(BaseModel):
    period: Literal['2000-2010','2010-2018','2018-2026','2000-2026']
    job_id: str | None=None

class HistoryMessage(BaseModel):
    role: Literal['user','assistant']
    content: str

class AskRequest(ReportRequest):
    question: str
    lang: Literal['fr','ar','en']='fr'
    history: list[HistoryMessage]=[]

@app.post('/api/report')
def report(req:ReportRequest,http:HTTPRequest):
    live=get_live(req.job_id,http)
    try:
        from .report import produce_report
        pdf=produce_report(req.period,live)
        return Response(pdf,media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="COAST-IA_Rapport_{req.period}.pdf"'})
    except ImportError:raise HTTPException(503,'Installer reportlab dans .venv (voir LIRE_MOI_PLUS.txt).')
    except ValueError as e:raise HTTPException(422,str(e))

@app.get('/api/assistant/status')
def ai_status():return assistant_ai.status()

@app.post('/api/assistant/ask')
def ai_ask(req:AskRequest,http:HTTPRequest):
    if not req.question.strip() or len(req.question)>1500 or len(req.history)>8 or any(len(m.content)>2000 for m in req.history):
        raise HTTPException(422,'Question ou historique trop long.')
    live=get_live(req.job_id,http)
    try:return assistant_ai.answer(req.period,req.question,req.lang,[m.model_dump() for m in req.history],live)
    except (ValueError,RuntimeError) as e:raise HTTPException(503,str(e)[:350])

# Sentinel-2 is intentionally independent from the Landsat V3 archive.
class SentinelRequest(BaseModel):
    method: Literal['NDWI','MNDWI']='NDWI'

@app.post('/api/sentinel/jobs',status_code=202)
def start_sentinel(req:SentinelRequest,http:HTTPRequest):
    owner=accounts.require(http,('sig','admin'))['id']
    admin.require_available()
    connection=engine_status()
    if not connection['ready']:raise HTTPException(503,connection['message'])
    if sharedstore.ENABLED:
        token=sharedstore.acquire()
        if not token:raise HTTPException(429,'Un calcul est déjà en cours.')
        ident=uuid.uuid4().hex
        try:
            result,bundle=sentinel.run(req.method)
            sharedstore.save('sentinel:'+ident,dict(status='done',result=result,message='Analyse Sentinel-2 terminée.',owner=owner))
            return {'id':ident}
        except Exception as e:
            raise HTTPException(503,'Calcul GEE non terminé : '+str(e)[:350])
        finally:
            try:sharedstore.release(token)
            except Exception:pass
    with lock:
        if any(j['status'] in ('queued','running') for j in list(jobs.values())+list(s2jobs.values())):
            raise HTTPException(429,'Un calcul est déjà en cours.')
        for key,j in list(s2jobs.items()):
            if time.time()-j['created']>3600:s2jobs.pop(key)
        ident=uuid.uuid4().hex
        s2jobs[ident]={'status':'queued','message':'En attente','created':time.time(),'owner':owner}
    def work():
        try:
            s2jobs[ident].update(status='running')
            result,bundle=sentinel.run(req.method,lambda message:s2jobs[ident].update(message=message))
            s2jobs[ident].update(status='done',result=result,bundle=bundle,message='Analyse Sentinel-2 terminée.')
        except Exception as e:s2jobs[ident].update(status='error',message=str(e)[:500])
    pool.submit(work)
    return {'id':ident}

@app.get('/api/sentinel/jobs/{ident}')
def sentinel_status(ident:str,http:HTTPRequest):
    j=sharedstore.load('sentinel:'+ident) if sharedstore.ENABLED else s2jobs.get(ident)
    return visible_job(own(j,http))

def sentinel_done(ident,http):
    j=sharedstore.load('sentinel:'+ident) if sharedstore.ENABLED else s2jobs.get(ident)
    j=own(j,http)
    if j.get('status')!='done':raise HTTPException(404,'Calcul Sentinel-2 indisponible : relancer le calcul.')
    if sharedstore.ENABLED:j['bundle']=sentinel.reconstruct(j['result']['method'])
    return j

@app.get('/api/sentinel/jobs/{ident}/image/{kind}/{key}.png')
def sentinel_image(ident:str,kind:Literal['rgb','transition'],key:str,http:HTTPRequest):
    j=sentinel_done(ident,http)
    try:return Response(sentinel.thumbnail(j['bundle'],kind,key),media_type='image/png',headers={'Cache-Control':'private, max-age=300'})
    except ValueError as e:raise HTTPException(422,str(e))
    except Exception as e:raise HTTPException(503,str(e)[:300])

@app.get('/api/sentinel/jobs/{ident}/map/{period}.{fmt}')
def sentinel_export_map(ident:str,period:str,fmt:Literal['png','pdf'],http:HTTPRequest):
    j=sentinel_done(ident,http)
    try:
        from .cartography import sentinel_map
        data=sentinel_map(j['result'],period,sentinel.thumbnail(j['bundle'],'transition',period),fmt)
        return Response(data,media_type='image/png' if fmt=='png' else 'application/pdf',headers={'Content-Disposition':f'attachment; filename="COAST-IA_Sentinel2_{period}.{fmt}"'})
    except ValueError as e:raise HTTPException(422,str(e))
    except Exception as e:raise HTTPException(503,str(e)[:300])

@app.get('/api/map/{period}.{fmt}')
def export_map(period:str,fmt:Literal['png','pdf'],http:HTTPRequest,job_id:str|None=None):
    live=get_live(job_id,http)
    try:
        from .cartography import landsat_map
        content=landsat_map(period,live,fmt)
        return Response(content,media_type='image/png' if fmt=='png' else 'application/pdf',headers={'Content-Disposition':f'attachment; filename="COAST-IA_Landsat_{period}.{fmt}"'})
    except ValueError as e:raise HTTPException(422,str(e))
    except Exception as e:raise HTTPException(503,str(e)[:300])

DIST=Path(__file__).resolve().parents[1]/'dist'
@app.get('/')
def landing():return FileResponse(DIST/'index.html')
@app.get('/accueil.html')
def old_landing():return RedirectResponse('/',303)
@app.get('/app')
def workspace(http:HTTPRequest):
    accounts.require(http)
    return FileResponse(DIST/'index.html')
app.mount('/',StaticFiles(directory=DIST,html=True),name='web')
