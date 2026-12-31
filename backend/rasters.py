"""Couches raster de visualisation Earth Engine. Les tuiles passent par Python."""
from .engine import init, YEARS
from . import sharedstore
from threading import Lock
from time import monotonic
from secrets import token_urlsafe
from collections import OrderedDict
LAYERS={'NDVI':{'palette':['#582b68','#cda787','#f7f0db','#a4c77d','#287a48','#10482f'],'min':-1,'max':1,'meaning':'Vegetation (SR)'},
        'NDWI':{'palette':['#8a421e','#e9cda4','#f7f6e9','#9bd4e7','#155da0'],'min':-1,'max':1,'meaning':'Indice eau (SR)'},
        'MNDWI':{'palette':['#774927','#e4cda4','#f6f6ec','#9bd8e7','#165696'],'min':-1,'max':1,'meaning':'Indice eau (TOA, seuil 0,10)'},
        'RGB':{'min':0,'max':0.3,'meaning':'Composite Landsat couleur naturelle (SR)'}}
_lock=Lock()
_maps=OrderedDict()
_ttl=1800

def raster(year,index):
    if year not in YEARS or index not in LAYERS:raise ValueError('Couche ou année invalide.')
    ee=init();old=year<=2010;toa=index=='MNDWI'
    zone=ee.Geometry.Rectangle([-2.450,35.050,-2.205,35.180])
    proj=ee.Projection('EPSG:32630').atScale(30)
    suffix='T1_TOA' if toa else 'T1_L2'
    col=ee.ImageCollection(f'LANDSAT/{"LT05" if old else "LC08"}/C02/{suffix}')
    if year==2026:col=col.merge(ee.ImageCollection(f'LANDSAT/LC09/C02/{suffix}'))
    def prep(i):
        if toa:
            src=['B2','B5'] if old else ['B3','B6']
            im=i.select(src,['Green','SWIR1'])
        else:
            src=['SR_B1','SR_B2','SR_B3','SR_B4','SR_B5','SR_B7'] if old else ['SR_B2','SR_B3','SR_B4','SR_B5','SR_B6','SR_B7']
            im=i.select(src,['Blue','Green','Red','NIR','SWIR1','SWIR2']).multiply(.0000275).add(-.2)
        return im.updateMask(i.select('QA_PIXEL').bitwiseAnd(63).eq(0)).updateMask(i.select('QA_RADSAT').eq(0))
    col=col.filterBounds(zone).filterDate(f'{year}-06-01',f'{year}-09-01').filter(ee.Filter.lt('CLOUD_COVER',40)).map(prep)
    count=col.size().getInfo()
    if not count:raise ValueError('Aucune scène valide.')
    im=col.median().setDefaultProjection(proj).updateMask(col.select('Green').count().setDefaultProjection(proj).gte(1)).clip(zone)
    if index=='RGB':
        vis={'bands':['Red','Green','Blue'],'min':0,'max':0.3}
    else:
        a,b={'NDVI':('NIR','Red'),'NDWI':('Green','NIR'),'MNDWI':('Green','SWIR1')}[index];a,b=im.select(a),im.select(b)
        if toa:a,b=a.max(0),b.max(0)
        sm=a.add(b);ok=sm.gt(.0001) if toa else sm.abs().gt(.0001)
        im=a.subtract(b).divide(sm.where(ok.Not(),1)).updateMask(ok).rename(index)
        vis={k:LAYERS[index][k] for k in ['min','max','palette']}
        vis['palette']=[x.lstrip('#') for x in vis['palette']]
    return im.getMapId(vis),count

def create_layer(year,index):
    key=(year,index)
    if sharedstore.ENABLED:
        cached=sharedstore.load(f'layerkey:{year}:{index}')
        if cached:
            return {'id':cached['id'],'year':year,'index':index,'images':cached['count'],**LAYERS[index]}
        mapid,count=raster(year,index)
        ident=token_urlsafe(12)
        sharedstore.save('tile:'+ident,{'mapid':mapid['mapid'],'url':mapid['tile_fetcher'].url_format},1800)
        sharedstore.save(f'layerkey:{year}:{index}',{'id':ident,'count':count},1700)
        return {'id':ident,'year':year,'index':index,'images':count,**LAYERS[index]}
    with _lock:
        for ident,(k,ts,_,_) in list(_maps.items()):
            if monotonic()-ts>_ttl:_maps.pop(ident,None)
            elif k==key:
                count=_maps[ident][3]
                return {'id':ident,'year':year,'index':index,'images':count,**LAYERS[index]}
        mapid,count=raster(year,index)
        ident=token_urlsafe(12)
        _maps[ident]=(key,monotonic(),mapid,count)
        while len(_maps)>12:_maps.popitem(last=False)
        return {'id':ident,'year':year,'index':index,'images':count,**LAYERS[index]}

def tile(ident,z,x,y):
    if not 0<=z<=18 or not 0<=x<2**z or not 0<=y<2**z:raise ValueError('Tuile invalide.')
    if sharedstore.ENABLED:
        item=sharedstore.load('tile:'+ident)
        if not item:raise KeyError('Couche expirée.')
        import google.auth
        from google.auth.transport.requests import AuthorizedSession
        import os,json
        from google.oauth2 import service_account
        scopes=['https://www.googleapis.com/auth/cloud-platform','https://www.googleapis.com/auth/earthengine']
        if os.getenv('GEE_SERVICE_ACCOUNT_JSON'):
            credentials=service_account.Credentials.from_service_account_info(json.loads(os.environ['GEE_SERVICE_ACCOUNT_JSON']),scopes=scopes)
        else:credentials,_=google.auth.default(scopes=scopes)
        url=item['url'].format(x=x,y=y,z=z)
        if not url.startswith('https://earthengine.googleapis.com/'):raise ValueError('URL de tuile invalide.')
        with AuthorizedSession(credentials) as session:
            response=session.get(url,timeout=30)
            response.raise_for_status()
            return response.content
    with _lock:
        value=_maps.get(ident)
        if not value or monotonic()-value[1]>_ttl:raise KeyError('Couche expirée, rechargez-la.')
        f=value[2]['tile_fetcher']
    return f.fetch_tile(x,y,z)
