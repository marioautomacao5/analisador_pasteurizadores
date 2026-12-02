import streamlit as st
import plotly.graph_objects as go
from services.db import database
from services.profile_service import capsules,list_profiles,compare
from ui.components import error
def render():
    st.title("Desvios e operação")
    st.caption("Compara uma Capsule com um Reference Profile salvo.")
    try:
        with database(True) as c:caps=capsules(c);profiles=list_profiles(c)
        if not caps or not profiles:st.info("É necessário ter Capsules e perfis de referência.");return
        cid=st.selectbox("Ciclo / Capsule",[x["capsule_id"] for x in caps])
        pid=st.selectbox("Perfil de referência",[x["profile_id"]+" — "+x["name"] for x in profiles])
        pid=pid.split(" — ")[0]
        if st.button("Pesquisar desvios",type="primary"):
            with database(True) as c:df=compare(c,cid,pid)
            outside=int(df.outside_band.sum());st.metric("Pontos fora da banda",f"{outside}/{len(df)}",f"{outside/len(df)*100:.1f}%")
            fig=go.Figure()
            for col,label in [("actual","Ciclo atual"),("reference","Referência"),("lower","Limite inferior"),("upper","Limite superior")]:
                fig.add_scatter(x=df.relative_percent,y=df[col],name=label)
            st.plotly_chart(fig,use_container_width=True)
            st.dataframe(df[df.outside_band],use_container_width=True)
    except Exception as e:error(e)
