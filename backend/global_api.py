"""COAST-IA Global API: protected geodata, review workflow and bounded GEE jobs."""
import csv, io, json, math, os, re, time, uuid
from typing import Literal
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from . import accounts, admin, sharedstore, global_engine as ge, engine

router=APIRouter(prefix='/api/global')
PERMISSIONS=('projects.create','layers.edit','compute','review','publish','catalog.manage','accounts.manage','audit.read')
DEFAULT={'user':['projects.create'],'sig':['projects.create','layers.edit','compute'],'expert':['projects.create','review'],'admin':list(PERMISSIONS)}
# Custom roles cannot grant account/catalog administration: principal admin manages those.
CUSTOM_ALLOWED={'projects.create','layers.edit','compute','review','publish'}
PKEY='global:projects'; RKEY='global:roles'; AKEY='global:audit'
def load(key,default):
    value=accounts.get(key)
    return value if value is not None else default

def mutate(key,default,fn):
    for _ in range(4):
        old=accounts.get(key)
        current=json.loads(json.dumps(old if old is not None else default))
        value=fn(current)
        if len(json.dumps(current,separators=(',',':')).encode())>1_500_000:raise HTTPException(507,'Limite de stockage du prototype atteinte.')
        if accounts.put(key,current,nx=True) if old is None else accounts.replace_if_current(key,old,current):return value
    raise HTTPException(409,'Données modifiées simultanément. Réessayez.')

def actor(req):return accounts.require(req)
def rights(u):
    if u['role']=='admin':return set(PERMISSIONS)
    cfg=accounts.get(RKEY) or {'roles':{},'assignments':{}}
    role=cfg['assignments'].get(u['id'])
    return set(cfg['roles'].get(role,DEFAULT.get(u['role'],[])))
def require(req,perm):
    u=actor(req)
    if perm not in rights(u):raise HTTPException(403,'Permission manquante : '+perm)
    return u
def audit(u,action,reference=''):
    entry={'time':int(time.time()),'user':u['id'],'action':action,'reference':str(reference)[:90]}
    try:mutate(AKEY,[],lambda items:(items.append(entry),items.__delitem__(slice(0,max(0,len(items)-150)))))
    except Exception:pass
def get_project(items,ident,u,write=False):
    for p in items:
        if p['id']==ident:
            if u['role']=='admin' or p['owner']==u['id'] or (not write and p['status']=='submitted' and 'review' in rights(u)):return p
            raise HTTPException(404,'Projet introuvable.')
    raise HTTPException(404,'Projet introuvable.')
def clean_project(p,public=False):
    if not public:return p
    return {k:p[k] for k in ('id','name','polygon','status','created','results') if k in p}
def geo(value):
    if not isinstance(value,dict) or value.get('type')!='FeatureCollection' or not isinstance(value.get('features'),list):raise ValueError('GeoJSON FeatureCollection requis.')
    if len(value['features'])>150:raise ValueError('Maximum 150 entités par couche.')
    count=0
    def walk(v):
        nonlocal count
        if not isinstance(v,list):raise ValueError('Coordonnées invalides.')
        if len(v)>=2 and all(type(x) in (int,float) for x in v):
            if len(v)!=2 or not all(math.isfinite(x) for x in v) or not -180<=v[0]<=180 or not -90<=v[1]<=90:raise ValueError('Coordonnées WGS84 invalides.')
            count+=1
        else:
            for x in v:walk(x)
    for f in value['features']:
        if not isinstance(f,dict) or f.get('type')!='Feature':raise ValueError('Entité GeoJSON invalide.')
        g=f.get('geometry') or {}
        if g.get('type') not in ('Point','MultiPoint','LineString','MultiLineString','Polygon','MultiPolygon'):raise ValueError('Géométrie non prise en charge.')
        walk(g.get('coordinates'))
        if not isinstance(f.get('properties') or {},dict):raise ValueError('Attributs invalides.')
    if count>5000 or len(json.dumps(value).encode())>120_000:raise ValueError('Couche trop volumineuse pour le prototype.')
    return value
class ProjectInput(BaseModel):
    name:str=Field(min_length=2,max_length=100)
    polygon:list[tuple[float,float]]=Field(min_length=3,max_length=200)
class LayerInput(BaseModel):
    name:str=Field(min_length=2,max_length=100)
    source:str=Field(default='Import utilisateur',max_length=150)
    color:str=Field(default='#2ac4d3',pattern=r'^#[0-9a-fA-F]{6}$')
    opacity:float=Field(default=.7,ge=0,le=1)
    data:dict
class LayerEdit(BaseModel):
    name:str=Field(min_length=2,max_length=100)
    color:str=Field(pattern=r'^#[0-9a-fA-F]{6}$')
    opacity:float=Field(ge=0,le=1)
class RoleInput(BaseModel):
    name:str=Field(min_length=2,max_length=35,pattern=r'^[\w -]+$')
    permissions:list[str]=Field(max_length=5)
class AssignInput(BaseModel):
    user_id:str=Field(pattern=r'^[0-9a-f]{64}$')
    role:str|None=None
class NewUser(BaseModel):
    email:str=Field(max_length=254)
    name:str=Field(min_length=2,max_length=80)
    password:str=Field(min_length=12,max_length=128)
    role:Literal['user','sig','expert','admin']='user'
class Sample(BaseModel):
    coordinates:tuple[float,float]
    class_id:Literal[0,1]
class Analysis(BaseModel):
    project_id:str|None=None
    polygon:list[tuple[float,float]]=Field(min_length=3,max_length=200)
    task:str='NDVI'
    sensor:Literal['Landsat','Sentinel-2']='Landsat'
    year:int=Field(ge=1984,le=2100)
    year2:int=Field(ge=1984,le=2100)
    month1:int=Field(default=6,ge=1,le=12)
    month2:int=Field(default=8,ge=1,le=12)
    scale:int=Field(default=30,ge=10,le=5000)
    method:Literal['NDWI','MNDWI','Random Forest','SVM','CART','K-means']='MNDWI'
    threshold:float=Field(default=0,ge=-1,le=1)
    water_level:float=Field(default=1,ge=0,le=20)
    weights:tuple[float,float]=(0.6,0.4)
    training:list[Sample]=Field(default_factory=list,max_length=300)
    validation:list[Sample]=Field(default_factory=list,max_length=300)
    line:list[tuple[float,float]]=Field(default_factory=list,max_length=80)
    @field_validator('task')
    @classmethod
    def valid_task(cls,v):
        if v not in ge.TASKS:raise ValueError('Traitement inconnu.')
        return v

def validated(body):
    d=body.model_dump(mode='json')
    try:
        d['polygon']=ge.polygon(d['polygon'])
        if d['year']>__import__('datetime').date.today().year or d['year2']>__import__('datetime').date.today().year:raise ValueError('Date future.')
        if d['month1']>d['month2']:raise ValueError('Mois de début postérieur à la fin.')
        if not all(0<=w<=1 for w in d['weights']):raise ValueError('Pondérations invalides.')
        if d['sensor']=='Sentinel-2' and d['scale']<20 and d['task'] in ('MNDWI','NDBI','NDMI','NBR','AWEI','BSI','CHANGEMENTS','CLASSIFICATION'):raise ValueError('Utiliser au moins 20 m pour les bandes SWIR de Sentinel-2.')
        if d['sensor']=='Landsat' and d['scale']<30:raise ValueError('Landsat : résolution minimale 30 m.')
        for p in d['training']+d['validation']:
            if not all(math.isfinite(x) for x in p['coordinates']):raise ValueError('Point non valide.')
        def inside(pt):
            x,y=pt
            if not all(math.isfinite(v) for v in pt):return False
            ring=d['polygon']; b=False
            for (ax,ay),(bx,by) in zip(ring,ring[1:]):
                if abs((bx-ax)*(y-ay)-(by-ay)*(x-ax))<1e-10 and min(ax,bx)<=x<=max(ax,bx) and min(ay,by)<=y<=max(ay,by):return True
                if (ay>y)!=(by>y) and x<(bx-ax)*(y-ay)/(by-ay)+ax:b=not b
            return b
        if any(not inside(p['coordinates']) for p in d['training']+d['validation']) or any(not inside(p) for p in d['line']):raise ValueError('Les points doivent se trouver dans la zone analysée.')
        if {tuple(p['coordinates']) for p in d['training']} & {tuple(p['coordinates']) for p in d['validation']}:raise ValueError('Séparer les points d’apprentissage et de validation.')
        return d
    except (ValueError,TypeError) as e:raise HTTPException(422,str(e))

@router.get('/public')
def public():
    rows=accounts.get(PKEY) or []
    return {'projects':[clean_project(p,True) for p in rows if p['status']=='published']}
@router.get('/workspace')
def workspace(req:Request):
    u=actor(req);rows=accounts.get(PKEY) or []
    return {'user':accounts.public(u),'permissions':sorted(rights(u)),'projects':[p for p in rows if p['owner']==u['id'] or u['role']=='admin' or ('review' in rights(u) and p['status']=='submitted')]}
@router.post('/projects',status_code=201)
def create(body:ProjectInput,req:Request):
    u=require(req,'projects.create')
    try:p=ge.polygon(body.polygon)
    except ValueError as e:raise HTTPException(422,str(e))
    obj={'id':uuid.uuid4().hex,'name':body.name.strip(),'polygon':p,'owner':u['id'],'status':'draft','created':int(time.time()),'layers':[],'results':[]}
    def f(rows):
        if len(rows)>=60:raise HTTPException(507,'Limite de 60 projets atteinte.')
        rows.append(obj);return obj
    out=mutate(PKEY,[],f);audit(u,'project.create',obj['id']);return out
@router.delete('/projects/{ident}')
def delete_project(ident:str,req:Request):
    u=actor(req)
    def f(rows):
        p=get_project(rows,ident,u,True);rows.remove(p);return {'deleted':True}
    out=mutate(PKEY,[],f);audit(u,'project.delete',ident);return out
@router.post('/projects/{ident}/layers',status_code=201)
def add_layer(ident:str,body:LayerInput,req:Request):
    u=require(req,'layers.edit')
    try:g=geo(body.data)
    except ValueError as e:raise HTTPException(422,str(e))
    lyr={'id':uuid.uuid4().hex,'name':body.name,'source':body.source,'color':body.color,'opacity':body.opacity,'data':g,'crs':'EPSG:4326','version':1}
    def f(rows):
        p=get_project(rows,ident,u,True)
        if len(p['layers'])>=8:raise HTTPException(507,'Maximum 8 couches par projet.')
        p['layers'].append(lyr);p['status']='draft';return lyr
    out=mutate(PKEY,[],f);audit(u,'layer.import',lyr['id']);return out
@router.put('/projects/{ident}/layers/{lid}')
def edit_layer(ident:str,lid:str,body:LayerEdit,req:Request):
    u=require(req,'layers.edit')
    def f(rows):
        p=get_project(rows,ident,u,True)
        for l in p['layers']:
            if l['id']==lid:l.update(body.model_dump());l['version']+=1;p['status']='draft';return l
        raise HTTPException(404,'Couche introuvable.')
    out=mutate(PKEY,[],f);audit(u,'layer.edit',lid);return out
@router.delete('/projects/{ident}/layers/{lid}')
def delete_layer(ident:str,lid:str,req:Request):
    u=require(req,'layers.edit')
    def f(rows):
        p=get_project(rows,ident,u,True);p['layers']=[x for x in p['layers'] if x['id']!=lid];p['status']='draft';return {'deleted':True}
    out=mutate(PKEY,[],f);audit(u,'layer.delete',lid);return out
@router.post('/projects/{ident}/review/{action}')
def review(ident:str,action:Literal['submit','approve','reject','publish'],req:Request):
    u=actor(req)
    if action in ('approve','reject'):require(req,'review')
    if action=='publish':require(req,'publish')
    def f(rows):
        p=get_project(rows,ident,u,action=='submit')
        if action=='submit':
            if not p['results']:raise HTTPException(422,'Aucun résultat enregistré.')
            p['status']='submitted'
        elif action in ('approve','reject'):
            if p['status']!='submitted':raise HTTPException(409,'Projet non soumis.')
            p['status']='approved' if action=='approve' else 'draft'
        else:
            if p['status']!='approved':raise HTTPException(409,'Valider le projet avant publication.')
            p['status']='published'
        return {'status':p['status']}
    out=mutate(PKEY,[],f);audit(u,'project.'+action,ident);return out
@router.post('/compute')
def compute(body:Analysis,req:Request):
    u=require(req,'compute');admin.require_available()
    if not accounts.throttle('global:'+u['id'],12,600):raise HTTPException(429,'Limite de calculs atteinte.')
    d=validated(body)
    if d['project_id']:get_project(accounts.get(PKEY) or [],d['project_id'],u,True)
    token=None
    if sharedstore.ENABLED:
        token=sharedstore.acquire()
        if not token:raise HTTPException(429,'Un calcul est déjà en cours.')
    try:
        out=ge.compute(d);ident=uuid.uuid4().hex
        url=out.pop('url')
        if not url.startswith('https://earthengine.googleapis.com/'):raise ValueError('Adresse des tuiles GEE inattendue.')
        record={'owner':u['id'],'url':url,'parameters':d,'stats':out['stats'],'legend':out['legend']}
        accounts.put('global:tile:'+ident,record,ttl=1800)
        result={'id':ident,**out}
        if d['project_id']:
            def f(rows):
                p=get_project(rows,d['project_id'],u,True)
                p['results'].append({'id':ident,'stats':out['stats'],'legend':out['legend'],'created':int(time.time())})
                p['results']=p['results'][-20:];p['status']='draft'
            mutate(PKEY,[],f)
        audit(u,'compute.'+d['task'],ident)
        return result
    except HTTPException:raise
    except ValueError as e:raise HTTPException(422,str(e))
    except Exception:raise HTTPException(503,'Calcul GEE non terminé. Vérifiez les droits Earth Engine, les dates, les quotas et la zone. Aucun résultat fictif n’est affiché.')
    finally:
        if token:
            try:sharedstore.release(token)
            except Exception:pass
def tile_record(ident,req):
    u=actor(req);r=accounts.get('global:tile:'+ident)
    if not r or (r['owner']!=u['id'] and u['role']!='admin'):raise HTTPException(404,'Résultat privé ou expiré.')
    return r
@router.get('/tiles/{ident}/{z}/{x}/{y}.png')
def tile(ident:str,z:int,x:int,y:int,req:Request):
    if not 0<=z<=18 or not 0<=x<2**z or not 0<=y<2**z:raise HTTPException(422,'Tuile invalide.')
    r=tile_record(ident,req)
    try:
        ee=engine.init()
        from google.auth.transport.requests import AuthorizedSession
        url=r['url'].format(z=z,x=x,y=y)
        if not url.startswith('https://earthengine.googleapis.com/'):raise ValueError()
        import google.auth
        from google.oauth2 import service_account
        scopes=['https://www.googleapis.com/auth/cloud-platform','https://www.googleapis.com/auth/earthengine']
        if os.getenv('GEE_SERVICE_ACCOUNT_JSON'):
            creds=service_account.Credentials.from_service_account_info(json.loads(os.environ['GEE_SERVICE_ACCOUNT_JSON']),scopes=scopes)
        else:
            try:creds,_=google.auth.default(scopes=scopes)
            except google.auth.exceptions.DefaultCredentialsError:creds=ee.data.get_persistent_credentials()
        with AuthorizedSession(creds) as s:
            response=s.get(url,timeout=20);response.raise_for_status()
            return Response(response.content,media_type='image/png',headers={'Cache-Control':'private,max-age=300'})
    except Exception:raise HTTPException(502,'Tuile GEE indisponible.')
@router.get('/results/{ident}/geotiff')
def geotiff(ident:str,req:Request):
    require(req,'compute');r=tile_record(ident,req)
    try:
        if r['stats']['area_km2']*1e6/r['stats']['scale_m']**2>2_000_000:raise ValueError('Export direct trop volumineux. Réduisez la zone ou augmentez la résolution.')
        im,roi,scale=ge.compute(r['parameters'],export=True)
        return {'url':im.getDownloadURL({'region':roi,'scale':scale,'format':'GEO_TIFF','crs':'EPSG:4326'})}
    except ValueError as e:raise HTTPException(422,str(e))
    except Exception:raise HTTPException(503,'Export Earth Engine indisponible.')
@router.get('/admin/config')
def config(req:Request):
    accounts.require(req,('admin',))
    return {'permissions':sorted(CUSTOM_ALLOWED),'config':accounts.get(RKEY) or {'roles':{},'assignments':{}},'audit':accounts.get(AKEY) or [],'users':accounts.list_users()['users']}
@router.post('/admin/roles')
def role(body:RoleInput,req:Request):
    u=accounts.require(req,('admin',))
    if body.name in DEFAULT or not set(body.permissions)<=CUSTOM_ALLOWED:raise HTTPException(422,'Rôle ou permission non autorisé.')
    def f(c):
        if len(c['roles'])>=20 and body.name not in c['roles']:raise HTTPException(507,'Maximum 20 rôles.')
        c['roles'][body.name]=sorted(set(body.permissions));return c
    out=mutate(RKEY,{'roles':{},'assignments':{}},f);audit(u,'role.save',body.name);return out
@router.post('/admin/assign')
def assign(body:AssignInput,req:Request):
    u=accounts.require(req,('admin',));target=accounts.get('user:'+body.user_id)
    if not target or target['role']=='admin':raise HTTPException(422,'Compte non modifiable.')
    def f(c):
        if body.role is None:c['assignments'].pop(body.user_id,None)
        elif body.role not in c['roles']:raise HTTPException(422,'Rôle inconnu.')
        else:c['assignments'][body.user_id]=body.role
        return c
    out=mutate(RKEY,{'roles':{},'assignments':{}},f);audit(u,'role.assign',body.user_id);return out
@router.post('/admin/users',status_code=201)
def create_user(body:NewUser,req:Request):
    u=accounts.require(req,('admin',));email=accounts.validate_email(body.email);accounts.validate_password(body.password)
    new=accounts.new_user(email,body.name.strip(),body.password,body.role)
    if not accounts.put('user:'+new['id'],new,nx=True):raise HTTPException(409,'Cette adresse existe déjà.')
    audit(u,'user.create',new['id']);return accounts.public(new)
