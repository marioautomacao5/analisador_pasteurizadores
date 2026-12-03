"""Smoke test somente leitura para a implantação do dashboard."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))


def main():
    import duckdb, pandas, numpy, plotly, streamlit
    from services.db import database, exists
    from services.catalog import catalog, period, values
    from services.analytics_service import definitions
    from services.workbench import cleanse
    import pandas as pd

    print("Dependências:", {"duckdb":duckdb.__version__,"pandas":pandas.__version__,"numpy":numpy.__version__,"plotly":plotly.__version__,"streamlit":streamlit.__version__})
    with database(True) as conn:
        for table in ("cdc_events","process_samples","signal_mapping"):
            assert exists(conn,table), f"Tabela ausente: {table}"
        p=period(conn)
        tags=catalog(conn,True)
        assert tags, "Nenhum sinal analítico disponível"
        signal=tags[0]["tag_name"]
        sample=values(conn,signal,limit=10)
        assert not sample.empty, f"Sem amostras para o sinal {signal}"
        d=definitions(conn)
        print("Período:",p)
        print("Sinais analíticos:",len(tags),"| sinal amostrado:",signal,"| linhas:",len(sample))
        print("Definições:",{k:len(v) for k,v in d.items()})
    preview=cleanse(pd.DataFrame({"sample_timestamp":pd.date_range("2026-01-01",periods=5,freq="min"),"value":[1.0,2.0,None,4.0,100.0]}),"Mediana móvel",3)
    assert "processed" in preview and len(preview)==5
    print("Smoke test concluído sem escrita no DuckDB.")

if __name__=="__main__": main()
