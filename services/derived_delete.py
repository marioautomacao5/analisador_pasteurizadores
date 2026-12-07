"""Conservative deletion of materialized runs; never deletes raw signals."""
from services.derived_catalog import inventory, SPECS
from services.db import exists

# Only metadata tables, never sample/value tables.
CHECKS = {
 'condition_definitions': ('condition_id','expression'),
 'formula_definitions': ('formula_id','expression'),
 'study_definitions': ('study_id','config'),
 'ui_cleansing_recipes': ('recipe_id','signal_name'),
 'ui_reference_profiles': ('profile_id','signal_name'),
}

def deletion_status(c, kind, run_id):
    rows=inventory(c)
    target=next((r for r in rows if r['source']==kind and r['run_id']==run_id),None)
    if target is None: raise ValueError('Execução derivada inexistente ou inválida')
    tag=target['tag_name']; blockers=[]
    for r in rows:
        if r['run_id']==run_id: continue
        if tag in r.get('parent_signals',[]) or tag in r.get('root_signals',[]):
            blockers.append('Série: '+r['tag_name'])
        elif r.get('lineage_status') not in ('RECORDED','LEGACY_RECONSTRUCTED'):
            blockers.append('Origem incompleta (não é possível excluir com segurança): '+r['tag_name'])
        elif r['source']=='calculus' and r.get('lineage_status')=='LEGACY_RECONSTRUCTED':
            if c.execute('SELECT condition_id FROM ui_calculus_runs WHERE run_id=?',[r['run_id']]).fetchone()[0]:
                blockers.append('Máscara histórica não verificável: '+r['tag_name'])
    for table,(ident,col) in CHECKS.items():
        if exists(c,table):
            for (key,) in c.execute(f'SELECT {ident} FROM {table} WHERE contains(CAST({col} AS VARCHAR), ?)',[tag]).fetchall():
                blockers.append(f'{table}: {key}')
    return dict(tag_name=tag, blockers=blockers, allowed=not blockers)

def delete_derived(c,kind,run_id,confirmation):
    c.execute('BEGIN')
    try:
        status=deletion_status(c,kind,run_id)
        if confirmation!=status['tag_name']: raise ValueError('Confirmação inválida')
        if not status['allowed']: raise ValueError('Exclusão bloqueada: '+'; '.join(status['blockers']))
        _,runs,vals,*_=next(s for s in SPECS if s[0]==kind)
        c.execute(f'DELETE FROM {vals} WHERE run_id=?',[run_id])
        if exists(c,'ui_signal_lineage'): c.execute('DELETE FROM ui_signal_lineage WHERE run_id=?',[run_id])
        c.execute(f'DELETE FROM {runs} WHERE run_id=?',[run_id])
        c.execute('COMMIT')
    except Exception:
        c.execute('ROLLBACK'); raise
    return status['tag_name']
