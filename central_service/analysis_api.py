import duckdb
from fastapi import APIRouter, Request, HTTPException
from services import catalog, analytics_service, calculus, profile_service, workbench
from services.wire import encode,decode
from central_service.analytics_store import source_path,initialize,equipment_connection

router=APIRouter()
GROUPS={catalog:'catalog values period',analytics_service:'definitions put_condition put_formula put_indicator put_study eval_condition eval_formula run',calculus:'calculate_from_database persist_calculus_run list_calculus_runs',profile_service:'capsules build list_profiles load compare',workbench:'save_cleansing_recipe list_cleansing_recipes persist_cleansed_series list_cleansed_runs value_search list_runs intervals_for_run capsules_for_run aligned_capsule_curves materialize_formula list_derived_runs'}
OPERATIONS={name:getattr(module,name) for module,names in GROUPS.items() for name in names.split()}

def count_capsules(c): return c.execute('SELECT count(*) FROM capsules').fetchone()[0]
def derived_values(c,kind,run_id):
    tables={'formula':'ui_derived_signal_values','calculus':'ui_calculus_values','cleansing':'ui_cleansed_samples'}
    if kind not in tables: raise ValueError('Tipo inválido')
    return c.execute(f'SELECT * FROM {tables[kind]} WHERE run_id=? ORDER BY sample_timestamp',[run_id]).df()
def raw_values(c,signal,start=None,end=None,limit=50000):
    from services.catalog import catalog
    from processing.process_samples import quote_identifier
    if signal not in {r['tag_name'] for r in catalog(c)}: raise ValueError('Sinal desconhecido')
    q=f'SELECT sample_timestamp,{quote_identifier(signal)} AS value FROM analytical_samples WHERE quality_status=\'VALID\''
    params=[]
    if start is not None: q+=' AND sample_timestamp>=?'; params.append(start)
    if end is not None: q+=' AND sample_timestamp<=?'; params.append(end)
    return c.execute(q+' ORDER BY sample_timestamp,event_key LIMIT ?',params+[int(limit)]).df()

def update_metadata(c,tag,description,unit,area,function):
    if tag not in {r['tag_name'] for r in catalog.catalog(c)}: raise ValueError('Sinal desconhecido')
    if tag.startswith('DER_'): raise ValueError('Metadados de execução derivada são imutáveis.')
    c.execute('UPDATE signal_mapping SET description=?,unit=?,process_area=?,signal_function=?,updated_at=now() WHERE tag_name=?',[description,unit,area,function,tag])

from services.derived_delete import deletion_status, delete_derived
OPERATIONS.update(deletion_status=deletion_status,delete_derived=delete_derived)

from services.object_management import refresh_clean, delete_study, delete_study_run
OPERATIONS.update(refresh_clean=refresh_clean,delete_study=delete_study,delete_study_run=delete_study_run)

from services.trend_query import trend_values
OPERATIONS["trend_values"]=trend_values

OPERATIONS.update(count_capsules=count_capsules,derived_values=derived_values,raw_values=raw_values,update_metadata=update_metadata)

@router.post('/api/v3/{source}/{operation}')
def invoke(source:str,operation:str,body:dict,request:Request):
    if operation not in OPERATIONS: raise HTTPException(404,'Operação desconhecida')
    try:
        path=source_path(source)
        args=decode(body['args']); kwargs=decode(body['kwargs'])
        def work():
            with equipment_connection(source) as c:
                from services.derived_catalog import prepare
                if operation not in {"catalog", "period", "count_capsules", "derived_values", "trend_values", "deletion_status", "delete_derived", "refresh_clean", "delete_study", "delete_study_run"}:
                    prepare(c)
                result=OPERATIONS[operation](c,*args,**kwargs)
                if operation=="catalog":
                    for item in result:
                        item["equipment_id"]=source
                        item["signal_id"]=source+":"+item["tag_name"]
                        item["root_signal_ids"]=[source+":"+t for t in item.get("root_signals",[item["tag_name"]])]
                        item["parent_signal_ids"]=[source+":"+t for t in item.get("parent_signals",[])]
                return result
        return encode(work())
    except Exception as e: raise HTTPException(400,str(e)) from e

@router.get('/api/v3/status')
def processing_status(request:Request):
    from central_service import config
    def work(raw):
        totals=raw.execute("SELECT source_id,count(*) FROM cdc_events WHERE operation IN (2,4) GROUP BY source_id").fetchall()
        pending=dict(raw.execute("SELECT source_id,count(*) FROM analytics_pending GROUP BY source_id").fetchall())
        return [(sid,n,n-pending.get(sid,0)) for sid,n in totals]
    counts={sid:(eligible,done) for sid,eligible,done in request.app.state.manager.call(work,name="analytics.status")}
    result=[]
    for s in config.SOURCES:
        sid=s['source_id']
        eligible,done=counts.get(sid,(0,0))
        with equipment_connection(sid) as c:
            total,valid,first,last=c.execute("SELECT count(*),count(*) FILTER(WHERE quality_status='VALID'),min(sample_timestamp),max(sample_timestamp) FROM process_samples").fetchone()
            tags=c.execute('SELECT count(*) FROM signal_mapping').fetchone()[0]
        result.append(dict(source_id=sid,eligible=eligible,processed=done,pending=eligible-done,samples=total,valid=valid,signals=tags,first=first,last=last))
    return result
