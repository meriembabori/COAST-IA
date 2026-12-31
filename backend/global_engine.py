"""Global bounded Earth Engine analyses. No local Saidia training model reused globally."""
from datetime import date
from math import cos, radians, isfinite
from .engine import init

SPECTRAL = {
 'NDVI':('NIR','Red'), 'NDWI':('Green','NIR'), 'MNDWI':('Green','SWIR1'),
 'NDBI':('SWIR1','NIR'), 'NDMI':('NIR','SWIR1'), 'NBR':('NIR','SWIR2')}
EXTRA = ('SAVI','EVI','AWEI','BSI')
TERRAIN = ('ALTITUDE','PENTE','EXPOSITION','OMBRAGE','BATHYMETRIE','ZONES_BASSES')
TASKS = ('RGB',*SPECTRAL,*EXTRA,*TERRAIN,'CHANGEMENTS','CLASSIFICATION','PROFIL','VULNERABILITE','RADAR')
BANDS=['Blue','Green','Red','NIR','SWIR1','SWIR2']
VEG=['a50026','eecf7a','f7f7df','75c879','126238']
WATER=['96452b','e6d7ba','f5f6df','54c5e4','064d9b']
TERR=['142c75','24a9ad','7acb7a','dfbe73','a36a51','ffffff']
CHANGE=['dce6e5','ff7a28','148cb8','234c6b']
ALGORITHMS=('NDWI','MNDWI','Random Forest','SVM','CART','K-means')

def polygon(points):
    """Small non-self-intersecting polygons in WGS84, no antimeridian crossing."""
    if not 3<=len(points)<=201:raise ValueError('Zone : 3 à 200 sommets.')
    p=[tuple(map(float,q)) for q in points]
    if any(len(q)!=2 or not all(map(isfinite,q)) or not -180<=q[0]<=180 or not -80<=q[1]<=80 for q in p):raise ValueError('Coordonnées WGS84 invalides ou latitude hors ±80°.')
    if p[0]==p[-1]:p.pop()
    if not 3<=len(p)<=200 or len(set(p))!=len(p):raise ValueError('Sommets répétés.')
    def o(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def on(a,b,c):return min(a[0],b[0])-1e-10<=c[0]<=max(a[0],b[0])+1e-10 and min(a[1],b[1])-1e-10<=c[1]<=max(a[1],b[1])+1e-10
    n=len(p)
    for i in range(n):
        a,b=p[i],p[(i+1)%n]
        for j in range(i+1,n):
            if j==i+1 or (i==0 and j==n-1):continue
            c,d=p[j],p[(j+1)%n];v=[o(a,b,c),o(a,b,d),o(c,d,a),o(c,d,b)]
            if v[0]*v[1]<0 and v[2]*v[3]<0 or any(abs(z)<1e-10 and on(x,y,t) for z,x,y,t in zip(v,[a,a,c,c],[b,b,d,d],[c,d,a,b])):raise ValueError('Polygone auto-intersecté.')
    w,e=min(x[0] for x in p),max(x[0] for x in p);s,h=min(x[1] for x in p),max(x[1] for x in p)
    approx=(e-w)*(h-s)*12321*cos(radians((s+h)/2))
    if e-w>3 or h-s>3 or approx>10000:raise ValueError('Zone trop grande : maximum 10 000 km² d’emprise, 3° par côté. Découpez la zone.')
    area=abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(p,p[1:]+p[:1])))/2
    if area<1e-8:raise ValueError('Zone trop petite.')
    return [list(q) for q in p+[p[0]]]

def collection(ee,roi,year,sensor,month1,month2):
    start=ee.Date.fromYMD(year,month1,1)
    end=ee.Date.fromYMD(year,month2,1).advance(1,'month')
    if year>date.today().year or month1>month2 or year<1984:raise ValueError('Dates indisponibles.')
    if sensor=='Sentinel-2':
        if year<2017:raise ValueError('Sentinel-2 SR : choisir 2017 ou après.')
        def prep(i):
            scl=i.select('SCL');mask=scl.neq(0).And(scl.neq(1)).And(scl.neq(3)).And(scl.neq(8)).And(scl.neq(9)).And(scl.neq(10)).And(scl.neq(11))
            return i.select(['B2','B3','B4','B8','B11','B12'],BANDS).multiply(.0001).updateMask(mask)
        col=ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED').filterBounds(roi).filterDate(start,end).filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE',70)).map(prep)
    else:
        def prep(older):
            def f(i):
                src=['SR_B1','SR_B2','SR_B3','SR_B4','SR_B5','SR_B7'] if older else ['SR_B2','SR_B3','SR_B4','SR_B5','SR_B6','SR_B7']
                return i.select(src,BANDS).multiply(.0000275).add(-.2).updateMask(i.select('QA_PIXEL').bitwiseAnd(63).eq(0)).updateMask(i.select('QA_RADSAT').eq(0))
            return f
        col=None
        for mission,first,last,older in [('LT05',1984,2012,True),('LE07',1999,2024,True),('LC08',2013,2100,False),('LC09',2021,2100,False)]:
            if first<=year<=last:
                c=ee.ImageCollection('LANDSAT/'+mission+'/C02/T1_L2').filterBounds(roi).filterDate(start,end).filter(ee.Filter.lt('CLOUD_COVER',70)).map(prep(older))
                col=c if col is None else col.merge(c)
        if col is None:raise ValueError('Aucun capteur Landsat disponible.')
    count=col.size().getInfo()
    if not count:raise ValueError('Aucune scène disponible pour ces dates et cette zone.')
    return col.median().clip(roi),count

def ratio(im,a,b,name):
    x,y=im.select(a),im.select(b);den=x.add(y);return x.subtract(y).divide(den.where(den.abs().lt(1e-6),1)).updateMask(den.abs().gte(1e-6)).rename(name)

def index(im,name):
    if name in SPECTRAL:return ratio(im,*SPECTRAL[name],name)
    formulas={'SAVI':'1.5*(n-r)/(n+r+0.5)','EVI':'2.5*(n-r)/(n+6*r-7.5*b+1)','AWEI':'4*(g-s)-0.25*n-2.75*t','BSI':'((s+r)-(n+b))/((s+r)+(n+b))'}
    return im.expression(formulas[name],{'n':im.select('NIR'),'r':im.select('Red'),'b':im.select('Blue'),'g':im.select('Green'),'s':im.select('SWIR1'),'t':im.select('SWIR2')}).rename(name)

def terrain(ee,roi):
    c=ee.ImageCollection('COPERNICUS/DEM/GLO30').filterBounds(roi.buffer(1000)).select('DEM')
    if not c.size().getInfo():raise ValueError('Aucune tuile Copernicus DEM pour cette zone.')
    return c.mosaic().setDefaultProjection(c.first().projection()).rename('ALTITUDE')

def compute(req, export=False):
    """Return ee image, rendering metadata, and actual reductions. Profile returns sampled DEM."""
    ee=init();ring=polygon(req['polygon']);roi=ee.Geometry.Polygon([ring],None,False)
    area=float(roi.area(10).getInfo());scale=req['scale'];task=req['task']
    if area/scale**2>12_000_000:raise ValueError('Trop de pixels : augmentez la résolution ou réduisez la zone.')
    stats={'area_km2':area/1e6,'scale_m':scale,'task':task,'sensor':req['sensor'],'year':req['year'],'year2':req['year2'],'method':req['method']}
    note='Résultat à interpréter selon la résolution et la couverture.'
    vis=None
    if task in TERRAIN or task in ('PROFIL','VULNERABILITE'):
        dem=terrain(ee,roi);slope=ee.Terrain.slope(dem)
        if task=='PROFIL':
            line=req.get('line') or []
            if not 2<=len(line)<=80:raise ValueError('Dessinez une ligne de 2 à 80 points dans la zone.')
            feats=ee.FeatureCollection([ee.Feature(ee.Geometry.Point(x),{'i':i}) for i,x in enumerate(line)])
            data=dem.sampleRegions(collection=feats,scale=scale,geometries=True).getInfo()['features']
            stats['profile']=[{'index':f['properties']['i'],'elevation':f['properties']['ALTITUDE'],'coordinates':f['geometry']['coordinates']} for f in sorted(data,key=lambda x:x['properties']['i'])]
            im=dem;vis={'min':0,'max':1500,'palette':TERR}
        elif task=='ALTITUDE':im=dem;vis={'min':0,'max':1500,'palette':TERR}
        elif task=='PENTE':im=slope.rename(task);vis={'min':0,'max':45,'palette':['eef8db','fbc361','db521d','6c1747']}
        elif task=='EXPOSITION':im=ee.Terrain.aspect(dem).rename(task);vis={'min':0,'max':360,'palette':['ff5252','ffce42','50c878','3c8bde','ff5252']}
        elif task=='OMBRAGE':im=ee.Terrain.hillshade(dem).rename(task);vis={'min':0,'max':255,'palette':['11151e','ffffff']}
        elif task=='BATHYMETRIE':
            im=ee.Image('NOAA/NGDC/ETOPO1').select('bedrock').rename(task);scale=max(scale,2000);stats['scale_m']=scale
            vis={'min':-5000,'max':0,'palette':['081c5c','2055b3','1ea9d3','d8f7f5']};im=im.updateMask(im.lt(0))
            note='ETOPO1 : relief régional à ~1 arc-minute, pas une bathymétrie portuaire.'
        elif task=='ZONES_BASSES':
            im=dem.lte(req['water_level']).And(dem.gte(0)).selfMask().rename(task);vis={'min':0,'max':1,'palette':['29b6f6','1066de']}
            stats['water_level_m']=req['water_level'];note='Seuil altimétrique seulement : aucune modélisation de la connectivité marine, des marées ou des vagues.'
        else:
            w=req['weights'];total=sum(w)
            if total<=0:raise ValueError('Pondérations nulles.')
            low=ee.Image(1).subtract(dem.max(0).min(50).divide(50));flat=ee.Image(1).subtract(slope.min(30).divide(30))
            im=low.multiply(w[0]/total).add(flat.multiply(w[1]/total)).rename(task)
            vis={'min':0,'max':1,'palette':['1a9850','a6d96a','ffffbf','fdae61','d73027']}
            note='Indice exploratoire à deux critères (altitude/pente) ; ce n’est ni un AHP complet ni une prévision du risque.'
        note+=' Copernicus DEM est un modèle de surface (MNS).' if task!='BATHYMETRIE' else ''
    elif task=='RADAR':
        c=ee.ImageCollection('COPERNICUS/S1_GRD').filterBounds(roi).filterDate(f"{req['year']}-{req['month1']:02d}-01",ee.Date.fromYMD(req['year'],req['month2'],1).advance(1,'month')).filter(ee.Filter.eq('instrumentMode','IW')).filter(ee.Filter.listContains('transmitterReceiverPolarisation','VV')).select('VV')
        stats['scenes']=c.size().getInfo()
        if not stats['scenes']:raise ValueError('Aucune scène radar.')
        im=c.median().rename('RADAR');vis={'min':-25,'max':0}
    else:
        a,n=collection(ee,roi,req['year'],req['sensor'],req['month1'],req['month2']);stats['scenes']=n
        if task=='RGB':im=a.select(['Red','Green','Blue']);vis={'min':0,'max':.3}
        elif task in SPECTRAL or task in EXTRA:
            im=index(a,task);vis={'min':-1,'max':1,'palette':WATER if task in ('NDWI','MNDWI','AWEI') else VEG}
            if task=='AWEI':vis={'min':-2,'max':2,'palette':WATER}
        elif task in ('CHANGEMENTS','CLASSIFICATION'):
            method=req['method']
            if method in ('NDWI','MNDWI'):
                def predict(i):return index(i,method).gt(req['threshold']).rename('water')
                note='Classification par seuil spectral ; eau/terre apparente.'
            else:
                # Training labels 0=land, 1=water; independent validation supplied by user.
                points=req.get('training',[]);validation=req.get('validation',[])
                if method=='K-means':
                    samples=a.sample(region=roi,scale=scale,numPixels=1200,seed=13,geometries=False)
                    model=ee.Clusterer.wekaKMeans(4).train(samples)
                    if task=='CHANGEMENTS':raise ValueError('K-means : clusters non interprétés, pas de transition eau/terre.')
                    im=a.cluster(model).rename('cluster');vis={'min':0,'max':3,'palette':['1a98b7','f4c45d','c95e83','7cbd87']}
                    note='Quatre groupes non supervisés, sans identification automatique eau/terre.'
                else:
                    if len(points)<10 or {p['class_id'] for p in points}!={0,1}:raise ValueError('Importer au moins 10 points d’apprentissage avec les classes 0 (terre) et 1 (eau).')
                    train=ee.FeatureCollection([ee.Feature(ee.Geometry.Point(p['coordinates']),{'class_id':p['class_id']}) for p in points])
                    training=a.sampleRegions(collection=train,properties=['class_id'],scale=scale)
                    model={'Random Forest':lambda:ee.Classifier.smileRandomForest(60),'SVM':lambda:ee.Classifier.libsvm(),'CART':lambda:ee.Classifier.smileCart()}[method]().train(training,'class_id',BANDS)
                    def predict(i):return i.classify(model).rename('water')
                    note='Classification supervisée entraînée sur les points fournis pour la zone et la première date.'
                    if validation:
                        vf=ee.FeatureCollection([ee.Feature(ee.Geometry.Point(p['coordinates']),{'class_id':p['class_id']}) for p in validation])
                        vm=predict(a).sampleRegions(collection=vf,properties=['class_id'],scale=scale).errorMatrix('class_id','water',order=[0,1])
                        stats['validation']={'matrix':vm.array().getInfo(),'accuracy':vm.accuracy().getInfo(),'kappa':vm.kappa().getInfo()}
                if method=='K-means':predict=None
            if method!='K-means':
                wa=predict(a)
                if task=='CLASSIFICATION':im=wa;vis={'min':0,'max':1,'palette':['e6b86e','087eae']}
                else:
                    if req['year2']<=req['year']:raise ValueError('La deuxième date doit être postérieure à la première.')
                    b,n2=collection(ee,roi,req['year2'],req['sensor'],req['month1'],req['month2']);stats['scenes2']=n2
                    wb=predict(b);im=wa.multiply(2).add(wb).rename('transition')
                    vis={'min':0,'max':3,'palette':CHANGE}
                    # 0 stable land; 1 land->water; 2 water->land; 3 stable water.
                    d=ee.Image.pixelArea().divide(10000).rename('ha').addBands(im).reduceRegion(reducer=ee.Reducer.sum().group(groupField=1,groupName='class'),geometry=roi,scale=scale,crs='EPSG:6933',maxPixels=15_000_000,tileScale=4).getInfo()
                    classes={int(g['class']):g['sum'] for g in d.get('groups',[])}
                    valid=sum(classes.values());er=classes.get(1,0);ac=classes.get(2,0)
                    stats.update(erosion_ha=er,accretion_ha=ac,net_ha=ac-er,valid_ha=valid,coverage_pct=min(100,100*valid/(area/10000)),stable_land_ha=classes.get(0,0),stable_water_ha=classes.get(3,0),erosion_ha_year=er/(req['year2']-req['year']),accretion_ha_year=ac/(req['year2']-req['year']))
                    note+=' Transitions apparentes sur la zone délimitée, pas nécessairement attribuables à la seule érosion du littoral.'
    im=im.clip(roi)
    if export:return im,roi,scale
    if task not in ('CHANGEMENTS','RGB'):
        band=im.bandNames().getInfo()[0]
        d=im.select([band]).reduceRegion(reducer=ee.Reducer.minMax().combine(ee.Reducer.mean(),sharedInputs=True).combine(ee.Reducer.count(),sharedInputs=True),geometry=roi,scale=scale,crs='EPSG:6933',maxPixels=15_000_000,tileScale=4).getInfo()
        stats['statistics']=d
        if task=='ZONES_BASSES':
            stats['screening_ha']=ee.Image.pixelArea().divide(10000).updateMask(im.mask()).reduceRegion(ee.Reducer.sum(),roi,scale,crs='EPSG:6933',maxPixels=15_000_000,tileScale=4).getInfo().get('area',0)
    if task=='CHANGEMENTS' and not stats.get('valid_ha'):raise ValueError('Aucun pixel commun valide.')
    stats['note']=note
    info=im.getMapId(vis)
    return {'stats':stats,'url':info['tile_fetcher'].url_format,'legend':vis}
