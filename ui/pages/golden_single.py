from ui import selection_labels as sl
from ui.capsule_selector import select_capsules
from ui.variability import population, metrics
from ui.golden_multi import curve
from services.remote import values
import json
import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from services.remote import database
from services.remote import catalog
from services.remote import definitions, capsules, build, list_profiles, load, compare
from services.workbench import deviation_summary
from ui.components import error
from ui.chart_controls import interactive_chart

def render():
    st.title("Golden Batch — Reference Profile")
    st.caption("Construa uma curva de referência a partir de ciclos aprovados e calcule bandas de tolerância estatística.")
    try:
        with database(True) as c: caps=capsules(c); studies=definitions(c)["studies"]; tag_rows=catalog(c); tags=[x["tag_name"] for x in tag_rows]; profiles=list_profiles(c)
        if not caps:
            st.info("Execute um estudo para gerar Capsules."); return
        cap_ids=[x["capsule_id"] for x in caps]
        with st.expander("Construir perfil de referência",True):
            name=st.text_input("Nome do perfil","Golden Batch — TT07")
            signal=st.selectbox("Sinal de referência",tags,format_func=sl.fmt(sl.signals(tag_rows)))
            chosen=select_capsules(caps,studies,'profile_bulk_'+str(c),0)
            a,b=st.columns(2); n=a.slider("Pontos de alinhamento",21,301,101,10); sigma=b.slider("Largura da banda (σ)",0.5,4.0,2.0,0.5)
            gap=st.number_input('Lacuna máxima (s)',min_value=0.1,value=5.)
            band=st.selectbox('Método da banda',['sigma','percentile','mad'],format_func=lambda x:{'sigma':'Média ± kσ','percentile':'P5–P95','mad':'Mediana ± k MAD escalado'}[x])
            exclude=st.checkbox('Excluir outliers estatísticos',value=False)
            if st.button('Construir Reference Profile',type='primary'):
                cm={r['capsule_id']:r for r in caps}; curves={}; durations={}
                if len({cm[i]['capsule_type'] for i in chosen})>1: raise ValueError('Selecione Capsules de um único tipo compatível.')
                st.session_state.pop('profile_result_'+str(c),None)
                for cid in chosen:
                    cap=cm[cid]; a0,b0=cap['start_timestamp'],cap['end_timestamp']
                    try:
                        raw=values(c,signal,a0,b0,100001)
                        if len(raw)>=100001: raise ValueError('Limite de amostras excedido')
                        y=curve(raw,a0,b0,gap,n,signal.startswith('MAN_') or signal=='STEP_NO_UHT')
                        if not np.isfinite(y).all(): raise ValueError('Cobertura integral insuficiente')
                        curves[cid]=y; durations[cid]=(pd.Timestamp(b0)-pd.Timestamp(a0)).total_seconds()
                    except Exception as exc: st.warning(f'{cid}: {exc}')
                if not curves: raise ValueError('Nenhuma Capsule válida')
                report=population(curves,durations)
                accepted=report.loc[~report.Outlier,'capsule_id'].tolist() if exclude else list(curves)
                if not accepted: raise ValueError('Nenhuma Capsule após tratamento')
                st.caption(f'{len(accepted)} de {len(chosen)} Capsules utilizadas. NRMSE indefinido para referência constante.')
                with database(False) as c: pid,df=build(c,name,signal,accepted,n,sigma,gap,band)
                center=df['median'] if band=='mad' else df['mean']
                final=pd.DataFrame([dict(capsule_id=i,study_id=cm[i]['study_id'],inicio=cm[i]['start_timestamp'],utilizada=i in accepted,**metrics(y,center,df.lower,df.upper)) for i,y in curves.items()])
                final=final.merge(report[['capsule_id','Outlier','duration']],on='capsule_id',how='left')
                st.session_state['profile_result_'+str(c)]=(pid,df,report,final,signal,band,len(chosen))
            result=st.session_state.get('profile_result_'+str(c))
            if result:
                pid,df,report,final,signal_result,band_result,total=result
                st.success(f'Perfil criado: {pid}')
                st.caption(f'Último resultado: {signal_result} / {band_result}. Alterações exigem novo cálculo.')
                fig=go.Figure(); fig.add_scatter(x=df.relative_percent,y=df['median'] if band_result=='mad' else df['mean'],name='Mediana de referência' if band_result=='mad' else 'Média de referência',line={'color':'#16857a'}); fig.add_scatter(x=df.relative_percent,y=df.lower,name='Limite inferior',line={'dash':'dash','color':'#4778b3'}); fig.add_scatter(x=df.relative_percent,y=df.upper,name='Limite superior',line={'dash':'dash','color':'#b66b31'}); interactive_chart(fig,use_container_width=True)
                st.subheader('Indicadores de erro — referência final')
                st.caption('Erros retrospectivos; ciclos usados no ajuste não constituem validação independente. NRMSE indefinido para referência constante.')
                a,b,d,e=st.columns(4); a.metric('Selecionadas',total); b.metric('Utilizadas',int(final.utilizada.sum())); d.metric('Outliers',int(final.Outlier.sum())); e.metric('Sem cobertura válida',total-len(final))
                st.dataframe(final,width='stretch')
                st.download_button('Exportar erros finais CSV',final.to_csv(index=False).encode('utf-8-sig'),'erros_finais.csv','text/csv')
                with st.expander('Diagnóstico inicial — população candidata'):
                    st.dataframe(report,width='stretch')
                    st.download_button('Exportar diagnóstico inicial',report.to_csv(index=False).encode('utf-8-sig'),'diagnostico.csv','text/csv')
                st.caption('Diagnóstico mantido nesta sessão; não é persistido no catálogo.')
        if profiles:
            st.subheader("Perfis salvos"); st.dataframe(profiles,use_container_width=True)
            pid=st.selectbox("Perfil para visualizar",[x["profile_id"] for x in profiles],format_func=sl.fmt(sl.named(profiles,"profile_id")))
            with database(True) as c: meta,df=load(c,pid)
            fig=go.Figure(); fig.add_scatter(x=df.relative_percent,y=df.median_value if json.loads(meta[5] or "{}").get("band")=="mad" else df.mean_value,name="Referência"); fig.add_scatter(x=df.relative_percent,y=df.lower_value,name="Limite inferior"); fig.add_scatter(x=df.relative_percent,y=df.upper_value,name="Limite superior"); interactive_chart(fig,use_container_width=True)
            st.download_button("Exportar perfil CSV",df.to_csv(index=False).encode("utf-8-sig"),"reference_profile.csv","text/csv")
    except Exception as exc: error(exc)
