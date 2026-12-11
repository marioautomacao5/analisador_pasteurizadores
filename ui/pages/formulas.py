from ui import selection_labels as sl
import json
import streamlit as st
import plotly.express as px
from services.remote import database
from services.remote import catalog
from services.remote import definitions, put_formula, put_indicator, eval_formula
from services.remote import materialize_formula, list_derived_runs
from ui.components import period, error

OPS={"Soma":"add","Subtração":"subtract","Multiplicação":"multiply","Divisão":"divide","Valor absoluto":"abs","Raiz quadrada":"sqrt","Potência":"power","Arredondamento":"round","Mínimo":"min","Máximo":"max"}



def render():
    st.title("Formula — sinais derivados e indicadores")
    st.caption("Fórmulas aritméticas e indicadores. Nenhuma operação altera as amostras originais.")
    try:
        with database(True) as c:
            tag_rows=catalog(c,True); tags=[x["tag_name"] for x in tag_rows]; defs=definitions(c)
        if not tags: st.info("Catálogo analítico vazio."); return
        with st.expander("Construtor de fórmula",True):
            a,b,c=st.columns(3); fid=a.text_input("ID",placeholder="FORM_DELTA_TT07_TT06"); name=b.text_input("Nome",placeholder="Diferença térmica"); unit=c.text_input("Unidade",placeholder="°C")
            op_label=st.selectbox("Operação",list(OPS))
            x,y=st.columns(2); left_type=x.selectbox("Operando esquerdo",["Sinal","Constante"]); left_signal=x.selectbox("Sinal esquerdo",tags,format_func=sl.fmt(sl.signals(tag_rows))) if left_type=="Sinal" else None; left_value=x.number_input("Constante esquerda",value=0.0) if left_type=="Constante" else None
            right_type=y.selectbox("Operando direito",["Sinal","Constante"]); right_signal=y.selectbox("Sinal direito",tags,format_func=sl.fmt(sl.signals(tag_rows))) if right_type=="Sinal" else None; right_value=y.number_input("Constante direita",value=0.0) if right_type=="Constante" else None
            decimals=st.number_input("Casas decimais (para arredondamento)",0,10,2)
            submitted=st.button("Salvar fórmula",type="primary",key="save_formula_visual")
            if submitted:
                try:
                    left={"signal":left_signal} if left_type=="Sinal" else {"value":left_value}
                    right={"signal":right_signal} if right_type=="Sinal" else {"value":right_value}
                    op=OPS[op_label]
                    if op in ("abs","sqrt","round"):
                        expr={"operator":op,"operand":left}
                        if op=="round": expr["decimals"]=int(decimals)
                    else: expr={"operator":op,"left":left,"right":right}
                    if not fid.strip() or not name.strip(): raise ValueError("Informe ID e nome.")
                    with database(False) as conn: put_formula(conn,fid.strip(),name.strip(),expr,unit=unit or None)
                    st.success("Fórmula salva."); st.json(expr)
                    with database(True) as conn: defs=definitions(conn)
                except Exception as exc: error(exc)
        with st.expander("Editor avançado JSON — fórmulas aninhadas"):
            adv_id=st.text_input("ID da fórmula avançada",key="adv_formula_id"); adv_name=st.text_input("Nome da fórmula avançada",key="adv_formula_name"); adv_unit=st.text_input("Unidade",key="adv_formula_unit")
            raw=st.text_area("Expressão JSON",'{"operator":"subtract","left":{"signal":"TT07"},"right":{"signal":"TT06"}}',height=130)
            st.caption("Operadores: add, subtract, multiply, divide, abs, sqrt, power, round, min, max. Folhas: signal ou value.")
            if st.button("Salvar fórmula avançada"):
                try:
                    expression=json.loads(raw)
                    if not adv_id.strip() or not adv_name.strip(): raise ValueError("Informe ID e nome.")
                    with database(False) as conn: put_formula(conn,adv_id.strip(),adv_name.strip(),expression,unit=adv_unit or None)
                    st.success("Fórmula avançada salva.")
                    with database(True) as conn: defs=definitions(conn)
                except Exception as exc: error(exc)
        if defs["formulas"]:
            st.subheader("Fórmulas salvas")
            st.dataframe([{k:v for k,v in f.items() if k!="expression"} for f in defs["formulas"]],width="stretch")
            selected=st.selectbox("Fórmula para avaliar",[x["formula_id"] for x in defs["formulas"]],format_func=sl.fmt(sl.named(defs["formulas"],"formula_id"))); start,end=period("formula_eval")
            x,y=st.columns(2)
            if x.button("Avaliar fórmula"):
                with database(True) as conn: result=eval_formula(conn,selected,start,end)
                st.json({k:v for k,v in result.items() if k!="sample_preview"}); st.dataframe(result["sample_preview"],width="stretch")
            if y.button("Materializar sinal derivado"):
                try:
                    with database(False) as conn: result=materialize_formula(conn,selected,start,end)
                    st.session_state.pop("_ui_catalog_cache",None)
                    st.success(f"Sinal derivado persistido em camada separada: {result}")
                except Exception as exc: error(exc)
            with database(True) as conn: derived=list_derived_runs(conn)
            if not derived.empty: st.dataframe(derived,width="stretch")
        with st.expander("Cadastrar indicador"):
            if defs["formulas"]:
                a,b,c=st.columns(3); iid=a.text_input("ID do indicador"); iname=b.text_input("Nome do indicador"); iunit=c.text_input("Unidade do indicador")
                fid=st.selectbox("Fórmula associada",[x["formula_id"] for x in defs["formulas"]],format_func=sl.fmt(sl.named(defs["formulas"],"formula_id"))); agg=st.selectbox("Agregação",["mean","sum","min","max","count","first","last","std","duration"],format_func=sl.fmt(sl.AGG))
                if st.button("Salvar indicador"):
                    try:
                        with database(False) as conn: put_indicator(conn,iid.strip(),iname.strip(),fid,agg,unit=iunit or None)
                        st.success("Indicador salvo.")
                    except Exception as exc: error(exc)
            else: st.info("Cadastre uma fórmula primeiro.")
        if defs["indicators"]: st.subheader("Indicadores cadastrados"); st.dataframe(defs["indicators"],width="stretch")
    except Exception as exc: error(exc)
