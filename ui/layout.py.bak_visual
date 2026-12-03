import streamlit as st

def setup():
    st.set_page_config(page_title="Pasteurização Analytics", page_icon="♨️", layout="wide", initial_sidebar_state="expanded")
    st.markdown("""<style>
    .stApp{background:#101820;color:#e8eef2}
    [data-testid='stSidebar']{background:#17232d}
    [data-testid='stMetric']{background:#17232d;padding:12px;border-radius:8px}
    div[data-testid='stExpander']{border:1px solid #30414e;border-radius:8px}
    </style>""", unsafe_allow_html=True)

def navigation():
    st.sidebar.title("PASTEURIZAÇÃO")
    st.sidebar.caption("Analytics • PET • Process Intelligence")
    groups={
        "Explorar e preparar":["Visão geral","Explorador de sinais","Value Search","Signal Cleansing"],
        "Modelar processo":["Conditions","Fórmulas e indicadores","Cálculo discreto","Estudos e ciclos","Batch Detection"],
        "Comparar ciclos":["Capsules e alinhamento","Golden Batch"],
        "Operar e organizar":["Deviation Search","Organizer"]
    }
    options=[]
    for label,items in groups.items():
        st.sidebar.markdown(f"**{label}**")
        options.extend(items)
    return st.sidebar.radio("Navegação", options, label_visibility="collapsed")
