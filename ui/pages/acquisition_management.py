import streamlit as st
import requests
from services.remote import URL,SOURCE

def render():
    st.title('Gerenciamento de aquisição')
    sid=SOURCE.get(); base=f'{URL}/api/schema/{sid}'
    try:
        r=requests.get(base,timeout=15); r.raise_for_status(); inv=r.json()
    except Exception:
        st.error('Inventário indisponível. Verifique permissões de metadados.'); return
    active=inv['active']; captured=set(inv['instances'][active]['columns'])
    st.caption('Instância ativa: '+active)
    st.dataframe([dict(**c,captured=c['name'] in captured) for c in inv['columns']])
    st.write('Pendentes:',[c['name'] for c in inv['columns'] if c['eligible'] and c['name'] not in captured])
    st.write('Qualidade ainda capturada:',[c for c in captured if '_quality' in c.lower()])
    key='schema_token_'+sid
    if key not in st.session_state:
        with st.form('schema_login',clear_on_submit=True):
            user=st.text_input('Usuário SQL administrativo'); pwd=st.text_input('Senha',type='password')
            if st.form_submit_button('Autenticar'):
                try:
                    r=requests.post(base+'/login',json={'user':user,'password':pwd},timeout=20); r.raise_for_status(); st.session_state[key]=r.json()['token']; st.rerun()
                except requests.RequestException: st.error('Autenticação recusada')
        return
    st.caption('Sessão expira no servidor após 5 minutos sem operação administrativa.')
    candidate=st.selectbox('Outra instância',[k for k in inv['instances'] if k!=active] or [''])
    confirm=st.checkbox('Confirmo backup, janela de manutenção e revisão do inventário')
    for label,action in [('Criar instância otimizada','prepare'),('Trocar aquisição','switch'),('Remover instância anterior','retire'),('Encerrar sessão','logout')]:
        if st.button(label,disabled=action!='logout' and not confirm):
            try:
                r=requests.post(base+'/action',json={'token':st.session_state[key],'action':action,'candidate':candidate},timeout=600)
                if r.status_code==401 or action=='logout': st.session_state.pop(key,None); st.rerun()
                if not r.ok: st.error(r.json().get('detail','Falha')); return
                st.success(str(r.json())); st.info('Atualize a página para conferir o inventário.')
            except requests.RequestException: st.error('Resposta indisponível. Confira o estado antes de repetir.')
