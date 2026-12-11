"""Presentation only: selectors retain their original IDs."""
from collections import Counter
import pandas as pd

def rows(data):
    return data.to_dict('records') if isinstance(data, pd.DataFrame) else data

def text(value):
    return '' if value is None or pd.isna(value) else str(value).strip()

def date(value):
    return pd.Timestamp(value).strftime('%d/%m/%Y %H:%M:%S') if text(value) else ''

def mapping(data, key, render):
    labels = {r[key]: render(r) or str(r[key]) for r in rows(data)}
    counts = Counter(labels.values())
    return {k: f'{v} — {k}' if counts[v] > 1 else v for k,v in labels.items()}

def named(data,key):
    return mapping(data,key,lambda r: ' — '.join(dict.fromkeys(filter(None,[text(r.get('name')),text(r[key])]))))

def signals(data):
    def label(r):
        name=text(r.get('description')); unit=text(r.get('unit')); tag=r['tag_name']
        return ' — '.join(filter(None,[name + (f' [{unit}]' if unit else '') if name else (f'[{unit}]' if unit else ''),tag]))
    return mapping(data,'tag_name',label)

def executions(data, studies):
    names=named(studies,'study_id')
    return mapping(data,'run_id',lambda r: ' | '.join(filter(None,[names.get(r.get('study_id'),text(r.get('study_id'))),date(r.get('started_at'))])))

def capsules(data, studies):
    names=named(studies,'study_id')
    return mapping(data,'capsule_id',lambda r: ' | '.join(filter(None,[names.get(r.get('study_id'),text(r.get('study_id'))),date(r.get('start_timestamp')),date(r.get('end_timestamp'))])))

def derived(data):
    return mapping(data,'run_id',lambda r: ' | '.join(filter(None,[text(r.get('name')) or text(r.get('formula_name')) or text(r.get('formula_id')) or text(r.get('signal_name')) or text(r.get('source_signal')),date(r.get('created_at')) or date(r.get('start_timestamp'))])))

def fmt(labels):
    return lambda x: labels.get(x,str(x))

TYPES={'PRODUCTION_CYCLE':'Ciclo de produção','CIP_CYCLE':'Ciclo CIP','BATCH':'Batelada','PROCESS_STATE':'Estado de processo','CUSTOM':'Personalizado'}
EQUIPMENT={'PET':'PET — Pasteurizador PET', **{f'SIG{i:02}':f'SIG{i:02} — Pasteurizador SIG {i:02}' for i in range(1,4)}}
AGG=dict(zip(['mean','sum','min','max','count','first','last','std','duration'],['Média','Soma','Mínimo','Máximo','Contagem','Primeiro','Último','Desvio padrão','Duração']))


def newest(data,key,field='created_at'):
    """Newest first; unknown dates last, alphabetical ID as stable tie-break."""
    items=sorted(rows(data),key=lambda r: str(r[key]).casefold())
    def stamp(r):
        v=pd.to_datetime(r.get(field),errors='coerce',utc=True)
        return (not pd.isna(v), v.value if not pd.isna(v) else 0)
    return sorted(items,key=stamp,reverse=True)
