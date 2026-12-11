from ui import selection_labels as sl
"""Cadastro, edição e execução independente de estudos via API existente."""
import streamlit as st
from services.remote import (SOURCE, database, definitions, put_study, run,
                             capsules_for_run, list_runs)
from ui.components import period, error

TYPES = ['PRODUCTION_CYCLE', 'CIP_CYCLE', 'BATCH', 'PROCESS_STATE', 'CUSTOM']


def _options(rows, field, saved):
    return list(dict.fromkeys([r[field] for r in rows if r.get('active', True)] + list(saved)))


def render():
    # AJ071: readable study description on the dark application theme.
    st.markdown("""
        <style>
        [data-testid="stTextArea"] [data-baseweb="textarea"],
        [data-testid="stTextArea"] [data-baseweb="textarea"] > div,
        [data-testid="stTextArea"] textarea {
            background-color: #F8FAFC !important;
        }
        [data-testid="stTextArea"] textarea {
            color: #1F2937 !important;
            -webkit-text-fill-color: #1F2937 !important;
            caret-color: #1F2937 !important;
            opacity: 1 !important;
        }
        [data-testid="stTextArea"] textarea::placeholder {
            color: #64748B !important;
            -webkit-text-fill-color: #64748B !important;
            opacity: 1 !important;
        }
        </style>
    """, unsafe_allow_html=True)
    st.title('Estudos, ciclos e execução analítica')
    source = SOURCE.get()
    prefix = f'cycles_{source}_'
    try:
        with database(True) as c:
            d = definitions(c)
        studies = {s['study_id']: s for s in d['studies']}
        active = {k: v for k, v in studies.items() if v.get('active', True)}
        if st.session_state.pop(prefix+'saved', False):
            st.success('Estudo salvo com sucesso.')
        tab = st.radio('Operação', ['Cadastro e edição', 'Executar estudo', 'Histórico'],
                       horizontal=True, key=prefix+'tab')
        if tab == 'Cadastro e edição':
            mode = st.radio('Modo', ['Novo estudo', 'Editar existente'], horizontal=True, key=prefix+'mode')
            editing = mode == 'Editar existente'
            if editing and not active:
                st.info('Nenhum estudo ativo disponível para edição.'); return
            chosen = st.selectbox('Estudo cadastrado', list(active), format_func=sl.fmt(sl.named(d['studies'],'study_id')), key=prefix+'edit') if editing else None
            old = active[chosen] if editing else {}
            if editing and str(old.get('version', '1')) not in ('1', '1.0'):
                st.warning('A API não permite preservar explicitamente a versão. A edição pode redefini-la.')
            cfg = dict(old.get('config') or {})
            key = prefix + ('edit_'+chosen if editing else 'new') + '_'
            conds = list(old.get('condition_ids') or [])
            forms = list(old.get('formula_ids') or [])
            inds = list(old.get('indicator_ids') or [])
            types = list(dict.fromkeys(TYPES + [x.get('config',{}).get('capsule_type','CUSTOM') for x in studies.values()] + [cfg.get('capsule_type', TYPES[0])]))
            with st.form(key+'form'):
                sid = st.text_input('ID do estudo', value=chosen or '', disabled=editing, key=key+'id')
                name = st.text_input('Nome', value=old.get('name') or '', key=key+'name')
                desc = st.text_area('Objetivo do estudo', value=old.get('description') or '', key=key+'desc')
                selected = st.multiselect('Conditions que definem estados / ciclos', _options(d['conditions'], 'condition_id', conds), default=conds, format_func=sl.fmt(sl.named(d['conditions'],'condition_id')), key=key+'conds')
                selected_forms = st.multiselect('Fórmulas', _options(d['formulas'], 'formula_id', forms), default=forms, format_func=sl.fmt(sl.named(d['formulas'],'formula_id')), key=key+'forms')
                selected_ind = st.multiselect('Indicadores a calcular por Capsule', _options(d['indicators'], 'indicator_id', inds), default=inds, format_func=sl.fmt(sl.named(d['indicators'],'indicator_id')), key=key+'inds')
                a,b,c = st.columns(3)
                captype = a.selectbox('Tipo de Capsule', types, index=types.index(cfg.get('capsule_type', TYPES[0])), format_func=sl.fmt(sl.TYPES), key=key+'type')
                custom_type = st.text_input('Nome do tipo personalizado (quando Personalizado)', key=key+'custom')
                gap = b.number_input('Lacuna máxima (s)', min_value=1.0, max_value=3600.0, value=float(cfg.get('max_gap_seconds', 120)), key=key+'gap')
                merge = c.number_input('Unir intervalos próximos (s)', min_value=0.0, max_value=3600.0, value=float(cfg.get('merge_gap_seconds', 0)), key=key+'merge')
                confirm = st.checkbox('Confirmo a atualização da definição existente', key=key+'confirm') if editing else True
                submitted = st.form_submit_button('Salvar alterações' if editing else 'Cadastrar estudo', type='primary')
            if submitted:
                sid = chosen if editing else sid.strip()
                if not sid or not name.strip() or not selected:
                    raise ValueError('Informe ID, nome e pelo menos uma Condition.')
                if not confirm:
                    raise ValueError('Confirme a atualização antes de salvar.')
                cfg.setdefault('aggregation', 'mean')
                cfg.setdefault('group_by', ['indicator', 'capsule_type'])
                if captype == 'CUSTOM':
                    captype = custom_type.strip()
                    if not captype or captype in TYPES: raise ValueError('Informe um nome personalizado distinto dos tipos padrão.')
                cfg.update(capsule_type=captype, max_gap_seconds=gap, merge_gap_seconds=merge)
                with database(False) as c:
                    current = {s['study_id']: s for s in definitions(c)['studies']}
                    if not editing and sid in current:
                        raise ValueError('ID existente. Utilize Editar existente.')
                    if editing and current.get(sid) != old:
                        raise ValueError('Definição alterada por outra sessão. Recarregue a página.')
                    put_study(c, sid, name.strip(), selected, formulas=selected_forms,
                              indicators=selected_ind, description=desc, config=cfg)
                st.session_state[prefix+'saved'] = True
                st.rerun()
        elif tab == 'Executar estudo':
            if not active:
                st.info('Cadastre um estudo antes de executar.'); return
            sid = st.selectbox('Estudo cadastrado', list(active), format_func=sl.fmt(sl.named(d['studies'],'study_id')), key=prefix+'execute')
            study = active[sid]
            st.write(study['name'])
            st.text(study.get('description') or '')
            st.write('Conditions:', ', '.join(study.get('condition_ids') or []))
            st.write('Indicadores:', ', '.join(study.get('indicator_ids') or []) or 'Nenhum')
            with st.expander('Configuração do estudo'):
                st.json(study.get('config') or {})
            with st.form(prefix+'run_form'):
                start,end = period(prefix+'period')
                submitted = st.form_submit_button('Executar estudo', type='primary')
            if submitted:
                if start >= end:
                    raise ValueError('A data final deve ser posterior à inicial.')
                with st.spinner('Executando estudo...'):
                    with database(False) as c:
                        result = run(c, sid, start, end)
                st.success('Execução retornada pelo motor analítico.')
                st.json(result)
        else:
            st.caption('Histórico das últimas 200 execuções retornadas pela API.')
            with database(True) as c:
                runs = list_runs(c)
            if runs.empty:
                st.info('Nenhuma execução registrada.'); return
            study_labels = sl.named(d['studies'],'study_id')
            ids = [r["study_id"] for r in d["studies"] if r["study_id"] in set(runs.study_id.dropna())]
            ids += [x for x in runs.study_id.dropna().unique() if x not in ids]
            selected = st.selectbox('Filtrar por estudo', [None]+ids, format_func=lambda x: 'Todos os estudos' if x is None else study_labels.get(x,x), key=prefix+'filter')
            if selected is not None:
                runs = runs[runs.study_id == selected]
            st.dataframe(runs.assign(execucao=runs.run_id.map(sl.executions(runs,d['studies']))), width='stretch')
            chosen = st.selectbox('Execução para inspecionar', runs.run_id.tolist(), format_func=sl.fmt(sl.executions(runs,d['studies'])), key=prefix+'inspect')
            with database(True) as c:
                caps = capsules_for_run(c, chosen)
            selected_run = runs.loc[runs.run_id == chosen].iloc[0]
            st.caption(f"Período analisado: {sl.date(selected_run.get('source_start'))} — {sl.date(selected_run.get('source_end'))}")
            st.write(f'Capsules geradas: **{len(caps)}**')
            if not caps.empty:
                st.dataframe(caps, width='stretch')
    except Exception as exc:
        error(exc)
