import streamlit as st
import plotly.express as px
import pandas as pd

from services.remote import database, catalog, values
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
        st.dataframe(dfcat, use_container_width=True)
        names = dfcat.tag_name.tolist()
        if not names:
            return
        with st.form('signals_query_form', clear_on_submit=False, enter_to_submit=False):
            signal = st.selectbox('Sinal para tendência', names)
            start, end = period('signals')
            limit = st.number_input('Limite de amostras', min_value=1000, max_value=100000, value=50000, step=1000)
            consultar = st.form_submit_button('Consultar tendência', type='primary')
        if consultar:
            if start >= end:
                st.warning('A data e hora inicial devem ser anteriores à data e hora final.')
            else:
                with database(True) as c:
                    df = values(st.session_state["equipment_selector"], signal, start, end, int(limit))
                if df.empty:
                    st.session_state['signals_df'] = None
                    st.warning('Sem amostras no período.')
                    return
                df['value'] = pd.to_numeric(df['value'], errors='coerce')
                df = df.dropna(subset=['value']).copy()
                if df.empty:
                    st.session_state['signals_df'] = None
                    st.warning('Não existem valores numéricos válidos.')
                    return
                st.session_state['signals_df'] = df
                st.session_state['signals_signal'] = signal
                st.session_state['signals_y_min'] = float(df.value.min())
                st.session_state['signals_y_max'] = float(df.value.max())
                st.session_state['signals_y_mode'] = 'Automática'
                st.session_state.pop('signals_scale_applied', None)
        df = st.session_state.get('signals_df')
        if df is None:
            return
        signal_atual = st.session_state.get('signals_signal', signal)
        st.divider()
        st.subheader(f'Tendência: {signal_atual}')
        with st.form('signals_scale_form', clear_on_submit=False, enter_to_submit=False):
            mode = st.radio('Escala do eixo Y', ['Automática', 'Manual'], horizontal=True, key='signals_y_mode')
            col1, col2 = st.columns(2)
            with col1:
                lo = st.number_input('Y mínimo', key='signals_y_min', format='%.6f')
            with col2:
                hi = st.number_input('Y máximo', key='signals_y_max', format='%.6f')
            aplicar = st.form_submit_button('Aplicar escala')
        if aplicar:
            if mode == 'Manual' and lo >= hi:
                st.error('O valor mínimo do eixo Y deve ser menor que o valor máximo.')
            else:
                st.session_state['signals_scale_applied'] = {'mode': mode, 'min': float(lo), 'max': float(hi)}
        scale = st.session_state.get('signals_scale_applied', {'mode': 'Automática'})
        fig = px.line(df, x='sample_timestamp', y='value', title=signal_atual)
        if scale['mode'] == 'Manual':
            fig.update_yaxes(range=[scale['min'], scale['max']], autorange=False)
        else:
            fig.update_yaxes(autorange=True)
        fig.update_layout(xaxis_title='Data e hora', yaxis_title='Valor do sinal', hovermode='x unified')
        interactive_chart(fig, use_container_width=True)
        a, b, c, d = st.columns(4)
        a.metric('Amostras', len(df))
        b.metric('Mínimo', f'{df.value.min():.3f}')
        c.metric('Média', f'{df.value.mean():.3f}')
        d.metric('Máximo', f'{df.value.max():.3f}')
        st.subheader('Estatísticas descritivas')
        timestamps = pd.to_datetime(df['sample_timestamp'], errors='coerce')
        inicio, fim = timestamps.min(), timestamps.max()
        col1, col2, col3 = st.columns(3)
        col1.metric('Primeira amostra', inicio.strftime('%d/%m/%Y %H:%M:%S') if pd.notna(inicio) else 'N/D')
        col2.metric('Última amostra', fim.strftime('%d/%m/%Y %H:%M:%S') if pd.notna(fim) else 'N/D')
        duracao = 'N/D'
        if pd.notna(inicio) and pd.notna(fim):
            dias, resto = divmod(int((fim-inicio).total_seconds()), 86400)
            horas, resto = divmod(resto, 3600)
            minutos, segundos = divmod(resto, 60)
            duracao = (f'{dias}d ' if dias else '') + f'{horas:02d}h {minutos:02d}min {segundos:02d}s'
        col3.metric('Duração do período', duracao)
        v = df['value']
        stats = pd.DataFrame([{'Amostras': len(v), 'Média': v.mean(), 'Desvio padrão': v.std(), 'Mínimo': v.min(), 'P25': v.quantile(.25), 'Mediana': v.median(), 'P75': v.quantile(.75), 'Máximo': v.max(), 'Amplitude': v.max()-v.min()}])
        st.dataframe(stats, hide_index=True, use_container_width=True, column_config={col: st.column_config.NumberColumn(col, format='%d' if col == 'Amostras' else '%.4f') for col in stats.columns})
        st.caption('Estatísticas calculadas sobre as amostras numéricas válidas retornadas pela consulta.')
        st.download_button('Exportar histórico CSV', df.to_csv(index=False).encode('utf-8-sig'), f'{signal_atual}.csv', 'text/csv', on_click='ignore')
    except Exception as exc:
        error(exc)
