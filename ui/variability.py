"""Pure robust diagnostics; statistical flags are not sanitary acceptance."""
import numpy as np
import pandas as pd

def robust_flags(values):
    a=np.asarray(values,float); ok=np.isfinite(a); z=np.full(len(a),np.nan); flag=np.zeros(len(a),bool)
    if ok.sum()<5: return z,flag
    x=a[ok]; med=np.median(x); mad=np.median(abs(x-med)); q1,q3=np.quantile(x,[.25,.75]); iqr=q3-q1
    if mad>0: z[ok]=.67448975*(x-med)/mad; flag[ok]=abs(z[ok])>3.5
    if iqr>0: flag[ok]|=(x<q1-1.5*iqr)|(x>q3+1.5*iqr)
    if mad==0 and iqr==0: flag[ok]=abs(x-med)>max(1e-9,abs(med)*1e-9)
    return z,flag

def metrics(y,center,lower,upper):
    y,c,l,h=map(lambda x:np.asarray(x,float),(y,center,lower,upper)); ok=np.isfinite(y)&np.isfinite(c)&np.isfinite(l)&np.isfinite(h)
    r={'Cobertura (%)':100*ok.mean()}
    if not ok.any(): return r
    e=y[ok]-c[ok]; rmse=float(np.sqrt(np.mean(e**2))); scale=float(np.ptp(c[ok]))
    r.update({'MAE':float(np.mean(abs(e))),'RMSE':rmse,'NRMSE faixa (%)':100*rmse/scale if scale>0 else np.nan,'MBE':float(e.mean()),'Erro máximo':float(abs(e).max()),'Fora da banda (%)':100*np.mean((y[ok]<l[ok])|(y[ok]>h[ok]))})
    return r

def population(curves,durations):
    ids=list(curves); a=np.vstack([curves[i] for i in ids]); center=np.nanmedian(a,axis=0); lo,hi=np.nanpercentile(a,[5,95],axis=0)
    rows=[dict(capsule_id=i,duration=durations[i],**metrics(curves[i],center,lo,hi)) for i in ids]
    df=pd.DataFrame(rows); df['Outlier']=False
    for col in ['duration','RMSE','MBE','Erro máximo']:
        if col in df:
            z,flag=robust_flags(df[col]); df['Z robusto '+col]=z; df['Outlier']|=flag
    return df
