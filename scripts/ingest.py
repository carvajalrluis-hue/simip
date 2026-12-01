import json, pathlib, urllib.request, urllib.parse, datetime, io, re, unicodedata, math
import pandas as pd
P=pathlib.Path('data/projects.json')
S=pathlib.Path('data/ingestion.json')
now=datetime.datetime.now(datetime.timezone.utc).isoformat()
base=json.loads(P.read_text())
projects={d['id']:d for d in base['projects']}
discovery=json.loads(pathlib.Path('data/discovery.json').read_text())
def norm(v):
    return re.sub(r'[^a-z0-9]','',unicodedata.normalize('NFKD',str(v).lower()).encode('ascii','ignore').decode())
def val(v):
    return '' if pd.isna(v) else str(v).strip()
def month(v):
    if isinstance(v,(datetime.date,datetime.datetime)): return v.strftime('%Y-%m')
    m=re.fullmatch(r'(ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)[- /](20\d\d)',val(v).lower())
    if m: return m[2]+'-'+str(['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'].index(m[1])+1).zfill(2)
    return ''
def key(u):
    m=re.search(r'/20(\d\d)/(\d\d)/',u)
    return tuple(map(int,m.groups())) if m else (0,0)
report={'checkedAt':now,'status':'Sin planillas válidas','added':0,'updated':0,'errors':[]}
docs=[d['url'] for d in discovery.get('documents',[]) if d.get('present') and urllib.parse.urlparse(d['url']).hostname=='planeamiento.mop.gob.cl' and d['url'].lower().endswith(('.xlsx','.xls'))]
if discovery.get('status')!='OK': docs=[]
for u in sorted(docs,key=key,reverse=True)[:8]:
    try:
        with urllib.request.urlopen(u,timeout=40) as r: raw=r.read(20000001)
        if len(raw)>20000000: raise ValueError('Archivo demasiado grande')
        sheets=pd.read_excel(io.BytesIO(raw),sheet_name=None,header=None)
        records={}; conflicts=set(); headers=[]
        for sheet,df in sheets.items():
            for i in range(min(30,len(df))):
                h={norm(v):j for j,v in enumerate(df.iloc[i])}
                if any('contrato' in k for k in h): headers.append([val(v) for v in df.iloc[i] if val(v)])
                aliases={'servicio':['direccion','serviciomop','unidadtecnica','nombreServicio'],'region':['nombreregion','regioncontrato'],'codcontrato':['codigocontrato','codcontratomop','codigocontratomop','numerocontrato','ncontrato','contratoid','idcontrato'],'nombrecontrato':['nombre','descripcioncontrato','denominacioncontrato','nombreobra'],'tipodegasto':['tipocontrato','tipodecontrato','tipologia','tipo','clasedegasto'],'meslicitacion':['mesdelicitacion','mesprogramadolicitacion','fechalicitacion','fechadelicitacion','mesestimadolicitacion'],'codbip':['codigobip','bip']}
                for target,choices in aliases.items():
                    if target not in h:
                        for a in choices:
                            if norm(a) in h:
                                h[target]=h[norm(a)]; break
                required=['servicio','region','codcontrato','nombrecontrato','tipodegasto','meslicitacion']
                if not all(k in h for k in required): continue
                for ix,row in df.iloc[i+1:].iterrows():
                    def get(k): return row.iloc[h[k]] if k in h else None
                    code=re.fullmatch(r'(\d{5,8})(?:\.0)?',val(get('codcontrato')))
                    name=val(get('nombrecontrato')); service=val(get('servicio')); region=val(get('region')); kind=val(get('tipodegasto')); date=month(get('meslicitacion'))
                    if not code or not name or not service or not region or not kind or not date: continue
                    ident='MOP-'+code[1]
                    agency={'direcciondevialidad':'Vialidad','direcciondeobrashidraulicas':'DOH','direcciondeobrasportuarias':'DOP'}.get(norm(service),service)
                    item={'id':ident,'bip':val(get('codbip')),'name':name,'agency':agency,'region':region,'type':kind,'amount':None,'currency':'CLP','status':'Programación MOP','milestone':date+' · mes programado','plannedMonth':date,'source':u,'sourceDate':'Archivo oficial '+str(key(u)),'confidence':'Extracción automática; estado contractual no verificado. Montos omitidos hasta validar unidad.','sourceRow':int(ix)+1,'sourceSheet':str(sheet),'history':[]}
                    if ident in records:
                        prior=records[ident]
                        fields=['name','agency','region','type','plannedMonth','bip']
                        if any(prior[k]!=item[k] for k in fields):
                            conflicts.add(ident)
                        continue
                    records[ident]=item
                break
        for ident in conflicts: records.pop(ident,None)
        if conflicts: report['errors'].append({'source':u,'error':'Códigos con datos contradictorios excluidos','count':len(conflicts),'ids':sorted(conflicts)[:30]})
        if not records:
            report['headers']=headers[:8]
            raise ValueError('No se reconoció estructura de columnas')
        # Only use newest successfully parsed document; never treat disappearance as cancellation.
        for ident,item in records.items():
            old=projects.get(ident)
            if old and key(old.get('source',''))>key(u): continue
            if old and old.get('amount') is not None and old.get('source')==u: item['amount']=old['amount']
            history=list(old.get('history',[])) if old else []
            if old and old.get('plannedMonth') and old['plannedMonth']!=item['plannedMonth']:
                history.append({'date':now,'event':'Cambio de mes programado: '+old['plannedMonth']+' → '+item['plannedMonth']})
                item['status']='Reprogramado' if item['plannedMonth']>old['plannedMonth'] else 'Programación MOP'
            elif old and old.get('source')==u and old.get('plannedMonth')==item['plannedMonth']:
                item['status']=old['status']
            elif not old: history.append({'date':now,'event':'Contrato detectado en planilla oficial'})
            item['history']=history
            item['planningEvidence']='Programación oficial, no adjudicación ni financiamiento confirmado'
            if old!=item:
                report['updated' if old else 'added']+=1
                projects[ident]=item
        report['ids']=sorted(records)
        report.update(status='OK' if u==sorted(docs,key=key,reverse=True)[0] else 'Histórico: fuente reciente no procesada',source=u,rows=len(records),latestSource=sorted(docs,key=key,reverse=True)[0])
        break
    except Exception as e:
        report['errors'].append({'source':u,'error':str(e)[:200]})
if report['status']=='OK' or report['status'].startswith('Histórico'):
    if report['added'] or report['updated']:
        base.update(asOf=now,projects=list(projects.values()))
        P.write_text(json.dumps(base,ensure_ascii=False,indent=2)+'\n')
S.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
