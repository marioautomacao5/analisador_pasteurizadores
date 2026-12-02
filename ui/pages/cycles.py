import streamlit as st
from services.db import database
from services.analytics_service import definitions,put_study,run
from services.profile_service import capsules
from ui.components import period,error
def render():
    st.title("Ciclos e Capsules")
    try:
        with database(True) as c:d=definitions(c)
        conds=d["conditions"]
        if not conds:st.info("Cadastre Conditions antes de segmentar ciclos.");return
        with st.expander("Criar estudo de segmentação",True):
            sid=st.text_input("ID do estudo", "ESTUDO_CICLOS_PET");name=st.text_input("Nome do estudo","Segmentação de ciclos PET")
            chosen=st.multiselect("Conditions que definem os intervalos",[x["condition_id"] for x in conds],default=[x["condition_id"] for x in conds if x["active"]])
            captype=st.selectbox("Tipo de Capsule",["PRODUCTION_CYCLE","CIP_CYCLE","BATCH","PROCESS_STATE"])
            gap=st.number_input("Lacuna máxima entre amostras (s)",min_value=1.0,value=120.0)
            merge=st.number_input("Unir intervalos separados por até (s)",min_value=0.0,value=0.0)
            start,end=period("study")
            if st.button("Salvar e executar estudo",type="primary"):
                try:
                    with database(False) as c:
                        put_study(c,sid,name,chosen,config={"capsule_type":captype,"max_gap_seconds":gap,"merge_gap_seconds":merge})
                        result=run(c,sid,start,end)
                    st.success("Estudo concluído.");st.json(result)
                except Exception as e:error(e)
        st.subheader("Capsules disponíveis")
        with database(True) as c:
            rows=capsules(c)
            if rows:st.dataframe(rows,use_container_width=True)
            else:st.info("Nenhuma Capsule gerada ainda.")
    except Exception as e:error(e)
