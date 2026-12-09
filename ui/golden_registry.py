import json, os, uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'data'/'golden_models'
def save(model):
    if not model.get('profiles'): raise ValueError('Modelo sem perfis')
    ROOT.mkdir(parents=True,exist_ok=True); path=ROOT/(uuid.uuid4().hex+'.json'); tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(model,ensure_ascii=False,allow_nan=False),encoding='utf-8'); os.replace(tmp,path); return path.name

def models(source):
    result={}
    for p in sorted(ROOT.glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True):
        try:
            m=json.loads(p.read_text(encoding='utf-8'))
            if m['config']['source']==source and m['profiles']: result[p.name]=m
        except (ValueError,KeyError,OSError,TypeError): continue
    return result
