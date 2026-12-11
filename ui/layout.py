import streamlit as st


def setup():
    st.set_page_config(
        page_title="Industrial Analytics",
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

    /* Seletor de equipamento — fundo claro */
    [data-testid="stSidebar"] [data-testid="stSelectbox"]
    [data-baseweb="select"] > div {
        background-color: #f0f0f0 !important;
        border-color: #c5c5c5 !important;
    }

    /* Seletor de equipamento — texto preto */
    [data-testid="stSidebar"] [data-testid="stSelectbox"]
    [data-baseweb="select"],
    [data-testid="stSidebar"] [data-testid="stSelectbox"]
    [data-baseweb="select"] * {
        color: #000000 !important;
        -webkit-text-fill-color: #000000 !important;
        opacity: 1 !important;
    }

    /* Texto do valor selecionado */
    [data-testid="stSidebar"] [data-testid="stSelectbox"]
    [data-baseweb="select"] input,
    [data-testid="stSidebar"] [data-testid="stSelectbox"]
    [data-baseweb="select"] span,
    [data-testid="stSidebar"] [data-testid="stSelectbox"]
    [data-baseweb="select"] div {
        color: #000000 !important;
        -webkit-text-fill-color: #000000 !important;
    }

    /* Seta do seletor */
    [data-testid="stSidebar"] [data-testid="stSelectbox"] svg {
        color: #000000 !important;
        fill: #000000 !important;
    }

    /* Lista suspensa dos seletores */
    [data-baseweb="popover"] [role="listbox"] {
        background-color: #f0f0f0 !important;
    }

    [data-baseweb="popover"] [role="option"],
    [data-baseweb="popover"] [role="option"] * {
        color: #000000 !important;
        -webkit-text-fill-color: #000000 !important;
    }

    [data-baseweb="popover"] [role="option"]:hover {
        background-color: #dbe5ec !important;
    }

    /* Opções de navegação */
    [data-testid="stSidebar"] [role="radiogroup"] label,
    [data-testid="stSidebar"] [role="radiogroup"] label * {
        color: #e8eef2 !important;
    }

    [data-testid="stSidebar"] [role="radiogroup"] label {
        background-color: transparent;
        border-radius: 6px;
        padding: 5px 8px;
    }

    [data-testid="stSidebar"] [role="radiogroup"] label:hover {
        background-color: #263b49;
    }

    /* Botões comuns e botões de formulários */
    .stButton > button,
    .stFormSubmitButton > button {
        color: #f1f5f9 !important;
        background-color: #263b49 !important;
        border: 1px solid #456071 !important;
        border-radius: 7px;
    }

    .stButton > button:hover,
    .stFormSubmitButton > button:hover {
        color: #ffffff !important;
        background-color: #345266 !important;
        border-color: #6b91a5 !important;
    }

    .stButton > button:focus,
    .stFormSubmitButton > button:focus {
        color: #ffffff !important;
        border-color: #79b8d0 !important;
    }

    /* Cards de indicadores */
    [data-testid="stMetric"] {
        background-color: #17232d !important;
        padding: 12px;
        border-radius: 8px;
    }

    /* Valores e títulos dos indicadores */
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

    /* Cabeçalhos dos grupos de navegação */
    [data-testid="stSidebar"]
    [data-testid="stMarkdownContainer"] p {
        color: #f1f5f9 !important;
    }

    /* Expanders */
    div[data-testid="stExpander"] {
        border: 1px solid #30414e;
        border-radius: 8px;
    }

    /* Cabeçalhos de expansores: fundo e texto coerentes */
    [data-testid="stExpander"] summary {
        background-color: #263b49 !important;
        color: #f1f5f9 !important;
    }
    [data-testid="stExpander"] summary * {
        color: #f1f5f9 !important;
        opacity: 1 !important;
    }
    </style>
    """, unsafe_allow_html=True)

def navigation():
    st.sidebar.title("INDUSTRIAL ANALYTICS")
    st.sidebar.caption("Process Intelligence")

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
            "Organizer",
            "Armazenamento", "Gerenciamento de aquisição"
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
