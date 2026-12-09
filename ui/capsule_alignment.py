"""Read-only alignment, preserving missing samples and time gaps."""
import numpy as np
import pandas as pd


def prepare(frame, start, end):
    d = frame[['sample_timestamp','value']].copy()
    d['sample_timestamp'] = pd.to_datetime(d.sample_timestamp, errors='coerce')
    d['value'] = pd.to_numeric(d.value, errors='coerce').replace([np.inf,-np.inf],np.nan)
    d = d.dropna(subset=['sample_timestamp']).sort_values('sample_timestamp')
    d = d[d.sample_timestamp.between(pd.Timestamp(start),pd.Timestamp(end))]
    # Ambiguous duplicate timestamps are not silently averaged.
    d.loc[d.sample_timestamp.duplicated(keep=False),'value'] = np.nan
    d = d.drop_duplicates('sample_timestamp')
    return (d.sample_timestamp-pd.Timestamp(start)).dt.total_seconds().to_numpy(), d.value.to_numpy(float)


def interpolate(t,y,grid,gap,step=False):
    out=np.full(len(grid),np.nan)
    valid=np.flatnonzero(np.isfinite(y))
    if not len(valid): return out
    breaks=np.flatnonzero((np.diff(valid)!=1)|(np.diff(t[valid])>gap))+1
    for idx in np.split(valid,breaks):
        x=t[idx]; v=y[idx]; mask=(grid>=x[0])&(grid<=x[-1])
        if step: out[mask]=v[np.searchsorted(x,grid[mask],side='right')-1]
        else: out[mask]=np.interp(grid[mask],x,v)
    return out


def volume_axis(t,v,duration,gap):
    if len(t)<2 or not np.isfinite(v).all() or t[0]>gap or duration-t[-1]>gap or np.any(np.diff(t)>gap):
        raise ValueError('Referência volumétrica sem cobertura contínua da Capsule.')
    if np.any(np.diff(v)<0) or v[-1]<=v[0]:
        raise ValueError('Volume deve ser acumulado crescente, sem resets e com incremento positivo.')
    # Do not infer volume before the first measured point.
    return v-v[0]


def align(frame,start,end,mode,n,gap,step=False,reference=None):
    duration=(pd.Timestamp(end)-pd.Timestamp(start)).total_seconds()
    if duration<=0: raise ValueError('Capsule com duração inválida.')
    t,y=prepare(frame,start,end)
    if mode=='volume':
        rt,rv=reference
        x=volume_axis(rt,rv,duration,gap)
        # Use time as the interpolation domain; keep repeated volume coordinates.
        grid=np.unique(np.r_[np.linspace(rt[0],rt[-1],n),rt])
        axis=np.interp(grid,rt,x)
    else:
        grid=np.linspace(0,duration,n)
        axis=grid/duration*100 if mode=='percent' else grid/60 if mode=='minutes' else grid
    # Preserve even gaps narrower than the regular grid.
    if len(t):
        missing=t[~np.isfinite(y)]
        jumps=(t[:-1]+t[1:])/2
        extra=np.r_[missing,jumps[np.diff(t)>gap]]
        extra=extra[(extra>=grid[0])&(extra<=grid[-1])]
        grid=np.unique(np.r_[grid,extra])
        if mode=='volume': axis=np.interp(grid,rt,x)
        else: axis=grid/duration*100 if mode=='percent' else grid/60 if mode=='minutes' else grid
    return pd.DataFrame({'x':axis,'elapsed_seconds':grid,'value':interpolate(t,y,grid,gap,step)})
