"""Planche cartographique A4 paysage, indépendante du zoom du navigateur."""
from io import BytesIO
from threading import Lock
import math
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.path import Path
from matplotlib.patches import PathPatch, Rectangle
from matplotlib.ticker import FuncFormatter
from PIL import Image
from .results import dataset

INK='#123c42'; TEAL='#006d68'; MUTED='#527178'; PAPER='#f3f8f7'
BLUE='#9fc8d9'; LAND='#e9e5d3'; ORANGE='#d76535'; GREEN='#008b72'; OLD='#8050b6'; NEW='#e4ac22'
PLOT_LOCK=Lock()
LABELS=[('Ras El Ma',-2.428,35.118),('Moulouya',-2.348,35.099),('Marina Saïdia',-2.286,35.088),('Saïdia',-2.243,35.063)]
def fr(n,dec=2):
    return f'{float(n):,.{dec}f}'.replace(',',' ').replace('.',',')
def polygon(ax,g,fill='none',stroke='none',lw=.6,ls='solid',z=2):
    polys=[g['coordinates']] if g['type']=='Polygon' else g['coordinates'] if g['type']=='MultiPolygon' else []
    for poly in polys:
        # Preserve polygon holes (GeoJSON exterior/interior orientations).
        verts=[];codes=[]
        for ring in poly:
            if len(ring)<4:continue
            verts+=ring;codes+=[Path.MOVETO]+[Path.LINETO]*(len(ring)-2)+[Path.CLOSEPOLY]
        if verts:ax.add_patch(PathPatch(Path(verts,codes),facecolor=fill,edgecolor=stroke,linewidth=lw,linestyle=ls,zorder=z))
def layout(period,sensor,method,scale,source,scope,bounds,stats,legend,notes,features=None,raster=None,fmt='png'):
    if fmt not in ('png','pdf'):raise ValueError('Format invalide.')
    with PLOT_LOCK:
        fig=plt.figure(figsize=(11.69,8.27),facecolor=PAPER)
        try:
            fig.add_artist(Rectangle((0,.86),1,.14,transform=fig.transFigure,facecolor=INK,edgecolor='none'))
            fig.add_artist(Rectangle((0,.853),1,.007,transform=fig.transFigure,facecolor='#40b9ae',edgecolor='none'))
            fig.text(.045,.962,'COAST-IA  /  OBSERVATOIRE DU LITTORAL',color='#bde9e4',size=10,weight='bold')
            fig.text(.045,.908,'Dynamique littorale : transitions eau–terre',color='white',size=22,weight='bold')
            fig.text(.955,.961,period.replace('-',' – '),color='white',size=14,weight='bold',ha='right')
            fig.text(.045,.816,'Saïdia – Moulouya – Ras El Ma  |  Maroc',color=INK,size=13,weight='bold')
            fig.text(.045,.787,f'{sensor}  ·  {method}  ·  {scale} m  ·  {scope}',color=MUTED,size=9.5)
            ax=fig.add_axes([.071,.285,.65,.467],facecolor=LAND if raster is None else '#dde6e5')
            x0,y0,x1,y1=bounds
            ax.set_xlim(x0,x1);ax.set_ylim(y0,y1);ax.set_aspect(1/math.cos(math.radians((y0+y1)/2)))
            if raster is not None:
                im=Image.open(BytesIO(raster)).convert('RGBA')
                ax.imshow(im,extent=(x0,x1,y0,y1),origin='upper',interpolation='nearest',zorder=1)
            else:
                y1a,y2a=map(int,period.split('-'))
                for f in features or []:
                    p=f['properties'];typ=p.get('type')
                    if typ=='mer' and p.get('annee')==y2a:polygon(ax,f['geometry'],BLUE,'#739fac',.5,z=1)
                    if typ in ('corridor','secteur','roi'):polygon(ax,f['geometry'],'none',{'corridor':'#16988b','secteur':'#918f80','roi':'#b88d19'}[typ],.9,'dashed',3)
                    if typ=='trait' and p.get('annee') in (y1a,y2a):
                        c=OLD if p['annee']==y1a else NEW;polygon(ax,f['geometry'],c,c,.25,z=4)
                    if typ=='changement' and p.get('periode')==period:
                        c=ORANGE if p.get('classe')==2 else GREEN;polygon(ax,f['geometry'],c,c,.18,z=5)
            ax.grid(color='white',alpha=.65,linewidth=.55,zorder=0)
            for name,x,y in LABELS:ax.text(x,y,name,fontsize=7.8,ha='center',color=INK,weight='bold',bbox=dict(facecolor='white',edgecolor='none',alpha=.8,pad=1.5),zorder=10)
            ax.annotate('N',xy=(.95,.95),xytext=(.95,.81),xycoords='axes fraction',textcoords='axes fraction',ha='center',fontsize=10,weight='bold',color=INK,arrowprops=dict(arrowstyle='-|>',color=INK,lw=1.5),zorder=11)
            kmdeg=2/(111.32*math.cos(math.radians((y0+y1)/2)));xx=x0+.011;yy=y0+.008
            ax.plot([xx,xx+kmdeg],[yy,yy],color=INK,lw=2.5,zorder=11);ax.plot([xx,xx],[yy-.001,yy+.001],color=INK,lw=1.3,zorder=11);ax.plot([xx+kmdeg,xx+kmdeg],[yy-.001,yy+.001],color=INK,lw=1.3,zorder=11)
            ax.text(xx+kmdeg/2,yy+.002,'2 km (approx.)',ha='center',fontsize=7.1,color=INK,bbox=dict(facecolor='white',edgecolor='none',alpha=.85,pad=1))
            ax.tick_params(labelsize=8,color=MUTED,labelcolor=MUTED);ax.xaxis.set_major_formatter(FuncFormatter(lambda v,p:f'{abs(v):.2f}° O'));ax.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f'{v:.2f}° N'))
            for sp in ax.spines.values():sp.set_color('#a4bdbc');sp.set_linewidth(.7)
            # sidebar metric hierarchy
            sx=.755; sw=.20
            for i,(label,value,color) in enumerate(stats):
                top=.742-i*.112
                fig.add_artist(Rectangle((sx,top-.09),sw,.098,transform=fig.transFigure,facecolor='white',edgecolor='#d6e5e3',lw=.7))
                fig.add_artist(Rectangle((sx,top-.09),.005,.098,transform=fig.transFigure,facecolor=color,edgecolor='none'))
                fig.text(sx+.016,top-.019,label,fontsize=8.5,color=MUTED,weight='bold')
                fig.text(sx+.016,top-.058,value,fontsize=17,color=color,weight='bold')
            fig.text(.755,.282,'Grille de calcul : UTM 30N',fontsize=8,color=MUTED)
            fig.text(.755,.263,'EPSG:32630  |  Carte : WGS84',fontsize=7.5,color=MUTED)
            fig.text(.045,.223,'LÉGENDE',fontsize=9.5,color=TEAL,weight='bold')
            for i,(label,color) in enumerate(legend):
                x=.045+(i%4)*.23;y=.187-(i//4)*.033
                if label.startswith('Corridor'):
                    fig.add_artist(Rectangle((x,y-.004),.014,.014,transform=fig.transFigure,facecolor='none',edgecolor=color,linewidth=1,linestyle='--'))
                else:fig.add_artist(Rectangle((x,y-.004),.014,.014,transform=fig.transFigure,facecolor=color,edgecolor='none'))
                fig.text(x+.019,y,label,fontsize=8.6,color=INK,va='center')
            fig.add_artist(Rectangle((.045,.065),.91,.063,transform=fig.transFigure,facecolor='#e4efed',edgecolor='none'))
            fig.text(.056,.105,source,color=INK,fontsize=8.5,weight='bold')
            fig.text(.056,.081,notes,color=MUTED,fontsize=7.7)
            fig.text(.045,.032,'Université Hassan II de Casablanca  |  FSBM  |  Master Géomatique Appliquée aux Géosciences et à l’Environnement',fontsize=7.5,color=MUTED)
            fig.text(.955,.032,'COAST-IA',fontsize=8,color=TEAL,weight='bold',ha='right')
            out=BytesIO();fig.savefig(out,format=fmt,dpi=300,facecolor=PAPER);return out.getvalue()
        finally:plt.close(fig)
def landsat_map(period,live=None,fmt='png'):
    ctx=dataset(period,live);s=ctx['stats'];a,b=period.split('-')
    stats=[('Terre → eau',fr(s['Erosion_ha'])+' ha',ORANGE),('Eau → terre',fr(s['Accretion_ha'])+' ha',GREEN),('Bilan net apparent',('+' if s['Bilan_net_ha']>0 else '')+fr(s['Bilan_net_ha'])+' ha',TEAL),('Couverture valide',fr(s['Couverture_pct'])+' %',INK)]
    legend=[('Terre → eau',ORANGE),('Eau → terre',GREEN),(f'Trait {a}',OLD),(f'Trait {b}',NEW),(f'Mer {b}',BLUE),('Terre / fond analytique',LAND),('Corridor / secteurs (limites)',TEAL)]
    src='USGS Landsat Collection 2 '+('TOA' if ctx['method']=='MNDWI' else 'Level 2')+'  |  Google Earth Engine  |  '+ctx['source']
    return layout(period,'Landsat',ctx['method'],30,src,'Polygone intersecté' if ctx['scope']=='polygone' else 'Corridor côtier',ctx['bounds'],stats,legend,'Transitions apparentes ; marées et houle non corrigées. Aucun fond satellite tiers dans cette planche.',features=ctx['features'],fmt=fmt)
def sentinel_map(result,period,raster,fmt='png'):
    s=next((r for r in result['comparisons'] if r['period']==period),None)
    if not s:raise ValueError('Période inconnue.')
    stats=[('Terre → eau',fr(s['land_to_water_ha'])+' ha',ORANGE),('Eau → terre',fr(s['water_to_land_ha'])+' ha',GREEN),('Bilan net apparent',('+' if s['net_ha']>0 else '')+fr(s['net_ha'])+' ha',TEAL),('Couverture commune',fr(result['coverage_pct'])+' %',INK)]
    legend=[('Eau stable','#8abbd2'),('Terre stable',LAND),('Terre → eau',ORANGE),('Eau → terre',GREEN),('Hors masque commun','#dde6e5')]
    return layout(period,'Sentinel-2 L2A',result['method']+' > 0 (eau)',result['resolution_m'],'Copernicus Sentinel-2 SR harmonisé  |  Google Earth Engine  |  Juin–août','Corridor · masque commun 2022–2026',result['bounds'],stats,legend,'Transitions eau–terre, incluant les eaux intérieures ; seuil exploratoire, pas de validation terrain.',raster=raster,fmt=fmt)
