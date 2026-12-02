import streamlit as st
def setup():
    st.set_page_config(page_title="Pasteurização Analytics",page_icon="♨️",layout="wide")
    st.markdown("<style>.stApp{background:#101820}[data-testid='stSidebar']{background:#17232d}[data-testid='stMetric']{background:#17232d;padding:12px;border-radius:8px}</style>",unsafe_allow_html=True)
def navigation():
    st.sidebar.title("PASTEURIZAÇÃO")
    st.sidebar.caption("Analytics • PET")
    return st.sidebar.radio("Navegação",["Visão geral","Explorador de sinais","Preparação de sinais","Conditions","Fórmulas e sinais derivados","Ciclos e Capsules","Golden Batch","Desvios e operação","Organizer / Estudos"])
