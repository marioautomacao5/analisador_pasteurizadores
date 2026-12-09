"""Durable pending queue; bootstrap before acquisition starts."""
import logging
from time import monotonic


def initialize(c, progress=lambda **kw: None, stop=None):
    c.execute('CREATE TABLE IF NOT EXISTS analytics_processed(event_key VARCHAR PRIMARY KEY)')
    c.execute('CREATE TABLE IF NOT EXISTS analytics_pending(event_key VARCHAR PRIMARY KEY, source_id VARCHAR NOT NULL, received_at TIMESTAMP NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS rc2_migration(version INTEGER PRIMARY KEY, completed BOOLEAN NOT NULL)')
    if c.execute('SELECT completed FROM rc2_migration WHERE version=1').fetchone() == (True,):
        progress(phase='complete', percent=100, eta_seconds=0)
        return
    c.execute('CREATE TABLE IF NOT EXISTS rc21_progress(id INTEGER PRIMARY KEY, cursor BIGINT, examined BIGINT)')
    cursor, examined = c.execute('SELECT cursor, examined FROM rc21_progress WHERE id=1').fetchone() or (-1, 0)
    total = c.execute('SELECT count(*) FROM cdc_events WHERE operation IN (2,4)').fetchone()[0]
    initial = examined
    started = monotonic()
    last_log = 0
    while True:
        elapsed = monotonic()-started
        rate = (examined-initial)/max(elapsed, .001)
        eta = round(max(0,total-examined)/rate) if rate else None
        state = dict(phase='migration', examined=examined, total=total, percent=round(100*examined/max(total,1),2), eta_seconds=eta)
        progress(**state)
        if monotonic()-last_log >= 10:
            logging.warning('RC2 migration %s/%s (%.2f%%), ETA=%s s',examined,total,state['percent'],eta)
            last_log=monotonic()
        if stop is not None and stop.is_set():
            raise InterruptedError('Migração interrompida; progresso preservado')
        rows = c.execute('SELECT rowid,event_key,source_id,received_at FROM cdc_events WHERE rowid>? AND operation IN (2,4) ORDER BY rowid LIMIT 2000', [cursor]).fetchall()
        c.execute('BEGIN')
        try:
            if rows:
                enqueue(c, [(r[1],r[2],r[3]) for r in rows])
                cursor=rows[-1][0]; examined+=len(rows)
                c.execute('INSERT INTO rc21_progress VALUES (1,?,?) ON CONFLICT(id) DO UPDATE SET cursor=excluded.cursor, examined=excluded.examined',[cursor,examined])
            else:
                if examined != total:
                    raise RuntimeError('Contagem de migração divergente; verificar banco antes de continuar')
                c.execute('INSERT INTO rc2_migration VALUES (1,true) ON CONFLICT(version) DO UPDATE SET completed=true')
            c.execute('COMMIT')
        except Exception:
            c.execute('ROLLBACK'); raise
        if not rows: break
    progress(phase='complete', examined=examined, total=total, percent=100, eta_seconds=0)


def enqueue(c, rows):
    if not rows:
        return
    # Bounded key lookup, not a join with the entire historical ledger.
    keys = [r[0] for r in rows]
    done = set()
    for i in range(0,len(keys),500):
        chunk=keys[i:i+500]
        done.update(r[0] for r in c.execute('SELECT event_key FROM analytics_processed WHERE event_key IN ('+','.join('?' for _ in chunk)+')',chunk).fetchall())
    pending=[r for r in rows if r[0] not in done]
    if pending:
        c.executemany('INSERT INTO analytics_pending VALUES (?,?,?) ON CONFLICT DO NOTHING',pending)
