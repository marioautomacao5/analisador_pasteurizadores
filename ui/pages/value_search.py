import streamlit as st
import plotly.express as px
from services.remote import database
from services.remote import catalog
from services.remote import value_search
from ui.components import period, error
from ui.chart_controls import interactive_chart

OPS = ["Maior que", "Maior ou igual", "Menor que", "Menor ou igual", "Igual", "Diferente", "Entre", "Nulo", "Não nulo"]

def render():
    st.title("Value Search — busca por valores")
    st.caption("Localize ocorrências de sinais por faixa, limite ou ausência de valor, respeitando a qualidade VALID.")
    try:
        with database(True) as c: tags = [x["tag_name"] for x in catalog(c, True)]
        if not tags: st.info("Catálogo analítico vazio."); return
        a,b = st.columns(2); signal = a.selectbox("Sinal", tags); op = b.selectbox("Critério", OPS)
        value = minimum = maximum = None
        if op == "Entre":
            x,y = st.columns(2); minimum=x.number_input("Mínimo", value=0.0); maximum=y.number_input("Máximo", value=100.0)
        elif op not in ("Nulo", "Não nulo"):
            value = st.number_input("Valor de comparação", value=0.0)
        start,end = period("value_search")
        limit = st.number_input("Máximo de ocorrências", 100, 100000, 10000, 100)
        if st.button("Pesquisar ocorrências", type="primary"):
            with database(True) as c: df = value_search(c, signal, op, value, minimum, maximum, start, end, int(limit))
            st.metric("Ocorrências encontradas", len(df))
            if not df.empty:
                interactive_chart(px.scatter(df, x="sample_timestamp", y="value", title=f"Value Search — {signal}"), use_container_width=True)
                st.dataframe(df, use_container_width=True)
                st.download_button("Exportar CSV", df.to_csv(index=False).encode("utf-8-sig"), f"value_search_{signal}.csv", "text/csv")
            else: st.info("Nenhuma ocorrência para os critérios informados.")
    except Exception as exc: error(exc)
