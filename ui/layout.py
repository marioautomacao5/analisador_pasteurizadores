import streamlit as st


def setup():
    st.set_page_config(
        page_title="Pasteurização Analytics",
        page_icon="♨️",
        layout="wide",
        initial_sidebar_state="expanded"
    )

    st.markdown("""
    <style>
    /* Fundo geral */
    .stApp {
        background-color: #101820;
        color: #e8eef2;
    }

    /* Menu lateral */
    [data-testid="stSidebar"] {
        background-color: #17232d;
    }

    [data-testid="stSidebar"] * {
        color: #e8eef2;
    }

    /* Título e textos do menu */
    [data-testid="stSidebar"] h1,
    [data-testid="stSidebar"] h2,
    [data-testid="stSidebar"] h3,
    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] p {
        color: #f1f5f9 !important;
    }

    /* Opções de navegação */
    [data-testid="stSidebar"] [role="radiogroup"] label {
        color: #e8eef2 !important;
        background-color: transparent;
        border-radius: 6px;
        padding: 5px 8px;
    }

    [data-testid="stSidebar"] [role="radiogroup"] label:hover {
        background-color: #263b49;
    }

    /* Texto dos botões */
    .stButton > button {
        color: #f1f5f9 !important;
        background-color: #263b49 !important;
        border: 1px solid #456071 !important;
        border-radius: 7px;
    }

    .stButton > button:hover {
        color: #ffffff !important;
        background-color: #345266 !important;
        border-color: #6b91a5 !important;
    }

    .stButton > button:focus {
        color: #ffffff !important;
        border-color: #79b8d0 !important;
    }


    /* Valores e títulos dos cards de indicadores */
    [data-testid="stMetric"] {
        background-color: #17232d !important;
    }

    [data-testid="stMetricLabel"],
    [data-testid="stMetricLabel"] *,
    [data-testid="stMetricValue"],
    [data-testid="stMetricValue"] *,
    [data-testid="stMetricDelta"],
    [data-testid="stMetricDelta"] * {
        color: #f1f5f9 !important;
        opacity: 1 !important;
    }

    [data-testid="stMetricValue"] {
        font-weight: 700 !important;
    }

    /* Títulos e rótulos dos campos dos formulários */
    [data-testid="stWidgetLabel"],
    [data-testid="stWidgetLabel"] *,
    [data-testid="stWidgetLabel"] p,
    .stTextInput label,
    .stNumberInput label,
    .stSelectbox label,
    .stMultiSelect label,
    .stDateInput label,
    .stTimeInput label,
    .stTextArea label,
    .stSlider label,
    .stCheckbox label,
    .stRadio label {
        color: #f1f5f9 !important;
        opacity: 1 !important;
    }

    /* Textos auxiliares dos formulários */
    [data-testid="stWidgetHelp"],
    [data-testid="stWidgetHelp"] *,
    [data-testid="stCaptionContainer"],
    [data-testid="stCaptionContainer"] * {
        color: #bdcbd5 !important;
        opacity: 1 !important;
    }

    /* Cabeçalhos e textos dos grupos de navegação */
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
        color: #f1f5f9 !important;
    }

    /* Indicadores */
    [data-testid="stMetric"] {
        background: #17232d;
        padding: 12px;
        border-radius: 8px;
    }

    /* Expanders */
    div[data-testid="stExpander"] {
        border: 1px solid #30414e;
        border-radius: 8px;
    }
    </style>
    """, unsafe_allow_html=True)


def navigation():
    st.sidebar.title("PASTEURIZAÇÃO")
    st.sidebar.caption("Analytics • PET • Process Intelligence")

    groups = {
        "Explorar e preparar": [
            "Visão geral",
            "Explorador de sinais",
            "Value Search",
            "Signal Cleansing",
            "Séries derivadas e comparação"
        ],
        "Modelar processo": [
            "Conditions",
            "Fórmulas e indicadores",
            "Cálculo discreto",
            "Estudos e ciclos",
            "Batch Detection"
        ],
        "Comparar ciclos": [
            "Capsules e alinhamento",
            "Golden Batch"
        ],
        "Operar e organizar": [
            "Deviation Search",
            "Organizer", "Armazenamento"
        ]
    }

    options = []

    for label, items in groups.items():
        st.sidebar.markdown(f"**{label}**")
        options.extend(items)

    return st.sidebar.radio(
        "Navegação",
        options,
        label_visibility="collapsed"
    )
