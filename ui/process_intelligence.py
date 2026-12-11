"""Read-only diagnostics. Models are historical references, not control commands."""
import numpy as np
import pandas as pd

from ui.variability import metrics

def diagnose(y,p):
    y=np.asarray(y,float); c=np.asarray(p['center'],float); lo=np.asarray(p['lower'],float); hi=np.asarray(p['upper'],float)
    ok=np.isfinite(y)&np.isfinite(c)&np.isfinite(lo)&np.isfinite(hi)
    if not ok.any(): raise ValueError('Sem cobertura comparável')
    e=y[ok]-c[ok]; outside=ok&((y<lo)|(y>hi)); scale=(hi-lo)/2
    z=ok&(scale>0); idx=np.flatnonzero(outside); runs=np.split(idx,np.flatnonzero(np.diff(idx)>1)+1) if len(idx) else []
    return {**metrics(y,c,lo,hi),'Cobertura (%)':100*ok.mean(),'Fora da banda (%)':100*outside.sum()/ok.sum(),'MAE':float(np.mean(abs(e))),'RMSE':float(np.sqrt(np.mean(e**2))),'Viés':float(e.mean()),'Erro normalizado pela semibanda':float(np.mean(abs(y[z]-c[z])/scale[z])) if z.any() else np.nan,'Intervalos (%)':'; '.join(f'{100*r[0]/max(1,len(y)-1):.1f}–{100*r[-1]/max(1,len(y)-1):.1f}' for r in runs)}

def pca_diagnostics(reference, observed):
    # Fit on independent reference cycles, not autocorrelated time points.
    a=np.asarray(reference,float); b=np.asarray(observed,float)
    if a.ndim!=2 or len(a)<max(5,a.shape[1]+2) or not np.isfinite(a).all(): raise ValueError('PCA exige pelo menos max(5, sinais + 2) ciclos de referência completos.')
    mu=a.mean(0); sd=a.std(0,ddof=1)
    if np.any(sd<=0): raise ValueError('PCA: variável constante na referência.')
    x=(a-mu)/sd; _,s,v=np.linalg.svd(x,full_matrices=False); eig=s*s/(len(a)-1); positive=eig>1e-10
    if not positive.any(): raise ValueError('PCA sem variância útil')
    k=min(int(np.searchsorted(np.cumsum(eig)/eig.sum(),.9)+1),int(positive.sum())); load=v[:k].T
    def calc(z):
        t=z@load; residual=z-t@load.T; return (t*t/eig[:k]).sum(1),(residual**2).sum(1),residual**2
    rt,rq,_=calc(x); t,q,contrib=calc((b-mu)/sd)
    return t,q,contrib,float(np.quantile(rt,.95)),float(np.quantile(rq,.95))
