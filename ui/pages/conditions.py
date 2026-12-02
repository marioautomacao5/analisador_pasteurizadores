import json
import streamlit as st
from services.db import database
from services.catalog import catalog
from services.analytics_service import definitions,put_condition,eval_condition
from ui.components import period,error
def render():
    st.title("Conditions")
    st.caption("O editor usa o formato JSON do motor analytics.conditions.")
    try:
        with database(True) as c:
            tags=[x["tag_name"] for x in catalog(c,True)];defs=definitions(c)
        with st.expander("Cadastrar / atualizar condição",True):
            cid=st.text_input("ID",placeholder="COND_PRODUCAO_PET");name=st.text_input("Nome");desc=st.text_input("Descrição")
            sig=st.selectbox("Sinal de exemplo",tags or ["TT07"])
            example={"operator":"and","conditions":[{"operator":"greater_equal","signal":sig,"value":98},{"operator":"less_equal","signal":sig,"value":103}]}
            raw=st.text_area("Expressão JSON",json.dumps(example,ensure_ascii=False,indent=2),height=210)
            st.caption("Operadores: greater_than, greater_equal, less_than, less_equal, equal, not_equal, between, is_null, is_not_null, and, or, not.")
            if st.button("Salvar condição"):
                try:
                    with database(False) as c:put_condition(c,cid.strip(),name.strip(),json.loads(raw),desc)
                    st.success("Condição salva.")
                except Exception as e:error(e)
        if defs["conditions"]:
            st.subheader("Condições existentes")
            st.dataframe([{k:v for k,v in x.items() if k!="expression"} for x in defs["conditions"]],use_container_width=True)
            chosen=st.selectbox("Condição para avaliar",[x["condition_id"] for x in defs["conditions"]])
            start,end=period("cond")
            if st.button("Avaliar"):
                with database(True) as c:r=eval_condition(c,chosen,start,end)
                st.metric("Correspondência",f"{r['match_percentage']}%")
                st.json(r)
    except Exception as e:error(e)
