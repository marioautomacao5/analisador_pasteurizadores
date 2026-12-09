from ui import selection_labels as sl
import streamlit as st
import plotly.express as px
from services.remote import database
from services.remote import list_runs, intervals_for_run, definitions
from ui.components import error
from ui.chart_controls import interactive_chart

def render():
    st.title("Batch Detection — segmentação e rastreabilidade")
    st.caption("Inspecione as execuções do motor, transições de Conditions e intervalos identificados.")
    try:
        with database(True) as c: runs=list_runs(c); studies=definitions(c)["studies"]
        if runs.empty: st.info("Ainda não há execuções. Configure um estudo em Ciclos e Capsules e execute-o."); return
        st.dataframe(runs[[x for x in ["run_id","study_id","started_at","finished_at","status","rows_processed"] if x in runs]],use_container_width=True)
        run_id=st.selectbox("Execução",runs.run_id.tolist(),format_func=sl.fmt(sl.executions(runs,studies)))
        with database(True) as c: df=intervals_for_run(c,run_id)
        if df.empty: st.warning("Esta execução não produziu intervalos."); return
        st.metric("Intervalos detectados",len(df))
        st.dataframe(df,use_container_width=True)
        chart=df.copy(); chart["state"]=chart.condition_name.fillna(chart.condition_id)
        chart["start_num"]=chart.start_timestamp
        chart["duration_min"]=(chart.end_timestamp-chart.start_timestamp).dt.total_seconds()/60
        interactive_chart(px.timeline(chart,x_start="start_timestamp",x_end="end_timestamp",y="state",color="state",title="Linha do tempo dos estados / Conditions"),use_container_width=True)
        st.download_button("Exportar intervalos CSV",df.to_csv(index=False).encode("utf-8-sig"),"condition_intervals.csv","text/csv")
    except Exception as exc: error(exc)
