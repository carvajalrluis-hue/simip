"""Monitor técnico de documentos públicos. No infiere estado contractual."""
import json, hashlib, datetime, urllib.request, urllib.error, pathlib
p=pathlib.Path('data/health.json')
old=json.loads(p.read_text()) if p.exists() else {}
previous={s['url']:s for s in old.get('sources',[])}
projects=json.loads(pathlib.Path('data/projects.json').read_text())['projects']
sources={d['source']:d['agency']+' · evidencia documental' for d in projects}
sources.update({'https://concesiones.mop.gob.cl/project/teleferico-alto-hospicio-iquique/':'Concesiones · teleférico','https://planeamiento.mop.gob.cl/':'DIRPLAN · portada'})
now=datetime.datetime.now(datetime.timezone.utc).isoformat()
result=[]
for url,name in sources.items():
    prev=previous.get(url,{})
    item={'url':url,'name':name,'status':'Error','changed':None,'sha256':prev.get('sha256'),'lastSuccess':prev.get('lastSuccess')}
    try:
        req=urllib.request.Request(url,headers={'User-Agent':'SIMIP public-document monitor/0.3'})
        with urllib.request.urlopen(req,timeout=35) as response:
            body=response.read(30_000_001)
            if len(body)>30_000_000: raise ValueError('Documento excede límite de 30 MB')
            if url.lower().endswith('.pdf') and not body.startswith(b'%PDF'): raise ValueError('Respuesta no es PDF')
            digest=hashlib.sha256(body).hexdigest()
            item.update(status='HTTP '+str(response.status),sha256=digest,lastSuccess=now,changed=(digest!=prev['sha256']) if prev.get('sha256') else None)
    except Exception as exc:
        item['status']='Error: '+str(exc)[:200]
    result.append(item)
p.write_text(json.dumps({'checkedAt':now,'sources':result},ensure_ascii=False,indent=2)+'\n')
