from ui import selection_labels as sl
from ui.capsule_selector import select_capsules
from ui.variability import metrics
import streamlit as st
import plotly.graph_objects as go
from services.remote import database
from services.remote import definitions, capsules, list_profiles, compare
from services.workbench import deviation_summary
from ui.components import error
from ui.chart_controls import interactive_chart

def render():
    st.title("Deviation Search — desvios e operação")
    st.caption("Pesquisa retrospectiva de desvios contra perfis de referência. Não é ainda um alarme online em tempo real.")
    try:
        with database(True) as c: caps=capsules(c); studies=definitions(c)["studies"]; profiles=list_profiles(c)
        if not caps or not profiles: st.info("Gere Capsules e pelo menos um Golden Batch."); return
        pids=[p["profile_id"] for p in profiles]; pid=st.selectbox("Reference Profile",pids,format_func=sl.fmt(sl.named(profiles,"profile_id")))
        selected=select_capsules(caps,studies,'dev_single_'+str(c),1)
        threshold=st.slider("Percentual de pontos fora da banda para classificar como desvio relevante",0,100,10)
        if st.button("Executar Deviation Search",type="primary"):
            results=[]
            with database(True) as c:
                for cid in selected:
                    df=compare(c,cid,pid); summary=deviation_summary(df); summary.update(metrics(df.actual,df.reference,df.lower,df.upper)); summary["capsule_id"]=cid; summary["status"]="DESVIO" if summary["percentage"]>=threshold else "DENTRO DA BANDA"; results.append((summary,df))
            st.dataframe([x[0] for x in results],use_container_width=True)
            for summary,df in results:
                with st.expander(f"{summary['status']} — {summary['capsule_id'][:12]} — {summary['percentage']}% fora da banda"):
                    fig=go.Figure()
                    for col,label in [("actual","Ciclo"),("reference","Referência"),("lower","Limite inferior"),("upper","Limite superior")]: fig.add_scatter(x=df.relative_percent,y=df[col],name=label)
                    interactive_chart(fig,use_container_width=True); st.dataframe(df[df.outside_band],use_container_width=True)
    except Exception as exc: error(exc)
