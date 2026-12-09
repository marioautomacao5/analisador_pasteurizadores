from ui import selection_labels as sl
import streamlit as st
import requests
from services.remote import URL,SOURCE

def render():
    st.title('Gerenciamento de armazenamento')
    def call(path,post=False):
        r=(requests.post if post else requests.get)(URL+'/api/storage/'+path,timeout=600); r.raise_for_status(); return r.json()
    try:
        d=call('status'); r=d['resources']; a,b,c=st.columns(3)
        a.metric('RAM disponível',f"{r['ram']/1024**3:.2f} GiB"); b.metric('CPU',f"{r['cpu']:.1f}%"); c.metric('Disco livre mínimo',f"{r['free']/1024**3:.2f} GiB")
        st.caption('Perfil: '+d['profile']); st.dataframe(d['files']); st.dataframe(d['manifest'])
        kind=st.selectbox('Camada',['raw','analytics'],format_func=sl.fmt({'raw':'Dados brutos','analytics':'Dados analíticos'})); source=SOURCE.get()
        if st.button('Diagnóstico RAW'): st.json(call('diagnostics'))
        if st.button('Testar compressão'): st.json(call(f'archive/{kind}/{source}?benchmark=true',True))
        if st.button('Arquivar lote sem exclusão'): st.json(call(f'archive/{kind}/{source}',True))
        st.info('Analytics permanece integral no DuckDB. Exclusão RAW exige backup verificado e autorização explícita.')
    except Exception as e: st.error(str(e))
