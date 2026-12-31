"""PDF scientifique généré à la demande à partir des résultats du serveur."""
from io import BytesIO
from math import cos,pi
from html import escape
from .results import dataset,hotspots
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor,white
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
W,H=A4
TEAL='#10685f';INK='#153841';MUTED='#567179';RED='#da6b28';GREEN='#008c79';BLUE='#78b8d2';PALE='#edf5f5';LINE='#d8e5e6'
def col(s):return HexColor(s)
def fmt(n,d=2):
    if n is None:return 'n.d.'
    return f'{float(n):,.{d}f}'.replace(',',' ').replace('.',',')
def text(c,x,y,s,size=10,color=INK,bold=False):
    c.setFont('Helvetica-Bold' if bold else 'Helvetica',size);c.setFillColor(col(color));c.drawString(x,y,str(s))
def rect(c,x,y,w,h,fill,stroke=None,r=0):
    c.setFillColor(col(fill));c.setStrokeColor(col(stroke or fill))
    if r:c.roundRect(x,y,w,h,r,fill=1,stroke=bool(stroke))
    else:c.rect(x,y,w,h,fill=1,stroke=bool(stroke))
def para(c,txt,x,y,w=505,size=10.5,color=INK):
    p=Paragraph(escape(str(txt)).replace('\n','<br/>'),ParagraphStyle('t',fontName='Helvetica',fontSize=size,leading=size*1.45,textColor=col(color)))
    _,h=p.wrap(w,1000);p.drawOn(c,x,y-h);return y-h
def header(c,context,page,title,sub):
    rect(c,0,H-82,W,82,TEAL)
    text(c,34,H-33,'COAST-IA  |  OBSERVATOIRE DU LITTORAL',13,'#e5f5f1',True)
    text(c,34,H-61,title,20,'#ffffff',True)
    text(c,34,H-101,sub,10,MUTED)
    c.setStrokeColor(col(LINE));c.line(34,40,W-34,40)
    text(c,34,25,'Maquette scientifique locale  |  FSBM - Université Hassan II de Casablanca',8,MUTED)
    c.setFont('Helvetica',8);c.setFillColor(col(MUTED));c.drawRightString(W-34,25,f'{page}/3')
def map_draw(c,ctx,x,y,w,h):
    b=ctx['bounds'];lat=(b[1]+b[3])/2;cs=cos(lat*pi/180);s=min((w-18)/((b[2]-b[0])*cs),(h-18)/(b[3]-b[1]));cx=(b[0]+b[2])/2;cy=(b[1]+b[3])/2
    def project(p):return (x+w/2+(p[0]-cx)*cs*s,y+h/2+(p[1]-cy)*s)
    def polygon(g,fill,stroke=None):
        p=c.beginPath();ps=[g['coordinates']] if g['type']=='Polygon' else g['coordinates'] if g['type']=='MultiPolygon' else []
        for poly in ps:
            for ring in poly:
                if not ring:continue
                p.moveTo(*project(ring[0]))
                for q in ring[1:]:p.lineTo(*project(q))
                p.close()
        if fill:c.setFillColor(col(fill))
        if stroke:c.setStrokeColor(col(stroke))
        c.setLineWidth(.7);c.drawPath(p,fill=bool(fill),stroke=bool(stroke),fillMode=0)
    rect(c,x,y,w,h,'#e8e9dd',LINE,7)
    y1,y2=map(int,ctx['period'].split('-'));features=ctx['features']
    for f in features:
        p=f['properties']
        if p.get('type')=='mer' and p.get('annee')==y2:polygon(f['geometry'],BLUE)
    for f in features:
        p=f['properties'];typ=p.get('type')
        if typ in ('corridor','secteur','roi'):polygon(f['geometry'],None,{'corridor':'#438f80','secteur':'#a19d87','roi':'#c69522'}[typ])
        elif typ=='trait' and p.get('annee') in (y1,y2):polygon(f['geometry'],'#8050b6' if p['annee']==y1 else '#e4ac22')
        elif typ=='changement':polygon(f['geometry'],RED if p.get('classe')==2 else GREEN)
    for name,lon,lat in [('Ras El Ma',-2.417,35.115),('Moulouya',-2.347,35.102),('Marina Saïdia',-2.291,35.087),('Saïdia',-2.24,35.07)]:
        px,py=project([lon,lat]);c.setFont('Helvetica-Bold',8);c.setFillColor(col(INK));c.drawCentredString(px,py,name)
    text(c,x+w-22,y+h-17,'N',9,INK,True);c.setStrokeColor(col(INK));c.line(x+w-18,y+h-40,x+w-18,y+h-22);c.line(x+w-18,y+h-22,x+w-22,y+h-27);c.line(x+w-18,y+h-22,x+w-14,y+h-27)
    px=2/111.32*s; c.setStrokeColor(col(INK));c.setLineWidth(2);c.line(x+15,y+15,x+15+px,y+15);text(c,x+15,y+20,'2 km (approx.)',7)
def kpi(c,x,y,w,title,v,color=INK):
    rect(c,x,y,w,67,PALE,LINE,7);text(c,x+11,y+46,title,9,MUTED,True);text(c,x+11,y+19,v,19,color,True)
def produce_report(period,live=None):
    ctx=dataset(period,live);s=ctx['stats'];rank=hotspots(ctx['sectors']);p=BytesIO();c=canvas.Canvas(p,pagesize=A4);c.setTitle('COAST-IA - Rapport scientifique '+period)
    scope='Polygone intersecté avec le corridor' if ctx['scope']=='polygone' else 'Corridor côtier complet'
    sub=f"{period}  |  {ctx['method']}  |  {ctx['source']}"
    header(c,ctx,1,'Bilan de l’évolution du littoral',sub)
    text(c,34,H-128,'Saïdia - Moulouya - Ras El Ma, Maroc',12,INK,True)
    text(c,34,H-145,scope+'  |  Landsat 30 m  |  EPSG:32630',10,MUTED)
    widths=(W-68-12)/2
    kpi(c,34,H-225,widths,'Érosion apparente',fmt(s['Erosion_ha'])+' ha',RED)
    kpi(c,46+widths,H-225,widths,'Accrétion apparente',fmt(s['Accretion_ha'])+' ha',GREEN)
    kpi(c,34,H-303,widths,'Bilan net',fmt(s['Bilan_net_ha'])+' ha',RED if s['Bilan_net_ha']<0 else GREEN)
    kpi(c,46+widths,H-303,widths,'Couverture valide commune',fmt(s['Couverture_pct'])+' %',TEAL)
    text(c,34,H-328,'Carte des transitions eau-terre',13,INK,True)
    map_draw(c,ctx,34,H-566,W-68,223)
    xx=34
    for label,color in [('Terre vers eau',RED),('Eau vers terre',GREEN),('Trait initial','#8050b6'),('Trait final','#e4ac22')]:
        rect(c,xx,H-586,9,9,color);text(c,xx+13,H-585,label,8);xx+=125
    text(c,34,H-605,'Source : géométries exportées de Google Earth Engine  |  fond vectoriel analytique',8,MUTED)
    text(c,34,H-635,'Interprétation',13,INK,True)
    direction='une perte nette apparente de surface terrestre' if s['Bilan_net_ha']<0 else 'un gain net apparent de surface terrestre' if s['Bilan_net_ha']>0 else 'un bilan net nul'
    q=f"Le bilan indique {direction} sur la période {period}. Le taux d’érosion apparent est {fmt(s.get('Erosion_ha_an'))} ha/an et celui d’accrétion {fmt(s.get('Accretion_ha_an'))} ha/an. Les valeurs correspondent à des transitions détectées aux pixels valides communs, pas à une preuve d’érosion naturelle."
    para(c,q,34,H-650,W-68,10.5)
    c.showPage()
    header(c,ctx,2,'Analyse sectorielle',sub)
    text(c,34,H-128,'Transitions brutes par secteur (ha)',13,INK,True)
    maxv=max([r['gross_ha'] for r in rank]+[1]); y=H-153
    for r in rank:
        text(c,34,y,r['secteur'],10,INK,True)
        c.setFillColor(col(RED));c.rect(158,y-3,310*r['erosion_ha']/maxv,12,fill=1,stroke=0)
        c.setFillColor(col(GREEN));c.rect(158+310*r['erosion_ha']/maxv,y-3,310*r['accretion_ha']/maxv,12,fill=1,stroke=0)
        text(c,478,y,fmt(r['gross_ha']),9)
        y-=29
    rect(c,34,y-2,9,9,RED);text(c,48,y,'Érosion apparente',9);rect(c,181,y-2,9,9,GREEN);text(c,195,y,'Accrétion apparente',9)
    y-=33;text(c,34,y,'Tableau détaillé',13,INK,True);y-=22
    columns=[(34,'Secteur'),(177,'Érosion'),(241,'Accrétion'),(314,'Bilan'),(382,'Brut'),(448,'% valide')]
    rect(c,34,y-4,W-68,19,PALE)
    for x,label in columns:text(c,x+4,y,label,9,INK,True)
    y-=20
    for r in rank:
        for (x,_),v in zip(columns,[r['secteur'],fmt(r['erosion_ha']),fmt(r['accretion_ha']),fmt(r['net_ha']),fmt(r['gross_ha']),fmt(r['share_pct'])]):text(c,x+4,y,v,9)
        c.setStrokeColor(col(LINE));c.line(34,y-5,W-34,y-5);y-=23
    y-=18;text(c,34,y,'Secteur à examiner en priorité',13,INK,True);y-=12
    if rank:
        r=rank[0];y=para(c,f"{r['secteur']} présente le volume de transitions brutes le plus élevé parmi les secteurs calculés : {fmt(r['gross_ha'])} ha. Le ratio rapporté à la surface valide de ce secteur est {fmt(r['share_pct'])} %. Ce classement descriptif ne constitue pas une carte de danger.",34,y)
    else:y=para(c,'Aucun secteur valide dans le périmètre.',34,y)
    y-=23;text(c,34,y,'Déplacements par transects',13,INK,True);y-=12
    if ctx['transects']:
        t=ctx['transects']['summary'];para(c,f"{t['valid']} profils exploitables sur {t['total']}, {t['excluded']} exclus. Recul d'au moins 30 m : {t['retreat']}; avancée d'au moins 30 m : {t['advance']}; déplacement médian {fmt(t['median_m'])} m. Analyse en repère métrique local; pas de correction des marées.",34,y)
    else:para(c,'Les transects ne sont pas recalculés pour les polygones personnalisés. Ils sont disponibles sur le corridor complet.',34,y)
    c.showPage()
    header(c,ctx,3,'Méthodologie et limites',sub)
    y=H-130
    steps=[
      ('Acquisition et préparation','Landsat 5/8/9, Collection 2. Juin-août, scènes nuageuses à moins de 40 %, QA_PIXEL et QA_RADSAT, médiane saisonnière. Grille 30 m, surfaces UTM 30N.'),
      ('Classification des surfaces','Random Forest : 100 arbres, six bandes SR + NDVI, NDWI et MNDWI SR. NDWI : SR, seuil 0. MNDWI autonome : TOA, seuil 0,10 commun. NDVI décrit la végétation et ne constitue pas une classe littorale.'),
      ('Extraction et calcul','Nettoyage local, composante marine connectée, interface eau-terre et corridor de 1,5 km autour de la ligne de référence. Comparaison post-classification et agrégation de pixelArea. Dans une sous-zone, intersection du polygone avec le corridor.'),
      ('Validation et restitution','Contrôle spatial sur références satellitaires réservées JRC / Dynamic World + Sentinel-2 SCL. Matrices de confusion et Kappa dans la maquette. Python FastAPI transmet les résultats, les géométries et les transects à l’interface.'),
      ('Précautions d’interprétation','Marées, houle, turbidité, embouchures, infrastructures et résolution peuvent affecter le trait apparent. Aucune validation terrain indépendante ni incertitude positionnelle mesurée. Le seuil MNDWI a été choisi après examen de références. Les variations sous 30 m ne sont pas interprétées comme fiables.')]
    for title,body in steps:
        text(c,34,y,title,13,TEAL,True);y=para(c,body,34,y-9,W-68,10.5)-25
    text(c,34,y,'Traçabilité du document',13,TEAL,True);y=para(c,f"Périmètre : {scope}. Méthode : {ctx['method']}. Source : {ctx['source']}. Les chiffres sont extraits directement des résultats servis par COAST-IA; aucun résultat n’est inventé par l’assistant.",34,y-9,W-68,10.5)
    c.save();return p.getvalue()
