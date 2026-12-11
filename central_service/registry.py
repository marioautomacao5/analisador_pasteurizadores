import json, re, os, threading
from pathlib import Path
LOCK=threading.RLock()
LEGACY={'PET':'PZ_PET','SIG01':'PZ_SIG_01','SIG02':'PZ_SIG_02','SIG03':'PZ_SIG_03'}
def normalize(s):
    s=dict(s)
    sid=s['source_id']
    if not re.fullmatch(r'[A-Za-z0-9_]{1,40}',sid) or sid.upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}: raise ValueError('ID inválido')
    s.setdefault('table',LEGACY.get(sid,'')); s.setdefault('schema','dbo'); s.setdefault('timestamp_column','E3TimeStamp'); s.setdefault('server_env','SQL_SERVER'); s.setdefault('historical_enabled',True); s.setdefault('display_name',sid); s.setdefault('area',''); s.setdefault('equipment_type','')
    for k in ('table','schema','timestamp_column','capture_instance','server_env'):
        if not re.fullmatch(r'[A-Za-z0-9_]{1,128}',s[k]): raise ValueError('Identificador inválido: '+k)
    if not re.fullmatch(r'SQL_SERVER(?:_[A-Za-z0-9_]+)?',s['server_env']): raise ValueError('Referência de servidor inválida')
    if not s.get('database') or not isinstance(s.get('enabled'),bool): raise ValueError('Configuração incompleta')
    return s
def load(path):
    rows=[normalize(s) for s in json.loads(path.read_text(encoding='utf-8-sig'))]
    if len({s['source_id'].lower() for s in rows})!=len(rows): raise ValueError('ID duplicado')
    return rows
def write(path,rows):
    tmp=path.with_suffix('.registry.tmp'); tmp.write_text(json.dumps(rows,indent=2,ensure_ascii=False),encoding='utf-8'); os.replace(tmp,path)
def update_capture(path,sid,new):
    with LOCK:
        rows=load(path)
        for s in rows:
            if s['source_id']==sid: s['capture_instance']=new
        write(path,rows)
