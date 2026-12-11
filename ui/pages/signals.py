from ui import selection_labels as sl
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd

from services.remote import database, catalog, trend_values
from ui.components import period, error
from ui.interaction import cached_catalog
from ui.chart_controls import interactive_chart


@st.fragment
def render():
    st.title('Signal Explorer — explorador de sinais')
    st.caption('Consulte o catálogo, metadados e tendências históricas dos sinais operacionais.')
    try:
        with database(True) as c:
            tags = cached_catalog(st.session_state["equipment_selector"])
        if not tags:
            st.info('Catálogo vazio.')
            return
        dfcat = pd.DataFrame(tags)
        with st.form('signals_filter', enter_to_submit=False):
            draft = st.text_input('Filtrar sinais por nome, área ou função')
            if st.form_submit_button('Aplicar filtro'):
                st.session_state['signals_filter_applied'] = draft
        query = st.session_state.get('signals_filter_applied', '')
        if query:
            mask = dfcat.astype(str).apply(lambda col: col.str.contains(query, case=False, na=False, regex=False)).any(axis=1)
            dfcat = dfcat[mask]
        st.dataframe(dfcat, width="stretch")
        names = dfcat.tag_name.tolist()
        if not names:
            return
        with st.form('signals_query_form', clear_on_submit=False, enter_to_submit=False):
            selected = st.multiselect('Sinais para tendência', names, default=names[:1], max_selections=10, format_func=sl.fmt(sl.signals(tags)))
            start, end = period('signals')
            limit = st.number_input('Limite de amostras por sinal', min_value=1000, max_value=100000, value=50000, step=1000)
            consultar = st.form_submit_button('Consultar tendência', type='primary')
        equipment = st.session_state['equipment_selector']
        if consultar:
            if not selected or start >= end:
                st.warning('Selecione sinais e um período válido.')
            else:
                frames = {}
                missing = []
                with st.spinner('Consultando sinais...'):
                    response = trend_values(equipment, selected, start, end, int(limit))
                    for signal in selected:
                        df = response[signal]['frame']
                        if response[signal]['reduced']:
                            st.info(f'{signal}: visualização reduzida; estatísticas e CSV referem-se aos pontos exibidos.')
                        if df.empty:
                            missing.append(signal)
                            continue
                        df = df.copy()
                        df['sample_timestamp'] = pd.to_datetime(df['sample_timestamp'], errors='coerce')
                        df['value'] = pd.to_numeric(df['value'], errors='coerce')
                        df = df.dropna(subset=['sample_timestamp']).sort_values('sample_timestamp')
                        if not df['value'].notna().any():
                            missing.append(signal)
                            continue
                        frames[signal] = df
                for key in list(st.session_state):
                    if key.startswith('signals_axis_'):
                        del st.session_state[key]
                st.session_state['signals_multi_result'] = (equipment, start, end, frames, missing)
        result = st.session_state.get('signals_multi_result')
        if not result or result[0] != equipment:
            return
        _, queried_start, queried_end, frames, missing = result
        if missing:
            st.warning('Sem valores numéricos: ' + ', '.join(missing))
        if not frames:
            return
        st.caption(f'Período consultado: {queried_start} — {queried_end}')
        height = st.slider('Altura por gráfico (px)', 180, 450, 240, 30, key='signals_multi_height')
        scales = {}
        with st.expander('Escalas e representação por sinal'):
            for i, (signal, df) in enumerate(frames.items()):
                st.markdown(f'**{signal}**')
                prefix = f'signals_axis_{i}_'
                a,b,c,d = st.columns(4)
                mode = a.selectbox('Escala Y', ['Automática','Manual'], key=prefix+'mode')
                lo = b.number_input('Y mínimo', value=float(df.value.min()), key=prefix+'lo', format='%.6f')
                hi = c.number_input('Y máximo', value=float(df.value.max()), key=prefix+'hi', format='%.6f')
                step = d.checkbox('Degraus', value=signal.startswith('MAN_') or signal == 'STEP_NO_UHT', key=prefix+'step')
                if mode == 'Manual' and lo >= hi:
                    st.warning(f'{signal}: escala inválida; usando automática.')
                scales[signal] = (mode == 'Manual' and lo < hi, lo, hi, step)
        n = len(frames)
        fig = make_subplots(rows=n, cols=1, shared_xaxes=True, vertical_spacing=min(.04,.25/n), subplot_titles=list(frames))
        stats = []
        exports = []
        for i,(signal,df) in enumerate(frames.items(),1):
            manual,lo,hi,step = scales[signal]
            fig.add_trace(go.Scattergl(x=df.sample_timestamp, y=df.value, name=signal, mode='lines', line_shape='hv' if step else 'linear', connectgaps=False), row=i,col=1)
            if manual:
                fig.update_yaxes(range=[lo,hi], autorange=False,row=i,col=1)
            v=df.value.dropna()
            first=df.loc[df.value.notna(),'sample_timestamp'].min()
            last=df.loc[df.value.notna(),'sample_timestamp'].max()
            stats.append({'Sinal':signal,'Amostras':len(v),'Média':v.mean(),'Desvio padrão':v.std(),'Mínimo':v.min(),'P25':v.quantile(.25),'Mediana':v.median(),'P75':v.quantile(.75),'Máximo':v.max(),'Amplitude':v.max()-v.min(),'Primeira amostra':first,'Última amostra':last,'Duração':str(last-first)})
            exports.append(df.assign(signal=signal))
        fig.update_xaxes(matches='x', showspikes=True, spikemode='across', spikesnap='cursor')
        fig.update_xaxes(title_text='Data e hora', row=n,col=1)
        fig.update_layout(height=height*n+80, hovermode='x unified', hoversubplots='axis', showlegend=True)
        interactive_chart(fig, use_container_width=True)
        st.subheader('Estatísticas descritivas')
        st.dataframe(pd.DataFrame(stats), hide_index=True, width='stretch')
        st.caption('Estatísticas e CSV dos pontos exibidos, não necessariamente de todas as amostras. Sem interpolação.')
        export=pd.concat(exports,ignore_index=True)
        st.download_button('Exportar histórico CSV', export.to_csv(index=False).encode('utf-8-sig'), f'{equipment}_sinais.csv', 'text/csv', on_click='ignore')
    except Exception as exc:
        error(exc)
