from ui.layout import setup, navigation
from ui.pages import acquisition_management
from ui.pages import home, signals, cleansing, conditions, formulas, cycles, golden_batch, operations, organizer
from ui.pages import value_search, batch_detection, alignment, calculus, multi_tools, storage_management

setup()
import streamlit as st
from services.remote import SOURCE, sources
try:
    equipment_ids=[x['source_id'] for x in sources()]
except Exception as exc:
    st.error(f'Serviço central indisponível: {exc}')
    st.stop()
equipment=st.sidebar.selectbox('Equipamento',equipment_ids,key='equipment_selector')
if st.session_state.get('_last_equipment') != equipment:
    for key in list(st.session_state):
        if key != 'equipment_selector': del st.session_state[key]
    st.session_state['_last_equipment']=equipment
SOURCE.set(equipment)
st.sidebar.caption('Dados e estudos isolados por equipamento')
page = navigation()
routes = {
    "Visão geral": home.render,
    "Explorador de sinais": signals.render,
    "Value Search": value_search.render,
    "Signal Cleansing": cleansing.render,
    "Conditions": conditions.render,
    "Fórmulas e indicadores": formulas.render,
    "Cálculo discreto": calculus.render,
    "Estudos e ciclos": cycles.render,
    "Batch Detection": batch_detection.render,
    "Capsules e alinhamento": alignment.render,
    "Golden Batch": golden_batch.render,
    "Deviation Search": operations.render,
    "Organizer": organizer.render,
    "Armazenamento": storage_management.render,
    "Gerenciamento de aquisição": acquisition_management.render,
    "Séries derivadas e comparação": multi_tools.render,
}
routes[page]()
