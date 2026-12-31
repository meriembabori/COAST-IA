"""Résultats réels de l'archive V3 ou d'un calcul du serveur."""
import json
from pathlib import Path
from functools import lru_cache
from .engine import PERIODS
ROOT=Path(__file__).resolve().parents[1]/'dist'/'data'
@lru_cache(maxsize=1)
def archives():
    return tuple(json.loads((ROOT/f).read_text(encoding='utf8')) for f in ('resultats.json','cartes.geojson','transects.json'))

def dataset(period,live=None):
    if period not in PERIODS:raise ValueError('Période invalide.')
    data,geo,transects=archives()
    if live:
        if live['period']!=period:raise ValueError('Calcul et période incompatibles.')
        return {'period':period,'method':live['method'],'source':'Calcul GEE + Python','scope':live.get('scope','corridor'),'stats':live['stats'],'sectors':live['sectors'],'features':live['geojson']['features'],'transects':live.get('transects'),'bounds':data['bounds'],'images':live.get('images',{}),'method_details':live.get('method_details')}
    years={int(y) for y in period.split('-')}
    features=[f for f in geo['features'] if f['properties'].get('type') in ('zone','corridor','secteur') or (f['properties'].get('type') in ('mer','trait') and f['properties'].get('annee') in years) or (f['properties'].get('type')=='changement' and f['properties'].get('periode')==period)]
    return {'period':period,'method':'Random Forest','source':'Archive V3 du 22/12/2026','scope':'corridor','stats':next(p for p in data['periods'] if p['Periode']==period),'sectors':[s for s in data['sectors'] if s['Periode']==period],'features':features,'transects':transects[period],'bounds':data['bounds'],'images':data['images'],'method_details':None}
def hotspots(rows):
    out=[]
    for s in rows:
        e,a=float(s.get('Erosion_ha') or 0),float(s.get('Accretion_ha') or 0)
        v=float(s.get('Surface_valide_ha') or 0)
        out.append({'secteur':s.get('Secteur','?'),'erosion_ha':e,'accretion_ha':a,'gross_ha':e+a,'net_ha':a-e,'valid_ha':v,'share_pct':100*(e+a)/v if v>0 else None})
    return sorted(out,key=lambda s:s['gross_ha'],reverse=True)
