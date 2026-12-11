import streamlit as st
import requests
from services.remote import URL,SOURCE

def render():
    st.title('Gerenciamento de aquisição')
    sid=SOURCE.get(); base=f'{URL}/api/schema/{sid}'
    historical_panel(sid)
    registry_panel(sid)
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

def historical_panel(sid):
    from datetime import datetime,timedelta
    from services.remote import sources
    with st.expander('Importação histórica — fila persistente'):
        st.caption('Somente antes do primeiro timestamp RAW CDC. Sobreposição com importações históricas é permitida. Execute em baixa carga.')
        ids=[x['source_id'] for x in sources() if x.get('historical_enabled',True)]
        with st.form('history_queue'):
            selected=st.multiselect('Equipamentos',ids,default=[sid] if sid in ids else [])
            start=st.text_input('Início', (datetime.now()-timedelta(days=30)).strftime('%Y-%m-%d 00:00:00'))
            end=st.text_input('Fim exclusivo',(datetime.now()-timedelta(days=20)).strftime('%Y-%m-%d 00:00:00'))
            confirm=st.checkbox('Confirmo backup e janela de baixa carga')
            if st.form_submit_button('Enfileirar'):
                for eq in selected:
                    try:
                        r=requests.post(f'{URL}/api/history/{eq}',json=dict(start=datetime.fromisoformat(start).isoformat(),end=datetime.fromisoformat(end).isoformat(),confirm=confirm),timeout=15); r.raise_for_status(); st.success(eq+' enfileirado')
                    except Exception as e: st.error(str(e))
        if st.button('Consultar fila',key='history_refresh'): st.session_state['history_show']=True
        if st.session_state.get('history_show'):
            for eq in ids:
                try:
                    r=requests.get(f'{URL}/api/history/{eq}',timeout=10); r.raise_for_status(); rows=r.json()
                    st.write(eq); st.dataframe(rows)
                    for j in rows:
                        if 'created' not in j: continue
                        actions={'queued':['pause','cancel'],'running':['pause','cancel'],'paused':['resume','cancel'],'failed':['resume']}.get(j['status'],[])
                        for action in actions:
                            if st.button(action+' '+j['id'][:8],key=j['id']+action):
                                r=requests.post(f'{URL}/api/history/{eq}/{j["id"]}/{action}',timeout=10); st.write(r.json()); st.rerun()
                except Exception as e: st.error(str(e))

def registry_panel(sid):
    from services.remote import sources
    with st.expander('Gerenciamento de equipamentos'):
        st.caption('Cadastro validado; requer reinicialização controlada. Configure credenciais no .env.central e CDC na origem antes de cadastrar.')
        token=st.session_state.get('schema_token_'+sid)
        if not token: st.info('Autentique-se no gerenciamento CDC abaixo.'); return
        rows=sources(); choice=st.selectbox('Fonte a editar',['Nova']+[x['source_id'] for x in rows]); old=next((x for x in rows if x['source_id']==choice),{})
        with st.form('registry_'+choice):
            data={k:st.text_input(label,value=str(old.get(k,default))) for k,label,default in [('source_id','ID',''),('display_name','Nome',''),('area','Área',''),('equipment_type','Tipo',''),('server_env','Variável de ambiente do servidor','SQL_SERVER'),('database','Banco',''),('schema','Schema','dbo'),('table','Tabela',''),('timestamp_column','Timestamp','E3TimeStamp'),('capture_instance','Instância CDC','')]}
            data['enabled']=st.checkbox('Aquisição CDC ativa',value=old.get('enabled',True)); data['historical_enabled']=st.checkbox('Histórico habilitado',value=old.get('historical_enabled',True))
            confirm=st.checkbox('Salvar configuração para próxima reinicialização')
            if st.form_submit_button('Validar / salvar'):
                try:
                    r=requests.post(URL+'/api/equipment/validate',json=dict(token=token,auth_source=sid,source=data,confirm=confirm),timeout=60)
                    if r.status_code==401: st.session_state.pop('schema_token_'+sid,None); st.rerun()
                    if not r.ok: st.error(r.json().get('detail')); return
                    st.json(r.json()); st.success('Configuração salva; reinicie o serviço' if confirm else 'Validação concluída')
                except Exception as e: st.error(str(e))
