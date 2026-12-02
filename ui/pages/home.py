import streamlit as st
from services.db import database
from services.catalog import period,catalog
from services.analytics_service import definitions
def render():
    st.title("Pasteurização Analytics")
    st.caption("Plataforma de análise de processo — PET")
    try:
        with database(True) as c:
            start,end,total,valid=period(c);tags=catalog(c);d=definitions(c)
        a,b,x,y=st.columns(4);a.metric("Amostras",f"{total:,}".replace(",","."));b.metric("Válidas",f"{valid:,}".replace(",","."))
        x.metric("Sinais",len(tags));y.metric("Conditions",len(d["conditions"]))
        st.write(f"Período armazenado: **{start} → {end}**")
        st.info("Entrada da interface: `streamlit run dashboard.py`. Aquisição CDC: `python app.py`.")
        st.markdown("### Fluxo de trabalho\n1. Explore e valide os sinais.\n2. Cadastre Conditions e fórmulas.\n3. Monte um estudo e execute a segmentação.\n4. Analise Capsules e construa o Golden Batch.\n5. Compare ciclos e investigue desvios.")
    except Exception as e: st.warning(str(e))
