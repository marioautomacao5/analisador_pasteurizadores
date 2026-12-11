"""Transactional management of persisted analytical objects."""
import json
from services.db import exists
from services.derived_catalog import inventory
from services.derived_delete import deletion_status, delete_derived

def refresh_clean(c, run_id, signal, method, window, df, parameters, confirmation):
    import pandas as pd
    c.execute('BEGIN')
    try:
        status=deletion_status(c,'cleansing',run_id)
        if not status['allowed'] or confirmation!=status['tag_name']: raise ValueError('Dependências ou confirmação inválida: '+str(status['blockers']))
        if df.empty or df.sample_timestamp.isna().any() or df.sample_timestamp.duplicated().any(): raise ValueError('Prévia vazia ou timestamps ambíguos')
        old=c.execute('SELECT signal_name FROM ui_cleansing_runs WHERE run_id=?',[run_id]).fetchone()
        if old[0]!=signal: raise ValueError('Mantenha o sinal original da série')
        if signal==status['tag_name']: raise ValueError('Autorreferência')
        from services.lineage import record
        rows=[(run_id,r.sample_timestamp,None if pd.isna(r.value) else float(r.value),None if pd.isna(r.processed) else float(r.processed)) for r in df.itertuples()]
        c.execute('DELETE FROM ui_cleansed_samples WHERE run_id=?',[run_id])
        c.executemany('INSERT INTO ui_cleansed_samples VALUES (?,?,?,?)',rows)
        c.execute('UPDATE ui_cleansing_runs SET method=?,window_size=?,row_count=? WHERE run_id=?',[method,int(window),len(rows),run_id])
        if exists(c,'ui_signal_lineage'): c.execute('DELETE FROM ui_signal_lineage WHERE run_id=?',[run_id])
        record(c,run_id,'cleansing',[signal],dict(method=method,window=window,parameters=parameters))
        c.execute('COMMIT')
    except Exception:
        c.execute('ROLLBACK'); raise
    return run_id

def delete_study(c, study_id, confirmation):
    if confirmation!=study_id: raise ValueError('Confirmação inválida')
    c.execute('BEGIN')
    try:
        if not c.execute('SELECT 1 FROM study_definitions WHERE study_id=?',[study_id]).fetchone(): raise ValueError('Estudo inexistente')
        if c.execute('SELECT 1 FROM study_runs WHERE study_id=? LIMIT 1',[study_id]).fetchone(): raise ValueError('Exclua primeiro as execuções do estudo')
        c.execute('DELETE FROM study_definitions WHERE study_id=?',[study_id]); c.execute('COMMIT')
    except Exception:
        c.execute('ROLLBACK'); raise
    return study_id

def delete_study_run(c, run_id, confirmation):
    if confirmation!=run_id: raise ValueError('Confirmação inválida')
    c.execute('BEGIN')
    try:
        if not c.execute('SELECT 1 FROM study_runs WHERE run_id=?',[run_id]).fetchone(): raise ValueError('Execução inexistente')
        ids={r[0] for r in c.execute('SELECT capsule_id FROM capsules WHERE run_id=?',[run_id]).fetchall()}
        if exists(c,'ui_reference_profiles'):
            for pid,raw in c.execute('SELECT profile_id,source_capsule_ids FROM ui_reference_profiles').fetchall():
                if ids.intersection(json.loads(raw or '[]')): raise ValueError('Perfil de referência dependente: '+pid)
        for table in ('indicator_values','condition_intervals','study_results','capsules','study_runs'):
            c.execute(f'DELETE FROM {table} WHERE run_id=?',[run_id])
        c.execute('COMMIT')
    except Exception:
        c.execute('ROLLBACK'); raise
    return run_id
