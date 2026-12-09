import streamlit as st
from ui.pages import golden_single
from ui.golden_multi_ui import render_golden

def render():
    mode=st.radio('Modo de análise',['Perfil convencional','Golden Batch multicritério'],horizontal=True,key='gb_mode')
    if mode=='Perfil convencional': golden_single.render()
    else: render_golden()
