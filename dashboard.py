import streamlit as st
from ui.layout import setup, navigation
from ui.pages import home, signals, cleansing, conditions, formulas, cycles, golden_batch, operations, organizer
setup()
page=navigation()
routes={"Visão geral":home.render,"Explorador de sinais":signals.render,"Preparação de sinais":cleansing.render,"Conditions":conditions.render,
"Fórmulas e sinais derivados":formulas.render,"Ciclos e Capsules":cycles.render,
"Golden Batch":golden_batch.render,"Desvios e operação":operations.render,"Organizer / Estudos":organizer.render}
routes[page]()
