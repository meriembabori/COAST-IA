"""Validation défensive du polygone utilisateur (longitude, latitude)."""
from math import isfinite
def validate_roi(points):
    if points is None:return None
    if not isinstance(points,list) or not 3<=len(points)<=100:raise ValueError("Dessiner de 3 à 100 sommets.")
    ring=[]
    for p in points:
        if not isinstance(p,(list,tuple)) or len(p)!=2:raise ValueError("Coordonnées invalides.")
        x,y=map(float,p)
        if not all(map(isfinite,(x,y))) or not (-2.46<=x<=-2.195 and 35.04<=y<=35.19):
            raise ValueError("Le polygone doit rester dans la zone d'étude.")
        if ring and (x,y)==ring[-1]:raise ValueError("Sommets consécutifs identiques.")
        ring.append((x,y))
    if ring[0]==ring[-1]:ring.pop()
    if len(set(ring))!=len(ring) or len(ring)<3:raise ValueError("Polygone invalide.")
    def orient(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def on(a,b,c):return min(a[0],b[0])-1e-12<=c[0]<=max(a[0],b[0])+1e-12 and min(a[1],b[1])-1e-12<=c[1]<=max(a[1],b[1])+1e-12
    def intersects(a,b,c,d):
        o1,o2,o3,o4=orient(a,b,c),orient(a,b,d),orient(c,d,a),orient(c,d,b)
        return (o1*o2<0 and o3*o4<0) or any(abs(x)<1e-12 and on(q,r,p) for x,q,r,p in [(o1,a,b,c),(o2,a,b,d),(o3,c,d,a),(o4,c,d,b)])
    n=len(ring)
    for i in range(n):
        for j in range(i+1,n):
            if j==i+1 or (i==0 and j==n-1):continue
            if intersects(ring[i],ring[(i+1)%n],ring[j],ring[(j+1)%n]):raise ValueError("Le polygone se croise : redessinez-le.")
    x0,y0=ring[0]
    area=abs(sum((a[0]-x0)*(b[1]-y0)-(b[0]-x0)*(a[1]-y0) for a,b in zip(ring,ring[1:]+ring[:1])))/2
    if area<1e-7:raise ValueError("Polygone trop petit pour Landsat à 30 m.")
    return [list(p) for p in ring]+[list(ring[0])]
