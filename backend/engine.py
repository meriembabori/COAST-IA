"""Calculs Earth Engine, sans clés ni jetons dans le navigateur.
Reprise des fonctions V3 : les échantillons exportés verrouillent le split.
"""
import json, os, threading
from pathlib import Path
from functools import lru_cache
from .transects import compute_transects
from .roi import validate_roi
BANDS=['Blue','Green','Red','NIR','SWIR1','SWIR2','MNDWI','NDWI','NDVI']
YEARS=(2000,2010,2018,2026)
# Seuil commun TOA retenu après contrôle des quatre dates dans GEE.
MNDWI_THRESHOLD=0.10
PERIODS=('2000-2010','2010-2018','2018-2026','2000-2026')
DATA=Path(__file__).parent/'data'
LOCK=threading.Lock()

@lru_cache(maxsize=1)
def init():
    import ee
    project=os.environ.get('EE_PROJECT')
    if not project: raise RuntimeError('Définir EE_PROJECT avec votre projet Google Cloud Earth Engine.')
    if os.getenv('COAST_ONLINE')=='1':
        import google.auth
        scopes=['https://www.googleapis.com/auth/cloud-platform','https://www.googleapis.com/auth/earthengine']
        if os.getenv('GEE_SERVICE_ACCOUNT_JSON'):
            from google.oauth2 import service_account
            credentials=service_account.Credentials.from_service_account_info(json.loads(os.environ['GEE_SERVICE_ACCOUNT_JSON']),scopes=scopes)
        else:
            credentials,_=google.auth.default(scopes=scopes)
        ee.Initialize(credentials=credentials,project=project)
    else:
        ee.Initialize(project=project)
    # Une vraie requête côté serveur, pas seulement une importation.
    ee.Number(1).getInfo()
    return ee

def status():
    try:
        init().Number(1).getInfo()
        return {'ready': True,'message':'Earth Engine authentifié.'}
    except Exception as exc:
        return {'ready':False,'message':str(exc)[:300]}

def run(period,method,report=lambda x:None,roi=None):
    if period not in PERIODS or method not in ('Random Forest','NDWI','MNDWI'):
        raise ValueError('Période ou méthode invalide.')
    ee=init()
    y1,y2=map(int,period.split('-'))
    zone=ee.Geometry.Rectangle([-2.450,35.050,-2.205,35.180])
    ref=ee.Geometry.LineString([[-2.435,35.143],[-2.347,35.124],[-2.292,35.109],[-2.218,35.081]],None,False)
    interior=zone.buffer(-60,1)
    corridor=ref.buffer(1500,1).intersection(interior,1)
    roi=validate_roi(roi)
    analysis_region=corridor
    if roi:
        analysis_region=corridor.intersection(ee.Geometry.Polygon([roi],None,False),1)
        if analysis_region.area(1).getInfo()<900:
            raise ValueError('Le polygone ne couvre pas assez du corridor côtier (minimum un pixel de 30 m).')
    proj=ee.Projection('EPSG:32630').atScale(30)
    geometry=ee.Geometry.Point([-2.310,35.165])
    feats=json.loads((DATA/'echantillons.geojson').read_text())['features']
    def get_features(y,role):
        # Les exports GeoJSON de GEE peuvent inclure geodesic=False sur les points.
        # GeometryConstructors.Point accepte uniquement les coordonnees et la projection.
        selected=[]
        for f in feats:
            p=f['properties']
            if p['annee'] != y or p['role'] != role:
                continue
            g=f['geometry']
            geom=ee.Geometry.Point(g['coordinates']) if g['type']=='Point' else ee.Geometry(g)
            selected.append(ee.Feature(geom,{'classe':p['classe']}))
        return ee.FeatureCollection(selected)
    sector_names=[('Ras El Ma',-2.450,-2.385),('Moulouya',-2.385,-2.325),('Marina Saidia',-2.325,-2.270),('Plage Saidia',-2.270,-2.205)]
    sectors=ee.FeatureCollection([ee.Feature(ee.Geometry.Rectangle([a,35.050,b,35.180],None,False).intersection(analysis_region,1),{'Secteur':s,'type':'secteur'}) for s,a,b in sector_names])
    if roi:
        sectors=sectors.map(lambda f:f.set('area_m2',f.geometry().area(1))).filter(ee.Filter.gt('area_m2',0))
    def prep(im,older):
        src=['SR_B1','SR_B2','SR_B3','SR_B4','SR_B5','SR_B7'] if older else ['SR_B2','SR_B3','SR_B4','SR_B5','SR_B6','SR_B7']
        mask=im.select('QA_PIXEL').bitwiseAnd(63).eq(0)
        return im.select(src,BANDS[:6]).multiply(.0000275).add(-.2).updateMask(mask).updateMask(im.select('QA_RADSAT').eq(0)).copyProperties(im,['system:time_start'])
    def composite(y):
        older=y<=2010
        if method=='MNDWI':
            # Les réflectances de surface SR classaient la zone marine 2018
            # en terre (SWIR1 > Green). La variante TOA a été testée dans GEE
            # aux quatre dates avec un seul seuil de 0,10.
            col=ee.ImageCollection('LANDSAT/LT05/C02/T1_TOA' if older else 'LANDSAT/LC08/C02/T1_TOA')
            if y==2026:
                col=col.merge(ee.ImageCollection('LANDSAT/LC09/C02/T1_TOA'))
            def prep_toa(i):
                src=['B2','B5'] if older else ['B3','B6']
                return i.select(src,['Green','SWIR1']).updateMask(
                    i.select('QA_PIXEL').bitwiseAnd(63).eq(0)).updateMask(
                    i.select('QA_RADSAT').eq(0))
            col=col.filterBounds(zone).filterDate(f'{y}-06-01',f'{y}-09-01').filter(ee.Filter.lt('CLOUD_COVER',40)).map(prep_toa)
            count=col.size().getInfo()
            if not count: raise RuntimeError(f'Aucune image Landsat TOA {y}.')
            im=col.median().setDefaultProjection(proj).updateMask(col.select('Green').count().setDefaultProjection(proj).gte(1)).clip(zone)
            g,sw=im.select('Green').max(0),im.select('SWIR1').max(0)
            sm=g.add(sw)
            idx=g.subtract(sw).divide(sm.where(sm.lte(.0001),1)).updateMask(sm.gt(.0001)).rename('MNDWI')
            return idx,count
        col=ee.ImageCollection('LANDSAT/LT05/C02/T1_L2' if older else 'LANDSAT/LC08/C02/T1_L2')
        if y==2026: col=col.merge(ee.ImageCollection('LANDSAT/LC09/C02/T1_L2'))
        col=col.filterBounds(zone).filterDate(f'{y}-06-01',f'{y}-09-01').filter(ee.Filter.lt('CLOUD_COVER',40)).map(lambda i:prep(i,older))
        count=col.size().getInfo()
        if not count: raise RuntimeError(f'Aucune image {y}.')
        im=col.median().setDefaultProjection(proj).updateMask(col.select('Green').count().setDefaultProjection(proj).gte(1)).clip(zone)
        def ratio(a,b,name):
            a,b=im.select(a),im.select(b); sm=a.add(b)
            return a.subtract(b).divide(sm.where(sm.abs().lte(.0001),1)).updateMask(sm.abs().gt(.0001)).rename(name)
        return im.addBands([ratio('Green','SWIR1','MNDWI'),ratio('Green','NIR','NDWI'),ratio('NIR','Red','NDVI')]),count
    def classify(y,im):
        if method=='Random Forest':
            train=im.select(BANDS).sampleRegions(collection=get_features(y,'train'),properties=['classe'],scale=30,projection=ee.Projection('EPSG:32630'),geometries=True,tileScale=4)
            model=ee.Classifier.smileRandomForest(numberOfTrees=100,minLeafPopulation=2,bagFraction=.7,seed=42).train(features=train,classProperty='classe',inputProperties=BANDS)
            raw=im.select(BANDS).classify(model).clip(zone)
        else:
            threshold=MNDWI_THRESHOLD if method=='MNDWI' else 0
            raw=im.select(method).lte(threshold).rename('classification').toByte().clip(zone)
        img=raw.rename('classe').toByte().reproject(crs=proj)
        clean=img.where(img.connectedPixelCount(100,True).lt(3),img.focalMode(radius=1,kernelType='square',units='pixels',iterations=1)).updateMask(img.mask()).clip(zone).rename('classe').toByte()
        water=clean.eq(0).selfMask().rename('eau').toByte()
        polygons=water.reduceToVectors(geometry=zone,crs=proj,scale=30,geometryType='polygon',eightConnected=True,labelProperty='classe',reducer=ee.Reducer.countEvery(),maxPixels=1e10,tileScale=4).map(lambda f:f.set('surface_m2',f.geometry().area(1)))
        sea=ee.Feature(polygons.sort('surface_m2',False).first())
        # Un seul pixel peut être masqué ou mal classé. En cas d'échec du
        # point de contrôle, tester la continuité marine dans un disque de 1 km.
        # Ce disque est entièrement en mer sur les quatre cartes RF archivées.
        if method=='MNDWI' or not sea.geometry().contains(geometry,1).getInfo():
            ref_mer=geometry.buffer(1000,1)
            ref_area=ref_mer.area(1)
            candidats=polygons.filterBounds(ref_mer).map(
                lambda f: f.set('ref_mer_pct',
                    f.geometry().intersection(ref_mer,1).area(1)
                    .divide(ref_area).multiply(100)))
            if candidats.size().getInfo()==0:
                raise RuntimeError(f'{method} {y} : aucun polygone eau dans le contrôle marin de 1 km.')
            candidat=ee.Feature(candidats.sort('ref_mer_pct',False).first())
            couverture=float(candidat.get('ref_mer_pct').getInfo())
            print(f'[COAST-IA] {method} {y} : couverture du contrôle marin = {couverture:.1f} %',flush=True)
            # Seuil de contrôle provisoire et explicite : le polygone doit
            # couvrir au moins 80 % de la référence. Ne pas forcer une mer
            # fragmentée ni masquer une classification non fiable.
            if couverture<80:
                raise RuntimeError(f'{method} {y} : contrôle marin insuffisant ({couverture:.1f} %, minimum 80 %). Revoir le seuil et les réflectances.')
            sea=candidat
        mer=water.clip(sea.geometry()).rename('mer').toByte()
        coastal=clean.updateMask(clean.eq(1).Or(clean.eq(0).And(mer.unmask(0,False).eq(1)))).rename('classe')
        mask=mer.unmask(0,False).clip(zone).toByte().reproject(crs=proj)
        edge=mask.subtract(mask.focalMin(radius=1,kernelType='cross',units='pixels',iterations=1))
        near=clean.eq(1).unmask(0).reproject(crs=proj).focalMax(radius=1,kernelType='cross',units='pixels',iterations=1)
        trait=edge.eq(1).And(near).selfMask().clip(corridor.intersection(interior,1)).rename('Trait_cote').toByte()
        return coastal,sea,trait
    if method=='MNDWI':
        print(f'[COAST-IA] MNDWI : réflectances Landsat TOA, seuil commun = {MNDWI_THRESHOLD:.2f}',flush=True)
        report('MNDWI : réflectances Landsat TOA, seuil 0,10.')
    report(f'Composite et classification : {y1}')
    im1,n1=composite(y1); c1,m1,t1=classify(y1,im1)
    report(f'Composite et classification : {y2}')
    im2,n2=composite(y2); c2,m2,t2=classify(y2,im2)
    report('Comparaison des deux dates et calcul des surfaces.')
    c1,c2=c1.reproject(crs=proj),c2.reproject(crs=proj)
    ch=c1.multiply(0).where(c1.eq(1).And(c2.eq(1)),1).where(c1.eq(1).And(c2.eq(0)),2).where(c1.eq(0).And(c2.eq(1)),3).updateMask(c1.mask().And(c2.mask())).rename('Changement').toByte().clip(analysis_region)
    keys=['Eau_inchangee_ha','Terre_inchangee_ha','Erosion_ha','Accretion_ha']
    area=ee.Image.pixelArea().divide(10000)
    surface=ee.Image.cat([area.multiply(ch.eq(i).unmask(0,False)).rename(k) for i,k in enumerate(keys)])
    global_stats=surface.reduceRegion(reducer=ee.Reducer.sum(),geometry=analysis_region,scale=30,crs='EPSG:32630',maxPixels=1e10,tileScale=4).getInfo()
    total_area=analysis_region.area(1).divide(10000).getInfo()
    def add_stats(stats):
        stats={k:float(stats.get(k) or 0) for k in keys}|{k:v for k,v in stats.items() if k not in keys}
        e,a=stats['Erosion_ha'],stats['Accretion_ha'];t=sum(stats[k] for k in keys);d=y2-y1
        return stats|{'Periode':period,'Duree_ans':d,'Resolution_m':30,'Bilan_net_ha':a-e,'Erosion_ha_an':e/d,'Accretion_ha_an':a/d,'Surface_valide_ha':t,'Couverture_pct':100*t/total_area}
    stats=add_stats(global_stats)
    stats['Surface_analyse_ha']=total_area
    if method=='MNDWI':
        stats['Seuil_MNDWI']=MNDWI_THRESHOLD
        stats['Donnees_MNDWI']='Landsat Collection 2 TOA'
    if stats['Surface_valide_ha']<=0: raise RuntimeError('Aucun pixel commun valide.')
    region_rows=surface.reduceRegions(collection=sectors,reducer=ee.Reducer.sum(),crs='EPSG:32630',scale=30,tileScale=4).getInfo()
    rows=[]
    for f in region_rows['features']:
        s=add_stats(f['properties']);s.pop('Couverture_pct',None);rows.append(s)
    report('Vectorisation des transitions et des traits de côte.')
    def vector(im,typ,year,per):
        return im.toInt16().reduceToVectors(geometry=analysis_region if typ=='changement' else corridor,crs=proj,scale=30,geometryType='polygon',eightConnected=True,labelProperty='classe',reducer=ee.Reducer.countEvery(),maxPixels=1e9,tileScale=4).map(lambda f:ee.Feature(f.geometry(),{'type':typ,'annee':year,'periode':per,'classe':f.get('classe')}))
    base=ee.FeatureCollection([ee.Feature(zone,{'type':'zone'}),ee.Feature(corridor,{'type':'corridor'}),ee.Feature(m1.geometry(),{'type':'mer','annee':y1}),ee.Feature(m2.geometry(),{'type':'mer','annee':y2})])
    if roi:base=base.merge(ee.FeatureCollection([ee.Feature(analysis_region,{'type':'roi'})]))
    fc=ee.FeatureCollection([base,sectors,vector(t1,'trait',y1,''),vector(t2,'trait',y2,''),vector(ch.updateMask(ch.gte(2)),'changement',0,period)]).flatten().getInfo()
    report('Mesure des déplacements par transects.')
    transects=compute_transects(fc,period) if not roi else None
    report('Calcul terminé.')
    result={'period':period,'method':method,'stats':stats,'sectors':rows,'geojson':fc,'images':{str(y1):n1,str(y2):n2}}
    result['transects']=transects
    result['roi']=roi
    result['scope']='polygone' if roi else 'corridor'
    if method=='MNDWI':
        result['method_details']={'reflectance':'TOA','threshold':MNDWI_THRESHOLD,'marine_control_min_pct':80}
    return result
