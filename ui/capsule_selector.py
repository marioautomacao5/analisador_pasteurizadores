import streamlit as st
import pandas as pd
from ui import selection_labels as sl

def select_capsules(caps, studies, key, default=0):
    rows=sl.rows(caps)
    if not rows: return []
    df=pd.DataFrame(rows)
    labels_study=sl.named(studies,'study_id')
    study_ids=list(dict.fromkeys(df.study_id.dropna()))
    chosen_studies=st.multiselect('Estudos (vazio = todos)',study_ids,format_func=sl.fmt(labels_study),key=key+'studies')
    if chosen_studies: df=df[df.study_id.isin(chosen_studies)]
    types=sorted(df.capsule_type.dropna().unique())
    typ=st.selectbox('Tipo de Capsule',[None]+types,format_func=lambda x:'Todos' if x is None else sl.TYPES.get(x,x),key=key+'type')
    if typ is not None: df=df[df.capsule_type==typ]
    if df.empty: return []
    a,b=st.columns(2)
    starts=pd.to_datetime(df.start_timestamp); ends=pd.to_datetime(df.end_timestamp)
    start=a.date_input('Data inicial',starts.min().date(),key=key+'start')
    end=b.date_input('Data final',ends.max().date(),key=key+'end')
    df=df[(starts>=pd.Timestamp(start))&(ends<pd.Timestamp(end)+pd.Timedelta(days=1))]
    df=df.sort_values('start_timestamp',ascending=False)
    # Repeated study runs can produce identical intervals; avoid weighting them twice.
    before=len(df); df=df.drop_duplicates(['capsule_type','start_timestamp','end_timestamp'])
    if before!=len(df): st.caption(f'{before-len(df)} intervalos repetidos omitidos.')
    ids=df.capsule_id.tolist(); labels=sl.capsules(rows,studies)
    st.caption(f'{len(ids)} Capsules completas no intervalo (datas inclusivas).')
    if st.checkbox('Selecionar todas do período',key=key+'all'): return ids
    return st.multiselect('Capsules',ids,default=ids[:default],format_func=sl.fmt(labels),key=key+'ids')
