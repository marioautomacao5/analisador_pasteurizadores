import json
import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from services.remote import database,catalog,definitions,capsules,values,eval_condition
from ui import selection_labels as sl
from ui.capsule_selector import select_capsules
from ui.variability import population
from ui.golden_multi import METRICS,metric,curve,rank
from ui import golden_registry as registry
from ui.process_intelligence import diagnose,pca_diagnostics


def fetch(source,signal,cap):
    d=values(source,signal,cap['start_timestamp'],cap['end_timestamp'],100001)
    if len(d)>=100001: raise ValueError('Limite de amostras excedido')
    return d

def is_step(s,meta):
    return s.startswith('MAN_') or s=='STEP_NO_UHT' or str(meta.get(s,{}).get('data_type','')).upper() in ('BOOL','BOOLEAN')

def context():
    with database(True) as source:
        return source,catalog(source),definitions(source),capsules(source)

def evaluate(source,cap,criteria,gap):
    cache={}; result=[]; errors=[]
    for c in criteria:
        try:
            k=c['metric']; s=c['object']; a=cap['start_timestamp']; b=cap['end_timestamp']
            if k=='duration': v=(pd.Timestamp(b)-pd.Timestamp(a)).total_seconds()
            elif k=='condition':
                r=eval_condition(source,s,a,b)
                if not r['total_samples']: raise ValueError('Condition sem amostras')
                v=float(r['match_percentage'])
            else:
                if s not in cache: cache[s]=fetch(source,s,cap)
                v=metric(cache[s],a,b,gap,k,c['target'])
            result.append(v)
        except Exception as e: result.append(None); errors.append(str(e))
    return result,errors

def render_golden():
    st.title('Golden Batch multicritério')
    try:
        source,tags,defs,caps=context(); prefix='gb_multi_'+source; labels=sl.signals(tags); meta={r['tag_name']:r for r in tags}; cl=sl.capsules(caps,defs['studies']); cm={r['capsule_id']:r for r in caps}; conditions=sl.named([r for r in defs['conditions'] if r['active']],'condition_id')
        if not caps or not tags: st.info('Gere Capsules e sinais primeiro.'); return
        upload=st.file_uploader('Importar configuração JSON',type=['json'],key=prefix+'upload')
        imported={}
        if upload: imported=json.loads(upload.getvalue()); imported=imported.get('config',imported)
        chosen=select_capsules(caps,defs['studies'],prefix+'bulk',0)
        study_ids=list(dict.fromkeys(cm[i]['study_id'] for i in chosen))
        study=study_ids[0] if len(study_ids)==1 else None
        exclude=st.checkbox('Excluir outliers estatísticos da referência',value=False,key=prefix+'exclude')
        name=st.text_input('Nome do modelo',imported.get('name','Golden Batch multicritério'),key=prefix+'name'); gap=st.number_input('Lacuna máxima (s)',min_value=0.1,value=float(imported.get('gap',5)),key=prefix+'gap')
        defaults=imported.get('criteria',[]); count=st.number_input('Quantidade de critérios',1,20,max(1,min(20,len(defaults) or 1)),key=prefix+'count'); criteria=[]
        st.caption('Defina limites na unidade da métrica. Bom e ruim determinam a escala 0–100. Critérios obrigatórios não entram na média ponderada.')
        for i in range(count):
            d=defaults[i] if i<len(defaults) else {}; key=prefix+str(i)
            with st.expander(f'Critério {i+1}',expanded=True):
                k=st.selectbox('Métrica',list(METRICS),index=list(METRICS).index(d.get('metric','std')),format_func=sl.fmt(METRICS),key=key+'metric'); opts=conditions if k=='condition' else labels
                if k=='duration': obj=None
                else:
                    if not opts: st.warning('Nenhum objeto disponível'); return
                    obj=st.selectbox('Condition' if k=='condition' else 'Sinal (inclui fórmulas persistidas)',list(opts),index=list(opts).index(d['object']) if d.get('object') in opts else 0,format_func=sl.fmt(opts),key=key+'object'+k)
                target=st.number_input('Alvo (valor ou segundo do acionamento)',value=float(d.get('target',0)),key=key+'target') if k in ('mae','event') else 0.
                required=st.checkbox('Obrigatório / eliminatório',value=bool(d.get('required',False)),key=key+'required')
                a,b=st.columns(2); good=a.number_input('Valor bom (100 pontos)',value=float(d.get('good',0)),key=key+'good'); bad=b.number_input('Valor ruim (0 pontos)',value=float(d.get('bad',1)),key=key+'bad')
                low=a.number_input('Limite inferior obrigatório',value=float(d.get('low',0)),key=key+'low') if required else 0.; high=b.number_input('Limite superior obrigatório',value=float(d.get('high',100)),key=key+'high') if required else 0.
                weight=st.number_input('Peso',min_value=0.,value=float(d.get('weight',1)),key=key+'weight') if not required else 0.
                criteria.append(dict(metric=k,object=obj,target=target,required=required,good=good,bad=bad,low=low,high=high,weight=weight))
        signals=st.multiselect('Sinais do perfil multivariável',list(labels),default=[s for s in imported.get('signals',[]) if s in labels],format_func=sl.fmt(labels),max_selections=8,key=prefix+'signals')
        method=st.selectbox('Método de referência',['median','mean','best'],format_func=sl.fmt({'median':'Mediana das melhores','mean':'Média das melhores','best':'Melhor Capsule'}),key=prefix+'method'); top=st.number_input('Quantidade de melhores Capsules',1,30,3,key=prefix+'top'); sigma=st.number_input('Banda (desvios padrão)',min_value=0.1,value=2.,key=prefix+'sigma')
        config=dict(name=name,gap=gap,criteria=criteria,signals=signals,method=method,top=top,sigma=sigma,source=source,study=study,studies=study_ids,capsule_type=cm[chosen[0]]['capsule_type'] if chosen else None)
        st.download_button('Exportar configuração',json.dumps(config,ensure_ascii=False,indent=2),'golden_config.json','application/json')
        if st.button('Avaliar e construir referência',type='primary',key=prefix+'go'):
            st.session_state.pop(prefix+'result',None)
            if not chosen or any(c['good']==c['bad'] for c in criteria) or not sum(c['weight'] for c in criteria if not c['required']): raise ValueError('Selecione ciclos, limites distintos e ao menos um critério classificatório com peso positivo.')
            if len({cm[i]['capsule_type'] for i in chosen})>1: raise ValueError('Selecione um único tipo de Capsule.')
            records={}; errors=[]; diagnostics=[]; rejected=set(); cache={}
            with st.spinner('Avaliando ciclos...'):
                for cid in chosen:
                    records[cid],err=evaluate(source,cm[cid],criteria,gap); errors.extend(f'{cl[cid]}: {e}' for e in err)
                ranking,detail=rank(records,criteria)
                for signal in signals:
                    curves={}; durations={}
                    for cid in chosen:
                        try:
                            cap=cm[cid]; y=curve(fetch(source,signal,cap),cap['start_timestamp'],cap['end_timestamp'],gap,step=is_step(signal,meta))
                            if np.isfinite(y).mean()<.95: raise ValueError('Cobertura alinhada inferior a 95%')
                            curves[cid]=y; durations[cid]=(pd.Timestamp(cap['end_timestamp'])-pd.Timestamp(cap['start_timestamp'])).total_seconds()
                        except Exception as e:
                            rejected.add(cid); errors.append(f'{cl[cid]} / {signal}: {e}')
                    cache[signal]=curves
                    if curves:
                        report=population(curves,durations); diagnostics.extend(report.assign(Sinal=signal).to_dict('records'))
                        if exclude: rejected.update(report.loc[report.Outlier,'capsule_id'])
                ranking['excluido_diagnostico']=ranking.capsule_id.isin(rejected)
                winners=ranking.loc[ranking.elegivel & ~ranking.excluido_diagnostico,'capsule_id'].tolist()[:1 if method=='best' else top]; profiles={}
                for signal in signals:
                    if not winners: break
                    arr=np.vstack([cache[signal][cid] for cid in winners]); center=np.nanmedian(arr,axis=0) if method=='median' else np.nanmean(arr,axis=0); std=np.nanstd(arr,axis=0)
                    profiles[signal]={'center':center.tolist(),'lower':(center-sigma*std).tolist(),'upper':(center+sigma*std).tolist()}
            model=dict(diagnostics=diagnostics,excluded=list(rejected),config=config,winners=winners,profiles=profiles,ranking=ranking.to_dict('records'),detail=detail.to_dict('records'))
            st.session_state[prefix+'result']=(model,errors)
        if prefix+'result' in st.session_state:
            model,errors=st.session_state[prefix+'result']; st.caption('Resultado da última avaliação; alterações exigem nova execução.')
            for e in errors: st.warning(e)
            if model.get('diagnostics'):
                st.subheader('Indicadores de erro e outliers — população candidata')
                st.caption('Referência exploratória: mediana e P5–P95; mínimo de cinco ciclos para sinalização robusta.')
                st.dataframe(pd.DataFrame(model['diagnostics']),width='stretch')
            for key in ('ranking','detail'):
                df=pd.DataFrame(model[key]); df['Capsule']=df.capsule_id.map(cl); st.dataframe(df.drop(columns='capsule_id'),width='stretch')
            for s,p in model['profiles'].items():
                fig=go.Figure(); x=np.linspace(0,100,len(p['center']));
                for k in ('center','lower','upper'): fig.add_scatter(x=x,y=p[k],name={'center':'Referência','lower':'Inferior','upper':'Superior'}[k],connectgaps=False)
                fig.update_layout(title=labels.get(s,s),xaxis_title='Progresso (%)'); st.plotly_chart(fig,width='stretch')
            clean=json.loads(json.dumps(model,default=str),parse_constant=lambda _:None)
            if st.button('Salvar modelo no catálogo local',key=prefix+'save'):
                st.success('Modelo salvo: '+registry.save(clean))
            st.download_button('Exportar modelo e resultados',json.dumps(clean,ensure_ascii=False,allow_nan=False),'golden_modelo.json','application/json')
    except Exception as e: st.error(str(e))

def render_deviation():
    st.title('Deviation Search — Process Intelligence')
    try:
        source,tags,defs,caps=context(); labels=sl.signals(tags); meta={r['tag_name']:r for r in tags}; cl=sl.capsules(caps,defs['studies']); cm={r['capsule_id']:r for r in caps}
        saved=registry.models(source); session=st.session_state.get('gb_multi_'+source+'result')
        if session and session[0].get('profiles'): saved['session']=session[0]
        options=list(saved)+['import']
        choice=st.selectbox('Golden Batch',options,format_func=lambda k: 'Importar JSON' if k=='import' else saved[k]['config']['name']+' — '+('sessão atual' if k=='session' else k[:8]))
        if choice=='import':
            f=st.file_uploader('Modelo Golden Batch exportado',type=['json'],key='dev_multi_file_'+source)
            if not f: st.info('Construa e salve um Golden Batch multicritério ou importe um modelo existente.'); return
            model=json.loads(f.getvalue())
        else: model=saved[choice]
        cfg=model['config']; profiles=model['profiles']
        if cfg['source']!=source or not profiles: raise ValueError('Modelo incompatível ou sem perfis')
        if choice=='import' and st.button('Salvar modelo importado'): st.success(registry.save(model))
        ids=[r['capsule_id'] for r in caps if (not cfg.get('capsule_type') or r['capsule_type']==cfg['capsule_type']) and r['capsule_id'] not in model['winners']]
        selected=select_capsules([cm[i] for i in ids],defs['studies'],'pi_bulk_'+source+choice,0)
        key='pi_result_'+source
        if st.button('Pesquisar desvios',type='primary'):
            st.session_state.pop(key,None)
            if not selected: raise ValueError('Selecione Capsules independentes da referência')
            rows=[]; traces={}; features={}; errors=[]; records={}
            with st.spinner('Calculando diagnóstico...'):
                for cid in list(dict.fromkeys(model['winners']+selected)):
                    cap=cm.get(cid); features[cid]={}
                    if cap is None: continue
                    if cid in selected:
                        records[cid],err=evaluate(source,cap,cfg['criteria'],cfg['gap']); errors.extend(cl[cid]+': '+e for e in err)
                    for s,p in profiles.items():
                        try:
                            y=curve(fetch(source,s,cap),cap['start_timestamp'],cap['end_timestamp'],cfg['gap'],len(p['center']),is_step(s,meta)); features[cid][s]=float(np.mean(y[np.isfinite(y)])) if np.isfinite(y).mean()>=.95 else np.nan
                            if cid in selected:
                                rows.append(dict(Capsule=cl[cid],Sinal=s,**diagnose(y,p))); traces[(cid,s)]=y
                        except Exception as e: errors.append(cl.get(cid,cid)+' / '+s+': '+str(e))
            st.session_state[key]=(choice,model,selected,rows,traces,features,errors,records)
        result=st.session_state.get(key)
        if not result or result[0]!=choice: return
        _,model,selected,rows,traces,features,errors,records=result; profiles=model['profiles']; st.caption('Resultado da última execução. Execute novamente após alterar a seleção.')
        for e in errors: st.warning(e)
        if records:
            ranking,detail=rank(records,model['config']['criteria']); ranking['Capsule']=ranking.capsule_id.map(cl); detail['Capsule']=detail.capsule_id.map(cl); st.dataframe(ranking.drop(columns='capsule_id')); st.dataframe(detail.drop(columns='capsule_id'))
        if not rows: st.warning('Nenhum sinal comparável'); return
        df=pd.DataFrame(rows); st.subheader('Ranking de desvios'); st.dataframe(df.sort_values('Fora da banda (%)',ascending=False),width='stretch')
        heat=df.pivot_table(index='Sinal',columns='Capsule',values='Fora da banda (%)'); st.plotly_chart(go.Figure(go.Heatmap(z=heat.values,x=heat.columns.tolist(),y=heat.index.tolist(),zmin=0,zmax=100,colorbar=dict(title='% fora'))),width='stretch')
        cid=st.selectbox('Ciclo para inspeção',selected,format_func=sl.fmt(cl)); s=st.selectbox('Sinal para inspeção',list(profiles),format_func=sl.fmt(labels)); p=profiles[s]; y=traces.get((cid,s))
        if y is not None:
            x=np.linspace(0,100,len(y)); fig=go.Figure()
            for k in ('lower','upper','center'): fig.add_scatter(x=x,y=p[k],name=k,connectgaps=False)
            fig.add_scatter(x=x,y=y,name='Execução',connectgaps=False); fig.update_layout(xaxis_title='Progresso (%)'); st.plotly_chart(fig,width='stretch')
        f=pd.DataFrame.from_dict(features,orient='index').reindex(columns=list(profiles)); ref=f.reindex(model['winners']); obs=f.reindex(selected)
        st.subheader('Referências históricas — médias por ciclo'); st.caption('Faixas observadas, não setpoints recomendados. Validar receita, segurança e variáveis manipuláveis.')
        st.dataframe(pd.DataFrame({'Mínimo referência':ref.min(),'Mediana referência':ref.median(),'Máximo referência':ref.max(),'Média ciclos avaliados':obs.mean(),'Diferença':obs.mean()-ref.median(),'N referência':ref.count()}))
        st.subheader('Correlação entre médias de ciclos independentes'); method=st.radio('Método',['pearson','spearman'],horizontal=True)
        if len(f)>=5: st.dataframe(f.corr(method=method,min_periods=5))
        else: st.info('São necessários pelo menos cinco ciclos para esta análise exploratória.')
        st.subheader('PCA / Hotelling T² / SPE')
        try:
            a=ref.dropna(); b=obs.dropna();
            if b.empty: raise ValueError('Sem ciclos avaliados completos')
            t,q,c,tl,ql=pca_diagnostics(a.values,b.values); st.caption('Limiares empíricos de treinamento (P95), exploratórios; não são alarmes validados.')
            st.dataframe(pd.DataFrame({'Capsule':[cl.get(i,i) for i in b.index],'T²':t,'SPE':q,'T² P95':tl,'SPE P95':ql})); st.dataframe(pd.DataFrame(c,index=[cl.get(i,i) for i in b.index],columns=b.columns)); st.caption('Contribuição residual SPE por sinal; associação, não causalidade.')
        except ValueError as e: st.info(str(e))
        st.download_button('Exportar diagnóstico CSV',df.to_csv(index=False).encode('utf-8-sig'),'diagnostico.csv','text/csv')
    except Exception as e: st.error(str(e))
