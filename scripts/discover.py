"""Discover official planning document links; do not infer contract status."""
import json, pathlib, urllib.request, urllib.parse, datetime
from html.parser import HTMLParser
URL='https://planeamiento.mop.gob.cl/contratos-de-obras-estudios-y-asesorias-por-licitar/'
class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.links=set()
    def handle_starttag(self,tag,attrs):
        if tag!='a': return
        href=dict(attrs).get('href','')
        u=urllib.parse.urljoin(URL,href)
        p=urllib.parse.urlparse(u)
        if p.scheme=='https' and p.hostname=='planeamiento.mop.gob.cl' and 'contratos' in p.path.lower() and 'licitar' in p.path.lower() and p.path.lower().endswith(('.pdf','.xlsx','.xls')):
            self.links.add(u)
out=pathlib.Path('data/discovery.json')
old=json.loads(out.read_text()) if out.exists() else {}
now=datetime.datetime.now(datetime.timezone.utc).isoformat()
try:
    with urllib.request.urlopen(URL,timeout=45) as r:
        parser=Links(); parser.feed(r.read(5000000).decode('utf-8','replace'))
    if not parser.links: raise ValueError('No matching documents; manual review needed')
    items={i['url']:i for i in old.get('documents',[])}
    for u in parser.links:
        items.setdefault(u,{'url':u,'firstSeen':now})
        items[u]['lastSeen']=now
    for u,i in items.items(): i['present']=u in parser.links
    result={'checkedAt':now,'status':'OK','source':URL,'documents':list(items.values())}
except Exception as e:
    result={**old,'checkedAt':now,'status':'Error: '+type(e).__name__,'source':URL}
out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
