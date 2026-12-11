from ui import selection_labels as sl
import streamlit as st
import plotly.express as px

from services.remote import database
from services.remote import catalog
from services.remote import definitions
from services.remote import calculate_from_database, persist_calculus_run, list_calculus_runs
from ui.components import period, error
from ui.chart_controls import interactive_chart


def _render_calculus(tags, conditions, tag_rows):
    st.subheader("Cálculo discreto — geração de sinais derivados")
    st.caption("Integração trapezoidal e derivadas numéricas em timestamps reais. Os resultados são armazenados em ui_calculus_*; process_samples permanece intacta.")
    with st.form("discrete_calculus_form"):
        a,b,c=st.columns(3)
        name=a.text_input("Nome do sinal derivado",placeholder="Volume acumulado FT")
        signal=b.selectbox("Sinal de origem",tags,key="calc_source",format_func=sl.fmt(sl.signals(tag_rows)))
        operation=c.selectbox("Operação",["Integral acumulada","Derivada"])
        d,e,f=st.columns(3)
        order=d.selectbox("Ordem do cálculo",[1,2,3,4,5])
        time_unit=e.selectbox("Unidade de tempo",["seconds","minutes","hours"],index=1,format_func=lambda x:{"seconds":"Segundo","minutes":"Minuto","hours":"Hora"}[x])
        max_gap=f.number_input("Gap máximo entre amostras (s)",min_value=1.0,max_value=86400.0,value=300.0,step=30.0)
        g,h,i=st.columns(3)
        initial=g.number_input("Valor inicial / reset da integral",value=0.0,format="%.6f",disabled=operation!="Integral acumulada")
        condition_options=["(Sem Condition — série inteira)"]+[x["condition_id"] for x in conditions]
        condition=h.selectbox("Condition para segmentar/resetar",condition_options,format_func=sl.fmt(sl.named(conditions,"condition_id")))
        unit=i.text_input("Unidade do sinal derivado",placeholder="Ex.: m³, L, °C/min")
        st.caption("Com Condition, o cálculo só ocorre nos trechos em que ela é verdadeira; cada trecho ativo reinicia a integral no valor inicial. Lacunas maiores que o gap máximo também iniciam novo segmento.")
        st.warning("Derivadas de ordem 2 ou superior amplificam ruído. Valide a qualidade do sinal e considere aplicar Signal Cleansing antes da análise.")
        start,end=period("calculus_period")
        action=st.radio("Ação",["Pré-visualizar","Salvar sinal derivado"],horizontal=True)
        submitted=st.form_submit_button("Executar cálculo",type="primary")
    if submitted:
        try:
            with database(action=="Pré-visualizar") as conn:
                result=calculate_from_database(conn,signal,"integral" if operation=="Integral acumulada" else "derivative",
                    start,end,order=int(order),time_unit=time_unit,max_gap_seconds=float(max_gap),
                    initial_value=float(initial),condition_id=None if condition.startswith("(") else condition)
                if action=="Salvar sinal derivado":
                    result=persist_calculus_run(conn,name=name.strip() or f"{operation} — {signal}",signal=signal,
                        operation="integral" if operation=="Integral acumulada" else "derivative",result=result,
                        unit=unit or None,order=int(order),time_unit=time_unit,max_gap_seconds=float(max_gap),
                        condition_id=None if condition.startswith("(") else condition,initial_value=float(initial))
                    st.session_state.pop("_ui_catalog_cache",None)
                    st.success(f"Sinal derivado salvo. Run ID: {result['run_id']} | {result['valid_values']:,} valores válidos")
                else:
                    st.session_state["calculus_preview"]=result
                    st.session_state["calculus_preview_meta"]={"signal":signal,"operation":operation,"unit":unit}
            if action=="Pré-visualizar": st.success("Prévia calculada. Nenhum dado foi gravado.")
        except Exception as exc: error(exc)
    preview=st.session_state.get("calculus_preview")
    if preview is not None and not preview.empty:
        meta=st.session_state.get("calculus_preview_meta",{})
        st.markdown("**Prévia do cálculo**")
        metric1,metric2,metric3=st.columns(3)
        metric1.metric("Amostras",f"{len(preview):,}")
        metric2.metric("Valores calculados",f"{preview.value.notna().sum():,}")
        metric3.metric("Segmentos ativos",f"{int((preview.active & ~preview.active.shift(fill_value=False)).sum()):,}")
        interactive_chart(px.line(preview,x="sample_timestamp",y="value",labels={"sample_timestamp":"Tempo","value":meta.get("unit") or "Sinal derivado"},title=f"{meta.get('operation','Cálculo')} — {meta.get('signal','')}"),use_container_width=True)
        st.dataframe(preview[["sample_timestamp","source_value","value","active"]].head(500),use_container_width=True)
        st.download_button("Baixar prévia CSV",preview.to_csv(index=False).encode("utf-8-sig"),"previa_sinal_derivado.csv","text/csv")
    with st.expander("Histórico de sinais calculados"):
        with database(True) as conn: runs=list_calculus_runs(conn)
        if runs.empty: st.info("Nenhum cálculo discreto materializado ainda.")
        else: st.dataframe(runs,use_container_width=True)



def render():
    st.title("Cálculo discreto")
    st.caption(
        "Geração de sinais derivados por integração numérica "
        "e diferenciação em timestamps reais."
    )

    try:
        with database(True) as conn:
            tag_rows = catalog(conn, True)
            tags = [x["tag_name"] for x in tag_rows]
            defs = definitions(conn)

        if not tags:
            st.info("Catálogo analítico vazio.")
            return

        _render_calculus(tags, defs["conditions"], tag_rows)
        from ui.object_controls import derived_controls
        with database(True) as conn: derived_controls(conn,"calculus")

    except Exception as exc:
        error(exc)
