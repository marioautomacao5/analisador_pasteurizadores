"""Materialização incremental isolada por equipamento; executada na fila do Manager."""
import os
import json
import logging
import threading
from contextlib import contextmanager
from time import perf_counter
import duckdb
from central_service import config
from processing.signal_mapping import create_signal_mapping_table
from processing.process_samples import CONTROL_COLUMNS, quote_identifier as qi, quote_sql_string as qs
from analytics.schema import create_analytics_schema

ROOT = config.ROOT / os.getenv('CENTRAL_ANALYTICS_PATH','data/equipment_analytics')
BATCH = max(1, int(os.getenv("ANALYTICS_BATCH_SIZE", "500")))

def source_path(source):
    if source not in {s['source_id'] for s in config.SOURCES}:
        raise ValueError('Equipamento desconhecido')
    ROOT.mkdir(parents=True, exist_ok=True)
    return ROOT / (source + '.duckdb')

def initialize(c):
    create_signal_mapping_table(c)
    c.execute('''CREATE TABLE IF NOT EXISTS process_samples(event_key VARCHAR PRIMARY KEY,
        source_start_lsn BLOB, source_seqval BLOB, source_operation UTINYINT,
        received_at TIMESTAMP, source_timestamp VARCHAR, sample_timestamp TIMESTAMP,
        quality_status VARCHAR, processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    create_analytics_schema(c)

_locks = {s["source_id"]: threading.RLock() for s in config.SOURCES}

def source_lock(source):
    return _locks[source]

@contextmanager
def equipment_connection(source):
    start = perf_counter()
    with source_lock(source):
        waited = perf_counter() - start
        started = perf_counter()
        c = duckdb.connect(str(source_path(source)), config={
            'threads': '1', 'memory_limit': os.getenv('CENTRAL_ANALYTICS_MEMORY_LIMIT','2GB'), 'preserve_insertion_order': 'false'
        })
        try:
            initialize(c)
            yield c
        finally:
            c.close()
            elapsed = perf_counter() - started
            if waited > 1 or elapsed > 2:
                logging.warning('Analytics %s wait=%.3fs execution=%.3fs', source, waited, elapsed)

def fetch_batch(raw, source):
    started = perf_counter()

    keys = raw.execute(
        """SELECT event_key
           FROM analytics_pending
           WHERE source_id=?
           ORDER BY received_at,event_key
           LIMIT ?""",
        [source,BATCH]
    ).fetchall()

    if not keys:
        return []

    elapsed = perf_counter() - started
    if elapsed > 0.5:
        logging.warning(
            "PERF pending.select %s rows=%d elapsed=%.3fs",
            source,len(keys),elapsed
        )

    started = perf_counter()

    query = """
        SELECT event_key,start_lsn,seqval,operation,
               received_at,payload
        FROM cdc_events
        WHERE event_key=?
    """

    result = []

    for (key,) in keys:
        row = raw.execute(query,[key]).fetchone()

        if row is None:
            raise RuntimeError(
                "Evento pendente ausente no RAW: " + key
            )

        result.append(row)

    elapsed = perf_counter() - started

    logging.info(
        "PERF raw.point_lookup %s rows=%d elapsed=%.3fs",
        source,len(result),elapsed
    )

    if elapsed > 0.5:
        logging.warning(
            "PERF raw.payload %s rows=%d elapsed=%.3fs",
            source,len(result),elapsed
        )

    return result


def reconcile_historical(c, tags, internal, expr):
    # Called inside the existing equipment transaction, under the same source lock.
    c.execute("CREATE TABLE IF NOT EXISTS history_cdc_reconciliation(historical_key VARCHAR, cdc_key VARCHAR, sample_timestamp TIMESTAMP, historical JSON, incoming JSON, divergent BOOLEAN, PRIMARY KEY(historical_key,cdc_key))")
    c.execute("CREATE OR REPLACE TEMP TABLE rc21_cdc_incoming AS SELECT "+','.join(e+' AS '+qi(n) for e,n in zip(expr,CONTROL_COLUMNS+[t for t,_ in tags]))+" FROM wide_batch")
    diff=' OR '.join('p.'+qi(t)+' IS DISTINCT FROM i.'+qi(t) for t,_ in tags) or 'false'
    c.execute("INSERT INTO history_cdc_reconciliation SELECT p.event_key,i.event_key,p.sample_timestamp,to_json(p),to_json(i),"+diff+" FROM process_samples p JOIN rc21_cdc_incoming i USING(sample_timestamp) WHERE starts_with(p.event_key,'HISTORICAL:') AND p.quality_status='VALID' AND i.quality_status='VALID' ON CONFLICT DO NOTHING")
    c.execute("UPDATE process_samples SET quality_status='HISTORICAL_SUPERSEDED' WHERE event_key IN (SELECT historical_key FROM history_cdc_reconciliation r JOIN rc21_cdc_incoming i ON r.cdc_key=i.event_key)")


def materialize_batch(source, rows):
    if not rows: return
    with equipment_connection(source) as c:
        c.execute('BEGIN')
        try:
            c.execute('CREATE TEMP TABLE incoming(event_key VARCHAR,start_lsn BLOB,seqval BLOB,operation UTINYINT,received_at TIMESTAMP,payload JSON)')
            # DataFrame registration avoids per-row DuckDB inserts.
            import pandas as pd
            frame=pd.DataFrame([(r[0],bytes(r[1]),bytes(r[2]),*r[3:]) for r in rows],columns=['event_key','start_lsn','seqval','operation','received_at','payload'])
            c.register('incoming_frame',frame)
            c.execute('INSERT INTO incoming SELECT * FROM incoming_frame')
            c.unregister('incoming_frame')
            inventory=c.execute('SELECT j.key,list(DISTINCT j.type) FROM incoming e,json_each(e.payload) j GROUP BY j.key').fetchall()
            columns={r[1].lower():(r[1],r[2]) for r in c.execute("PRAGMA table_info('process_samples')").fetchall()}
            mapping={r[0]:(r[1],r[2]) for r in c.execute("SELECT tag_name,data_type,source_json_types FROM signal_mapping").fetchall()}
            tags=[]
            reserved={x.lower() for x in CONTROL_COLUMNS+['processed_at']}
            for tag,types in inventory:
                if tag.lower() in reserved or "_quality" in tag.lower(): continue
                types=set(types)-{'NULL'}
                dtype='DOUBLE' if types <= {'DOUBLE','BIGINT','UBIGINT','BOOLEAN'} else 'VARCHAR'
                if tag.lower() in columns:
                    actual,old=columns[tag.lower()]
                    if actual!=tag: raise ValueError('Tags diferem apenas por maiúsculas: '+tag)
                    # Preserve existing numeric types unless incoming data needs promotion.
                    if not types: dtype=old
                    if old != dtype and old != 'VARCHAR':
                        c.execute(f'ALTER TABLE process_samples ALTER COLUMN {qi(tag)} TYPE {dtype}')
                    elif old=='VARCHAR': dtype=old
                else:
                    c.execute(f'ALTER TABLE process_samples ADD COLUMN {qi(tag)} {dtype}')
                    columns[tag.lower()]=(tag,dtype)
                if mapping.get(tag) != (dtype,','.join(sorted(types))):
                    c.execute('''INSERT INTO signal_mapping(tag_name,data_type,source_json_types,is_analytical,source,updated_at)
                    VALUES (?,?,?,?,?,now()) ON CONFLICT(tag_name) DO UPDATE SET data_type=excluded.data_type,
                    source_json_types=excluded.source_json_types,updated_at=excluded.updated_at''',
                    [tag,dtype,','.join(sorted(types)),not tag.lower().endswith('_quality') and tag.lower()!=next(x for x in config.SOURCES if x['source_id']==source)['timestamp_column'].lower(),source])
                tags.append((tag,dtype))
            # Deduplicate narrow keys before constructing the wide sample frame.
            accepted = {r[0] for r in c.execute("""SELECT e.event_key FROM incoming e
                ANTI JOIN process_samples p ON p.event_key=e.event_key
                ANTI JOIN process_samples legacy ON legacy.source_start_lsn=e.start_lsn
                    AND legacy.source_seqval=e.seqval AND legacy.source_operation=e.operation""").fetchall()}
            configured_stamp=next(x for x in config.SOURCES if x['source_id']==source)['timestamp_column']
            stamp_tag=next((t for t,_ in inventory if t.lower()==configured_stamp.lower()),configured_stamp)
            def scalar(v):
                if v is None: return None
                if isinstance(v,str): return v
                return json.dumps(v,ensure_ascii=False,separators=(',',':'))
            records=[]
            for r in rows:
                if r[0] not in accepted: continue
                payload=json.loads(r[5])
                values=[r[0],bytes(r[1]),bytes(r[2]),r[3],r[4],scalar(payload.get(stamp_tag))]
                for tag,dtype in tags:
                    v=payload.get(tag)
                    values.append(('1' if v else '0') if dtype=='DOUBLE' and isinstance(v,bool) else scalar(v))
                records.append(values)
            if records:
                # Parse each JSON object once, not once per signal/expression.
                # Internal names avoid collisions with actual signal names.
                internal=[f'v{i}' for i in range(6+len(tags))]
                wide=pd.DataFrame(records,columns=internal)
                c.register('wide_batch',wide)
                try:
                    stamp='TRY_CAST(v5 AS TIMESTAMP)'
                    expr=['v0','v1','v2','v3','v4','CAST(v5 AS VARCHAR)',stamp,
                          f"CASE WHEN {stamp} IS NULL THEN 'INVALID_TIMESTAMP' ELSE 'VALID' END"]
                    for i,(_,dtype) in enumerate(tags,6):
                        expr.append(f'TRY_CAST(v{i} AS {dtype})')
                    names=','.join(qi(x) for x in CONTROL_COLUMNS+[t for t,_ in tags])
                    reconcile_historical(c, tags, internal, expr)
                    c.execute(f"INSERT INTO process_samples ({names}) SELECT {','.join(expr)} FROM wide_batch ON CONFLICT DO NOTHING")
                finally:
                    c.unregister('wide_batch')
            c.execute('COMMIT')
        except Exception:
            c.execute('ROLLBACK'); raise

def mark_batch(raw, rows):
    import pandas as pd

    raw.register(
        "processed_batch",
        pd.DataFrame({"event_key":[r[0] for r in rows]})
    )

    try:
        raw.execute("BEGIN")
        try:
            started = perf_counter()
            raw.execute("""
                INSERT INTO analytics_processed
                SELECT event_key FROM processed_batch
                ON CONFLICT DO NOTHING
            """)
            elapsed = perf_counter() - started
            if elapsed > 0.5:
                logging.warning(
                    "PERF processed.insert rows=%d elapsed=%.3fs",
                    len(rows), elapsed
                )

            started = perf_counter()
            raw.execute("""
                DELETE FROM analytics_pending
                WHERE event_key IN (
                    SELECT event_key FROM processed_batch
                )
            """)
            elapsed = perf_counter() - started
            if elapsed > 0.5:
                logging.warning(
                    "PERF pending.delete rows=%d elapsed=%.3fs",
                    len(rows), elapsed
                )

            started = perf_counter()
            raw.execute("COMMIT")
            elapsed = perf_counter() - started
            if elapsed > 0.5:
                logging.warning(
                    "PERF mark.commit rows=%d elapsed=%.3fs",
                    len(rows), elapsed
                )
        except Exception:
            raw.execute("ROLLBACK")
            raise
    finally:
        raw.unregister("processed_batch")

    return len(rows)


class Processor:
    def __init__(self,manager):
        self.manager=manager; self.stop=threading.Event(); self.thread=threading.Thread(target=self.run,daemon=True)
    def start(self): self.thread.start()
    def close(self): self.stop.set(); self.thread.join()
    def run(self):
        while not self.stop.is_set():
            count=0
            for s in config.SOURCES:
                if self.stop.is_set(): break
                try:
                    source=s['source_id']
                    started=perf_counter()
                    rows=self.manager.call(
                        lambda c:fetch_batch(c,source),
                        name=f"analytics.fetch.{source}"
                    )
                    if rows:
                        materialize_batch(source,rows)
                        count+=self.manager.call(
                            lambda c:mark_batch(c,rows),
                            name=f"analytics.mark.{source}"
                        )
                        logging.info('Analytics %s rows=%d elapsed=%.3fs',source,len(rows),perf_counter()-started)
                except Exception: logging.exception('Processamento %s',s['source_id'])
            self.stop.wait(0.2 if count else 5)
