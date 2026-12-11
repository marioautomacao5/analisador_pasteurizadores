from services.db import require,cols
CONTROL={"event_key","source_start_lsn","source_seqval","source_operation","received_at","source_timestamp","sample_timestamp","quality_status","processed_at"}
def catalog(conn,analytical_only=False):
    require(conn,"signal_mapping","process_samples")
    available=set(cols(conn,"process_samples"))
    where="WHERE is_analytical=TRUE" if analytical_only else ""
    rows=conn.execute(f"SELECT tag_name,data_type,description,unit,process_area,signal_function,engineering_min,engineering_max,is_analytical,validation_status,source FROM signal_mapping {where} ORDER BY lower(tag_name), tag_name").fetchall()
    keys=[x[0] for x in conn.description]
    from services.derived_catalog import inventory
    derived=sorted(inventory(conn), key=lambda r: r["tag_name"].casefold())
    derived.sort(key=lambda r: (r.get("created_at") is not None, r.get("created_at")), reverse=True)
    return [dict(zip(keys,r)) for r in rows if r[0] in available and r[0] not in CONTROL and "_quality" not in r[0].lower()] + derived
def values(conn,signal,start=None,end=None,limit=50000):
    if signal not in {x["tag_name"] for x in catalog(conn)}: raise ValueError("Sinal inexistente ou indisponível.")
    q=f'SELECT sample_timestamp,TRY_CAST("{signal.replace(chr(34),chr(34)*2)}" AS DOUBLE) AS value FROM analytical_samples WHERE sample_timestamp IS NOT NULL AND quality_status=\'VALID\''
    p=[]
    if start is not None: q+=" AND sample_timestamp>=?";p.append(start)
    if end is not None: q+=" AND sample_timestamp<=?";p.append(end)
    q+=" ORDER BY sample_timestamp LIMIT ?";p.append(int(limit))
    return conn.execute(q,p).df()
def period(conn):
    require(conn,"process_samples")
    return conn.execute("SELECT MIN(sample_timestamp),MAX(sample_timestamp),COUNT(*),COUNT(*) FILTER(WHERE quality_status='VALID') FROM process_samples").fetchone()
