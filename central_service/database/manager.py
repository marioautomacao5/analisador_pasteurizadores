import hashlib, json, queue, threading, itertools
from central_service.database.pending import initialize, enqueue
from concurrent.futures import Future
import duckdb
import logging
from time import perf_counter

def event_key(source, capture, lsn, seq, op):
    return hashlib.sha256(json.dumps([source,capture,bytes(lsn).hex(),bytes(seq).hex(),int(op)]).encode()).hexdigest()

class Manager:
    def __init__(self,path,progress=lambda **kw: None,stop=None):
        self.progress=progress
        self.stop=stop
        self.q=queue.PriorityQueue()
        self.sequence=itertools.count()
        self.ready=Future()
        self.lock=threading.Lock()
        self.closed=False
        self.path=path
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()
        self.ready.result()
    def run(self):
        c=None
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            c=duckdb.connect(str(self.path), config={"threads": "1", "memory_limit": "2GB", "preserve_insertion_order": "false"})
            c.execute("""CREATE TABLE IF NOT EXISTS cdc_events(event_key VARCHAR PRIMARY KEY, source_id VARCHAR NOT NULL, capture_instance VARCHAR NOT NULL, start_lsn BLOB, seqval BLOB, operation UTINYINT, update_mask BLOB, payload JSON, received_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
            c.execute("""CREATE TABLE IF NOT EXISTS acquisition_checkpoint(source_id VARCHAR, capture_instance VARCHAR, last_lsn BLOB, updated_at TIMESTAMP, PRIMARY KEY(source_id,capture_instance))""")
            initialize(c,self.progress,self.stop)
            self.ready.set_result(True)
        except Exception as e:
            if c is not None: c.close()
            self.ready.set_exception(e)
            return
        try:
            while True:
                _,_,item=self.q.get()
                if item is None: break
                fn,f,queued,name=item
                started=perf_counter()
                try: f.set_result(fn(c))
                except Exception as e: f.set_exception(e)
                finally:
                    elapsed=perf_counter()-started
                    if elapsed>2 or started-queued>1:
                        logging.warning("RAW %s queue wait=%.3fs execution=%.3fs depth=%d",name,started-queued,elapsed,self.q.qsize())
        finally: c.close()
    def call(self,fn,name=None,priority=10):
        with self.lock:
            if self.closed: raise RuntimeError("Banco encerrado")
            f=Future()
            self.q.put((priority,next(self.sequence),(fn,f,perf_counter(),name or fn.__qualname__)))
        return f.result()
    def checkpoint(self,s,k):
        row=self.call(lambda c:c.execute("SELECT last_lsn FROM acquisition_checkpoint WHERE source_id=? AND capture_instance=?",[s,k]).fetchone(),name="cdc.checkpoint",priority=0)
        return bytes(row[0]) if row else None
    def save(self,s,k,lsn):
        def work(c):
            c.execute("INSERT INTO acquisition_checkpoint VALUES (?,?,?,now()) ON CONFLICT(source_id,capture_instance) DO UPDATE SET last_lsn=excluded.last_lsn,updated_at=excluded.updated_at",[s,k,lsn])
        self.call(work,name="cdc.save",priority=0)
    def ingest(self,s,k,rows):
        records=[]
        for r in rows:
            l,q,o=bytes(r["__$start_lsn"]),bytes(r["__$seqval"]),int(r["__$operation"])
            payload=json.dumps({a:b for a,b in r.items() if not a.startswith("__$")},default=str,ensure_ascii=False,allow_nan=False)
            records.append((event_key(s,k,l,q,o),s,k,l,q,o,r.get("__$update_mask"),payload))
        def work(c):
            c.execute("BEGIN")
            try:
                c.executemany("INSERT INTO cdc_events(event_key,source_id,capture_instance,start_lsn,seqval,operation,update_mask,payload) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",records)
                keys=[r[0] for r in records if r[5] in (2,4)]
                for i in range(0,len(keys),500):
                    chunk=keys[i:i+500]
                    enqueue(c,c.execute("SELECT event_key,source_id,received_at FROM cdc_events WHERE event_key IN ("+",".join("?" for _ in chunk)+")",chunk).fetchall())
                c.execute("COMMIT")
            except Exception:
                c.execute("ROLLBACK")
                raise
        if records: self.call(work,name="cdc.ingest",priority=0)
    def status(self):
        def work(c):
            return {"database":str(self.path),"events":c.execute("SELECT count(*) FROM cdc_events").fetchone()[0],"sources":[dict(source_id=s,events=n) for s,n in c.execute("SELECT source_id,count(*) FROM cdc_events GROUP BY source_id").fetchall()],"checkpoints":[dict(source_id=s,capture_instance=k,last_lsn=l,updated_at=str(t)) for s,k,l,t in c.execute("SELECT source_id,capture_instance,hex(last_lsn),updated_at FROM acquisition_checkpoint").fetchall()]}
        return self.call(work)
    def close(self):
        with self.lock:
            self.closed=True
            self.q.put((999,next(self.sequence),None))
        self.thread.join()
