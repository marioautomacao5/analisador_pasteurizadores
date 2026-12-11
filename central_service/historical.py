"""Persistent historical queue. Conservative CDC boundary; no checkpoint writes."""
import json, logging, threading, uuid, shutil, time
from datetime import datetime
import duckdb, pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from central_service import config
from central_service.analytics_store import equipment_connection
from central_service.sources.sqlserver_reader import connect
from central_service.schema_admin import source
from processing.process_samples import quote_identifier as qi
from storage import engine
router=APIRouter(prefix='/api/history')
ROOT=config.ROOT/'data'/'historical_pilot'
LOCK=threading.RLock(); STOP=threading.Event(); THREAD=None; MANAGER=None; ACTIVE=None

def save(j,force=False):
    with LOCK:
        ROOT.mkdir(parents=True,exist_ok=True); p=ROOT/(j['id']+'.json')
        if p.exists() and not force and j.get('status') in ('running','completed','failed'):
            old=json.loads(p.read_text(encoding='utf-8'))
            if old['status'] in ('paused','cancelled'): j['status']=old['status']
        tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(j,ensure_ascii=False),encoding='utf-8'); tmp.replace(p)
def jobs():
    with LOCK: return [json.loads(p.read_text(encoding='utf-8')) for p in sorted(ROOT.glob('*.json'))]
def sqlid(s): return '['+s.replace(']',']]')+']'
def check(j):
    if STOP.is_set(): raise InterruptedError('Serviço encerrado')
    with LOCK:
        current=next(x for x in jobs() if x['id']==j['id'])
        if current['status'] in ('paused','cancelled'): raise InterruptedError(current['status'])
    engine.guard()
def boundary(sid,stamp,end):
    def inspect(c):
        engine.init(c)

        if c.execute("""
            SELECT count(*)
            FROM storage_manifest
            WHERE source_id=?
              AND (purged OR kind<>'raw')
        """,[sid]).fetchone()[0]:
            raise ValueError(
                'Expurgo ou arquivo analitico existente: '
                'reconciliacao necessaria'
            )

        missing = c.execute("""
            SELECT count(*)
            FROM storage_keys k
            WHERE k.source_id=?
              AND k.kind='raw'
              AND NOT EXISTS (
                  SELECT 1
                  FROM cdc_events e
                  WHERE e.event_key=k.event_key
                    AND e.source_id=k.source_id
              )
        """,[sid]).fetchone()[0]

        if missing:
            raise ValueError(
                f'{missing} eventos arquivados ausentes no RAW'
            )

        archived = c.execute("""
            SELECT coalesce(sum(rows),0)
            FROM storage_manifest
            WHERE source_id=? AND kind='raw'
        """,[sid]).fetchone()[0]

        indexed = c.execute("""
            SELECT count(*)
            FROM storage_keys
            WHERE source_id=? AND kind='raw'
        """,[sid]).fetchone()[0]

        if archived != indexed:
            raise ValueError(
                'Manifesto e indice de arquivos divergentes'
            )

        path='$.'+stamp

        first, invalid = c.execute("""
            SELECT
                min(TRY_CAST(
                    json_extract_string(payload,?) AS TIMESTAMP
                )),
                count(*) FILTER (
                    WHERE TRY_CAST(
                        json_extract_string(payload,?) AS TIMESTAMP
                    ) IS NULL
                )
            FROM cdc_events
            WHERE source_id=? AND operation IN (2,4)
        """,[path,path,sid]).fetchone()

        if invalid:
            raise ValueError(
                f'{invalid} eventos RAW com timestamp invalido'
            )

        return first

    first=MANAGER.call(
        inspect,
        name='history.boundary',
        priority=20
    )

    logging.info(
        'Historical boundary %s: first=%s end=%s',
        sid,first,end
    )

    if first is None or end>first:
        raise ValueError(
            f'Periodo deve terminar antes da fronteira RAW: {first}'
        )

def run(j):
    global ACTIVE
    ACTIVE=j['id']
    sid=j['source_id']; s=source(sid); start=datetime.fromisoformat(j['start']); end=datetime.fromisoformat(j['end']); folder=ROOT/j['id']; folder.mkdir(exist_ok=True)
    t=time.monotonic(); j.update(status='running',error=None); save(j)
    try:
        check(j); boundary(sid,s['timestamp_column'],end)
        with equipment_connection(sid) as c:
            columns={r[1]:r[2] for r in c.execute("PRAGMA table_info('process_samples')").fetchall()}
            allowed={r[0] for r in c.execute('SELECT tag_name FROM signal_mapping WHERE is_analytical').fetchall()}
        if not j.get('staged'):
            for p in folder.glob('*.parquet'): p.unlink()
            j.update(extracted=0,inserted=0,skipped=0,conflicts=0,chunk=0); save(j)
            with connect(s) as sql:
                cur=sql.cursor(); cur.execute('SET LOCK_TIMEOUT 3000'); cur.execute('SET DEADLOCK_PRIORITY LOW')
                names=[r[0] for r in cur.execute('SELECT name FROM sys.columns WHERE object_id=OBJECT_ID(?) ORDER BY column_id',s['schema']+'.'+s['table']).fetchall()]
                stamp=next(n for n in names if n.lower()==s['timestamp_column'].lower()); tags=[n for n in names if n in allowed and n in columns and '_quality' not in n.lower() and n!=stamp]
                if not tags: raise ValueError('Catálogo vazio: aguarde materialização CDC')
                cur.execute('SELECT '+','.join(map(sqlid,[stamp]+tags))+' FROM '+sqlid(s['schema'])+'.'+sqlid(s['table'])+' WHERE '+sqlid(stamp)+' >= ? AND '+sqlid(stamp)+' < ? OPTION (MAXDOP 1)',start,end)
                with duckdb.connect(':memory:',config={'threads':'1','memory_limit':'512MB'}) as stage:
                    i=0
                    while True:
                        check(j); rows=cur.fetchmany(5000)
                        if not rows: break
                        frame=pd.DataFrame.from_records([(r[0],*[None if v is None else ('1' if v is True else '0' if v is False else str(v)) for v in r[1:]]) for r in rows],columns=['sample_timestamp']+tags)
                        for tag in tags: frame[tag]=frame[tag].astype('string')
                        stage.register('batch',frame); p=folder/f'{i:08d}.parquet'; stage.execute('COPY batch TO '+engine.lit(p)+' (FORMAT PARQUET, COMPRESSION ZSTD)'); stage.unregister('batch'); i+=1
                        j['extracted']+=len(rows); j['rate']=round(j['extracted']/max(.1,time.monotonic()-t),1); save(j); STOP.wait(.1)
            if i:
                with duckdb.connect(':memory:',config={'threads':'1','memory_limit':'512MB'}) as stage:
                    stage.execute('SET temp_directory='+engine.lit(folder/'spill'))
                    n,u=stage.execute('SELECT count(*),count(DISTINCT sample_timestamp) FROM read_parquet(?)',[str(folder/'*.parquet')]).fetchone()
                    if n!=u or n!=j['extracted']: raise ValueError('Timestamp duplicado/nulo ou contagem divergente')
            j.update(staged=True,tags=tags,parts=i); save(j)
        tags=j['tags']
        # A published chunk is idempotent even if the process dies before saving progress.
        for i in range(j.get('chunk',0),j['parts']):
            check(j)
            with equipment_connection(sid) as c:
                c.execute('BEGIN')
                try:
                    c.execute('CREATE TEMP TABLE historical_stage AS SELECT * FROM read_parquet(?)',[str(folder/f'{i:08d}.parquet')])
                    columns={r[1]:r[2] for r in c.execute("PRAGMA table_info('process_samples')").fetchall()}
                    expr=[]
                    validations=[]
                    for tag in tags:
                        dtype=columns[tag]
                        if dtype not in {'DOUBLE','VARCHAR','BIGINT','UBIGINT','HUGEINT','INTEGER','BOOLEAN','FLOAT','SMALLINT','UTINYINT'}: raise ValueError('Tipo não suportado: '+dtype)
                        validations.append(f'count(*) FILTER (WHERE {qi(tag)} IS NOT NULL AND TRY_CAST({qi(tag)} AS {dtype}) IS NULL)')
                        expr.append(f'CAST(h.{qi(tag)} AS {dtype})')
                    invalid=c.execute('SELECT '+','.join(validations)+' FROM historical_stage').fetchone()
                    if any(invalid): raise ValueError('Conversão inválida: '+', '.join(tag for tag,n in zip(tags,invalid) if n))
                    diff=' OR '.join(f'p.{qi(tag)} IS DISTINCT FROM {e}' for tag,e in zip(tags,expr))
                    conflicts=c.execute('SELECT count(DISTINCT h.sample_timestamp) FROM historical_stage h JOIN process_samples p USING(sample_timestamp) WHERE '+diff).fetchone()[0]
                    existing=c.execute('SELECT count(*) FROM historical_stage h WHERE EXISTS (SELECT 1 FROM process_samples p WHERE p.sample_timestamp=h.sample_timestamp)').fetchone()[0]
                    fields=['event_key','source_timestamp','sample_timestamp','quality_status','received_at']+tags
                    vals=["'HISTORICAL:' || CAST(? AS VARCHAR) || ':' || CAST(h.sample_timestamp AS VARCHAR)",'CAST(h.sample_timestamp AS VARCHAR)','h.sample_timestamp',"'VALID'",'now()']+expr
                    n=c.execute('SELECT count(*) FROM historical_stage').fetchone()[0]
                    c.execute('INSERT INTO process_samples ('+','.join(map(qi,fields))+') SELECT '+','.join(vals)+' FROM historical_stage h WHERE NOT EXISTS (SELECT 1 FROM process_samples p WHERE p.sample_timestamp=h.sample_timestamp)',[sid]); c.execute('COMMIT')
                except Exception: c.execute('ROLLBACK'); raise
            j.update(chunk=i+1,inserted=j.get('inserted',0)+n-existing,skipped=j.get('skipped',0)+existing-conflicts,conflicts=j.get('conflicts',0)+conflicts); save(j); STOP.wait(.2)
        j['status']='completed'; save(j)
    except InterruptedError:
        with LOCK:
            current=next(x for x in jobs() if x['id']==j['id']); j['status']=current['status'] if current['status'] in ('paused','cancelled') else 'queued'; save(j)
    except Exception as e:
        logging.exception('Historical %s',j['id']); j.update(status='paused' if 'recursos insuficientes' in str(e) else 'failed',error=str(e)); save(j)
def loop():
    while not STOP.is_set():
        with LOCK: queued=sorted((j for j in jobs() if j['status']=='queued'),key=lambda j:j.get('created',''))
        if queued:
            try: run(queued[0])
            except Exception as e:
                logging.exception('Historical queue'); queued[0].update(status='failed',error=str(e)); save(queued[0])
            finally:
                global ACTIVE
                ACTIVE=None
        else: STOP.wait(1)
def open_queue(m):
    global MANAGER,THREAD
    MANAGER=m; STOP.clear()
    for j in jobs():
        if j['status']=='running': j['status']='queued' if 'created' in j else 'interrupted'; save(j)
    THREAD=threading.Thread(target=loop,daemon=True); THREAD.start()
def close():
    STOP.set()
    if THREAD: THREAD.join()
class ImportRequest(BaseModel):
    start:datetime; end:datetime; confirm:bool=False
@router.get('/{sid}')
def status(sid:str):
    source(sid); return [j for j in jobs() if j['source_id']==sid]
@router.post('/{sid}')
def start(sid:str,body:ImportRequest):
    s=source(sid)
    if not s.get('historical_enabled') or not body.confirm or body.start.tzinfo or body.end.tzinfo or body.start>=body.end: raise HTTPException(400,'Período ou confirmação inválida')
    with LOCK:
        for existing in jobs():
            if existing['source_id']==sid and existing['status'] in ('queued','running','paused') and existing['start']==body.start.isoformat() and existing['end']==body.end.isoformat():
                raise HTTPException(409,'Já existe tarefa ativa para este período')
        j=dict(id=uuid.uuid4().hex,source_id=sid,start=body.start.isoformat(),end=body.end.isoformat(),created=datetime.now().isoformat(),status='queued',extracted=0); save(j); return j
@router.post('/{sid}/{job_id}/{action}')
def control(sid:str,job_id:str,action:str):
    with LOCK:
        j=next((j for j in jobs() if j['id']==job_id and j['source_id']==sid),None)
        if not j or 'created' not in j: raise HTTPException(404,'Tarefa desconhecida ou piloto')
        transitions={'pause':({'queued','running'},'paused'),'resume':({'paused','failed'},'queued'),'cancel':({'queued','running','paused'},'cancelled')}
        if action not in transitions or j['status'] not in transitions[action][0]: raise HTTPException(409,'Transição inválida')
        if action=='resume' and ACTIVE==job_id: raise HTTPException(409,'Aguarde parada efetiva')
        j['status']=transitions[action][1]; save(j,force=True); return j
