from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from central_service import config,registry,schema_admin
from central_service.sources.sqlserver_reader import connect
import time, logging
router=APIRouter(prefix='/api/equipment')
class Change(BaseModel):
    token:str
    auth_source:str
    source:dict
    confirm:bool=False
@router.post('/validate')
def validate(body:Change):
    with schema_admin.LOCK:
        e=schema_admin.SESSIONS.get(body.token)
        if not e or e[3]!=body.auth_source or time.monotonic()>=e[2]: raise HTTPException(401,'Sessão expirada')
        user,pwd,_,_=e
    try:
        s=registry.normalize({k:v for k,v in body.source.items() if k in {'source_id','display_name','area','equipment_type','server_env','database','schema','table','timestamp_column','capture_instance','enabled','historical_enabled'}})
        with schema_admin.admin(s,user,pwd) as c:
            if 1 not in tuple(c.cursor().execute("SELECT IS_MEMBER('db_owner'), IS_SRVROLEMEMBER('sysadmin')").fetchone()): raise ValueError('Sem autorização no destino')
        with connect(s) as c:
            inv=schema_admin.inventory(c,s)
            if s['timestamp_column'].lower() not in {x.lower() for x in inv['instances'][s['capture_instance']]['columns']}: raise ValueError('Timestamp não capturado')
            r=c.cursor(); lo,hi=r.execute('SELECT sys.fn_cdc_get_min_lsn(?),sys.fn_cdc_get_max_lsn()',s['capture_instance']).fetchone()
            if not any(lo) or bytes(lo)>bytes(hi): raise ValueError('Janela CDC inválida')
            r.execute(f"SELECT TOP 0 * FROM cdc.fn_cdc_get_all_changes_{s['capture_instance']}(?,?,'all')",lo,hi)
            r.execute(f"SELECT TOP 0 [{s['timestamp_column']}] FROM [{s['schema']}].[{s['table']}]")
        if body.confirm:
            with registry.LOCK:
                path=config.ROOT/'sources.json'; rows=registry.load(path)
                old=next((x for x in rows if x['source_id'].lower()==s['source_id'].lower()),None)
                if old:
                    for k in ('source_id','database','schema','table','timestamp_column','capture_instance','server_env'):
                        if old[k]!=s[k]: raise ValueError('Identidade de fonte existente não pode mudar: '+k)
                    rows=[s if x is old else x for x in rows]
                else:
                    if any(all(x[k].lower()==s[k].lower() for k in ('server_env','database','schema','table')) for x in rows): raise ValueError('Tabela já cadastrada')
                    rows.append(s)
                registry.write(path,rows)
            logging.info('Equipment registry changed by %s: %s',user,s['source_id'])
        with schema_admin.LOCK:
            if body.token in schema_admin.SESSIONS: schema_admin.touch(body.token,user,pwd,body.auth_source)
        return {'inventory':inv,'restart_required':body.confirm}
    except ValueError as e: raise HTTPException(409,str(e))
    except Exception: raise HTTPException(409,'Falha de validação SQL; confira permissões e conexão')
