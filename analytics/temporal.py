"""Retrospective complete-capsule duration predicates; no writes."""
import math
from datetime import datetime

def number(x, name):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or x<0:
        raise ValueError(name+' deve ser numérico, finito e não negativo')
    return float(x)

def duration_sql(e, available, start, end):
    from analytics.conditions import _build_expression
    def nested(x):
        return isinstance(x,dict) and (x.get('operator')=='duration_filter' or any(nested(v) for v in x.values())) or isinstance(x,list) and any(nested(v) for v in x)
    base=e.get('condition')
    if nested(base): raise ValueError('Filtro temporal aninhado não suportado')
    sql, params=_build_expression(base,available)
    gap=number(e.get('max_gap_seconds',3),'Lacuna máxima')
    if gap<=0: raise ValueError('Lacuna máxima deve ser positiva')
    mode=e.get('mode','fixed'); op=e.get('comparison','greater_equal')
    ops={'greater_equal':'>=','greater_than':'>','less_equal':'<=','less_than':'<','between':'BETWEEN','outside':'NOT BETWEEN'}
    if op not in ops: raise ValueError('Comparação inválida')
    lo=number(e.get('minimum',0),'Limite'); hi=number(e.get('maximum',lo),'Limite superior')
    if op in ('between','outside') and hi<lo: raise ValueError('Limites invertidos')
    ref=''; refparams=[]; ranges=[]; rp=[]
    if start is not None and end is not None:
        ranges.append('(sample_timestamp>=? AND sample_timestamp<=?)'); rp.extend([start,end])
    if mode!='fixed':
        if mode not in ('mean','median','percentile'): raise ValueError('Referência inválida')
        a=datetime.fromisoformat(e['reference_start']); b=datetime.fromisoformat(e['reference_end'])
        if a>=b or a.tzinfo or b.tzinfo: raise ValueError('Período de referência inválido')
        if ranges: ranges.append('(sample_timestamp>=? AND sample_timestamp<=?)'); rp.extend([a,b])
        q=number(e.get('percentile',0.5),'Percentil')
        if q>1: raise ValueError('Percentil deve estar entre 0 e 1')
        agg={'mean':'avg(duration)','median':'median(duration)','percentile':f'quantile_cont(duration,{q})'}[mode]
        ref=f', reference AS (SELECT CASE WHEN count(*)>=3 THEN {agg} END AS baseline FROM complete WHERE first_t>=? AND next_t<=?)'
        refparams=[a,b]
    where=' AND ('+' OR '.join(ranges)+')' if ranges else ''
    threshold='?' if mode=='fixed' else '(SELECT baseline FROM reference)*?'
    pred=f'duration {ops[op]} {threshold}'
    vals=[lo]
    if op in ('between','outside'): pred+=' AND '+threshold; vals.append(hi)
    query=f"""event_key IN (WITH raw AS (
      SELECT sample_timestamp AS t, CASE WHEN count(*)=1 AND count(*) FILTER(WHERE quality_status='VALID')=1 THEN bool_and(({sql})) ELSE NULL END AS state
      FROM analytical_samples WHERE sample_timestamp IS NOT NULL {where} GROUP BY 1
    ), neighbors AS (SELECT *,lag(t) OVER w AS pt,lag(state) OVER w AS ps,lead(t) OVER w AS nt,lead(state) OVER w AS ns FROM raw WINDOW w AS (ORDER BY t)),
    marked AS (SELECT *,CASE WHEN state IS DISTINCT FROM ps OR pt IS NULL OR epoch(t-pt)>? THEN 1 ELSE 0 END AS cut FROM neighbors),
    grouped AS (SELECT *,sum(cut) OVER(ORDER BY t ROWS UNBOUNDED PRECEDING) AS grp FROM marked),
    runs AS (SELECT grp,min(t) AS first_t,max(t) AS last_t,first(pt ORDER BY t) AS prev_t,first(ps ORDER BY t) AS prev_state,last(nt ORDER BY t) AS next_t,last(ns ORDER BY t) AS next_state FROM grouped WHERE state IS TRUE GROUP BY grp),
    complete AS (SELECT *,epoch(next_t-first_t) AS duration FROM runs WHERE prev_state IS FALSE AND next_state IS FALSE AND epoch(first_t-prev_t)<=? AND epoch(next_t-last_t)<=?) {ref},
    selected AS (SELECT first_t,last_t FROM complete WHERE {pred})
    SELECT a.event_key FROM analytical_samples a JOIN selected s ON a.sample_timestamp BETWEEN s.first_t AND s.last_t WHERE a.quality_status='VALID')"""
    return query,params+rp+[gap,gap,gap]+refparams+vals
