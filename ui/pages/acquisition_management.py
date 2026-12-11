import streamlit as st
import requests
from services.remote import URL,SOURCE

def render():
    st.title('Gerenciamento de aquisição')
    sid=SOURCE.get(); base=f'{URL}/api/schema/{sid}'
    history,cdc,equipment,resources=st.tabs(['Histórico','CDC','Equipamentos','Recursos'])
    with history: historical_panel(sid)
    with equipment: registry_panel(sid)
    with resources: resource_panel()
    with cdc: cdc_panel(sid)

def cdc_panel(sid):
    base=f'{URL}/api/schema/{sid}'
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

STATUS_PT = {'queued':'Aguardando execução','running':'Executando','paused':'Pausado','failed':'Falhou','completed':'Concluído','cancelled':'Cancelado','interrupted':'Interrompido'}
ACTIVE_STATES = {'queued','running','paused'}
PHASE_PT = {'validation':'Validação','recovery':'Recuperação','extraction':'Extração','publication':'Publicação','waiting_resources':'Aguardando recursos','completed':'Concluído'}

def split_jobs(rows):
    ordered=sorted(rows,key=lambda j:j.get('created') or j.get('start') or '',reverse=True)
    return ([j for j in ordered if j.get('status') in ACTIVE_STATES],
            [j for j in ordered if j.get('status') not in ACTIVE_STATES])

def job_actions(eq,j):
    if 'created' not in j: return
    actions={'queued':['pause','cancel'],'running':['pause','cancel'],'paused':['resume','cancel'],'failed':['resume']}.get(j['status'],[])
    if not actions: return
    cols=st.columns(len(actions))
    for col,action in zip(cols,actions):
        if col.button({'pause':'Pausar','resume':'Retomar','cancel':'Cancelar'}[action],key='history_'+eq+j['id']+action):
            try:
                r=requests.post(f'{URL}/api/history/{eq}/{j["id"]}/{action}',timeout=10)
                if not r.ok:
                    st.error(str(r.json().get('detail','Operação recusada'))); return
                st.session_state['history_notice']='Solicitação aceita pelo serviço.'
                st.rerun(scope='fragment')
            except requests.RequestException:
                st.error('Resposta indisponível. Confira a fila antes de repetir.')

def job_card(eq,j):
    from datetime import datetime
    def number(k): return int(j.get(k) or 0)
    status=j.get('status',''); phase=j.get('phase','')
    with st.container(border=True):
        st.markdown(f"**{j['id'][:8]} — {STATUS_PT.get(status,status)}**")
        st.caption(f"{j.get('start','')} até {j.get('end','')} (fim exclusivo)")
        if status=='running': st.write(PHASE_PT.get(phase,phase))
        if j.get('work_phase')=='recovery' and number('recovery_files_total'):
            st.caption(f"Arquivos: {number('recovery_files_total'):,} disponíveis; {number('chunk'):,} lotes contabilizados no total da tarefa. Percentual exclusivo da recuperação indisponível.")
        if 'scan_rows' in j:
            expected=number('estimated_rows') or max(1,(datetime.fromisoformat(j['end'])-datetime.fromisoformat(j['start'])).total_seconds())
            ratio=number('scan_rows')/expected
            st.progress(min(1.,ratio),text=f'Extração estimada a 1 Hz: {ratio*100:.2f}%')
        a,b,c,d=st.columns(4)
        a.metric('Extraídos (varredura)',f"{number('scan_rows') if 'scan_rows' in j else number('extracted'):,}")
        b.metric('Inseridos',f"{number('inserted'):,}")
        c.metric('Ignorados',f"{number('skipped'):,}")
        d.metric('Conflitos',f"{number('conflicts'):,}")
        st.caption(f"Publicados/processados: {number('published'):,} | Lotes: {number('chunk'):,}")
        if status=='running' and phase=='waiting_resources':
            r=j.get('resources') or {}
            st.warning('Aguardando disponibilidade de recursos e estabilização.')
            if r: st.caption(f"RAM livre: {r.get('ram',0)/2**30:.2f} GiB | CPU: {r.get('cpu',0):.1f}% | Disco: {r.get('free',0)/2**30:.2f} GiB | Medição: {r.get('timestamp','')}")
        if j.get('error'):
            with st.expander('Detalhes técnicos',expanded=False): st.text(str(j['error']))
        job_actions(eq,j)

@st.fragment(run_every=10)
def historical_panel(sid):
    from datetime import datetime,timedelta
    from services.remote import sources
    try:
        ids=[x['source_id'] for x in sources() if x.get('historical_enabled',True)]
    except Exception:
        st.error('Cadastro de equipamentos indisponível.'); return
    with st.expander('Nova importação histórica',expanded=False):
        st.caption('Sobreposição CDC permitida; arquivos analíticos expurgados exigem revisão. Execute em baixa carga.')
        with st.form('history_queue'):
            selected=st.multiselect('Equipamentos',ids,default=[sid] if sid in ids else [])
            start=st.text_input('Início',(datetime.now()-timedelta(days=30)).strftime('%Y-%m-%d 00:00:00'))
            end=st.text_input('Fim exclusivo',(datetime.now()-timedelta(days=20)).strftime('%Y-%m-%d 00:00:00'))
            confirm=st.checkbox('Confirmo backup e janela de baixa carga')
            if st.form_submit_button('Enfileirar'):
                for eq in selected:
                    try:
                        r=requests.post(f'{URL}/api/history/{eq}',json=dict(start=datetime.fromisoformat(start).isoformat(),end=datetime.fromisoformat(end).isoformat(),confirm=confirm),timeout=15)
                        r.raise_for_status(); st.success(eq+' enfileirado')
                    except Exception as e: st.error(str(e))
    st.subheader('Fila operacional')
    if st.session_state.get('history_notice'): st.success(st.session_state.pop('history_notice'))
    choices=['Todos']+ids
    chosen=st.selectbox('Consultar equipamento',choices,index=choices.index(sid) if sid in ids else 0,key='history_filter_equipment')
    st.caption('Atualização automática a cada 10 segundos enquanto a página estiver aberta.')
    st.button('Atualizar fila',key='history_refresh')
    for eq in ids if chosen=='Todos' else [chosen]:
        try:
            r=requests.get(f'{URL}/api/history/{eq}',timeout=10); r.raise_for_status(); rows=r.json()
        except Exception:
            st.error(eq+': fila indisponível'); continue
        active,archived=split_jobs(rows)
        st.subheader(eq)
        if not active: st.info('Nenhuma tarefa ativa ou pausada.')
        for j in active: job_card(eq,j)
        with st.expander(f'Histórico e detalhes — {len(archived)} tarefas encerradas',expanded=False):
            states=sorted({j.get('status','') for j in archived})
            selected_states=st.multiselect('Status',states,default=states,format_func=lambda x:STATUS_PT.get(x,x),key='history_states_'+eq)
            filtered=[j for j in archived if j.get('status','') in selected_states]
            st.dataframe([{'ID':j['id'],'Início':j.get('start'),'Fim exclusivo':j.get('end'),'Status':STATUS_PT.get(j.get('status'),j.get('status')),'Inseridos':j.get('inserted'),'Ignorados':j.get('skipped'),'Conflitos':j.get('conflicts')} for j in filtered],hide_index=True)
            options=['']+[j['id'] for j in filtered]
            detail=st.selectbox('Consultar detalhes de uma tarefa',options,format_func=lambda x:x[:8] if x else 'Selecione',key='history_detail_'+eq)
            if detail:
                j=next(j for j in filtered if j['id']==detail)
                st.json(j)
                job_actions(eq,j)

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

@st.fragment(run_every=10)
def resource_panel():
    try:
        r=requests.get(URL+'/api/storage/status',timeout=15); r.raise_for_status(); data=r.json()['resources']
        a,b,c,d=st.columns(4)
        a.metric('RAM livre (GiB)',f"{data['ram']/2**30:.2f}")
        b.metric('CPU (%)',f"{data['cpu']:.1f}")
        c.metric('Disco livre (GiB)',f"{data['free']/2**30:.2f}")
        d.metric('Serviço (GiB)',f"{data['rss']/2**30:.2f}")
        st.caption(data['timestamp'])
    except Exception as e: st.error(str(e))
