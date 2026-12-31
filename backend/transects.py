"""Transects exploratoires sur la limite marine vectorisée GEE.
Sans dépendance supplémentaire: projection métrique locale WGS84 centrée
sur la zone. Aucune précision subpixel ou correction de marée revendiquée.
"""
from math import cos, sin, sqrt, hypot, pi
from statistics import median, mean

BASELINE=[[-2.435,35.143],[-2.347,35.124],[-2.292,35.109],[-2.218,35.081]]
LON0,LAT0=-2.3275,35.115
A,E2=6378137.0,0.00669437999014
phi=LAT0*pi/180
N=A/sqrt(1-E2*sin(phi)**2)
M=A*(1-E2)/(1-E2*sin(phi)**2)**1.5
SX,SY=N*cos(phi)*pi/180,M*pi/180
STEP=250
HALF=1000
SUPPORT=60
SECTORS=[('Ras El Ma',-2.450,-2.385),('Moulouya',-2.385,-2.325),('Marina Saidia',-2.325,-2.270),('Plage Saidia',-2.270,-2.205)]

def xy(p):return ((p[0]-LON0)*SX,(p[1]-LAT0)*SY)
def ll(p):return [round(LON0+p[0]/SX,8),round(LAT0+p[1]/SY,8)]
def add(p,u,t):return (p[0]+u[0]*t,p[1]+u[1]*t)
def delta(a,b):return (a[0]-b[0],a[1]-b[1])
def cross(a,b):return a[0]*b[1]-a[1]*b[0]
def dot(a,b):return a[0]*b[0]+a[1]*b[1]

def polygons(g):
    ps=[g['coordinates']] if g['type']=='Polygon' else g['coordinates'] if g['type']=='MultiPolygon' else []
    return [[list(map(xy,r)) for r in p if len(r)>=4] for p in ps if p]

def bbox(r):
    xs,ys=zip(*r)
    return min(xs),min(ys),max(xs),max(ys)

def contains_ring(r,p):
    x,y=p;inside=False
    for a,b in zip(r,r[1:]):
        if (a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:inside=not inside
    return inside

def prep(features):
    ps=[p for f in features for p in polygons(f['geometry']) if p]
    return [(p,bbox(p[0])) for p in ps]

def contains(ps,p):
    for rings,(x0,y0,x1,y1) in ps:
        if x0<=p[0]<=x1 and y0<=p[1]<=y1 and contains_ring(rings[0],p) and not any(contains_ring(r,p) for r in rings[1:]):return True
    return False

def nearest_segment(p,a,b):
    v=delta(b,a);den=dot(v,v)
    t=max(0,min(1,dot(delta(p,a),v)/den)) if den else 0
    d=delta(p,add(a,v,t));return dot(d,d)

def support_at(ps,p):
    for rs,(x0,y0,x1,y1) in ps:
        if x0-SUPPORT<=p[0]<=x1+SUPPORT and y0-SUPPORT<=p[1]<=y1+SUPPORT:
            if contains([(rs,(x0,y0,x1,y1))],p):return True
            if any(nearest_segment(p,a,b)<=SUPPORT**2 for r in rs for a,b in zip(r,r[1:])):return True
    return False

def crossing(ps,traits,p,u):
    land,sea=add(p,u,-HALF),add(p,u,HALF)
    if contains(ps,land) or not contains(ps,sea):return None,'Extremites non conformes'
    xs,ys=zip(land,sea);xmin,xmax=min(xs),max(xs);ymin,ymax=min(ys),max(ys)
    hits=[]
    for rs,(x0,y0,x1,y1) in ps:
        if x1<xmin or x0>xmax or y1<ymin or y0>ymax:continue
        for ring in rs:
            for a,b in zip(ring,ring[1:]):
                v=delta(b,a);w=delta(a,p);den=cross(u,v)
                if abs(den)<1e-9:continue
                t=cross(w,v)/den;s=cross(w,u)/den
                if -HALF<t<HALF and -1e-9<=s<=1+1e-9:hits.append(t)
    unique=[]
    for t in sorted(hits):
        if not unique or abs(t-unique[-1])>0.01:unique.append(t)
    # Ignorer les contacts tangents; garder les véritables changements d'état.
    switches=[]
    for i,t in enumerate(unique):
        before=(unique[i-1]+t)/2 if i else (-HALF+t)/2
        after=(unique[i+1]+t)/2 if i+1<len(unique) else (HALF+t)/2
        if contains(ps,add(p,u,before))!=contains(ps,add(p,u,after)):switches.append(t)
    if len(switches)!=1:return None,'Intersections multiples' if switches else 'Pas d intersection'
    t=switches[0]
    if not support_at(traits,add(p,u,t)):return None,'Trait GEE non confirme'
    return t,'OK'

def compute_transects(fc,period):
    y1,y2=map(int,period.split('-'));features=fc['features']
    seas={y:prep([f for f in features if f['properties'].get('type')=='mer' and f['properties'].get('annee')==y]) for y in [y1,y2]}
    traits={y:prep([f for f in features if f['properties'].get('type')=='trait' and f['properties'].get('annee')==y]) for y in [y1,y2]}
    pts=list(map(xy,BASELINE));segments=[];total=0
    for p,q in zip(pts,pts[1:]):
        v=delta(q,p);l=hypot(*v);segments.append((total,total+l,p,(v[0]/l,v[1]/l)));total+=l
    rows=[]
    for chain in range(STEP,int(total)-STEP+1,STEP):
        start,end,p,v=next(s for s in segments if s[0]<=chain<=s[1]);center=add(p,v,chain-start)
        u=(-v[1],v[0]) # normale gauche : orientée vers la mer
        t1,s1=crossing(seas[y1],traits[y1],center,u);t2,s2=crossing(seas[y2],traits[y2],center,u)
        status='OK' if s1==s2=='OK' else '; '.join(str(y)+': '+s for y,s in [(y1,s1),(y2,s2)] if s!='OK')
        net=t2-t1 if t1 is not None and t2 is not None else None
        lon=ll(center)[0];sector=next((s for s,a,b in SECTORS if a<=lon<b),'Hors secteur')
        rows.append({'id':f'T{len(rows)+1:03d}','chainage_m':chain,'secteur':sector,'line':[ll(add(center,u,-HALF)),ll(add(center,u,HALF))],'initial':ll(add(center,u,t1)) if t1 is not None else None,'final':ll(add(center,u,t2)) if t2 is not None else None,'nsm_m':round(net,2) if net is not None else None,'epr_m_an':round(net/(y2-y1),3) if net is not None else None,'statut':status})
    ok=[r['nsm_m'] for r in rows if r['nsm_m'] is not None]
    return {'period':period,'spacing_m':STEP,'length_m':2*HALF,'projection':'Repere metrique local WGS84 (approximation tangente)','resolution_m':30,'rows':rows,'summary':{'total':len(rows),'valid':len(ok),'excluded':len(rows)-len(ok),'mean_m':round(mean(ok),2) if ok else None,'median_m':round(median(ok),2) if ok else None,'retreat':sum(x<=-30 for x in ok),'advance':sum(x>=30 for x in ok),'below_resolution':sum(-30<x<30 for x in ok)}}
