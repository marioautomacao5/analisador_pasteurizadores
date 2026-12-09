import os, shutil, hashlib, uuid, threading, logging, csv
from pathlib import Path
from datetime import datetime,timedelta
import duckdb, psutil
from central_service import config
from storage import backup
from central_service.analytics_store import source_path

def env(k,d): return os.getenv('CENTRAL_'+k,str(d))
ROOT=(config.ROOT/env('ARCHIVE_PATH','data/archive')).resolve()
BATCH=max(1,min(10000,int(env('ARCHIVE_BATCH_SIZE',1000))))
AUTO=False  # RC2 core: historical archive scans suspended pending bounded implementation
PURGE=False  # RC1.1: intentionally disabled during homologation
BACKUP=env('BACKUP_PATH','')
def lit(x): return "'"+str(x).replace("'","''")+"'"
def sha(p):
    with open(p,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def resources():
    ROOT.mkdir(parents=True,exist_ok=True)
    return dict(timestamp=datetime.now().isoformat(),ram=psutil.virtual_memory().available,cpu=psutil.cpu_percent(interval=.2),rss=psutil.Process().memory_info().rss,free=min(shutil.disk_usage(ROOT).free,shutil.disk_usage(config.PATH.parent).free))
def guard():
    r=resources()
    if r['ram']<float(env('MIN_FREE_RAM_GB',3))*1024**3 or r['cpu']>float(env('MAX_CPU_PERCENT',75)) or r['free']<(float(env('MIN_FREE_DISK_GB',20))+.5)*1024**3: raise RuntimeError('Manutenção adiada: recursos insuficientes')
def init(c):
    c.execute('CREATE TABLE IF NOT EXISTS storage_manifest(id VARCHAR PRIMARY KEY,kind VARCHAR,source_id VARCHAR,path VARCHAR,sha256 VARCHAR,rows BIGINT,purged BOOLEAN DEFAULT false)')
    c.execute('CREATE TABLE IF NOT EXISTS storage_keys(kind VARCHAR,source_id VARCHAR,event_key VARCHAR,PRIMARY KEY(kind,source_id,event_key))')
def status(c):
    init(c); paths=[config.PATH]+[source_path(s['source_id']) for s in config.SOURCES]
    return dict(resources=resources(),profile=env('STORAGE_PROFILE','engineering'),files=[dict(path=str(p),bytes=p.stat().st_size if p.exists() else 0) for p in paths],manifest=c.execute('SELECT * FROM storage_manifest LIMIT 1000').fetchdf().astype(str).to_dict('records'),auto=AUTO,purge=PURGE)
def eligible():
    return '''SELECT e.* FROM cdc_events e JOIN acquisition_checkpoint k ON e.source_id=k.source_id AND e.capture_instance=k.capture_instance WHERE e.source_id=? AND e.received_at<? AND e.start_lsn<=k.last_lsn AND (e.operation IN (1,3) OR EXISTS (SELECT 1 FROM analytics_processed p WHERE p.event_key=e.event_key))'''
def cutoff(kind): return datetime.now()-timedelta(days=max(1,int(env('RAW_RETENTION_DAYS',2) if kind=='raw' else env('ANALYTICS_RETENTION_DAYS',90))))
def verify(c,p,table):
    q='read_parquet('+lit(p)+')'; n=c.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
    if c.execute(f'SELECT count(*) FROM {q}').fetchone()[0]!=n: raise RuntimeError('Contagem divergente')
    for a,b in [(table,q),(q,table)]:
        if c.execute(f'SELECT count(*) FROM (SELECT * FROM {a} EXCEPT ALL SELECT * FROM {b})').fetchone()[0]: raise RuntimeError('Conteúdo divergente')
    return n

# Serialize archive jobs, never hold an equipment lock while calling Manager.
_archive_lock = threading.Lock()

def archive(manager,kind,source,benchmark=False):
    from central_service.analytics_store import equipment_connection
    if kind not in ('raw','analytics') or source not in {s['source_id'] for s in config.SOURCES}:
        raise ValueError('Seleção inválida')
    if kind=="raw": raise RuntimeError("Arquivamento RAW suspenso nesta versão RC2 core")
    with _archive_lock:
        guard()
        import pyarrow  # lossless snapshot transfer
        col='received_at' if kind=='raw' else 'sample_timestamp'
        def snapshot(c):
            init(c)
            c.execute('CREATE TABLE IF NOT EXISTS analytics_processed(event_key VARCHAR PRIMARY KEY)')
            if kind=='analytics':
                return c.execute('SELECT event_key FROM storage_keys WHERE kind=? AND source_id=?',[kind,source]).fetch_arrow_table()
            q='SELECT * FROM cdc_events WHERE source_id=?' if benchmark else eligible()
            args=[source] if benchmark else [source,cutoff(kind)]
            if not benchmark:
                q='SELECT q.* FROM ('+q+') q ANTI JOIN (SELECT event_key FROM storage_keys WHERE kind=? AND source_id=?) a USING(event_key)'
                args += [kind,source]
            return c.execute('SELECT * FROM ('+q+') q ORDER BY '+col+',event_key LIMIT ?',args+[BATCH]).fetch_arrow_table()
        data=manager.call(snapshot)
        if kind=='analytics':
            with equipment_connection(source) as db:
                q='SELECT * FROM process_samples WHERE sample_timestamp IS NOT NULL'; args=[]
                if not benchmark:
                    db.register('archive_keys',data)
                    q+=' AND sample_timestamp<?'; args=[cutoff(kind)]
                    q='SELECT q.* FROM ('+q+') q ANTI JOIN archive_keys USING(event_key)'
                data=db.execute('SELECT * FROM ('+q+') q ORDER BY '+col+',event_key LIMIT ?',args+[BATCH]).fetch_arrow_table()
        with duckdb.connect(':memory:',config={'threads':'1','memory_limit':'512MB'}) as db:
            db.register('snapshot_data',data)
            db.execute('CREATE TEMP TABLE storage_batch AS SELECT * REPLACE (CAST(payload AS JSON) AS payload) FROM snapshot_data' if kind=='raw' else 'CREATE TEMP TABLE storage_batch AS SELECT * FROM snapshot_data')
            day=db.execute('SELECT min('+col+')::DATE FROM storage_batch').fetchone()[0]
            if day is None: return {'rows':0}
            db.execute('DELETE FROM storage_batch WHERE '+col+'::DATE<>?',[day])
            folder=ROOT/('benchmark' if benchmark else kind)/source/day.strftime('%Y/%m/%d'); folder.mkdir(parents=True,exist_ok=True)
            results=[]
            for codec in (['uncompressed','snappy','zstd'] if benchmark else ['zstd']):
                key=uuid.uuid4().hex; p=folder/(key+'.parquet'); tmp=folder/(key+'.partial')
                try:
                    db.execute(f'COPY storage_batch TO {lit(tmp)} (FORMAT PARQUET, COMPRESSION {codec})')
                    n=verify(db,tmp,'storage_batch'); digest=sha(tmp)
                    with tmp.open('rb+') as f: os.fsync(f.fileno())
                    tmp.replace(p)
                    if not benchmark:
                        keys=db.execute('SELECT event_key FROM storage_batch').fetch_arrow_table()
                        def publish(c):
                            c.register('new_storage_keys',keys)
                            try:
                                c.execute('BEGIN')
                                try:
                                    c.execute('INSERT INTO storage_manifest VALUES (?,?,?,?,?,?,false)',[key,kind,source,str(p.relative_to(ROOT)),digest,n])
                                    c.execute('INSERT INTO storage_keys SELECT ?,?,event_key FROM new_storage_keys',[kind,source])
                                    c.execute('COMMIT')
                                except Exception: c.execute('ROLLBACK'); raise
                            finally: c.unregister('new_storage_keys')
                        manager.call(publish)
                    results.append(dict(id=key,rows=n,bytes=p.stat().st_size,codec=codec,path=str(p)))
                finally: tmp.unlink(missing_ok=True)
            return {'rows':n,'files':results}

def purge(c,key):
    guard(); init(c)
    if not PURGE: raise RuntimeError('Exclusão bloqueada: configuração/backup')
    row=c.execute("SELECT source_id,path,sha256,rows,purged FROM storage_manifest WHERE id=? AND kind='raw'",[key]).fetchone()
    if not row: raise ValueError('Lote RAW desconhecido')
    source,path,digest,n,done=row
    if done: return {'deleted':0}
    p=backup.safe(ROOT,path)
    if sha(p)!=digest: raise RuntimeError('Arquivo local inválido')
    if env('ALLOW_PURGE_BEFORE_BACKUP','false').lower()!='true':
        dest=backup.destination()
        if dest is None: raise RuntimeError('Backup indisponível')
        b=backup.safe(dest,path)
        if b.resolve()==p.resolve() or sha(b)!=digest: raise RuntimeError('Backup inválido')
    c.execute('BEGIN')
    try:
        c.execute('CREATE TEMP TABLE storage_purge AS SELECT q.* FROM ('+eligible()+') q SEMI JOIN read_parquet('+lit(p)+') a USING(event_key)',[source,cutoff('raw')])
        if verify(c,p,'storage_purge')!=n: raise RuntimeError('Lote não elegível')
        c.execute('DELETE FROM cdc_events WHERE event_key IN (SELECT event_key FROM storage_purge)'); c.execute('UPDATE storage_manifest SET purged=true WHERE id=?',[key]); c.execute('DROP TABLE storage_purge'); c.execute('COMMIT')
    except Exception: c.execute('ROLLBACK'); raise
    return {'deleted':n}
class Scheduler:
    def __init__(self,m): self.m=m; self.stop=threading.Event(); self.thread=threading.Thread(target=self.run,daemon=True)
    def start(self): self.thread.start()
    def close(self): self.stop.set(); self.thread.join()
    def sync(self,dest):
        def pending(c):
            init(c)
            c.execute('CREATE TABLE IF NOT EXISTS storage_backup_receipts(backup_id VARCHAR,id VARCHAR, PRIMARY KEY(backup_id,id))')
            return c.execute("SELECT m.id,m.path,m.sha256 FROM storage_manifest m ANTI JOIN (SELECT id FROM storage_backup_receipts WHERE backup_id=?) b USING(id) ORDER BY m.path LIMIT 20",[env('BACKUP_ID','')]).fetchall()
        for key,path,digest in self.m.call(pending):
            if self.stop.is_set(): break
            backup.copy_verified(dest,path,backup.safe(ROOT,path),digest,sha)
            self.m.call(lambda c:c.execute('INSERT INTO storage_backup_receipts VALUES (?,?) ON CONFLICT DO NOTHING',[env('BACKUP_ID',''),key]))
    def run(self):
        i=0
        while not self.stop.wait(60):
            try:
                r=resources(); p=config.ROOT/'logs'/'storage_resources.csv'; p.parent.mkdir(exist_ok=True)
                with p.open('a',newline='',encoding='utf8') as f:
                    w=csv.DictWriter(f,fieldnames=list(r));
                    if f.tell()==0: w.writeheader()
                    w.writerow(r)
                if AUTO:
                    s=config.SOURCES[i%len(config.SOURCES)]['source_id']; i+=1
                    started=datetime.now()
                    result=archive(self.m,'raw',s)
                    logging.info('Storage %s rows=%s elapsed=%s',s,result['rows'],datetime.now()-started)
            except Exception as e: logging.info('Storage: %s',e)
            try:
                dest=backup.destination()
                if dest is not None and env('ENABLE_BACKUP','false').lower()=='true':
                    self.sync(dest)
            except Exception as e: logging.info('Storage: %s',e)

def restore_raw(c,key):
    guard(); init(c)
    row=c.execute("SELECT path,sha256,rows FROM storage_manifest WHERE id=? AND kind='raw'",[key]).fetchone()
    if not row: raise ValueError('Lote desconhecido')
    path,digest,n=row; p=backup.safe(ROOT,path)
    if not p.exists():
        dest=backup.destination()
        if dest is None: raise RuntimeError('Histórico indisponível')
        p=backup.safe(dest,path)
    if sha(p)!=digest: raise RuntimeError('Checksum divergente')
    c.execute('BEGIN')
    try:
        c.execute('INSERT INTO cdc_events BY NAME SELECT * FROM read_parquet('+lit(p)+') ON CONFLICT DO NOTHING')
        from central_service.database.pending import enqueue
        restored=c.execute("SELECT event_key,source_id,received_at FROM read_parquet("+lit(p)+") WHERE operation IN (2,4)").fetchall()
        enqueue(c,restored)
        c.execute('CREATE TEMP TABLE restored_check AS SELECT e.* FROM cdc_events e SEMI JOIN read_parquet('+lit(p)+') a USING(event_key)')
        if verify(c,p,'restored_check')!=n: raise RuntimeError('Recuperação divergente')
        c.execute('DROP TABLE restored_check')
        c.execute('UPDATE storage_manifest SET purged=false WHERE id=?',[key]); c.execute('COMMIT')
    except Exception: c.execute('ROLLBACK'); raise
    return {'archive_rows':n}