from ui import selection_labels as sl
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from services.remote import values, save_cleansing_recipe, list_cleansing_recipes, persist_cleansed_series, list_cleansed_runs
from services.workbench import cleanse
from ui.components import period, error
from ui.interaction import cached_catalog
from ui.replace_values import replace_values
from ui.chart_controls import interactive_chart

METHOD = 'Replace Values'
OPS = {'Menor que': 'lt', 'Menor ou igual': 'le', 'Maior que': 'gt', 'Maior ou igual': 'ge', 'Igual': 'eq', 'Diferente': 'ne'}

@st.fragment
def render():
    st.title('Signal Cleansing — preparação de sinais')
    st.caption('Dados brutos preservados. A prévia e a persistência abrangem apenas as amostras consultadas.')
    try:
        source = st.session_state['equipment_selector']
        tag_rows = cached_catalog(source)
        tags = [x['tag_name'] for x in tag_rows]
        if not tags:
            st.info('Catálogo vazio.'); return
        with st.form('cleansing_query', enter_to_submit=False):
            signal = st.selectbox('Sinal', tags, format_func=sl.fmt(sl.signals(tag_rows)))
            start, end = period('cleansing')
            method = st.selectbox('Tratamento', [METHOD, 'Mediana móvel', 'Média móvel', 'Interpolação linear', 'Hampel (remoção de outliers)'])
            cap = st.number_input('Limite de amostras', 1000, 100000, 50000, step=1000)
            st.caption('Parâmetros de Replace Values (ignorados nos outros métodos). Regras avaliam o original; a última regra coincidente prevalece.')
            rules = []
            for i, defaults in enumerate([('Menor que', 0.0), ('Maior que', 30000.0), ('Igual', 0.0)]):
                a,b,c,d = st.columns(4)
                enabled = a.checkbox(f'Regra {i+1}', value=i<2, key=f'clean_enable_{i}')
                op = b.selectbox('Operador', list(OPS), index=list(OPS).index(defaults[0]), key=f'clean_op_{i}')
                threshold = c.number_input('Limite', value=defaults[1], key=f'clean_threshold_{i}')
                replacement = d.number_input('Substituir por', value=0.0, key=f'clean_replace_{i}')
                if enabled: rules.append(dict(operator=OPS[op], threshold=threshold, replacement=replacement))
            st.caption('30.000 é ilustrativo: valide a faixa física e se vazões negativas são realmente inválidas.')
            window = st.slider('Janela (outros métodos)', 3, 101, 9, step=2)
            limit = st.number_input('Limite de lacunas (0 = sem limite)', 0, 1000, 0)
            submit = st.form_submit_button('Gerar prévia', type='primary')
        if submit:
            st.session_state.pop('cleansing_preview', None)
            if start >= end:
                st.warning('Intervalo inválido.'); return
            if method == METHOD and not rules:
                st.warning('Ative pelo menos uma regra.'); return
            df = values(source, signal, start, end, int(cap))
            if df.empty:
                st.warning('Sem amostras no período.'); return
            df = df.sort_values('sample_timestamp').copy()
            params = {'rules': rules} if method == METHOD else {'interpolation_limit': int(limit)}
            df = replace_values(df, rules) if method == METHOD else cleanse(df, method, window, None if limit == 0 else int(limit))
            st.session_state['cleansing_preview'] = dict(source=source, signal=signal, method=method, window=window, df=df, parameters=params)
            st.session_state['clean_recipe_name'] = f'{signal.split("_", 2)[-1].rsplit("_", 1)[0] if signal.startswith("DER_") else signal}_CLEAN'
        p = st.session_state.get('cleansing_preview')
        if p and p['source'] == source:
            df = p['df']
            st.subheader(f"Prévia: {p['signal']} — {p['method']}")
            fig = go.Figure()
            fig.add_scatter(x=df.sample_timestamp,y=df.value,name='Original',opacity=.45)
            fig.add_scatter(x=df.sample_timestamp,y=df.processed,name='Tratado')
            interactive_chart(fig,use_container_width=True)
            changed = ~(df.value.eq(df.processed) | (df.value.isna() & df.processed.isna()))
            a,b,c = st.columns(3)
            a.metric('Amostras',len(df)); b.metric('Valores ausentes',int(df.value.isna().sum())); c.metric('Alterações',int(changed.sum()))
            st.dataframe(df,use_container_width=True)
            st.download_button('Exportar prévia CSV',df.to_csv(index=False).encode('utf-8-sig'),f"{p['signal']}_CLEAN.csv",'text/csv',on_click='ignore')
            with st.form('cleansing_save', enter_to_submit=False):
                name = st.text_input('Nome da receita / série',key='clean_recipe_name')
                save = st.form_submit_button('Salvar receita de limpeza')
                persist = st.form_submit_button('Persistir série tratada na camada derivada')
            if save or persist:
                if not name.strip():
                    st.warning('Informe um nome.'); return
                if save:
                    rid = save_cleansing_recipe(source,name,p['signal'],p['method'],p['window'],parameters=p['parameters'])
                    st.success(f'Receita salva: {rid}')
                if persist:
                    run = persist_cleansed_series(source,name,p['signal'],p['method'],p['window'],df,parameters=p['parameters'])
                    st.session_state.pop('_ui_catalog_cache', None)
                    st.success(f'Série persistida: {run}. Disponível no catálogo na próxima interação.')
        from ui.object_controls import derived_controls
        derived_controls(source,"cleansing",p)
        with st.expander('Receitas e séries salvas'):
            if st.button('Atualizar lista',key='clean_refresh'):
                st.session_state['clean_saved'] = (source,list_cleansing_recipes(source),list_cleansed_runs(source))
            saved = st.session_state.get('clean_saved')
            if saved and saved[0] == source:
                st.dataframe(saved[1],use_container_width=True)
                st.dataframe(saved[2],use_container_width=True)
    except Exception as exc:
        error(exc)
