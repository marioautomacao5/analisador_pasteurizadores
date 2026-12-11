import json,uuid
import numpy as np
import pandas as pd
from services.catalog import catalog
from services.db import exists

def init_profiles(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS ui_reference_profiles(profile_id VARCHAR PRIMARY KEY,name VARCHAR,signal_name VARCHAR,unit VARCHAR,source_capsule_ids JSON,metadata JSON,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS ui_reference_profile_points(profile_id VARCHAR,relative_percent DOUBLE,mean_value DOUBLE,median_value DOUBLE,std_value DOUBLE,lower_value DOUBLE,upper_value DOUBLE,PRIMARY KEY(profile_id,relative_percent))")

def capsules(conn,study_id=None):
    if not exists(conn,"capsules"): return []
    q="SELECT capsule_id,run_id,study_id,capsule_type,start_timestamp,end_timestamp FROM capsules WHERE end_timestamp IS NOT NULL";p=[]
    if study_id:q+=" AND study_id=?";p.append(study_id)
    q+=" ORDER BY start_timestamp DESC"
    rows=conn.execute(q,p).fetchall()
    return [dict(zip(["capsule_id","run_id","study_id","capsule_type","start_timestamp","end_timestamp"],r)) for r in rows]

def capsule_curve(conn,cid,signal,n=101,gap=None):
    if signal not in {x["tag_name"] for x in catalog(conn)}: raise ValueError("Sinal inválido.")
    cap=conn.execute("SELECT start_timestamp,end_timestamp FROM capsules WHERE capsule_id=?",[cid]).fetchone()
    if not cap: raise ValueError("Capsule não encontrada.")
    q=f'SELECT sample_timestamp,TRY_CAST("{signal.replace(chr(34),chr(34)*2)}" AS DOUBLE) FROM analytical_samples WHERE sample_timestamp BETWEEN ? AND ? AND quality_status=\'VALID\' ORDER BY sample_timestamp'
    df=conn.execute(q,[cap[0],cap[1]]).df()
    if signal.startswith("DER_") and df.iloc[:,1].isna().any(): raise ValueError("Série derivada sem cobertura integral da cápsula; selecione uma cápsula coberta.")
    if len(df)<2: raise ValueError("Capsule sem amostras suficientes.")
    elapsed=(df.iloc[:,0]-df.iloc[:,0].iloc[0]).dt.total_seconds().to_numpy()
    duration=elapsed[-1];y=pd.to_numeric(df.iloc[:,1],errors="coerce").to_numpy(float)
    ok=np.isfinite(y)&np.isfinite(elapsed)
    if duration<=0 or ok.sum()<2: raise ValueError("Dados insuficientes para alinhamento.")
    if gap is not None:
        from ui.golden_multi import curve
        frame=df.copy(); frame.columns=['sample_timestamp','value']
        aligned=curve(frame,cap[0],cap[1],gap,n,signal.startswith('MAN_') or signal=='STEP_NO_UHT')
        if not np.isfinite(aligned).all(): raise ValueError('Cobertura integral exigida para perfil condicional')
        return pd.DataFrame({'relative_percent':np.linspace(0,100,n),'value':aligned})
    grid=np.linspace(0,100,n)
    return pd.DataFrame({"relative_percent":grid,"value":np.interp(grid,elapsed[ok]/duration*100,y[ok])})

def build(conn,name,signal,ids,n=101,sigma=2,gap=None,band="sigma"):
    if not name.strip(): raise ValueError("Informe o nome do perfil.")
    if not ids: raise ValueError("Selecione pelo menos uma Capsule.")
    init_profiles(conn);meta={x["tag_name"]:x for x in catalog(conn)}
    curves=[capsule_curve(conn,c,signal,n,gap).value.to_numpy() for c in ids]
    a=np.vstack(curves);mean=np.mean(a,axis=0);med=np.median(a,axis=0)
    std=np.std(a,axis=0,ddof=1) if len(ids)>1 else np.zeros(n)
    lower,upper=mean-sigma*std,mean+sigma*std
    if band=='percentile': lower,upper=np.percentile(a,[5,95],axis=0)
    elif band=='mad': lower,upper=med-sigma*1.4826*np.median(abs(a-med),axis=0),med+sigma*1.4826*np.median(abs(a-med),axis=0)
    elif band!='sigma': raise ValueError('Banda inválida')
    pid=str(uuid.uuid4());grid=np.linspace(0,100,n)
    conn.execute("BEGIN")
    try:
        conn.execute("INSERT INTO ui_reference_profiles(profile_id,name,signal_name,unit,source_capsule_ids,metadata) VALUES(?,?,?,?,CAST(? AS JSON),CAST(? AS JSON))",[pid,name,signal,meta[signal].get("unit"),json.dumps(ids),json.dumps({"sigma":sigma,"gap":gap,"band":band})])
        conn.executemany("INSERT INTO ui_reference_profile_points VALUES(?,?,?,?,?,?,?)",[(pid,float(x),float(m),float(md),float(sd),float(l),float(h)) for x,m,md,sd,l,h in zip(grid,mean,med,std,lower,upper)])
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK");raise
    return pid,pd.DataFrame({"relative_percent":grid,"mean":mean,"median":med,"std":std,"lower":lower,"upper":upper})

def list_profiles(conn):
    if not exists(conn,"ui_reference_profiles"): return []
    rows=conn.execute("SELECT profile_id,name,signal_name,unit,created_at FROM ui_reference_profiles ORDER BY created_at DESC").fetchall()
    return [dict(zip(["profile_id","name","signal_name","unit","created_at"],r)) for r in rows]

def load(conn,pid):
    if not exists(conn,"ui_reference_profiles"): raise ValueError("Nenhum perfil de referência foi criado.")
    meta=conn.execute("SELECT * FROM ui_reference_profiles WHERE profile_id=?",[pid]).fetchone()
    if not meta: raise ValueError("Perfil não encontrado.")
    df=conn.execute("SELECT relative_percent,mean_value,median_value,std_value,lower_value,upper_value FROM ui_reference_profile_points WHERE profile_id=? ORDER BY relative_percent",[pid]).df()
    return meta,df

def compare(conn,cid,pid):
    meta,ref=load(conn,pid);curve=capsule_curve(conn,cid,meta[2],len(ref),json.loads(meta[5] or "{}").get("gap"));v=curve.value.to_numpy()
    lo=ref.lower_value.to_numpy();hi=ref.upper_value.to_numpy();mean=(ref.median_value if json.loads(meta[5] or "{}").get("band")=="mad" else ref.mean_value).to_numpy()
    return pd.DataFrame({"relative_percent":ref.relative_percent,"actual":v,"reference":mean,"lower":lo,"upper":hi,"deviation":v-mean,"outside_band":(v<lo)|(v>hi)})
