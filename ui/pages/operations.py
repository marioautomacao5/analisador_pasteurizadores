import streamlit as st
from ui.pages import operations_single
from ui.golden_multi_ui import render_deviation

def render():
    mode=st.radio('Modo de análise',['Perfil convencional','Desvio multivariável'],horizontal=True,key='dev_mode')
    if mode=='Perfil convencional': operations_single.render()
    else: render_deviation()
