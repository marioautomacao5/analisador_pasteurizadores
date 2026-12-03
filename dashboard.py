from ui.layout import setup, navigation
from ui.pages import home, signals, cleansing, conditions, formulas, cycles, golden_batch, operations, organizer
from ui.pages import value_search, batch_detection, alignment, calculus

setup()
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
}
routes[page]()
