"""Read-only analytical projection; one immutable tag per persisted run."""
import re
from services.db import exists

SPECS = (
    ('cleansing','ui_cleansing_runs','ui_cleansed_samples','name','signal_name','processed_value',None),
    ('formula','ui_derived_signal_runs','ui_derived_signal_values','formula_name',None,'value','unit'),
    ('calculus','ui_calculus_runs','ui_calculus_values','name','source_signal','derived_value','unit'),
)

def qi(s):
    return '"'+str(s).replace('"','""')+'"'

def literal(s):
    return "'"+str(s).replace("'","''")+"'"

def inventory(c):
    result=[]
    for kind,runs,vals,name,parent,value,unit in SPECS:
        if not (exists(c,runs) and exists(c,vals)): continue
        for rid,label,origin,u,created in c.execute(f'SELECT run_id,{name},{parent or "NULL"},{unit or "NULL"},created_at FROM {runs} ORDER BY created_at DESC NULLS LAST, run_id').fetchall():
            if not re.fullmatch(r'[0-9a-fA-F-]{36}',str(rid)): continue
            # Full UUID makes versions independent even with identical names.
            tag='DER_'+kind.upper()+'_'+re.sub(r'[^a-zA-Z0-9_]', '_',str(label or kind))[:60]+'_'+rid.replace('-','')
            result.append(dict(tag_name=tag,data_type='DOUBLE',description=str(label),unit=u,process_area=None,signal_function=kind,engineering_min=None,engineering_max=None,is_analytical=True,validation_status='DERIVED',source=kind,run_id=rid,created_at=created,parent_signal=origin,table=vals,value_column=value))
    from services.lineage import enrich
    return enrich(c,result)

def prepare(c, selected=None):
    rows=inventory(c)
    if selected is not None:
        rows=[r for r in rows if r["tag_name"] in selected]
    raw={r[1].lower() for r in c.execute("PRAGMA table_info('process_samples')").fetchall()}
    if any(r['tag_name'].lower() in raw for r in rows): raise ValueError('Colisão de nome de sinal derivado')
    fields=['p.*']; joins=[]
    for i,r in enumerate(rows):
        a=f'd{i}'; col=qi(r['value_column']); table=qi(r['table']); rid=literal(r['run_id'])
        # Timestamp-only legacy runs: ambiguous timestamps yield NULL, never arbitrary values.
        joins.append(f'LEFT JOIN (SELECT sample_timestamp, CASE WHEN count(*)=1 THEN max({col}) ELSE NULL END AS v FROM {table} WHERE run_id={rid} GROUP BY sample_timestamp) {a} ON p.sample_timestamp={a}.sample_timestamp')
        fields.append(f'{a}.v AS {qi(r["tag_name"])}')
    c.execute('CREATE OR REPLACE TEMP VIEW analytical_samples AS SELECT '+','.join(fields)+' FROM process_samples p '+' '.join(joins))
    return rows
