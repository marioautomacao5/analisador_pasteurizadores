"""Explicit, staged CDC changes. No automatic DDL."""
import json, os, re, secrets, threading, time
from contextlib import contextmanager
import pyodbc
from central_service import config
from central_service.sources.sqlserver_reader import connect, quote, acquire
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router=APIRouter(prefix='/api/schema')
TTL=300
LOCK=threading.RLock()
OPERATIONS=threading.Lock()
SESSIONS={}
TABLES={'PET':'PZ_PET','SIG01':'PZ_SIG_01','SIG02':'PZ_SIG_02','SIG03':'PZ_SIG_03'}

def eligible(name): return '_quality' not in name.lower()
def source(sid):
    for s in config.SOURCES:
        if s['source_id']==sid and sid in TABLES: return s
    raise HTTPException(404,'Equipamento desconhecido')

def expire(token):
    with LOCK:
        entry=SESSIONS.get(token)
        if entry and time.monotonic()>=entry[2]: SESSIONS.pop(token,None)

def touch(token, user, password, sid):
    SESSIONS[token]=(user,password,time.monotonic()+TTL,sid)
    timer=threading.Timer(TTL,expire,args=(token,)); timer.daemon=True; timer.start()

@contextmanager
def admin(s,user,password):
    fields={'DRIVER':os.getenv('SQL_DRIVER','ODBC Driver 18 for SQL Server'),'SERVER':os.environ['SQL_SERVER'],'DATABASE':s['database'],'UID':user,'PWD':password,'Encrypt':'yes','TrustServerCertificate':os.getenv('SCHEMA_TRUST_SERVER_CERTIFICATE','no')}
    c=pyodbc.connect(';'.join(k+'='+quote(v) for k,v in fields.items()),autocommit=True,timeout=10)
    c.timeout=60
    try: yield c
    finally: c.close()

def inventory(c,s):
    table=TABLES[s['source_id']]; cur=c.cursor()
    cols=[dict(name=r[0],type=r[1],eligible=eligible(r[0])) for r in cur.execute('SELECT c.name,t.name FROM sys.columns c JOIN sys.types t ON c.user_type_id=t.user_type_id WHERE c.object_id=OBJECT_ID(?) ORDER BY c.column_id','dbo.'+table)]
    instances={}
    for r in cur.execute('SELECT capture_instance,role_name,supports_net_changes FROM cdc.change_tables WHERE source_object_id=OBJECT_ID(?)','dbo.'+table): instances[r[0]]={'role':r[1],'net':bool(r[2])}
    for k,v in instances.items():
        v['columns']=[r[0] for r in c.cursor().execute('SELECT cc.column_name FROM cdc.captured_columns cc JOIN cdc.change_tables ct ON cc.object_id=ct.object_id WHERE ct.capture_instance=? ORDER BY cc.column_ordinal',k)]
    if not cols or s['capture_instance'] not in instances: raise RuntimeError('Inventário incompleto; verificar permissões CDC')
    return {'columns':cols,'instances':instances,'active':s['capture_instance']}

class Login(BaseModel):
    user:str
    password:str
class Action(BaseModel):
    token:str
    action:str
    candidate:str=''

@router.get('/{sid}')
def inspect(sid:str):
    try:
        with connect(source(sid)) as c: return inventory(c,source(sid))
    except Exception:
        import logging
        logging.exception('Falha no inventário CDC: %s', sid)
        raise HTTPException(409,'Inventário indisponível; verificar logs do serviço central')

@router.post('/{sid}/login')
def login(sid:str,body:Login):
    s=source(sid)
    try:
        with admin(s,body.user,body.password) as c:
            if 1 not in tuple(c.cursor().execute("SELECT IS_MEMBER('db_owner'), IS_SRVROLEMEMBER('sysadmin')").fetchone()): raise ValueError()
    except Exception: raise HTTPException(403,'Autenticação ou autorização administrativa falhou')
    token=secrets.token_urlsafe(32)
    with LOCK: touch(token,body.user,body.password,sid)
    return {'token':token,'ttl':TTL}

@router.post('/{sid}/action')
def action(sid:str,body:Action,request:Request):
    s=source(sid)
    with LOCK:
        entry=SESSIONS.get(body.token)
        if not entry or entry[3]!=sid or time.monotonic()>=entry[2]:
            SESSIONS.pop(body.token,None); raise HTTPException(401,'Sessão expirada')
        if body.action=='logout': SESSIONS.pop(body.token,None); return {'ok':True}
        user,password,_,_=entry
        touch(body.token,user,password,sid)
    import logging
    logging.info('CDC admin user=%s source=%s action=%s',user,sid,body.action)
    try:
        with OPERATIONS, request.app.state.workers.locks[sid]:
            with LOCK:
                current=SESSIONS.get(body.token)
                if not current or time.monotonic()>=current[2]: raise ValueError("Sessão expirada antes da execução")
            with admin(s,user,password) as c:
                inv=inventory(c,s); old=inv['active']; desired=[x['name'] for x in inv['columns'] if x['eligible']]; cur=c.cursor()
                if body.action=='prepare':
                    if len(inv['instances'])!=1: raise ValueError('Já existem duas instâncias; revisar antes de prosseguir')
                    if set(desired)==set(inv['instances'][old]['columns']): raise ValueError('Nenhuma alteração necessária')
                    if inv['instances'][old]['net']: raise ValueError('Net changes requer revisão manual')
                    if not any(x.lower()=='e3timestamp' for x in desired): raise ValueError('Timestamp obrigatório ausente')
                    new='ia_'+sid+'_'+secrets.token_hex(5)
                    cur.execute('EXEC sys.sp_cdc_enable_table @source_schema=?,@source_name=?,@capture_instance=?,@role_name=?,@supports_net_changes=0,@captured_column_list=?','dbo',TABLES[sid],new,inv['instances'][old]['role'],','.join('['+x.replace(']',']]')+']' for x in desired))
                    return {'candidate':new}
                new=body.candidate
                if not re.fullmatch(r'[A-Za-z0-9_]+',new) or new not in inv['instances'] or new==old: raise ValueError('Instância candidata inválida')
                if body.action=='switch':
                    if set(inv['instances'][new]['columns'])!=set(desired): raise ValueError('Esquema candidato divergente')
                    m=request.app.state.manager
                    # Drain old instance completely while worker is excluded.
                    acquire(m,s,config.BATCH,threading.Event())
                    last=m.checkpoint(sid,old)
                    with connect(s) as reader:
                        r=reader.cursor(); lo,hi=r.execute('SELECT sys.fn_cdc_get_min_lsn(?),sys.fn_cdc_get_max_lsn()',new).fetchone()
                        if last is None or not any(lo) or not bytes(lo)<=last<=bytes(hi): raise ValueError('Sem sobreposição válida de LSN')
                        r.execute(f"SELECT TOP 0 * FROM cdc.fn_cdc_get_all_changes_{new}(?,?,'all')",last,last)
                    m.save(sid,new,last)
                    # Persist before publishing to worker. Old instance remains intact.
                    path=config.ROOT/'sources.json'; tmp=path.with_suffix('.schema.tmp')
                    tmp.write_text(json.dumps([dict(x,capture_instance=new) if x is s else x for x in config.SOURCES],indent=2),encoding='utf-8'); os.replace(tmp,path)
                    s['capture_instance']=new
                    return {'active':new,'boundary':last.hex()}
                if body.action=='retire':
                    # Validate active and inactive capture instances.
                    if new == old:
                        raise ValueError('Não é permitido remover a instância ativa')

                    if old not in inv['instances']:
                        raise ValueError('Instância ativa inexistente')

                    if not re.fullmatch(r'[A-Za-z0-9_]+', old):
                        raise ValueError('Nome da instância ativa inválido')

                    if inv['instances'][new]['net']:
                        raise ValueError('Net changes requer revisão manual')

                    m = request.app.state.manager

                    active = m.checkpoint(sid, old)
                    previous = m.checkpoint(sid, new)

                    if active is None or previous is None:
                        raise ValueError('Checkpoints insuficientes para remoção')

                    active = bytes(active)
                    previous = bytes(previous)

                    if active <= previous:
                        raise ValueError('Captura ativa ainda não avançou')

                    # Validate active CDC window using acquisition credentials.
                    with connect(s) as reader:
                        r = reader.cursor()

                        lo, hi = r.execute(
                            'SELECT sys.fn_cdc_get_min_lsn(?), '
                            'sys.fn_cdc_get_max_lsn()',
                            old
                        ).fetchone()

                        if lo is None or hi is None:
                            raise ValueError('Limites CDC indisponíveis')

                        lo = bytes(lo)
                        hi = bytes(hi)

                        if not any(lo) or not lo <= active <= hi:
                            raise ValueError(
                                'Checkpoint ativo fora da janela CDC'
                            )

                        r.execute(
                            f"SELECT TOP 0 * FROM "
                            f"cdc.fn_cdc_get_all_changes_{old}"
                            f"(?,?,'all')",
                            active,
                            active
                        )

                    logging.info(
                        'CDC retire validated: source=%s active=%s '
                        'candidate=%s active_lsn=%s previous_lsn=%s',
                        sid, old, new,
                        active.hex(), previous.hex()
                    )

                    cur.execute(
                        'EXEC sys.sp_cdc_disable_table '
                        '@source_schema=?,'
                        '@source_name=?,'
                        '@capture_instance=?',
                        'dbo', TABLES[sid], new
                    )

                    logging.info(
                        'CDC instance retired: source=%s instance=%s',
                        sid, new
                    )

                    return {'retired': new}

                raise ValueError('Operação desconhecida')
    except ValueError as e: raise HTTPException(409,str(e))
    except Exception: raise HTTPException(409,'Operação falhou; revisar inventário e checkpoints antes de repetir')

