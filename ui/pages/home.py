import streamlit as st
from services.db import database
from services.catalog import period, catalog
from services.analytics_service import definitions
from services.workbench import list_runs, capsules_for_run

def render():
    st.title("Pasteurização Analytics")
    st.caption("Plataforma de exploração, segmentação, comparação de ciclos e análise de desvios — PET")
    try:
        with database(True) as c:
            start,end,total,valid=period(c); tags=catalog(c); d=definitions(c); runs=list_runs(c)
            n_caps=c.execute("SELECT COUNT(*) FROM capsules").fetchone()[0] if c.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name='capsules'").fetchone()[0] else 0
        cols=st.columns(5); cols[0].metric("Amostras",f"{total:,}".replace(",",".")); cols[1].metric("Amostras válidas",f"{valid:,}".replace(",",".")); cols[2].metric("Sinais",len(tags)); cols[3].metric("Conditions",len(d["conditions"])); cols[4].metric("Capsules",n_caps)
        st.write(f"**Período disponível:** {start} → {end}")
        st.markdown("### Fluxo recomendado")
        st.markdown("1. Explore os sinais e verifique unidades e faixas.\n2. Use Value Search e Signal Cleansing para caracterizar ruídos e transições.\n3. Cadastre Conditions simples e compostas.\n4. Crie um estudo e execute a segmentação.\n5. Revise intervalos e Capsules; alinhe ciclos.\n6. Construa o Golden Batch e execute Deviation Search.\n7. Organize e exporte as definições e resultados.")
        st.info("Interface: `streamlit run dashboard.py` • Aquisição CDC: `python app.py`. Não execute dois processos escritores no mesmo DuckDB simultaneamente.")
        if not runs.empty: st.subheader("Últimas execuções"); st.dataframe(runs.head(10),use_container_width=True)
    except Exception as exc: st.error(str(exc))
