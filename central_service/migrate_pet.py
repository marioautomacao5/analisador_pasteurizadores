"""Execute offline, antes da primeira inicialização v3. Nunca altera a origem."""
import argparse
from pathlib import Path
import shutil
import duckdb
from central_service.analytics_store import source_path

def main():
    p=argparse.ArgumentParser(); p.add_argument('legacy',type=Path); args=p.parse_args()
    src=args.legacy.resolve(); dst=source_path('PET')
    if not src.is_file(): raise SystemExit('Banco legado não encontrado')
    if dst.exists(): raise SystemExit('PET já existe no destino. Não sobrescrito.')
    if Path(str(src)+'.wal').exists(): raise SystemExit('WAL presente: encerre o coletor legado e faça checkpoint antes de copiar.')
    with duckdb.connect(str(src),read_only=True) as c:
        names={r[0] for r in c.execute('SHOW TABLES').fetchall()}
        if not {'process_samples','signal_mapping'}<=names: raise SystemExit('Banco legado incompatível')
    tmp=dst.with_suffix('.tmp'); shutil.copy2(src,tmp); tmp.replace(dst)
    print('PET copiado para',dst)
if __name__=='__main__': main()
