import streamlit as st
import pandas as pd
import plotly.express as px
from services import remote as r
from ui.components import period,error
from ui.chart_controls import interactive_chart

def render():
    st.title('Sinais derivados, catálogo e comparação')
    source=r.SOURCE.get()
    if 'delete_success' in st.session_state: st.success(st.session_state.pop('delete_success'))
    try:
        a,b,c=st.tabs(['Séries persistidas','Catálogo e valores brutos','Comparação entre equipamentos'])
        with a:
            kind=st.selectbox('Origem do sinal derivado',['formula','calculus','cleansing'])
            runs={'formula':r.list_derived_runs,'calculus':r.list_calculus_runs,'cleansing':r.list_cleansed_runs}[kind](source)
            if runs.empty: st.info('Nenhuma série salva deste tipo.')
            else:
                st.dataframe(runs)
                labels = {}

                for _, row in runs.iterrows():

                    run_id = row["run_id"]

                    if kind == "formula":
                        formula_id = row.get("formula_id")

                        labels[run_id] = (
                            str(formula_id)
                            if pd.notna(formula_id)
                            else str(run_id)
                        )
                    else:
                        labels[run_id] = str(run_id)

                rid = st.selectbox(
                    "Execução",
                    runs["run_id"].tolist(),
                    format_func=lambda x: labels.get(x, str(x)),
                    key=f"derived_execution_{source}_{kind}"
                )
                if st.button('Carregar série'):
                    df=r.derived_values(source,kind,rid)
                    col={'formula':'value','calculus':'derived_value','cleansing':'processed_value'}[kind]
                    interactive_chart(px.line(df,x='sample_timestamp',y=col))
                    st.download_button('Exportar série',df.to_csv(index=False),'derivado.csv')
                with st.expander('Excluir série derivada'):
                    if st.button('Verificar dependências', key='delete_check'):
                        st.session_state['delete_check_result']=(source,kind,rid,r.deletion_status(source,kind,rid))
                    check=st.session_state.get('delete_check_result')
                    if check and check[:3]==(source,kind,rid):
                        status=check[3]
                        if status['blockers']:
                            st.warning('Exclusão bloqueada por dependências ou origem incerta.')
                            st.write(status['blockers'])
                        else:
                            st.warning('Exclusão definitiva da execução selecionada e seus valores.')
                            with st.form('delete_'+str(rid)):
                                confirm=st.checkbox('Confirmo a exclusão definitiva')
                                if st.form_submit_button('Excluir série'):
                                    if not confirm: st.warning('Confirme a exclusão.')
                                    else:
                                        r.delete_derived(source,kind,rid,status['tag_name'])
                                        st.session_state.pop('delete_check_result',None)
                                        st.session_state['delete_success']='Série excluída: '+status['tag_name']
                                        st.rerun()

        with b:
            tags=r.catalog(source)
            if tags:
                st.dataframe(tags)
                tag=st.selectbox('Tag', [x['tag_name'] for x in tags]); meta=next(x for x in tags if x['tag_name']==tag)
                with st.form('metadata_'+tag):
                    desc=st.text_input('Descrição',meta.get('description') or '')
                    unit=st.text_input('Unidade',meta.get('unit') or '')
                    area=st.text_input('Área',meta.get('process_area') or '')
                    func=st.text_input('Função',meta.get('signal_function') or '')
                    if st.form_submit_button('Salvar metadados'):
                        r.update_metadata(source,tag,desc,unit,area,func); st.success('Metadados salvos.')
                start,end=period('raw')
                if st.button('Consultar valores brutos'):
                    df=r.raw_values(source,tag,start,end); st.dataframe(df)
                    st.download_button('Exportar valores',df.to_csv(index=False),'valores.csv')
        with c:
            ids=[x['source_id'] for x in r.sources()]
            selected=st.multiselect('Equipamentos',ids,default=[source])
            pairs={}
            for sid in selected:
                tags=r.catalog(sid,True)
                if tags: pairs[sid]=st.selectbox('Sinal '+sid,[x['tag_name'] for x in tags],key='compare_'+sid)
            start,end=period('compare')
            st.caption('Confirme equivalência física e unidades antes de comparar sinais.')
            if st.button('Comparar tendências') and pairs:
                frames=[r.values(sid,tag,start,end,50000).assign(equipamento=sid,sinal=tag) for sid,tag in pairs.items()]
                df=pd.concat(frames,ignore_index=True)
                interactive_chart(px.line(df,x='sample_timestamp',y='value',color='equipamento'))
                st.download_button('Exportar comparação',df.to_csv(index=False),'comparacao.csv')
    except Exception as exc: error(exc)
