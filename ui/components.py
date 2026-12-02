import streamlit as st
from datetime import datetime,time
def period(key):
    a,b=st.columns(2);d1=a.date_input("Data inicial",key=key+"a");d2=b.date_input("Data final",key=key+"b")
    c,d=st.columns(2);t1=c.time_input("Hora inicial",time(0,0),key=key+"c");t2=d.time_input("Hora final",time(23,59),key=key+"d")
    return datetime.combine(d1,t1),datetime.combine(d2,t2)
def error(e):
    st.error(str(e));st.caption("Confirme tabelas processadas, permissões e disponibilidade do DuckDB.")
