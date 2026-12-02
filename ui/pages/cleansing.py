import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from services.db import database
from services.catalog import catalog,values
from ui.components import period,error
def render():
    st.title("Signal Cleansing — prévia")
    st.caption("Suavização e preenchimento exploratórios; nenhum dado original é alterado.")
    try:
        with database(True) as c:tags=[x["tag_name"] for x in catalog(c)]
        if not tags:st.info("Catálogo vazio.");return
        signal=st.selectbox("Sinal",tags);start,end=period("clean")
        method=st.selectbox("Método",["Mediana móvel","Média móvel","Interpolação linear"])
        window=st.slider("Janela (amostras ímpares)",3,101,9,step=2)
        if st.button("Gerar prévia"):
            with database(True) as c:df=values(c,signal,start,end,50000)
            if df.empty:st.warning("Sem amostras.");return
            df["value"]=pd.to_numeric(df.value,errors="coerce")
            if method=="Mediana móvel":df["processed"]=df.value.rolling(window,center=True,min_periods=1).median()
            elif method=="Média móvel":df["processed"]=df.value.rolling(window,center=True,min_periods=1).mean()
            else:df["processed"]=df.value.interpolate(limit_direction="both")
            fig=go.Figure();fig.add_scatter(x=df.sample_timestamp,y=df.value,name="Original",opacity=.45)
            fig.add_scatter(x=df.sample_timestamp,y=df.processed,name="Tratado")
            st.plotly_chart(fig,use_container_width=True);st.metric("Nulos no sinal",int(df.value.isna().sum()))
            st.dataframe(df,use_container_width=True)
            st.warning("Resultado temporário para avaliação. Não foi persistido.")
    except Exception as e:error(e)
