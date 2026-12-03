import streamlit as st
from services.db import database
from services.analytics_service import definitions, put_study, run
from services.workbench import capsules_for_run, list_runs
from ui.components import period, error

def render():
    st.title("Estudos, ciclos e execução analítica")
    st.caption("Configure Conditions, indicadores e parâmetros de segmentação; o motor executa detecção, Capsules e agregações.")
    try:
        with database(True) as c: d=definitions(c)
        conds=[x for x in d["conditions"] if x["active"]]; indicators=[x for x in d["indicators"] if x["active"]]
        if not conds: st.warning("Cadastre Conditions antes de criar um estudo."); return
        with st.form("study_run_form"):
            a,b=st.columns(2); sid=a.text_input("ID do estudo","ESTUDO_CICLOS_PET"); name=b.text_input("Nome","Segmentação de ciclos PET")
            description=st.text_area("Objetivo do estudo", "Segmentação de estados e rastreabilidade de ciclos")
            selected=st.multiselect("Conditions que definem estados / ciclos",[x["condition_id"] for x in conds],default=[x["condition_id"] for x in conds])
            selected_ind=st.multiselect("Indicadores a calcular por Capsule",[x["indicator_id"] for x in indicators])
            a,b,c=st.columns(3); captype=a.selectbox("Tipo de Capsule",["PRODUCTION_CYCLE","CIP_CYCLE","BATCH","PROCESS_STATE","CUSTOM"]); gap=b.number_input("Lacuna máxima (s)",1.0,3600.0,120.0); merge=c.number_input("Unir intervalos próximos (s)",0.0,3600.0,0.0)
            start,end=period("study_period")
            submitted=st.form_submit_button("Salvar e executar estudo",type="primary")
        if submitted:
            try:
                if not sid.strip() or not name.strip() or not selected: raise ValueError("Informe ID, nome e pelo menos uma Condition.")
                with database(False) as c:
                    put_study(c,sid.strip(),name.strip(),selected,indicators=selected_ind,description=description,config={"capsule_type":captype,"max_gap_seconds":gap,"merge_gap_seconds":merge,"aggregation":"mean","group_by":["indicator","capsule_type"]})
                    result=run(c,sid.strip(),start,end)
                st.success("Execução concluída."); st.json(result)
            except Exception as exc: error(exc)
        st.subheader("Execuções anteriores")
        with database(True) as c: runs=list_runs(c)
        if runs.empty: st.info("Nenhuma execução registrada.")
        else:
            st.dataframe(runs,use_container_width=True)
            chosen=st.selectbox("Execução para inspecionar",runs.run_id.tolist())
            with database(True) as c: caps=capsules_for_run(c,chosen)
            st.write(f"Capsules geradas: **{len(caps)}**")
            if not caps.empty: st.dataframe(caps,use_container_width=True)
    except Exception as exc: error(exc)
