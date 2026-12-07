"""Non-destructive, identity-bound backup of immutable archives."""
import os, json, shutil, stat, uuid
from pathlib import Path

GIB=1024**3

def safe(root, relative):
    root=Path(root).absolute(); rel=Path(relative)
    if rel.is_absolute() or rel.drive or '..' in rel.parts: raise RuntimeError('Caminho invalido')
    p=root/rel
    for x in [root,*[root.joinpath(*rel.parts[:i]) for i in range(1,len(rel.parts)+1)]]:
        if x.is_symlink() or (x.exists() and getattr(x.stat(follow_symlinks=False),'st_file_attributes',0)&1024):
            raise RuntimeError('Link/junction bloqueado')
    if not p.resolve().is_relative_to(root.resolve()): raise RuntimeError('Caminho fora do destino')
    return p

def destination():
    expected=os.getenv('CENTRAL_BACKUP_ID',''); configured=os.getenv('CENTRAL_BACKUP_PATH','')
    if not expected or not configured: return None
    p=Path(configured); candidates=[p]
    if os.name=='nt' and os.getenv('CENTRAL_BACKUP_MODE','removable')=='removable':
        candidates += [Path(f'{letter}:\\')/p.name for letter in 'DEFGHIJKLMNOPQRSTUVWXYZ']
    matches=set()
    for root in candidates:
        try:
            marker=safe(root,'backup_identity.json')
            d=json.loads(marker.read_text(encoding='utf-8-sig'))
            if d.get('application')=='Industrial_Analytics' and d.get('backup_id')==expected: matches.add(root.resolve())
        except (OSError,ValueError,RuntimeError): continue
    if len(matches)>1: raise RuntimeError('Identidade duplicada')
    return next(iter(matches),None)

def copy_verified(root, relative, source, digest, sha):
    if destination()!=root: raise RuntimeError('Destino desconectado ou alterado')
    target=safe(root,relative)
    if sha(source)!=digest: raise RuntimeError('Origem divergente')
    if target.exists():
        if sha(target)!=digest: raise RuntimeError('Destino divergente; sobrescrita bloqueada')
        return
    size=source.stat().st_size
    used=0
    for folder,dirs,files in os.walk(root,followlinks=False):
        for name in dirs+files:
            p=safe(root,Path(folder).relative_to(root)/name)
            if p.is_file(): used+=p.stat().st_size
    if used+size>float(os.getenv('CENTRAL_BACKUP_MAX_SIZE_GB','150'))*GIB or shutil.disk_usage(root).free-size<float(os.getenv('CENTRAL_BACKUP_MIN_FREE_GB','50'))*GIB:
        raise RuntimeError('Limite de backup atingido')
    target.parent.mkdir(parents=True,exist_ok=True)
    tmp=safe(root,target.relative_to(root).with_name(target.name+'.'+uuid.uuid4().hex+'.partial'))
    with source.open('rb') as a,tmp.open('xb') as b:
        shutil.copyfileobj(a,b,1024*1024); b.flush(); os.fsync(b.fileno())
    if sha(tmp)!=digest or destination()!=root: raise RuntimeError('Copia nao validada')
    # hard link publishes without replacing an existing file (NTFS supported).
    os.link(tmp,target)
    tmp.unlink()
