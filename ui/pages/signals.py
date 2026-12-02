import streamlit as st
import plotly.express as px
from services.db import database
from services.catalog import catalog,values
from ui.components import period,error
def render():
    st.title("Explorador de sinais")
    try:
        with database(True) as c:
            tags=catalog(c)
            if not tags: st.info("Catálogo vazio.");return
            st.dataframe(tags,use_container_width=True)
            name=st.selectbox("Sinal", [x["tag_name"] for x in tags])
            start,end=period("sig")
            if st.button("Consultar tendência"):
                df=values(c,name,start,end)
                if df.empty: st.warning("Sem amostras.")
                else:
                    st.plotly_chart(px.line(df,x="sample_timestamp",y="value",title=name),use_container_width=True)
                    st.dataframe(df.describe().T)
    except Exception as e:error(e)
