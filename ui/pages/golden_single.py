from ui import selection_labels as sl
import streamlit as st
import plotly.graph_objects as go
from services.remote import database
from services.remote import catalog
from services.remote import definitions, capsules, build, list_profiles, load, compare
from services.workbench import deviation_summary
from ui.components import error
from ui.chart_controls import interactive_chart

def render():
    st.title("Golden Batch — Reference Profile")
    st.caption("Construa uma curva de referência a partir de ciclos aprovados e calcule bandas de tolerância estatística.")
    try:
        with database(True) as c: caps=capsules(c); studies=definitions(c)["studies"]; tag_rows=catalog(c); tags=[x["tag_name"] for x in tag_rows]; profiles=list_profiles(c)
        if not caps:
            st.info("Execute um estudo para gerar Capsules."); return
        cap_ids=[x["capsule_id"] for x in caps]
        with st.expander("Construir perfil de referência",True):
            name=st.text_input("Nome do perfil","Golden Batch — TT07")
            signal=st.selectbox("Sinal de referência",tags,format_func=sl.fmt(sl.signals(tag_rows)))
            chosen=st.multiselect("Ciclos de referência",cap_ids,default=cap_ids[:min(3,len(cap_ids))],format_func=sl.fmt(sl.capsules(caps,studies)))
            a,b=st.columns(2); n=a.slider("Pontos de alinhamento",21,301,101,10); sigma=b.slider("Largura da banda (σ)",0.5,4.0,2.0,0.5)
            if st.button("Construir Reference Profile",type="primary"):
                with database(False) as c: pid,df=build(c,name,signal,chosen,n,sigma)
                st.success(f"Perfil criado: {pid}")
                fig=go.Figure(); fig.add_scatter(x=df.relative_percent,y=df["mean"],name="Média de referência"); fig.add_scatter(x=df.relative_percent,y=df.lower,name="Limite inferior",line={"dash":"dash"}); fig.add_scatter(x=df.relative_percent,y=df.upper,name="Limite superior",line={"dash":"dash"}); interactive_chart(fig,use_container_width=True)
        if profiles:
            st.subheader("Perfis salvos"); st.dataframe(profiles,use_container_width=True)
            pid=st.selectbox("Perfil para visualizar",[x["profile_id"] for x in profiles],format_func=sl.fmt(sl.named(profiles,"profile_id")))
            with database(True) as c: meta,df=load(c,pid)
            fig=go.Figure(); fig.add_scatter(x=df.relative_percent,y=df.mean_value,name="Média"); fig.add_scatter(x=df.relative_percent,y=df.lower_value,name="Limite inferior"); fig.add_scatter(x=df.relative_percent,y=df.upper_value,name="Limite superior"); interactive_chart(fig,use_container_width=True)
            st.download_button("Exportar perfil CSV",df.to_csv(index=False).encode("utf-8-sig"),"reference_profile.csv","text/csv")
    except Exception as exc: error(exc)
