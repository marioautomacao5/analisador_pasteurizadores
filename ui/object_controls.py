import streamlit as st
from services.remote import invoke, catalog

def derived_controls(source,kind,preview=None):
    with st.expander('Gerenciar séries persistidas'):
        rows=[r for r in catalog(source) if r.get('source')==kind and r.get('run_id')]
        if not rows: st.info('Nenhuma série persistida.'); return
        byid={r['run_id']:r for r in rows}
        rid=st.selectbox('Série',list(byid),format_func=lambda k:byid[k]['description']+' — '+k[:8],key='manage_'+kind)
        tag=byid[rid]['tag_name']
        if st.button('Verificar dependências',key='check_'+kind):
            st.session_state['deps_'+kind]=(source,rid,invoke(source,'deletion_status',kind,rid))
        state=st.session_state.get('deps_'+kind)
        if not state or state[:2]!=(source,rid): return
        status=state[2]
        if not status['allowed']: st.warning('Operação bloqueada'); st.write(status['blockers']); return
        confirm=st.checkbox('Confirmo alteração permanente da série selecionada',key='confirm_'+kind+'_'+rid)
        if kind=='cleansing' and preview and preview.get('source')==source:
            st.caption('Atualizar substitui todo o período persistido pela prévia atual; não acrescenta amostras. O nome e ID são preservados.')
            if st.button('Substituir pela prévia',disabled=not confirm,key='refresh_'+rid):
                invoke(source,'refresh_clean',rid,preview['signal'],preview['method'],preview['window'],preview['df'],preview['parameters'],tag)
                st.session_state.pop('_ui_catalog_cache',None); st.session_state.pop('deps_'+kind,None); st.success('Série atualizada'); st.rerun()
        if st.button('Excluir série',disabled=not confirm,key='delete_'+rid):
            invoke(source,'delete_derived',kind,rid,tag)
            st.session_state.pop('_ui_catalog_cache',None); st.session_state.pop('deps_'+kind,None); st.rerun()

def study_controls(source,definitions,runs):
    with st.expander('Excluir estudos e execuções'):
        studies={r['study_id']:r['name'] for r in definitions['studies']}
        if not runs.empty:
            rid=st.selectbox('Execução',runs.run_id.tolist(),key='manage_study_run')
            if st.checkbox('Confirmo exclusão dos resultados desta execução',key='confirm_run_'+rid):
                if st.button('Excluir execução',key='delete_run_'+rid):
                    invoke(source,'delete_study_run',rid,rid); st.rerun()
        if studies:
            sid=st.selectbox('Estudo',list(studies),format_func=studies.get,key='manage_study')
            if st.checkbox('Confirmo exclusão da definição do estudo',key='confirm_study_'+sid):
                if st.button('Excluir estudo',key='delete_study_'+sid):
                    invoke(source,'delete_study',sid,sid); st.rerun()
