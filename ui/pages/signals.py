import streamlit as st
import plotly.express as px
import pandas as pd

from services.remote import database
from services.remote import catalog, values
from ui.components import period, error


def render():
    st.title("Signal Explorer — explorador de sinais")
    st.caption(
        "Consulte o catálogo, metadados e tendências históricas "
        "dos sinais operacionais."
    )

    try:
        with database(True) as c:
            tags = catalog(c)

        if not tags:
            st.info("Catálogo vazio.")
            return

        dfcat = pd.DataFrame(tags)

        query = st.text_input(
            "Filtrar sinais por nome, área ou função"
        )

        if query:
            mask = dfcat.astype(str).apply(
                lambda col: col.str.contains(
                    query,
                    case=False,
                    na=False
                )
            ).any(axis=1)

            dfcat = dfcat[mask]

        st.dataframe(dfcat, use_container_width=True)

        names = dfcat.tag_name.tolist()

        if not names:
            return

        signal = st.selectbox(
            "Sinal para tendência",
            names
        )

        start, end = period("signals")

        limit = st.number_input(
            "Limite de amostras",
            min_value=1000,
            max_value=100000,
            value=50000,
            step=1000
        )

        # Consulta ao banco
        if st.button("Consultar tendência", type="primary"):

            with database(True) as c:
                df = values(
                    c,
                    signal,
                    start,
                    end,
                    int(limit)
                )

            if df.empty:
                st.session_state["signals_df"] = None
                st.warning("Sem amostras no período.")
                return

            df["value"] = pd.to_numeric(
                df["value"],
                errors="coerce"
            )

            df = df.dropna(subset=["value"]).copy()

            if df.empty:
                st.session_state["signals_df"] = None
                st.warning("Não existem valores numéricos válidos.")
                return

            # Guarda os dados na sessão para evitar nova consulta
            # quando o usuário alterar os controles do gráfico.
            st.session_state["signals_df"] = df
            st.session_state["signals_signal"] = signal

            # Inicializa a escala com os limites dos dados consultados.
            st.session_state["signals_y_min"] = float(df["value"].min())
            st.session_state["signals_y_max"] = float(df["value"].max())

        # Recupera os dados da sessão
        df = st.session_state.get("signals_df")

        if df is None:
            return

        signal_atual = st.session_state.get(
            "signals_signal",
            signal
        )

        st.divider()
        st.subheader(f"Tendência: {signal_atual}")

        # Controles de escala do eixo Y
        escala = st.radio(
            "Escala do eixo Y",
            ["Automática", "Manual"],
            horizontal=True,
            key="signals_y_mode"
        )

        y_min = None
        y_max = None

        if escala == "Manual":

            col1, col2 = st.columns(2)

            with col1:
                y_min = st.number_input(
                    "Y mínimo",
                    key="signals_y_min",
                    format="%.6f"
                )

            with col2:
                y_max = st.number_input(
                    "Y máximo",
                    key="signals_y_max",
                    format="%.6f"
                )

            if y_min >= y_max:
                st.error(
                    "O valor mínimo do eixo Y deve ser menor "
                    "que o valor máximo."
                )
                return

        # Criação do gráfico
        fig = px.line(
            df,
            x="sample_timestamp",
            y="value",
            title=signal_atual
        )

        if escala == "Manual":
            fig.update_yaxes(
                range=[float(y_min), float(y_max)],
                autorange=False
            )
        else:
            fig.update_yaxes(autorange=True)

        fig.update_layout(
            xaxis_title="Data e hora",
            yaxis_title="Valor do sinal",
            hovermode="x unified"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        # Indicadores
        a, b, c, d = st.columns(4)

        a.metric("Amostras", len(df))
        b.metric("Mínimo", f"{df.value.min():.3f}")
        c.metric("Média", f"{df.value.mean():.3f}")
        d.metric("Máximo", f"{df.value.max():.3f}")

        # Estatísticas descritivas
        st.subheader("Estatísticas descritivas")

        timestamps = pd.to_datetime(
            df["sample_timestamp"],
            errors="coerce"
        )

        # Informações temporais
        col1, col2, col3 = st.columns(3)

        inicio = timestamps.min()
        fim = timestamps.max()

        col1.metric(
            "Primeira amostra",
            inicio.strftime("%d/%m/%Y %H:%M:%S")
            if pd.notna(inicio) else "N/D"
        )

        col2.metric(
            "Última amostra",
            fim.strftime("%d/%m/%Y %H:%M:%S")
            if pd.notna(fim) else "N/D"
        )

        col3.metric(
            "Duração do período",
            str(fim - inicio).split(".")[0]
            if pd.notna(inicio) and pd.notna(fim)
            else "N/D"
        )

        # Estatísticas exclusivamente numéricas
        numeric_values = pd.to_numeric(
            df["value"],
            errors="coerce"
        ).dropna()

        stats = pd.DataFrame([{
            "Amostras": len(numeric_values),
            "Média": numeric_values.mean(),
            "Desvio padrão": numeric_values.std(),
            "Mínimo": numeric_values.min(),
            "P25": numeric_values.quantile(0.25),
            "Mediana": numeric_values.median(),
            "P75": numeric_values.quantile(0.75),
            "Máximo": numeric_values.max(),
            "Amplitude": (
                numeric_values.max()
                - numeric_values.min()
            )
        }])

        st.dataframe(
            stats,
            hide_index=True,
            use_container_width=True,
            column_config={
                col: st.column_config.NumberColumn(
                    col,
                    format="%d" if col == "Amostras"
                    else "%.4f"
                )
                for col in stats.columns
            }
        )

        st.caption(
            "Estatísticas calculadas sobre as amostras "
            "numéricas válidas retornadas pela consulta."
        )

        # Exportação
        st.download_button(
            "Exportar histórico CSV",
            df.to_csv(index=False).encode("utf-8-sig"),
            f"{signal_atual}.csv",
            "text/csv"
        )

    except Exception as exc:
        error(exc)
