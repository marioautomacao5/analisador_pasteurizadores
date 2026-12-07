import streamlit as st
import plotly.graph_objects as go
from services.remote import database
from services.remote import catalog
from services.remote import capsules_for_run, aligned_capsule_curves
from ui.components import error
from ui.chart_controls import interactive_chart

def render():
    st.title("Capsules, Capsule Time e alinhamento de ciclos")
    st.caption("Filtre ciclos, compare curvas no tempo relativo e exporte as séries alinhadas.")
    try:
        with database(True) as c:
            caps=capsules_for_run(c); tags=[x["tag_name"] for x in catalog(c)]
        if caps.empty: st.info("Nenhuma Capsule encontrada. Execute um estudo primeiro."); return
        a,b=st.columns(2); types=["Todos"]+sorted(caps.capsule_type.dropna().unique().tolist()); typ=a.selectbox("Tipo",types)
        if typ!="Todos": caps=caps[caps.capsule_type==typ]
        signal=b.selectbox("Sinal para comparar",tags)
        ids=caps.capsule_id.tolist(); selected=st.multiselect("Capsules",ids,default=ids[:min(5,len(ids))],format_func=lambda x: f"{x[:8]} — {caps.loc[caps.capsule_id==x,'start_timestamp'].iloc[0]}")
        n=st.slider("Resolução do alinhamento",21,301,101,10)
        if st.button("Alinhar e comparar",type="primary"):
            with database(True) as c: df=aligned_capsule_curves(c,selected,signal,n)
            if df.empty: st.warning("Sem dados para alinhar."); return
            fig=go.Figure()
            for col in df.columns:
                if col!="relative_percent": fig.add_scatter(x=df.relative_percent,y=df[col],mode="lines",name=col[:8])
            interactive_chart(fig,use_container_width=True)
            st.dataframe(df.describe().T,use_container_width=True)
            st.download_button("Exportar curvas alinhadas",df.to_csv(index=False).encode("utf-8-sig"),f"aligned_{signal}.csv","text/csv")
        st.subheader("Filtro temporal de Capsules")
        st.dataframe(caps[["capsule_id","study_id","capsule_type","start_timestamp","end_timestamp"]],use_container_width=True)
    except Exception as exc: error(exc)
