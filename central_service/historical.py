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
    # Resource waits occur outside DuckDB transactions and equipment locks.
    while True:
        r=engine.resources()
        limits=dict(ram=float(engine.env('HISTORY_MIN_FREE_RAM_GB',engine.env('MIN_FREE_RAM_GB',3)))*1024**3,
                    cpu=float(engine.env('MAX_CPU_PERCENT',75)),
                    free=(float(engine.env('MIN_FREE_DISK_GB',20))+.5)*1024**3)
        reasons=[k for k in ('ram','cpu','free') if (r[k]>limits[k] if k=='cpu' else r[k]<limits[k])]
        j['resources']=r
        if not reasons and j.get('phase')=='waiting_resources':
            for _ in range(3):
                if STOP.wait(10): raise InterruptedError('Serviço encerrado')
                with LOCK:
                    if next(x for x in jobs() if x['id']==j['id'])['status'] in ('paused','cancelled'): raise InterruptedError('Interrompido')
                r=engine.resources(); j['resources']=r
                if r['ram']<limits['ram'] or r['cpu']>limits['cpu'] or r['free']<limits['free']:
                    reasons=['estabilização']; break
        if not reasons:
            j.update(phase=j.get('work_phase','validation'),error=None)
            return
        j.update(phase='waiting_resources',error='Recursos: '+', '.join(reasons))
        save(j)
        STOP.wait(10)
        if STOP.is_set(): raise InterruptedError('Serviço encerrado')
        with LOCK:
            if next(x for x in jobs() if x['id']==j['id'])['status'] in ('paused','cancelled'):
                raise InterruptedError('Interrompido')
def boundary(sid,stamp,end):
    def inspect(c):
        engine.init(c)
        return c.execute("SELECT count(*) FROM storage_manifest WHERE source_id=? AND kind='analytics' AND purged",[sid]).fetchone()[0]
    if MANAGER.call(inspect,name='history.archive_guard',priority=20):
        raise ValueError('Arquivo analítico expurgado: reconciliação externa necessária')

def digest(p):
    import hashlib
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def publish(j,p,tags,start,end):
    sid=j['source_id']; checksum=digest(p)
    with equipment_connection(sid) as c:
        c.execute("CREATE TABLE IF NOT EXISTS history_rc2_ledger(job VARCHAR, checksum VARCHAR, rows BIGINT, inserted BIGINT, skipped BIGINT, conflicts BIGINT, PRIMARY KEY(job,checksum))")
        c.execute("CREATE TABLE IF NOT EXISTS history_rc2_conflicts(job VARCHAR, checksum VARCHAR, sample_timestamp TIMESTAMP, incoming JSON, existing JSON)")
        prior=c.execute("SELECT rows,inserted,skipped,conflicts FROM history_rc2_ledger WHERE job=? AND checksum=?",[j['id'],checksum]).fetchone()
        if prior: return
        c.execute('BEGIN')
        try:
            c.execute('CREATE OR REPLACE TEMP TABLE history_input AS SELECT * FROM read_parquet(?)',[str(p)])
            cols={r[1]:r[2] for r in c.execute("PRAGMA table_info('process_samples')").fetchall()}
            actual=[r[1] for r in c.execute("PRAGMA table_info('history_input')").fetchall()]
            if set(actual)!=set(['sample_timestamp']+tags): raise ValueError('Schema staging divergente')
            if c.execute("SELECT count(*) FROM history_input WHERE sample_timestamp IS NULL OR sample_timestamp<? OR sample_timestamp>=?",[start,end]).fetchone()[0]: raise ValueError('Timestamp inválido no staging')
            n=c.execute('SELECT count(*) FROM history_input').fetchone()[0]
            if not tags or any(t not in cols or '_quality' in t.lower() for t in tags): raise ValueError('Tags inválidas')
            types={'DOUBLE','VARCHAR','BIGINT','UBIGINT','HUGEINT','INTEGER','BOOLEAN','FLOAT','SMALLINT','UTINYINT'}
            if any(cols[t] not in types for t in tags): raise ValueError('Tipo não suportado')
            checks=[f'count(*) FILTER (WHERE {qi(t)} IS NOT NULL AND TRY_CAST({qi(t)} AS {cols[t]}) IS NULL)' for t in tags]
            if any(c.execute('SELECT '+','.join(checks)+' FROM history_input').fetchone()): raise ValueError('Conversão inválida')
            projection=','.join(f'CAST({qi(t)} AS {cols[t]}) AS {qi(t)}' for t in tags)
            c.execute('CREATE OR REPLACE TEMP TABLE history_unique AS SELECT DISTINCT sample_timestamp,'+projection+' FROM history_input')
            c.execute('CREATE OR REPLACE TEMP TABLE history_ambiguous AS SELECT sample_timestamp FROM history_unique GROUP BY 1 HAVING count(*)>1')
            diff=' OR '.join(f'p.{qi(t)} IS DISTINCT FROM h.{qi(t)}' for t in tags)
            c.execute('CREATE OR REPLACE TEMP TABLE history_bad AS SELECT sample_timestamp FROM history_ambiguous UNION SELECT h.sample_timestamp FROM history_unique h JOIN process_samples p USING(sample_timestamp) WHERE p.quality_status=\'VALID\' AND ('+diff+')')
            c.execute("INSERT INTO history_rc2_conflicts SELECT ?,?,h.sample_timestamp,to_json(h),to_json(p) FROM history_unique h JOIN history_bad b USING(sample_timestamp) LEFT JOIN process_samples p USING(sample_timestamp)",[j['id'],checksum])
            # A conflict discovered in a later batch is retained; prior data is never overwritten.
            conflicts=c.execute('SELECT count(*) FROM history_input WHERE sample_timestamp IN (SELECT sample_timestamp FROM history_bad)').fetchone()[0]
            fields=['event_key','source_timestamp','sample_timestamp','quality_status','received_at']+tags
            vals=["'HISTORICAL:' || CAST(? AS VARCHAR) || ':' || CAST(h.sample_timestamp AS VARCHAR)",'CAST(h.sample_timestamp AS VARCHAR)','h.sample_timestamp',"'VALID'",'now()']+['h.'+qi(t) for t in tags]
            predicate='NOT EXISTS (SELECT 1 FROM history_bad b WHERE b.sample_timestamp=h.sample_timestamp) AND NOT EXISTS (SELECT 1 FROM process_samples p WHERE p.sample_timestamp=h.sample_timestamp AND (p.quality_status=\'VALID\' OR starts_with(p.event_key,\'HISTORICAL:\')))'
            inserted=c.execute('SELECT count(*) FROM history_unique h WHERE '+predicate).fetchone()[0]
            c.execute('INSERT INTO process_samples ('+','.join(map(qi,fields))+') SELECT '+','.join(vals)+' FROM history_unique h WHERE '+predicate,[sid])
            c.execute('INSERT INTO history_rc2_ledger VALUES (?,?,?,?,?,?)',[j['id'],checksum,n,inserted,n-inserted-conflicts,conflicts])
            c.execute('COMMIT')
        except Exception:
            c.execute('ROLLBACK'); raise

def totals(j):
    with equipment_connection(j['source_id']) as c:
        r=c.execute('SELECT count(*),coalesce(sum(rows),0),coalesce(sum(inserted),0),coalesce(sum(skipped),0),coalesce(sum(conflicts),0) FROM history_rc2_ledger WHERE job=?',[j['id']]).fetchone()
    j.update(chunk=r[0],published=r[1],inserted=r[2],skipped=r[3],conflicts=r[4]); save(j)

def run(j):
    global ACTIVE
    ACTIVE=j['id']
    if not j.get('rc2_scan_complete') and not j.get('rc2_initialized') and (j.get('chunk',0) or j.get('inserted',0)):
        j.update(status='failed',error='Migração de tarefa parcialmente publicada RC1 exige revisão manual'); save(j); return
    j['rc2_initialized']=True
    sid=j['source_id']; src=source(sid)
    start=datetime.fromisoformat(j['start']); end=datetime.fromisoformat(j['end'])
    folder=ROOT/j['id']; folder.mkdir(exist_ok=True)
    j.update(status='running',error=None,work_phase='validation',phase='validation')
    save(j)
    try:
        check(j); boundary(sid,src['timestamp_column'],end)
        with equipment_connection(sid) as c:
            allowed={r[0] for r in c.execute('SELECT tag_name FROM signal_mapping WHERE is_analytical').fetchall()}
        # Never delete legacy or interrupted staging. Each new scan has unique file names.
        files=sorted(folder.glob('*.parquet'))
        with duckdb.connect(':memory:',config={'threads':'1','memory_limit':'256MB'}) as stage:
            for p in files:
                j['work_phase']='recovery'; j['recovery_files_total']=len(files); check(j)
                tags=[r[0] for r in stage.execute('DESCRIBE SELECT * FROM read_parquet(?)',[str(p)]).fetchall() if r[0]!='sample_timestamp']
                if not set(tags)<=allowed: raise ValueError('Staging contém tags fora do catálogo')
                publish(j,p,tags,start,end); totals(j)
        if not j.get('rc2_scan_complete'):
            j.update(work_phase='extraction',scan_rows=0,estimated_rows=int((end-start).total_seconds()),rate=0); save(j)
            check(j)
            attempt=uuid.uuid4().hex
            with connect(src) as sql:
                cur=sql.cursor(); cur.execute('SET LOCK_TIMEOUT 3000'); cur.execute('SET DEADLOCK_PRIORITY LOW')
                names=[r[0] for r in cur.execute('SELECT name FROM sys.columns WHERE object_id=OBJECT_ID(?) ORDER BY column_id',src['schema']+'.'+src['table']).fetchall()]
                stamp=next(n for n in names if n.lower()==src['timestamp_column'].lower())
                tags=[n for n in names if n in allowed and '_quality' not in n.lower() and n!=stamp]
                if not tags: raise ValueError('Catálogo vazio')
                cur.execute('SELECT '+','.join(map(sqlid,[stamp]+tags))+' FROM '+sqlid(src['schema'])+'.'+sqlid(src['table'])+' WHERE '+sqlid(stamp)+' >= ? AND '+sqlid(stamp)+' < ? OPTION (MAXDOP 1)',start,end)
                t=time.monotonic(); i=0
                while True:
                    j['work_phase']='extraction'; check(j)
                    size=500 if j['resources']['ram']<4*1024**3 else 2000
                    rows=cur.fetchmany(size)
                    if not rows: break
                    frame=pd.DataFrame.from_records([(r[0],*[None if v is None else ('1' if v is True else '0' if v is False else str(v)) for v in r[1:]]) for r in rows],columns=['sample_timestamp']+tags)
                    for tag in tags: frame[tag]=frame[tag].astype('string')
                    p=folder/f'rc2_{attempt}_{i:08d}.parquet'; tmp=p.with_suffix('.tmp')
                    with duckdb.connect(':memory:',config={'threads':'1','memory_limit':'256MB'}) as stage:
                        stage.register('batch',frame); stage.execute('COPY batch TO '+engine.lit(tmp)+' (FORMAT PARQUET, COMPRESSION ZSTD)')
                    n=len(rows); tmp.replace(p); del frame,rows
                    j['scan_rows']+=n; j['rate']=round(j['scan_rows']/max(.1,time.monotonic()-t),1); save(j)
                    j['work_phase']='publication'; check(j); publish(j,p,tags,start,end); totals(j); i+=1
                    STOP.wait(.1)
            j['rc2_scan_complete']=True; save(j)
        j.update(status='completed',phase='completed',error=None); save(j)
    except InterruptedError:
        with LOCK:
            current=next(x for x in jobs() if x['id']==j['id'])
            j['status']=current['status'] if current['status'] in ('paused','cancelled') else 'queued'; save(j)
    except Exception as e:
        logging.exception('Historical RC2 %s',j['id']); j.update(status='failed',error=str(e)); save(j)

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
            if existing['source_id']==sid and existing['status'] in ('queued','running','paused') and datetime.fromisoformat(existing['start'])<body.end and datetime.fromisoformat(existing['end'])>body.start:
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
