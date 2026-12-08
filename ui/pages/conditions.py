import json
import streamlit as st
from services.remote import database
from services.remote import catalog
from services.remote import definitions, put_condition, eval_condition
from ui.components import period, error

OPS = ["greater_than", "greater_equal", "less_than", "less_equal", "equal", "not_equal", "between", "is_null", "is_not_null"]
LABELS = {"greater_than": ">", "greater_equal": ">=", "less_than": "<", "less_equal": "<=", "equal": "=", "not_equal": "!=", "between": "entre", "is_null": "é nulo", "is_not_null": "não é nulo"}

def render():
    st.title("Conditions — construtor de condições")
    st.caption("Crie regras simples ou compostas. As expressões são salvas no motor analytics existente.")
    try:
        with database(True) as c:
            tags = [x["tag_name"] for x in catalog(c, True)]
            defs = definitions(c)
        if not tags:
            st.warning("Nenhum sinal analítico disponível."); return
        with st.expander("Construtor visual", expanded=True):
            a,b = st.columns(2)
            cid = a.text_input("ID da Condition", placeholder="COND_TT07_ESTERILIZACAO")
            name = b.text_input("Nome", placeholder="Temperatura de esterilização")
            description = st.text_input("Descrição / finalidade")
            logic = st.radio("Combinação das regras", ["and", "or"], horizontal=True, format_func=lambda x: "TODAS (AND)" if x == "and" else "QUALQUER (OR)")
            count = st.number_input("Quantidade de regras", min_value=1, max_value=5, value=2, step=1)
            clauses = []
            for i in range(int(count)):
                st.markdown(f"**Regra {i+1}**")
                x,y,z = st.columns([2,1.5,1.5])
                sig = x.selectbox(f"Sinal {i+1}", tags, key=f"cond_sig_{i}")
                op = y.selectbox(f"Operador {i+1}", OPS, key=f"cond_op_{i}", format_func=lambda v: LABELS[v])
                if op == "between":
                    lo = z.number_input(f"Mínimo {i+1}", value=0.0, key=f"cond_lo_{i}")
                    hi = st.number_input(f"Máximo {i+1}", value=100.0, key=f"cond_hi_{i}")
                    clauses.append({"operator": op, "signal": sig, "minimum": lo, "maximum": hi})
                elif op not in ("is_null", "is_not_null"):
                    val = z.number_input(f"Valor {i+1}", value=0.0, key=f"cond_val_{i}")
                    clauses.append({"operator": op, "signal": sig, "value": val})
                else:
                    clauses.append({"operator": op, "signal": sig})
            submitted = st.button("Salvar Condition", type="primary", key="save_condition_visual")
            if submitted:
                try:
                    if not cid.strip() or not name.strip(): raise ValueError("Informe ID e nome.")
                    expression = clauses[0] if len(clauses) == 1 else {"operator": logic, "conditions": clauses}
                    for clause in clauses:
                        if clause["operator"] == "between":
                            if clause["minimum"] > clause["maximum"]:
                                raise ValueError("O mínimo não pode superar o máximo.")
                    with st.spinner("Salvando Condition..."):
                        with database(False) as c:
                            put_condition(c, cid.strip(), name.strip(), expression, description)
                    with database(True) as c:
                        defs = definitions(c)
                    st.success("Condition salva no DuckDB.")
                except Exception as exc: error(exc)
        with st.expander("Editor avançado JSON — expressões aninhadas"):
            adv_id=st.text_input("ID da Condition avançada",key="adv_condition_id")
            adv_name=st.text_input("Nome da Condition avançada",key="adv_condition_name")
            adv_desc=st.text_input("Descrição",key="adv_condition_desc")
            raw = st.text_area("Expressão JSON", '{\n  "operator": "and",\n  "conditions": [\n    {"operator": "greater_equal", "signal": "TT07", "value": 98},\n    {"operator": "less_equal", "signal": "TT07", "value": 103}\n  ]\n}', height=180)
            x,y=st.columns(2)
            if x.button("Validar JSON"):
                try:
                    parsed = json.loads(raw)
                    st.json(parsed)
                    st.success("JSON sintaticamente válido. A validação de sinais ocorre ao avaliar.")
                except Exception as exc: error(exc)
            if y.button("Salvar Condition avançada"):
                try:
                    parsed=json.loads(raw)
                    if not adv_id.strip() or not adv_name.strip(): raise ValueError("Informe ID e nome.")
                    with database(False) as c: put_condition(c,adv_id.strip(),adv_name.strip(),parsed,adv_desc)
                    st.success("Condition avançada salva.")
                except Exception as exc: error(exc)
        st.subheader("Conditions cadastradas")
        if defs["conditions"]:
            st.dataframe([{k:v for k,v in row.items() if k != "expression"} for row in defs["conditions"]], width="stretch")
            chosen = st.selectbox("Condition para avaliação", [x["condition_id"] for x in defs["conditions"]])
            start,end = period("condition_eval")
            if st.button("Avaliar Condition", type="primary"):
                with database(True) as c: result = eval_condition(c, chosen, start, end)
                a,b,d = st.columns(3); a.metric("Amostras avaliadas", result["total_samples"]); b.metric("Correspondências", result["matching_samples"]); d.metric("Aderência", f"{result['match_percentage']:.2f}%")
                st.dataframe(result["sample_preview"], width="stretch")
        else: st.info("Cadastre a primeira Condition para habilitar a segmentação.")
    except Exception as exc: error(exc)
