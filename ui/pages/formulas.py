import json
import streamlit as st
from services.db import database
from services.catalog import catalog
from services.analytics_service import definitions,put_formula,put_indicator,eval_formula
from ui.components import period,error
def render():
    st.title("Fórmulas e sinais derivados")
    try:
        with database(True) as c:
            tags=[x["tag_name"] for x in catalog(c,True)];defs=definitions(c)
        with st.expander("Cadastrar fórmula",True):
            fid=st.text_input("ID da fórmula");name=st.text_input("Nome da fórmula");unit=st.text_input("Unidade")
            sig=st.selectbox("Sinal de exemplo",tags or ["TT07"])
            raw=st.text_area("Expressão JSON",json.dumps({"operator":"subtract","left":{"signal":sig},"right":{"value":100}},indent=2),height=180)
            st.caption("Operadores: add, subtract, multiply, divide, abs, sqrt, power, round, min, max. Folhas: signal ou value.")
            if st.button("Salvar fórmula"):
                try:
                    with database(False) as c:put_formula(c,fid.strip(),name.strip(),json.loads(raw),unit=unit or None)
                    st.success("Fórmula salva.")
                except Exception as e:error(e)
        defs=definitions(c) if False else defs
        if defs["formulas"]:
            f=st.selectbox("Fórmula para avaliar",[x["formula_id"] for x in defs["formulas"]]);start,end=period("form")
            if st.button("Calcular prévia"):
                with database(True) as c:r=eval_formula(c,f,start,end)
                st.json({k:v for k,v in r.items() if k!="sample_preview"});st.dataframe(r["sample_preview"],use_container_width=True)
        with st.expander("Cadastrar indicador"):
            if defs["formulas"]:
                iid=st.text_input("ID do indicador");iname=st.text_input("Nome do indicador")
                f=st.selectbox("Fórmula", [x["formula_id"] for x in defs["formulas"]]);agg=st.selectbox("Agregação",["mean","sum","min","max","count","first","last","std"])
                if st.button("Salvar indicador"):
                    with database(False) as c:put_indicator(c,iid.strip(),iname.strip(),f,agg)
                    st.success("Indicador salvo.")
            else:st.info("Cadastre uma fórmula primeiro.")
    except Exception as e:error(e)
