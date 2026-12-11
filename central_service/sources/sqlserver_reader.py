import os,re
import pyodbc
pyodbc.pooling=False
from contextlib import contextmanager

def quote(v): return "{"+v.replace("}","}}")+"}"

@contextmanager
def connect(source):
    sid=source["source_id"]
    user=os.getenv("SQL_USER_"+sid) or os.getenv("SQL_USER","")
    pwd=os.getenv("SQL_PASSWORD_"+sid) or os.getenv("SQL_PASSWORD","")
    if not user or not pwd: raise ValueError("Credenciais ausentes para "+sid)
    fields={"DRIVER":os.getenv("SQL_DRIVER","ODBC Driver 18 for SQL Server"),"SERVER":os.environ[source.get("server_env", "SQL_SERVER")],"DATABASE":source["database"],"UID":user,"PWD":pwd,"Encrypt":"yes","TrustServerCertificate":"yes"}
    c=pyodbc.connect(";".join(k+"="+quote(v) for k,v in fields.items()),autocommit=True,timeout=15)
    c.timeout=30
    try: yield c
    finally: c.close()

def acquire(manager,source,batch,stop):
    s,k=source["source_id"],source["capture_instance"]
    if not re.fullmatch(r"[A-Za-z0-9_]+",k): raise ValueError("Capture instance inválida")
    with connect(source) as c:
        cur=c.cursor()
        lo,hi=cur.execute("SELECT sys.fn_cdc_get_min_lsn(?),sys.fn_cdc_get_max_lsn()",k).fetchone()
        lo,hi=bytes(lo),bytes(hi)
        if not any(lo) or lo>hi: raise RuntimeError("Limites CDC inválidos")
        last=manager.checkpoint(s,k)
        if last is not None and last>hi: raise RuntimeError("Checkpoint à frente do CDC")
        if last==hi: return
        start=lo if last is None else bytes(cur.execute("SELECT sys.fn_cdc_increment_lsn(?)",last).fetchone()[0])
        if start<lo: raise RuntimeError("Janela CDC perdida")
        if start>hi: return
        cur.execute(f"SELECT * FROM cdc.fn_cdc_get_all_changes_{k}(?,?,'all') ORDER BY __$start_lsn,__$seqval,__$operation",start,hi)
        names=[x[0] for x in cur.description]
        while not stop.is_set():
            rows=cur.fetchmany(batch)
            if not rows:
                manager.save(s,k,hi)
                return
            manager.ingest(s,k,[{n:v for n,v in zip(names,r) if "_quality" not in n.lower()} for r in rows])
