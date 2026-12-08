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


def render():

    # ==========================================================
    # ESTILO VISUAL
    # ==========================================================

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
        "Crie regras simples ou compostas. "
        "As expressões são salvas no motor analytics existente."
    )

    try:

        # ======================================================
        # CARREGAMENTO DO CATÁLOGO E DEFINIÇÕES
        # ======================================================

        with database(True) as c:
            tags = [
                x["tag_name"]
                for x in catalog(c, True)
            ]

            defs = definitions(c)

        if not tags:
            st.warning("Nenhum sinal analítico disponível.")
            return

        # ======================================================
        # CONSTRUTOR VISUAL
        # ======================================================

        with st.expander("Construtor visual", expanded=True):

            a, b = st.columns(2)

            cid = a.text_input(
                "ID da Condition",
                placeholder="COND_TT07_ESTERILIZACAO",
                key="condition_visual_id"
            )

            name = b.text_input(
                "Nome",
                placeholder="Temperatura de esterilização",
                key="condition_visual_name"
            )

            description = st.text_input(
                "Descrição / finalidade",
                key="condition_visual_description"
            )

            logic = st.radio(
                "Combinação das regras",
                ["and", "or"],
                horizontal=True,
                format_func=lambda x: (
                    "TODAS (AND)"
                    if x == "and"
                    else "QUALQUER (OR)"
                ),
                key="condition_visual_logic"
            )

            count = st.number_input(
                "Quantidade de regras",
                min_value=1,
                max_value=5,
                value=2,
                step=1,
                key="condition_rule_count"
            )

            clauses = []

            # ==================================================
            # GERAÇÃO DINÂMICA DAS REGRAS
            # ==================================================

            for i in range(int(count)):

                st.divider()

                st.markdown(f"**Regra {i + 1}**")

                x, y, z = st.columns([2, 1.5, 1.5])

                sig = x.selectbox(
                    f"Sinal {i + 1}",
                    tags,
                    key=f"cond_sig_{i}"
                )

                op = y.selectbox(
                    f"Operador {i + 1}",
                    OPS,
                    key=f"cond_op_{i}",
                    format_func=lambda v: LABELS[v]
                )

                # Operador entre

                if op == "between":

                    lo = z.number_input(
                        f"Mínimo {i + 1}",
                        value=0.0,
                        key=f"cond_lo_{i}"
                    )

                    hi = st.number_input(
                        f"Máximo {i + 1}",
                        value=100.0,
                        key=f"cond_hi_{i}"
                    )

                    clauses.append({
                        "operator": op,
                        "signal": sig,
                        "minimum": lo,
                        "maximum": hi
                    })

                # Operadores sem valor numérico

                elif op in ("is_null", "is_not_null"):

                    clauses.append({
                        "operator": op,
                        "signal": sig
                    })

                # Operadores convencionais

                else:

                    val = z.number_input(
                        f"Valor {i + 1}",
                        value=0.0,
                        key=f"cond_val_{i}"
                    )

                    clauses.append({
                        "operator": op,
                        "signal": sig,
                        "value": val
                    })

            st.divider()

            # ==================================================
            # CONSTRUÇÃO DA EXPRESSÃO
            # ==================================================

            expression = (
                clauses[0]
                if len(clauses) == 1
                else {
                    "operator": logic,
                    "conditions": clauses
                }
            )

            # Pré-visualização da expressão

            with st.expander("Visualizar expressão JSON"):

                st.json(expression)

            # ==================================================
            # SALVAMENTO DA CONDITION
            # ==================================================

            if st.button(
                "Salvar Condition",
                type="primary",
                key="save_condition_visual"
            ):

                try:

                    if not cid.strip():
                        raise ValueError(
                            "Informe o ID da Condition."
                        )

                    if not name.strip():
                        raise ValueError(
                            "Informe o nome da Condition."
                        )

                    for i, clause in enumerate(clauses):

                        if clause["operator"] == "between":

                            if clause["minimum"] > clause["maximum"]:

                                raise ValueError(
                                    f"Regra {i + 1}: "
                                    "o mínimo não pode superar o máximo."
                                )

                    with st.spinner("Salvando Condition..."):

                        with database(False) as c:

                            put_condition(
                                c,
                                cid.strip(),
                                name.strip(),
                                expression,
                                description
                            )

                    st.success(
                        f"Condition '{cid.strip()}' salva com sucesso."
                    )

                    # Atualiza as definições cadastradas

                    with database(True) as c:
                        defs = definitions(c)

                except Exception as exc:
                    error(exc)

        # ======================================================
        # EDITOR AVANÇADO JSON
        # ======================================================

        with st.expander(
            "Editor avançado JSON — expressões aninhadas"
        ):

            adv_id = st.text_input(
                "ID da Condition avançada",
                key="adv_condition_id"
            )

            adv_name = st.text_input(
                "Nome da Condition avançada",
                key="adv_condition_name"
            )

            adv_desc = st.text_input(
                "Descrição",
                key="adv_condition_desc"
            )

            default_json = json.dumps(
                {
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
                },
                indent=4,
                ensure_ascii=False
            )

            raw = st.text_area(
                "Expressão JSON",
                value=default_json,
                height=350,
                key="adv_condition_json"
            )

            x, y = st.columns(2)

            # ==================================================
            # VALIDAÇÃO JSON
            # ==================================================

            if x.button(
                "Validar JSON",
                key="validate_condition_json"
            ):

                try:

                    parsed = json.loads(raw)

                    st.json(parsed)

                    st.success(
                        "JSON sintaticamente válido. "
                        "A validação dos sinais ocorre ao avaliar."
                    )

                except Exception as exc:
                    error(exc)

            # ==================================================
            # SALVAMENTO DA CONDITION AVANÇADA
            # ==================================================

            if y.button(
                "Salvar Condition avançada",
                type="primary",
                key="save_condition_advanced"
            ):

                try:

                    parsed = json.loads(raw)

                    if not adv_id.strip():
                        raise ValueError(
                            "Informe o ID da Condition."
                        )

                    if not adv_name.strip():
                        raise ValueError(
                            "Informe o nome da Condition."
                        )

                    with st.spinner(
                        "Salvando Condition avançada..."
                    ):

                        with database(False) as c:

                            put_condition(
                                c,
                                adv_id.strip(),
                                adv_name.strip(),
                                parsed,
                                adv_desc
                            )

                    st.success(
                        "Condition avançada salva com sucesso."
                    )

                    with database(True) as c:
                        defs = definitions(c)

                except Exception as exc:
                    error(exc)

        # ======================================================
        # CONDITIONS CADASTRADAS
        # ======================================================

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

            chosen = st.selectbox(
                "Condition para avaliação",
                [
                    x["condition_id"]
                    for x in registered
                ],
                key="condition_eval_selected"
            )

            start, end = period("condition_eval")

            # ==================================================
            # AVALIAÇÃO DA CONDITION
            # ==================================================

            if st.button(
                "Avaliar Condition",
                type="primary",
                key="evaluate_condition"
            ):

                try:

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