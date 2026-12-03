import json
import streamlit as st
from services.db import database
from services.analytics_service import definitions
from services.workbench import list_runs, list_cleansing_recipes
from ui.components import error

def render():
    st.title("Organizer — estudos e ativos analíticos")
    st.caption("Inventário central das definições, execuções e receitas da plataforma.")
    try:
        with database(True) as c:
            d=definitions(c); runs=list_runs(c); recipes=list_cleansing_recipes(c)
        tabs=st.tabs(["Studies","Conditions","Formulas","Indicators","Runs","Cleansing recipes"])
        datasets=[d["studies"],d["conditions"],d["formulas"],d["indicators"],runs,recipes]
        for tab,data in zip(tabs,datasets):
            with tab:
                if hasattr(data,"empty"):
                    if data.empty: st.info("Sem registros.")
                    else: st.dataframe(data,use_container_width=True)
                elif data: st.dataframe([{k:v for k,v in x.items() if k!="expression"} for x in data],use_container_width=True)
                else: st.info("Sem registros.")
        payload={"studies":d["studies"],"conditions":d["conditions"],"formulas":d["formulas"],"indicators":d["indicators"]}
        st.download_button("Exportar definições JSON",json.dumps(payload,ensure_ascii=False,default=str,indent=2).encode("utf-8"),"analytics_definitions.json","application/json")
    except Exception as exc: error(exc)
