"""Extension indépendante Sentinel-2. Aucune valeur fictive en cas d'échec GEE."""
from io import BytesIO
from urllib.request import urlopen
from urllib.error import HTTPError
import json
from threading import Lock
from PIL import Image, ImageChops
from .engine import init
YEARS=tuple(range(2022,2027))
PERIODS=tuple(f'{y}-{y+1}' for y in YEARS[:-1])+('2022-2026',)
BOUNDS=(-2.450,35.050,-2.205,35.180)
DATASET='COPERNICUS/S2_SR_HARMONIZED'
COLORS=['#8abbd2','#e9e5d3','#d76535','#008b72']
METHODS={'NDWI':10,'MNDWI':20}
KEYS=('water_stable_ha','land_stable_ha','land_to_water_ha','water_to_land_ha')
def _prepare(method,progress=lambda m:None,verify=True):
    ee=init();scale=METHODS[method];projection=ee.Projection('EPSG:32630').atScale(scale)
    zone=ee.Geometry.Rectangle(list(BOUNDS))
    line=ee.Geometry.LineString([[-2.435,35.143],[-2.347,35.124],[-2.292,35.109],[-2.218,35.081]],None,False)
    corridor=line.buffer(1500,1).intersection(zone.buffer(-60,1),1)
    def prepare(i):
        scl=i.select('SCL')
        valid=scl.eq(4).Or(scl.eq(5)).Or(scl.eq(6))
        return i.select(['B2','B3','B4','B8','B11']).multiply(0.0001).updateMask(valid)
    composites={};classified={};counts={}
    for y in YEARS:
        progress(f'Sentinel-2 : composite juin–août {y}…')
        collection=ee.ImageCollection(DATASET).filterBounds(zone).filterDate(f'{y}-06-01',f'{y}-09-01').filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE',40)).map(prepare)
        if verify:
            counts[str(y)]=int(collection.size().getInfo())
            if not counts[str(y)]:raise RuntimeError(f'Aucune scène Sentinel-2 pour {y}.')
        # La grille 20 m de MNDWI ne prétend pas améliorer la résolution SWIR.
        im=collection.median().setDefaultProjection(projection).clip(zone)
        a=im.select('B3');b=im.select('B8' if method=='NDWI' else 'B11')
        den=a.add(b);valid=den.gt(.0001)
        idx=a.subtract(b).divide(den.where(valid.Not(),1)).updateMask(valid)
        classified[y]=idx.gt(0).rename('water').toByte().reproject(crs=projection)
        composites[y]=im
    common=classified[YEARS[0]].mask()
    for y in YEARS[1:]:common=common.And(classified[y].mask())
    common=common.selfMask().clip(corridor)
    return ee,scale,zone,corridor,composites,classified,counts,common

def reconstruct(method):
    ee,scale,zone,corridor,composites,classified,_,common=_prepare(method,verify=False)
    return {'ee':ee,'zone':ee.Geometry.Rectangle(list(BOUNDS),None,False),'composites':composites,
            'annual_classes':{y:classified[y].clip(corridor) for y in YEARS},
            'annual_previews':{},'thumbnails':{},'lock':Lock()}

def run(method,progress=lambda m:None):
    if method not in METHODS:raise ValueError('Méthode Sentinel-2 invalide.')
    ee,scale,zone,corridor,composites,classified,counts,common=_prepare(method,progress,True)
    area=ee.Image.pixelArea().divide(10000)
    def sum_area(mask):
        return area.updateMask(mask).rename('ha')
    progress('Calcul du masque valide commun et des superficies annuelles…')
    bands=[sum_area(common).rename('valid_ha')]
    for y in YEARS:bands.append(sum_area(classified[y].eq(1).And(common)).rename(f'water_{y}'))
    changes={}
    for p in PERIODS:
        a,b=map(int,p.split('-'));w1,w2=classified[a],classified[b]
        ch=w1.multiply(0).where(w1.eq(0).And(w2.eq(0)),1).where(w1.eq(0).And(w2.eq(1)),2).where(w1.eq(1).And(w2.eq(0)),3).updateMask(common).rename('transition').toByte().clip(corridor)
        changes[p]=ch
        for i,k in enumerate(KEYS):bands.append(sum_area(ch.eq(i)).rename(f'{p.replace("-","_")}_{k}'))
    values=ee.Image.cat(bands).reduceRegion(reducer=ee.Reducer.sum(),geometry=corridor,crs='EPSG:32630',scale=scale,maxPixels=1e9,tileScale=4).getInfo()
    valid=float(values.get('valid_ha') or 0)
    total=float(corridor.area(1).divide(10000).getInfo())
    if valid<=0 or total<=0:raise RuntimeError('Aucun pixel valide commun aux cinq années.')
    annual=[{'year':y,'images':counts[str(y)],'water_ha':float(values.get(f'water_{y}') or 0),'land_ha':max(0,valid-float(values.get(f'water_{y}') or 0))} for y in YEARS]
    comparisons=[]
    for p in PERIODS:
        a,b=map(int,p.split('-'));row={k:float(values.get(f'{p.replace("-","_")}_{k}') or 0) for k in KEYS}
        row.update(period=p,years=b-a,net_ha=row['water_to_land_ha']-row['land_to_water_ha'])
        comparisons.append(row)
    result={'sensor':'Sentinel-2 L2A','dataset':DATASET,'method':method,'threshold':0,'resolution_m':scale,'season':'01 juin – 31 août','years':list(YEARS),'annual':annual,'comparisons':comparisons,'valid_ha':valid,'corridor_ha':total,'coverage_pct':100*valid/total,'bounds':list(BOUNDS),'scope':'corridor côtier, pixels valides communs aux cinq années'}
    # Les objets EE restent côté serveur, jamais dans le JSON public.
    bundle={'ee':ee,'zone':ee.Geometry.Rectangle(list(BOUNDS),None,False),'composites':composites,'changes':changes,'annual_classes':{y:classified[y].clip(corridor) for y in YEARS},'annual_previews':{},'thumbnails':{},'lock':Lock()}
    return result,bundle

# Rendu indépendant des statistiques : même emprise et même grille de
# visualisation pour toutes les années. Le calcul des surfaces reste dans GEE.
PREVIEW_WIDTH=1400
PREVIEW_HEIGHT=round(PREVIEW_WIDTH*(BOUNDS[3]-BOUNDS[1])/(BOUNDS[2]-BOUNDS[0]))
BINARY_VIS={'min':0,'max':1,'palette':['000000','ffffff']}

def _download_png(image,params,label):
    try:
        url=image.getThumbURL(params)
        with urlopen(url,timeout=120) as response:
            raw=response.read(15_000_001)
    except HTTPError as exc:
        body=exc.read(8192).decode('utf-8','replace')
        try:
            detail=json.loads(body).get('error',{}).get('message',body)
        except (ValueError,AttributeError):
            detail=body
        raise RuntimeError(f'GEE HTTP {exc.code} ({label}) : {detail[:600]}') from exc
    if len(raw)>15_000_000:
        raise RuntimeError('Image GEE trop volumineuse.')
    with Image.open(BytesIO(raw)) as im:
        return im.convert('RGBA')

def _region(bundle,box):
    x0,y0,x1,y1=box
    west,south,east,north=BOUNDS
    dx=(east-west)/PREVIEW_WIDTH
    dy=(north-south)/PREVIEW_HEIGHT
    return bundle['ee'].Geometry.Rectangle(
        [west+x0*dx,north-y1*dy,west+x1*dx,north-y0*dy],
        None,False)

def _class_patch(bundle,image,year,box):
    x0,y0,x1,y1=box
    width,height=x1-x0,y1-y0
    try:
        im=_download_png(image,{
            **BINARY_VIS,'region':_region(bundle,box),
            'crs':'EPSG:4326','dimensions':f'{width}x{height}','format':'png'
        },f'classification {year}, {width}x{height}')
        if im.size!=(width,height):
            raise RuntimeError(f'Grille GEE inattendue : {im.size}, attendu {(width,height)}.')
        return im
    except Exception as exc:
        # Un calcul annuel isolé consomme moins de mémoire. Si nécessaire,
        # subdiviser seulement les fenêtres qui échouent, sans changer le seuil.
        error=str(exc).lower()
        if not any(word in error for word in ('memory limit','memory capacity','computation timed out','timed out')):
            raise
        if max(width,height)<=64:
            raise RuntimeError(f'Classification {year} impossible même sur une petite tuile : {exc}') from exc
        if width>=height:
            mid=x0+width//2
            boxes=[(x0,y0,mid,y1),(mid,y0,x1,y1)]
        else:
            mid=y0+height//2
            boxes=[(x0,y0,x1,mid),(x0,mid,x1,y1)]
        out=Image.new('RGBA',(width,height))
        for part in boxes:
            out.paste(_class_patch(bundle,image,year,part),(part[0]-x0,part[1]-y0))
        return out

def _annual_preview(bundle,year):
    cache=bundle['annual_previews']
    if year not in cache:
        cache[year]=_class_patch(bundle,bundle['annual_classes'][year],year,
                                  (0,0,PREVIEW_WIDTH,PREVIEW_HEIGHT))
    return cache[year]

def _compose_transition(previews,a,b):
    # Les cinq masques sont intersectés en mémoire locale. Les pixels hors
    # corridor ou invalides dans au moins une année restent transparents.
    common=Image.new('L',previews[a].size,255)
    for y in YEARS:
        valid=previews[y].getchannel('A').point(lambda v:255 if v else 0)
        common=ImageChops.darker(common,valid)
    w1=previews[a].getchannel('R').point(lambda v:255 if v>=128 else 0)
    w2=previews[b].getchannel('R').point(lambda v:255 if v>=128 else 0)
    land1,land2=ImageChops.invert(w1),ImageChops.invert(w2)
    masks=[ImageChops.darker(w1,w2),ImageChops.darker(land1,land2),
           ImageChops.darker(land1,w2),ImageChops.darker(w1,land2)]
    out=Image.new('RGBA',common.size,(0,0,0,0))
    for color,mask in zip(COLORS,masks):
        rgb=tuple(bytes.fromhex(color[1:]))
        out.paste((*rgb,255),(0,0,*out.size),ImageChops.darker(common,mask))
    return out

def thumbnail(bundle,kind,key):
    cache_key=(kind,key)
    with bundle['lock']:
        if cache_key in bundle['thumbnails']:
            return bundle['thumbnails'][cache_key]
        if kind=='rgb' and key in map(str,YEARS):
            image=bundle['composites'][int(key)]
            vis={'bands':['B4','B3','B2'],'min':0,'max':.3,'gamma':1.1}
            for dimensions in (1400,800,400):
                try:
                    im=_download_png(image,{**vis,'region':bundle['zone'],
                        'crs':'EPSG:4326','dimensions':dimensions,'format':'png'},f'rgb {key}')
                    break
                except Exception:
                    if dimensions==400:raise
        elif kind=='transition' and key in PERIODS:
            a,b=map(int,key.split('-'))
            previews={y:_annual_preview(bundle,y) for y in YEARS}
            im=_compose_transition(previews,a,b)
        else:
            raise ValueError('Carte Sentinel-2 inconnue.')
        f=BytesIO()
        im.save(f,'PNG')
        raw=f.getvalue()
        bundle['thumbnails'][cache_key]=raw
        return raw
