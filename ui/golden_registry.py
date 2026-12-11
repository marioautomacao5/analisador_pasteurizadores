import json, os, uuid
from datetime import datetime, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'data'/'golden_models'
def save(model):
    if not model.get('profiles'): raise ValueError('Modelo sem perfis')
    ROOT.mkdir(parents=True,exist_ok=True); path=ROOT/(uuid.uuid4().hex+'.json'); tmp=path.with_suffix('.tmp')
    model=dict(model,created_at=datetime.now(timezone.utc).isoformat())
    tmp.write_text(json.dumps(model,ensure_ascii=False,allow_nan=False),encoding='utf-8'); os.replace(tmp,path); return path.name

def models(source):
    result={}
    for p in sorted(ROOT.glob('*.json')):
        try:
            m=json.loads(p.read_text(encoding='utf-8'))
            if m['config']['source']==source and m['profiles']: result[p.name]=m
        except (ValueError,KeyError,OSError,TypeError): continue
    def stamp(item):
        try: return datetime.fromisoformat(item[1]["created_at"]).timestamp()
        except (KeyError,ValueError,TypeError,OverflowError): return float("-inf")
    return dict(sorted(result.items(),key=stamp,reverse=True))
