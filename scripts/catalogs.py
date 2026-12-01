"""Discover public investment catalog links. No claims of funding or execution."""
import json, pathlib, urllib.request, urllib.parse, datetime, re
from html.parser import HTMLParser
now=datetime.datetime.now(datetime.timezone.utc).isoformat()
P=pathlib.Path('data/catalogs.json')
old=json.loads(P.read_text()) if P.exists() else {}
sources=[
 ('Concesiones - cartera','https://concesiones.mop.gob.cl/project_category/cartera-2026-2030/'),
 ('Concesiones - licitación','https://concesiones.mop.gob.cl/concesiones/proyectos-en-licitacion/'),
 ('MINVU','https://www.minvu.gob.cl/'),
 ('DIPRES','https://www.dipres.gob.cl/'),
 ('SNI','https://sni.gob.cl/'),
 ('ChileCompra - datos abiertos','https://datos-abiertos.chilecompra.cl/descargas'),
 ('ChileCompra - OCDS','https://datos-abiertos.chilecompra.cl/descargas/procesos-ocds')]
class Links(HTMLParser):
    def __init__(self,url): super().__init__();self.url=url;self.a=None;self.results=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a': self.a=[urllib.parse.urljoin(self.url,dict(attrs).get('href','')),'']
    def handle_data(self,data):
        if self.a: self.a[1]+=data
    def handle_endtag(self,tag):
        if tag=='a' and self.a:
            self.results.append(self.a);self.a=None
def fetch(url):
    req=urllib.request.Request(url,headers={'User-Agent':'SIMIP public catalog monitor'})
    with urllib.request.urlopen(req,timeout=25) as r:
        parser=Links(url);parser.feed(r.read(4000000).decode('utf8','replace'));return parser.results
previous={s['url']:s for s in old.get('sources',[])}
result=[]
for name,url in sources:
    prior=previous.get(url,{})
    item={'name':name,'url':url,'checkedAt':now,'lastSuccess':prior.get('lastSuccess'),'status':'Error','links':prior.get('links',[])}
    try:
        links=fetch(url)
        if name.startswith('Concesiones'):
            for n in range(2,8):
                page=url.rstrip('/')+'/page/'+str(n)+'/'
                if not any('/page/'+str(n)+'/' in x[0] for x in links): break
                try: links+=fetch(page)
                except Exception: break
        seen={}
        for link,label in links:
            u=urllib.parse.urlparse(link)
            label=' '.join(label.split())
            if u.scheme!='https' or not label or len(label)<6: continue
            if name.startswith('Concesiones'):
                if not (u.hostname=='concesiones.mop.gob.cl' and re.match(r'^/project/[^/]+/?$',u.path)):continue
            elif not re.search(r'licitaci|inversi|presupuest|ejecuci|cartera|proyecto|descarga|datos abiertos|ocds',label,re.I):continue
            if u.hostname!=urllib.parse.urlparse(url).hostname and not (u.hostname or '').endswith(('.gob.cl','.chilecompra.cl')):continue
            seen[link.split('#')[0]]=label[:250]
        if not seen: raise ValueError('No se encontraron enlaces pertinentes')
        prev={x['url']:x for x in prior.get('links',[])}
        entries=[{'url':u,'name':label,'firstSeen':prev.get(u,{}).get('firstSeen',now),'new':u not in prev and bool(prev)} for u,label in sorted(seen.items())][:400]
        item.update(status='OK',lastSuccess=now,links=entries)
    except Exception as e: item['status']='Error: '+str(e)[:180]
    result.append(item)
P.write_text(json.dumps({'checkedAt':now,'sources':result},ensure_ascii=False,indent=2)+'\n')
