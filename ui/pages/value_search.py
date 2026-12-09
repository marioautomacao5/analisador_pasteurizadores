from ui import selection_labels as sl
import streamlit as st
import plotly.express as px

from services.remote import database, catalog, value_search
from ui.components import period, error
from ui.chart_controls import interactive_chart


OPS = [
    "Maior que",
    "Maior ou igual",
    "Menor que",
    "Menor ou igual",
    "Igual",
    "Diferente",
    "Entre",
    "Nulo",
    "Não nulo"
]


def render():
    st.title("Value Search — busca por valores")

    st.caption(
        "Localize ocorrências de sinais originais e derivados "
        "por faixa, limite ou ausência de valor."
    )

    try:
        with database(True) as c:
            tag_rows = catalog(c, True)
            tags = [x["tag_name"] for x in tag_rows]

        if not tags:
            st.info("Catálogo analítico vazio.")
            return

        # Formulário sem recargas durante o preenchimento
        with st.form("value_search_form"):

            a, b = st.columns(2)

            signal = a.selectbox("Sinal", tags, format_func=sl.fmt(sl.signals(tag_rows)))
            op = b.selectbox("Critério", OPS)

            x, y, z = st.columns(3)

            comparison_value = x.number_input(
                "Valor de comparação",
                value=0.0
            )

            lower_value = y.number_input(
                "Mínimo",
                value=0.0
            )

            upper_value = z.number_input(
                "Máximo",
                value=100.0
            )

            st.caption(
                "Para o critério Entre, utilize Mínimo e Máximo. "
                "Para Nulo e Não nulo, os valores são ignorados. "
                "Nos demais critérios, utilize Valor de comparação."
            )

            start, end = period("value_search")

            limit = st.number_input(
                "Máximo de ocorrências",
                min_value=100,
                max_value=100000,
                value=10000,
                step=100
            )

            submitted = st.form_submit_button(
                "Pesquisar ocorrências",
                type="primary"
            )

        # Executar somente após confirmação
        if submitted:

            value = minimum = maximum = None

            valid = True

            if start >= end:
                st.warning(
                    "A data final deve ser posterior à inicial."
                )
                valid = False

            if op == "Entre":
                minimum = lower_value
                maximum = upper_value

                if minimum > maximum:
                    st.warning(
                        "O mínimo não pode ser maior que o máximo."
                    )
                    valid = False

            elif op not in ("Nulo", "Não nulo"):
                value = comparison_value

            if valid:
                with st.spinner("Pesquisando ocorrências..."):

                    with database(True) as c:
                        df = value_search(
                            c,
                            signal,
                            op,
                            value,
                            minimum,
                            maximum,
                            start,
                            end,
                            int(limit)
                        )

                # Persistência dos resultados na sessão
                st.session_state["value_search_result"] = {
                    "df": df,
                    "signal": signal,
                    "op": op,
                    "start": start,
                    "end": end
                }

        # Exibição independente do formulário
        result = st.session_state.get("value_search_result")

        if result is not None:

            df = result["df"]
            result_signal = result["signal"]

            st.divider()

            st.subheader("Resultados da pesquisa")

            st.caption(
                f"Sinal: {result_signal} | "
                f"Critério: {result['op']} | "
                f"Período: {result['start']:%d/%m/%Y %H:%M} "
                f"até {result['end']:%d/%m/%Y %H:%M}"
            )

            st.metric(
                "Ocorrências encontradas",
                len(df)
            )

            if not df.empty:

                fig = px.scatter(
                    df,
                    x="sample_timestamp",
                    y="value",
                    title=f"Value Search — {result_signal}",
                    labels={
                        "sample_timestamp": "Tempo",
                        "value": "Valor"
                    }
                )

                interactive_chart(
                    fig,
                    use_container_width=True
                )

                st.dataframe(
                    df,
                    use_container_width=True
                )

                st.download_button(
                    "Exportar CSV",
                    df.to_csv(index=False).encode("utf-8-sig"),
                    f"value_search_{result_signal}.csv",
                    "text/csv",
                    on_click="ignore"
                )

            else:
                st.info(
                    "Nenhuma ocorrência para os critérios informados."
                )

    except Exception as exc:
        error(exc)