import streamlit as st
import plotly.graph_objects as go
from services.db import database
from services.catalog import catalog
from services.profile_service import capsules,build,list_profiles,load
from ui.components import error
def render():
    st.title("Golden Batch / Reference Profile")
    try:
        with database(True) as c:
            caps=capsules(c);tags=[x["tag_name"] for x in catalog(c)]
            profiles=list_profiles(c)
        if not caps:st.info("Execute um estudo e gere Capsules primeiro.");return
        ids=[x["capsule_id"] for x in caps]
        with st.expander("Construir perfil de referência",True):
            name=st.text_input("Nome do perfil","Golden Batch TT07")
            signal=st.selectbox("Sinal",tags)
            chosen=st.multiselect("Capsules de referência",ids,default=ids[:min(3,len(ids))])
            n=st.slider("Pontos de alinhamento",21,301,101,step=10)
            sigma=st.slider("Tolerância (desvios padrão)",0.5,4.0,2.0,step=.5)
            if st.button("Construir Golden Batch",type="primary"):
                try:
                    with database(False) as c:pid,df=build(c,name,signal,chosen,n,sigma)
                    st.success(f"Perfil criado: {pid}")
                    fig=go.Figure();fig.add_scatter(x=df.relative_percent,y=df["mean"],name="Média")
                    fig.add_scatter(x=df.relative_percent,y=df.lower,name="Limite inferior",line={"dash":"dash"})
                    fig.add_scatter(x=df.relative_percent,y=df.upper,name="Limite superior",line={"dash":"dash"})
                    st.plotly_chart(fig,use_container_width=True)
                except Exception as e:error(e)
        if profiles:
            st.subheader("Perfis salvos")
            st.dataframe(profiles,use_container_width=True)
            selected=st.selectbox("Visualizar perfil",[p["profile_id"] for p in profiles])
            with database(True) as c:meta,df=load(c,selected)
            fig=go.Figure();fig.add_scatter(x=df.relative_percent,y=df.mean_value,name="Média")
            fig.add_scatter(x=df.relative_percent,y=df.lower_value,name="Limite inferior")
            fig.add_scatter(x=df.relative_percent,y=df.upper_value,name="Limite superior")
            st.plotly_chart(fig,use_container_width=True)
    except Exception as e:error(e)
