import streamlit as st
import plotly.graph_objects as go
from services.remote import database
from services.remote import catalog, values
from services.workbench import cleanse
from services.remote import save_cleansing_recipe, list_cleansing_recipes, persist_cleansed_series, list_cleansed_runs
from ui.components import period, error

def render():
    st.title("Signal Cleansing — preparação de sinais")
    st.caption("Transformações exploratórias e receitas versionáveis. Os dados brutos de process_samples nunca são sobrescritos.")
    try:
        with database(True) as c: tags=[x["tag_name"] for x in catalog(c)]
        if not tags: st.info("Catálogo vazio."); return
        signal=st.selectbox("Sinal",tags); start,end=period("cleansing")
        method=st.selectbox("Tratamento",["Mediana móvel","Média móvel","Interpolação linear","Hampel (remoção de outliers)"])
        window=st.slider("Janela (amostras)",3,101,9,step=2)
        limit=st.number_input("Limite de lacunas para interpolação (amostras; 0 = sem limite)",0,1000,0)
        if st.button("Gerar prévia",type="primary"):
            with database(True) as c: df=values(c,signal,start,end,50000)
            if df.empty: st.warning("Sem amostras no período."); return
            df=cleanse(df,method,window,None if limit==0 else int(limit))
            fig=go.Figure(); fig.add_scatter(x=df.sample_timestamp,y=df.value,name="Original",opacity=.45); fig.add_scatter(x=df.sample_timestamp,y=df.processed,name="Tratado")
            st.plotly_chart(fig,use_container_width=True)
            a,b,d=st.columns(3); a.metric("Amostras",len(df)); b.metric("Valores ausentes",int(df.value.isna().sum())); d.metric("Alterações",int((df.delta.abs()>1e-12).sum()))
            st.dataframe(df,use_container_width=True)
            st.session_state["cleansing_preview"]={"signal":signal,"method":method,"window":window,"df":df}
        if "cleansing_preview" in st.session_state:
            p=st.session_state["cleansing_preview"]
            recipe_name=st.text_input("Nome da receita de limpeza",f"{st.session_state['cleansing_preview']['signal']} — {st.session_state['cleansing_preview']['method']}")
            if st.button("Salvar receita de limpeza"):
                with database(False) as c: rid=save_cleansing_recipe(c,recipe_name,p["signal"],p["method"],p["window"])
                st.success(f"Receita salva: {rid}")
            if st.button("Persistir série tratada na camada derivada"):
                with database(False) as c: run_id=persist_cleansed_series(c,recipe_name,p["signal"],p["method"],p["window"],p["df"])
                st.success(f"Série tratada persistida sem alterar process_samples. Execução: {run_id}")
        with st.expander("Receitas salvas"):
            with database(True) as c: recipes=list_cleansing_recipes(c); saved=list_cleansed_runs(c)
            if recipes.empty: st.info("Nenhuma receita salva.")
            else: st.dataframe(recipes,use_container_width=True)
            st.markdown("**Séries tratadas materializadas**")
            if saved.empty: st.info("Nenhuma série tratada persistida.")
            else: st.dataframe(saved,use_container_width=True)
    except Exception as exc: error(exc)
