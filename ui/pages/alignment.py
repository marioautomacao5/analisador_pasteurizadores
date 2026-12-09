import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from plotly.colors import qualitative
from services.remote import database, catalog, capsules_for_run, definitions, list_runs, values
from ui import selection_labels as sl
from ui.components import error
from ui.chart_controls import interactive_chart
from ui.capsule_alignment import align, prepare, volume_axis

LIMIT=100001
MODES={'percent':'Percentual (%)','seconds':'Tempo decorrido (s)','minutes':'Tempo decorrido (min)','volume':'Volume acumulado'}


def render():
    st.title('Capsules, Capsule Time e alinhamento de ciclos')
    try:
        with database(True) as source:
            caps=capsules_for_run(source); tags=catalog(source); studies=definitions(source)['studies']; runs=list_runs(source)
        if caps.empty or not tags:
            st.info('Nenhuma Capsule ou sinal disponível.'); return
        prefix=f'alignment_v2_{source}_'
        labels=sl.signals(tags); meta={r['tag_name']:r for r in tags}; names=list(labels)
        caplabels=sl.capsules(caps,studies); runlabels=sl.executions(runs,studies)
        studynames=sl.named(studies,'study_id')
        for rid,group in caps.groupby('run_id',sort=False):
            if rid not in runlabels:
                r=group.iloc[0]; runlabels[rid]=f"{studynames.get(r.study_id,r.study_id)} | ciclo {sl.date(r.start_timestamp)} | {rid}"
        ids=list(dict.fromkeys(caps.run_id.tolist()))
        chosen=st.selectbox('Execução',[None]+ids,format_func=lambda x:'Todas as execuções' if x is None else runlabels[x],key=prefix+'run')
        if chosen is not None: caps=caps[caps.run_id==chosen]
        typ=st.selectbox('Tipo de Capsule',['Todos']+sorted(caps.capsule_type.dropna().unique()),format_func=sl.fmt(sl.TYPES),key=prefix+'type')
        if typ!='Todos': caps=caps[caps.capsule_type==typ]
        with st.form(prefix+'form'):
            selected=st.multiselect('Capsules',caps.capsule_id.tolist(),default=caps.capsule_id.tolist()[:3],format_func=sl.fmt(caplabels),max_selections=10)
            signals=st.multiselect('Sinais para comparar',names,default=names[:1],format_func=sl.fmt(labels),max_selections=8)
            mode=st.selectbox('Eixo X',list(MODES),format_func=sl.fmt(MODES))
            ref=st.selectbox('Referência acumulada (somente modo volume)',[None]+names,format_func=lambda x:'Selecione um volume acumulado' if x is None else labels[x])
            n=st.slider('Resolução base',21,301,101,10)
            gap=st.number_input('Lacuna máxima de interpolação (s)',min_value=0.1,value=5.0,step=1.0)
            submit=st.form_submit_button('Alinhar e comparar',type='primary')
        if submit:
            st.session_state.pop(prefix+'result',None)
            if not selected or not signals or (mode=='volume' and ref is None):
                st.warning('Selecione Capsules, sinais e, no modo volume, uma referência acumulada.'); return
            frames=[]; warnings=[]
            def fetch(cid,signal,start,end):
                d=values(source,signal,start,end,LIMIT)
                if len(d)>=LIMIT: raise ValueError('Limite de 100.000 amostras excedido; Capsule não alinhada.')
                return d
            with st.spinner('Consultando e alinhando amostras...'):
                for cid in selected:
                    r=caps[caps.capsule_id==cid].iloc[0]; start=r.start_timestamp; end=r.end_timestamp
                    reference=None; rawref=None
                    if mode=='volume':
                        try:
                            rawref=fetch(cid,ref,start,end); reference=prepare(rawref,start,end)
                            volume_axis(*reference,(pd.Timestamp(end)-pd.Timestamp(start)).total_seconds(),gap)
                        except Exception as exc:
                            warnings.append(f'{caplabels[cid]}: {exc}'); continue
                    for signal in signals:
                        try:
                            d=rawref if mode=='volume' and signal==ref else fetch(cid,signal,start,end)
                            step=signal.startswith('MAN_') or signal=='STEP_NO_UHT' or str(meta[signal].get('data_type','')).upper() in ('BOOLEAN','BOOL')
                            a=align(d,start,end,mode,n,gap,step,reference)
                            if not a.value.notna().any(): raise ValueError('Sem cobertura numérica na grade.')
                            if a.value.isna().any(): warnings.append(f'{caplabels[cid]} / {labels[signal]}: cobertura parcial.')
                            frames.append(a.assign(capsule_id=cid,capsule=caplabels[cid],signal=signal,signal_label=labels[signal],cycle_start=start,axis_mode=mode,reference_signal=ref if mode=='volume' else None,step=step))
                        except Exception as exc: warnings.append(f'{caplabels[cid]} / {labels[signal]}: {exc}')
            st.session_state[prefix+'result']=(frames,warnings,mode,labels.get(ref,''),meta.get(ref,{}).get('unit'),selected,signals)
        result=st.session_state.get(prefix+'result')
        if result:
            frames,warnings,mode,ref_label,unit,selected,signals=result
            for w in warnings: st.warning(w)
            if frames:
                df=pd.concat(frames,ignore_index=True); shown=list(dict.fromkeys(df.signal))
                fig=make_subplots(rows=len(shown),cols=1,shared_xaxes=True,subplot_titles=[df.loc[df.signal==s,'signal_label'].iloc[0] for s in shown],vertical_spacing=min(.08,.3/len(shown)))
                colors={cid:qualitative.Plotly[i%len(qualitative.Plotly)] for i,cid in enumerate(selected)}
                for i,s in enumerate(shown,1):
                    for cid,g in df[df.signal==s].groupby('capsule_id',sort=False):
                        fig.add_trace(go.Scatter(x=g.x,y=g.value,mode='lines+markers' if g.value.notna().sum()==1 else 'lines',name=g.capsule.iloc[0],legendgroup=str(cid),line=dict(color=colors[cid],shape='hv' if g.step.iloc[0] else 'linear'),connectgaps=False),row=i,col=1)
                axis=MODES[mode] if mode!='volume' else f'Volume desde primeira amostra [{unit or "unidade da referência"}]'
                fig.update_xaxes(title_text=axis,row=len(shown),col=1)
                fig.update_layout(height=280*len(shown)+100,hovermode='x unified')
                st.caption('Resultado da última execução de alinhamento. Alterações nos filtros exigem nova execução.')
                if mode=='volume': st.caption(f'Referência: {ref_label}. Zero na primeira amostra disponível; não há extrapolação de volume.')
                interactive_chart(fig,use_container_width=True)
                st.dataframe(df.groupby(['capsule','signal_label']).value.agg(['count','min','max','mean']).reset_index(),width='stretch')
                st.download_button('Exportar curvas alinhadas',df.to_csv(index=False).encode('utf-8-sig'),'capsules_alinhadas.csv','text/csv',on_click='ignore')
            else: st.info('Nenhuma curva válida para exibir.')
        st.subheader('Capsules disponíveis')
        st.dataframe(caps.assign(Capsule=caps.capsule_id.map(caplabels))[['Capsule','start_timestamp','end_timestamp']],width='stretch')
    except Exception as exc: error(exc)
