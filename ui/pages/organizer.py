import streamlit as st
from services.db import database
from services.analytics_service import definitions
from ui.components import error
def render():
    st.title("Organizer / Estudos")
    try:
        with database(True) as c:d=definitions(c)
        for key,label in [("studies","Estudos"),("conditions","Conditions"),("formulas","Fórmulas"),("indicators","Indicadores")]:
            st.subheader(label);st.dataframe(d[key],use_container_width=True)
        with database(True) as c:
            if c.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name='study_runs'").fetchone()[0]:
                st.subheader("Execuções")
                st.dataframe(c.execute("SELECT run_id,study_id,started_at,finished_at,status,rows_processed,error_message FROM study_runs ORDER BY started_at DESC LIMIT 100").df(),use_container_width=True)
    except Exception as e:error(e)
