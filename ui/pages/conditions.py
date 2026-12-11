from ui import selection_labels as sl
import json
import streamlit as st

from services.remote import database
from services.remote import catalog
from services.remote import definitions, put_condition, eval_condition
from ui.components import period, error


OPS = [
    "greater_than",
    "greater_equal",
    "less_than",
    "less_equal",
    "equal",
    "not_equal",
    "between",
    "is_null",
    "is_not_null",
]

LABELS = {
    "greater_than": ">",
    "greater_equal": ">=",
    "less_than": "<",
    "less_equal": "<=",
    "equal": "=",
    "not_equal": "!=",
    "between": "entre",
    "is_null": "é nulo",
    "is_not_null": "não é nulo",
}

DEFAULT_EXPRESSION = {
    "operator": "and",
    "conditions": [
        {
            "operator": "greater_equal",
            "signal": "TT07",
            "value": 98
        },
        {
            "operator": "less_equal",
            "signal": "TT07",
            "value": 103
        }
    ]
}


# ==========================================================
# FUNÇÕES AUXILIARES
# ==========================================================

def format_json(expression):

    if isinstance(expression, str):
        expression = json.loads(expression)

    return json.dumps(
        expression,
        indent=4,
        ensure_ascii=False
    )


def load_advanced_condition(registered):

    selected = st.session_state.get(
        "adv_condition_selector", ""
    )

    if not selected:

        st.session_state["adv_condition_id"] = ""
        st.session_state["adv_condition_name"] = ""
        st.session_state["adv_condition_desc"] = ""

        st.session_state["adv_condition_json"] = format_json(
            DEFAULT_EXPRESSION
        )

        return

    row = registered[selected]

    # Converte antes de atualizar os campos.
    expression = format_json(row["expression"])

    st.session_state["adv_condition_id"] = row["condition_id"]

    st.session_state["adv_condition_name"] = (
        row.get("name")
        or row.get("condition_name")
        or ""
    )

    st.session_state["adv_condition_desc"] = (
        row.get("description") or ""
    )

    st.session_state["adv_condition_json"] = expression


def save_condition(cid, name, expression, description, create_only=False):

    if not cid.strip():
        raise ValueError("Informe o ID da Condition.")

    if not name.strip():
        raise ValueError("Informe o nome da Condition.")

    if not isinstance(expression, dict):
        raise ValueError("A expressão deve ser um objeto JSON.")

    with database(False) as c:

        put_condition(
            c,
            cid.strip(),
            name.strip(),
            expression,
            description, create_only=create_only
        )


def refresh_definitions():

    with database(True) as c:
        return definitions(c)


# ==========================================================
# PÁGINA PRINCIPAL
# ==========================================================

def render():

    # ======================================================
    # ESTILO VISUAL
    # ======================================================

    st.markdown("""
        <style>
        div[data-testid="stTextArea"] textarea {
            color: #1F2937 !important;
            -webkit-text-fill-color: #1F2937 !important;
            background-color: #F8FAFC !important;
            font-family: monospace !important;
            font-size: 14px !important;
            caret-color: #1F2937 !important;
        }
        </style>
    """, unsafe_allow_html=True)

    st.title("Conditions — construtor de condições")

    st.caption(
        "Crie, edite e avalie condições simples ou compostas."
    )

    try:

        # ==================================================
        # CATÁLOGO E DEFINIÇÕES
        # ==================================================

        with database(True) as c:

            tag_rows = catalog(c, True)
            tags = [x["tag_name"] for x in tag_rows]

            defs = definitions(c)

        temporal_panel(defs)

        if not tags:
            st.warning("Nenhum sinal analítico disponível.")
            return

        # ==================================================
        # CONSTRUTOR VISUAL
        # ==================================================

        from ui.condition_builder import render_builder
        if render_builder(tags, tag_rows, defs, save_condition):
            defs = refresh_definitions()

        # ==================================================
        # EDITOR AVANÇADO JSON
        # ==================================================

        with st.expander(
            "Editor avançado JSON — expressões aninhadas"
        ):

            registered_conditions = {
                row["condition_id"]: row
                for row in defs.get("conditions", [])
            }

            # ==============================================
            # INICIALIZAÇÃO DO EDITOR
            # ==============================================

            defaults = {
                "adv_condition_id": "",
                "adv_condition_name": "",
                "adv_condition_desc": "",
                "adv_condition_json": format_json(
                    DEFAULT_EXPRESSION
                ),
            }

            for key, value in defaults.items():

                if key not in st.session_state:
                    st.session_state[key] = value

            # ==============================================
            # SELEÇÃO DE CONDITION EXISTENTE
            # ==============================================

            st.selectbox(
                "Selecionar Condition existente",
                options=[""] + list(registered_conditions),
                format_func=lambda x: (
                    f"{x} — "
                    f"{registered_conditions[x].get('name') or registered_conditions[x].get('condition_name') or ''}"
                    if x
                    else "Nova Condition"
                ),
                key="adv_condition_selector",
                on_change=load_advanced_condition,
                args=(registered_conditions,)
            )

            selected = st.session_state.get(
                "adv_condition_selector", ""
            )

            if selected:

                st.caption(
                    f"Editando Condition: {selected}"
                )

            else:

                st.caption(
                    "Modo de criação de uma nova Condition."
                )

            # ==============================================
            # RECARREGAR OU LIMPAR EDITOR
            # ==============================================

            st.button(
                "Recarregar Condition"
                if selected
                else "Limpar editor",
                key="reload_condition_advanced",
                on_click=load_advanced_condition,
                args=(registered_conditions,)
            )

            # ==============================================
            # METADADOS DA CONDITION
            # ==============================================

            a, b = st.columns(2)

            adv_id = a.text_input(
                "ID da Condition avançada",
                key="adv_condition_id", disabled=bool(selected)
            )

            adv_name = b.text_input(
                "Nome da Condition avançada",
                key="adv_condition_name"
            )

            adv_desc = st.text_input(
                "Descrição",
                key="adv_condition_desc"
            )

            # ==============================================
            # EDITOR JSON
            # ==============================================

            raw = st.text_area(
                "Expressão JSON",
                height=350,
                key="adv_condition_json"
            )

            x, y = st.columns(2)

            # ==============================================
            # VALIDAR JSON
            # ==============================================

            if x.button(
                "Validar JSON",
                key="validate_condition_json"
            ):

                try:

                    parsed = json.loads(raw)

                    if not isinstance(parsed, dict):
                        raise ValueError(
                            "A expressão deve ser um objeto JSON."
                        )

                    st.json(parsed)

                    st.success(
                        "JSON sintaticamente válido. "
                        "A validação dos sinais ocorre ao avaliar."
                    )

                except Exception as exc:
                    error(exc)

            # ==============================================
            # SALVAR OU ATUALIZAR CONDITION
            # ==============================================

            if y.button(
                "Atualizar Condition"
                if selected
                else "Salvar Condition avançada",
                type="primary",
                key="save_condition_advanced"
            ):

                try:

                    parsed = json.loads(raw)

                    if selected and adv_id.strip() != selected:

                        raise ValueError(
                            "Para atualizar uma Condition, "
                            "mantenha seu ID original. "
                            "Para criar outra, selecione "
                            "'Nova Condition'."
                        )

                    with st.spinner("Salvando Condition..."):

                        save_condition(
                            adv_id,
                            adv_name,
                            parsed,
                            adv_desc, create_only=not bool(selected)
                        )

                    st.success(
                        f"Condition '{adv_id.strip()}' "
                        "salva com sucesso."
                    )

                    defs = refresh_definitions()

                except Exception as exc:
                    error(exc)

        # ==================================================
        # CONDITIONS CADASTRADAS
        # ==================================================

        st.divider()

        st.subheader("Conditions cadastradas")

        registered = defs.get("conditions", [])

        if registered:

            st.dataframe(
                [
                    {
                        k: v
                        for k, v in row.items()
                        if k != "expression"
                    }
                    for row in registered
                ],
                width="stretch",
                hide_index=True
            )

            # ==============================================
            # SELEÇÃO PARA AVALIAÇÃO
            # ==============================================

            chosen = st.selectbox(
                "Condition para avaliação",
                [
                    x["condition_id"]
                    for x in registered
                ],
                format_func=sl.fmt(sl.named(registered, "condition_id")),
                key="condition_eval_selected"
            )

            start, end = period("condition_eval")

            # ==============================================
            # AVALIAÇÃO DA CONDITION
            # ==============================================

            if st.button(
                "Avaliar Condition",
                type="primary",
                key="evaluate_condition"
            ):

                try:

                    if start >= end:
                        raise ValueError(
                            "O início deve ser anterior ao fim."
                        )

                    with st.spinner("Avaliando Condition..."):

                        with database(True) as c:

                            result = eval_condition(
                                c,
                                chosen,
                                start,
                                end
                            )

                    a, b, d = st.columns(3)

                    a.metric(
                        "Amostras avaliadas",
                        result["total_samples"]
                    )

                    b.metric(
                        "Correspondências",
                        result["matching_samples"]
                    )

                    d.metric(
                        "Aderência",
                        f"{result['match_percentage']:.2f}%"
                    )

                    st.dataframe(
                        result["sample_preview"],
                        width="stretch",
                        hide_index=True
                    )

                except Exception as exc:
                    error(exc)

        else:

            st.info(
                "Cadastre a primeira Condition "
                "para habilitar a segmentação."
            )

    except Exception as exc:
        error(exc)

def temporal_panel(defs):
    with st.expander("Condição temporal — duração de ocorrências"):
        st.caption("Somente ocorrências completas, com transições observadas. Lacunas, nulos e timestamps duplicados interrompem a validação. Referência estatística exige três ocorrências completas.")
        all_rows={r['condition_id']:r for r in defs.get('conditions',[])}
        rows={k:r for k,r in all_rows.items() if r.get('active',True)}
        if not rows: return
        base=st.selectbox('Condição de origem',list(rows),index=None,placeholder='Selecione a origem',key='temporal_base')
        with st.form('temporal_form'):
            cid=st.text_input('ID da condição temporal')
            name=st.text_input('Nome da condição temporal')
            mode=st.selectbox('Referência',['fixed','mean','median','percentile'],format_func=lambda x:{'fixed':'Segundos','mean':'Média × fator','median':'Mediana × fator','percentile':'Percentil × fator'}[x])
            op=st.selectbox('Comparação',['greater_equal','greater_than','less_equal','less_than','between','outside'],format_func=lambda x:{'greater_equal':'≥','greater_than':'>','less_equal':'≤','less_than':'<','between':'Entre','outside':'Fora'}[x])
            lo=st.number_input('Limite inferior / valor (segundos ou fator)',min_value=0.,value=60.)
            hi=st.number_input('Limite superior (para intervalo)',min_value=0.,value=120.)
            gap=st.number_input('Lacuna máxima (s)',min_value=0.001,value=3.)
            a=st.text_input('Início da referência (ISO, se estatística)')
            b=st.text_input('Fim da referência (ISO, se estatística)')
            q=st.number_input('Percentil (0 a 1)',min_value=0.,max_value=1.,value=0.5)
            confirm=st.checkbox('Confirmo substituir a definição se o ID já existir')
            if st.form_submit_button('Salvar condição temporal'):
                try:
                    if base is None: raise ValueError('Selecione a condição de origem')
                    if cid.strip()==base: raise ValueError('Use ID diferente da origem')
                    if cid.strip() in all_rows and not confirm: raise ValueError('Confirme atualização')
                    expr=rows[base]['expression']; expr=json.loads(expr) if isinstance(expr,str) else expr
                    if 'duration_filter' in json.dumps(expr): raise ValueError('Origem temporal aninhada não suportada')
                    if op in ('between','outside') and hi<lo: raise ValueError('Limites invertidos')
                    if mode!='fixed':
                        from datetime import datetime
                        x,y=datetime.fromisoformat(a),datetime.fromisoformat(b)
                        if x>=y or x.tzinfo or y.tzinfo: raise ValueError('Referência inválida')
                    expression=dict(operator='duration_filter',condition=expr,comparison=op,mode=mode,minimum=lo,maximum=hi,max_gap_seconds=gap,reference_start=a,reference_end=b,percentile=q,source_condition_id=base)
                    save_condition(cid,name,expression,'Filtro temporal; expressão de origem copiada: '+base,create_only=not confirm)
                    st.success('Condição salva. Avalie no painel abaixo após atualizar a página.')
                except Exception as exc: error(exc)
