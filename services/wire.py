"""JSON tipado, sem pickle ou execução de código remoto."""
import datetime as dt
import math
import base64
from decimal import Decimal
import pandas as pd
import numpy as np

def encode(x):
    if x is None or x is pd.NA or x is pd.NaT: return None
    if isinstance(x,pd.DataFrame):
        return {'@':'frame','columns':list(x.columns),'rows':[[encode(v) for v in r] for r in x.itertuples(index=False,name=None)],'dtypes':[str(t) for t in x.dtypes]}
    if isinstance(x,np.generic): return encode(x.item())
    if isinstance(x,(dt.datetime,dt.date)): return {'@':'datetime','value':x.isoformat()}
    if isinstance(x,(bytes,bytearray,memoryview)): return {'@':'bytes','value':base64.b64encode(bytes(x)).decode()}
    if isinstance(x,Decimal): return encode(float(x))
    if isinstance(x,float): return x if math.isfinite(x) else None
    if isinstance(x,tuple): return {'@':'tuple','value':[encode(v) for v in x]}
    if isinstance(x,list): return [encode(v) for v in x]
    if isinstance(x,dict): return {'@':'dict','value':{str(k):encode(v) for k,v in x.items()}}
    if isinstance(x,(str,int,bool)): return x
    raise TypeError(type(x).__name__)

def decode(x):
    if isinstance(x,list): return [decode(v) for v in x]
    if not isinstance(x,dict): return x
    t=x['@']
    if t=='dict': return {k:decode(v) for k,v in x['value'].items()}
    if t=='tuple': return tuple(decode(v) for v in x['value'])
    if t=='datetime': return dt.datetime.fromisoformat(x['value'])
    if t=='bytes': return base64.b64decode(x['value'])
    if t=='frame':
        df=pd.DataFrame([[decode(v) for v in r] for r in x['rows']],columns=x['columns'])
        for col,dtype in zip(x['columns'],x['dtypes']):
            if dtype.startswith('datetime'): df[col]=pd.to_datetime(df[col])
            elif dtype in ('bool','float64','float32','int64','int32'): df[col]=df[col].astype(dtype)
        return df
    raise ValueError('Tipo de transporte inválido')
