"""Multicriteria scoring; no database writes."""
import numpy as np
import pandas as pd
from ui.capsule_alignment import prepare, interpolate

METRICS={'mean':'Média','std':'Desvio padrão','cv':'Coeficiente de variação (%)','mae':'Erro absoluto médio ao alvo','min':'Mínimo','max':'Máximo','integral':'Integral (unidade × s)','condition':'Aderência à Condition (%)','duration':'Duração (s)','event':'Erro do primeiro acionamento (s)'}

def curve(frame,start,end,gap,n=101,step=False):
    t,y=prepare(frame,start,end); duration=(pd.Timestamp(end)-pd.Timestamp(start)).total_seconds()
    if duration<=0 or len(t)<2 or not np.isfinite(y).all() or t[0]>gap or duration-t[-1]>gap or np.any(np.diff(t)>gap):
        raise ValueError('Cobertura insuficiente ou lacuna excessiva')
    return interpolate(t,y,np.linspace(0,duration,n),gap,step)

def metric(frame,start,end,gap,kind,target=0):
    curve(frame,start,end,gap)
    t,y=prepare(frame,start,end)
    if kind=='mean': return float(np.trapz(y,t)/(t[-1]-t[0])) if not hasattr(np,'trapezoid') else float(np.trapezoid(y,t)/(t[-1]-t[0]))
    if kind=='std': return float(np.std(y))
    if kind=='cv':
        if abs(y.mean())<1e-12: raise ValueError('Média nula')
        return float(100*y.std()/abs(y.mean()))
    if kind=='mae': return float(np.mean(abs(y-target)))
    if kind=='min': return float(y.min())
    if kind=='max': return float(y.max())
    if kind=='integral': return float((np.trapezoid if hasattr(np,'trapezoid') else np.trapz)(y,t))
    if kind=='event':
        if not np.isin(y,[0,1]).all(): raise ValueError('Acionamento exige sinal binário')
        edges=np.flatnonzero((y[:-1]==0)&(y[1:]==1))
        if not len(edges): raise ValueError('Sem transição 0→1 observada')
        return float(abs(t[edges[0]+1]-target))
    raise ValueError('Métrica desconhecida')

def score(value,good,bad):
    if not np.isfinite(value) or good==bad: raise ValueError('Valor ou limites inválidos')
    return float(np.clip(100*(value-bad)/(good-bad),0,100))

def rank(records,criteria):
    out=[]; detail=[]
    for cid,vals in records.items():
        eligible=True; points=weight=0.; reasons=[]
        for i,c in enumerate(criteria):
            v=vals[i]; s=None
            if v is None or not np.isfinite(v): eligible=False; reasons.append(f'Critério {i+1}: sem dados')
            else:
                s=score(v,c['good'],c['bad'])
                if c['required'] and not min(c['low'],c['high'])<=v<=max(c['low'],c['high']): eligible=False; reasons.append(f'Critério {i+1}: fora do limite')
                if not c['required']: points+=s*c['weight']; weight+=c['weight']
            detail.append(dict(capsule_id=cid,criterio=i+1,valor=v,pontos=s))
        out.append(dict(capsule_id=cid,elegivel=eligible,pontuacao=points/weight if eligible and weight else None,motivo='; '.join(reasons)))
    return pd.DataFrame(out).sort_values(['elegivel','pontuacao'],ascending=False),pd.DataFrame(detail)
