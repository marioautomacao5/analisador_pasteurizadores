"""Immutable provenance snapshots, scoped to the equipment database."""
import json
from services.db import exists

FIELDS=('description','unit','process_area','signal_function','engineering_min','engineering_max')

def references(expr):
    if isinstance(expr,str): expr=json.loads(expr)
    found=[]
    def walk(x):
        if isinstance(x,dict):
            if isinstance(x.get('signal'),str): found.append(x['signal'])
            for v in x.values(): walk(v)
        elif isinstance(x,list):
            for v in x: walk(v)
    walk(expr)
    return list(dict.fromkeys(found))

def snapshots(c):
    if not exists(c,'ui_signal_lineage'): return {}
    return {rid:json.loads(payload) for rid,payload in c.execute('SELECT run_id,payload FROM ui_signal_lineage').fetchall()}

def record(c,rid,kind,parents,parameters):
    from services.catalog import catalog
    tags={r['tag_name']:r for r in catalog(c)}
    inputs=[]; roots=[]
    for tag in dict.fromkeys(parents):
        if tag not in tags: raise ValueError(f'Origem não encontrada: {tag}')
        r=tags[tag]
        inputs.append({k:r.get(k) for k in ('tag_name','run_id','source',*FIELDS)})
        roots.extend(r.get('root_signals') or ([tag] if not r.get('run_id') else []))
    payload=dict(parent_signals=list(dict.fromkeys(parents)),root_signals=list(dict.fromkeys(roots)),inputs=inputs,transformation=kind,parameters=parameters,lineage_status='RECORDED' if all(not tags[t].get('run_id') or tags[t].get('lineage_status') in ('RECORDED','LEGACY_RECONSTRUCTED') for t in parents) else 'PARTIAL')
    c.execute('CREATE TABLE IF NOT EXISTS ui_signal_lineage(run_id VARCHAR PRIMARY KEY,payload JSON NOT NULL)')
    c.execute('INSERT INTO ui_signal_lineage VALUES (?,CAST(? AS JSON))',[rid,json.dumps(payload,default=str)])

def enrich(c,rows):
    raw={r[0]:dict(zip(FIELDS,r[1:])) for r in c.execute('SELECT tag_name,'+','.join(FIELDS)+' FROM signal_mapping').fetchall()}
    saved=snapshots(c); bytag={r['tag_name']:r for r in rows}; done=set()
    def visit(r,stack):
        tag=r['tag_name']
        if tag in done: return
        if tag in stack: raise ValueError('Ciclo de origem derivada')
        p=saved.get(r['run_id']); parent=r['parent_signal']; origin=None
        if p:
            r.update(p)
            if r['source']=='cleansing' and p['inputs']: origin=p['inputs'][0]
        else:
            roots=[]; status='LEGACY_UNKNOWN'
            if parent in raw: origin=raw[parent]; roots=[parent]; status='LEGACY_RECONSTRUCTED'
            elif parent in bytag:
                origin=bytag[parent]; visit(origin,stack|{tag}); roots=origin['root_signals']; status='LEGACY_RECONSTRUCTED' if origin['lineage_status'] in ('RECORDED','LEGACY_RECONSTRUCTED') else 'PARTIAL'
            r.update(parent_signals=[parent] if parent else [],root_signals=roots,lineage_status=status)
        if origin and r['source']=='cleansing':
            for k in FIELDS: r[k]=origin.get(k)
        elif p and p['inputs']:
            areas={x.get('process_area') for x in p['inputs']}
            if len(areas)==1: r['process_area']=next(iter(areas))
        done.add(tag)
    for r in rows: visit(r,set())
    return rows
