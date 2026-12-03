import streamlit as st
import plotly.express as px
from services.db import database
from services.catalog import catalog, values
from ui.components import period, error

def render():
    st.title("Signal Explorer — explorador de sinais")
    st.caption("Consulte o catálogo, metadados e tendências históricas dos sinais operacionais.")
    try:
        with database(True) as c: tags=catalog(c)
        if not tags: st.info("Catálogo vazio."); return
        dfcat=__import__('pandas').DataFrame(tags)
        query=st.text_input("Filtrar sinais por nome, área ou função")
        if query:
            mask=dfcat.astype(str).apply(lambda col: col.str.contains(query,case=False,na=False)).any(axis=1)
            dfcat=dfcat[mask]
        st.dataframe(dfcat,use_container_width=True)
        names=dfcat.tag_name.tolist()
        if not names: return
        signal=st.selectbox("Sinal para tendência",names)
        start,end=period("signals")
        limit=st.number_input("Limite de amostras",1000,100000,50000,1000)
        if st.button("Consultar tendência",type="primary"):
            with database(True) as c: df=values(c,signal,start,end,int(limit))
            if df.empty: st.warning("Sem amostras no período."); return
            st.plotly_chart(px.line(df,x="sample_timestamp",y="value",title=signal),use_container_width=True)
            a,b,c,d=st.columns(4); a.metric("Amostras",len(df)); b.metric("Mínimo",f"{df.value.min():.3f}"); c.metric("Média",f"{df.value.mean():.3f}"); d.metric("Máximo",f"{df.value.max():.3f}")
            st.dataframe(df.describe().T,use_container_width=True)
            st.download_button("Exportar histórico CSV",df.to_csv(index=False).encode("utf-8-sig"),f"{signal}.csv","text/csv")
    except Exception as exc: error(exc)
