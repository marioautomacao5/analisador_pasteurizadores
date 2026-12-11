"""Bounded display-only queries; legacy analytical operations unchanged."""
from services.catalog import catalog
from services.derived_catalog import prepare, qi

def trend_values(c, signals, start, end, limit=50000):
    if not isinstance(signals,list) or not 1<=len(signals)<=10 or len(set(signals))!=len(signals):
        raise ValueError('Selecione 1 a 10 sinais distintos')
    if start>=end or not 1000<=int(limit)<=100000:
        raise ValueError('Período ou limite inválido')
    limit=int(limit)
    if not set(signals)<= {r['tag_name'] for r in catalog(c)}:
        raise ValueError('Sinal desconhecido')
    prepare(c,set(signals))
    fields=','.join(f'TRY_CAST({qi(s)} AS DOUBLE) AS v{i}' for i,s in enumerate(signals))
    # One bounded temporal projection, with deterministic ordering and extrema per bucket.
    c.execute('CREATE TEMP TABLE trend_input AS SELECT sample_timestamp,event_key,'+fields+" FROM analytical_samples WHERE quality_status='VALID' AND sample_timestamp>=? AND sample_timestamp<=?",[start,end])
    total=c.execute('SELECT count(*) FROM trend_input').fetchone()[0]
    result={}
    for i,s in enumerate(signals):
        v=f'v{i}'
        if total<=limit:
            frame=c.execute(f'SELECT sample_timestamp,{v} AS value FROM trend_input ORDER BY sample_timestamp,event_key').df()
        else:
            # Four representatives per temporal bucket: first, last, min, max.
            buckets=max(1,limit//4)
            frame=c.execute(f"""WITH b AS (SELECT *,least(?-1,greatest(0,floor(epoch(sample_timestamp-CAST(? AS TIMESTAMP))*?/epoch(CAST(? AS TIMESTAMP)-CAST(? AS TIMESTAMP))))) AS bucket FROM trend_input),
            ranked AS (SELECT sample_timestamp,event_key,{v},
            row_number() OVER(PARTITION BY bucket ORDER BY sample_timestamp,event_key) AS a,
            row_number() OVER(PARTITION BY bucket ORDER BY sample_timestamp DESC,event_key DESC) AS z,
            row_number() OVER(PARTITION BY bucket ORDER BY {v} ASC NULLS LAST,sample_timestamp,event_key) AS lo,
            row_number() OVER(PARTITION BY bucket ORDER BY {v} DESC NULLS LAST,sample_timestamp,event_key) AS hi FROM b)
            SELECT sample_timestamp,{v} AS value FROM ranked WHERE a=1 OR z=1 OR lo=1 OR hi=1 ORDER BY sample_timestamp,event_key""",[buckets,start,buckets,end,start]).df()
        result[s]={'frame':frame,'reduced':total>limit,'total':total}
    return result
