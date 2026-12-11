"""Cliente de operações analíticas; nunca abre DuckDB nem envia SQL."""
import os
from contextlib import contextmanager
from contextvars import ContextVar
import requests
from services.wire import encode,decode
SOURCE=ContextVar('equipment',default='PET')
URL=os.getenv('ANALYTICS_API_URL','http://127.0.0.1:8765').rstrip('/')

def sources():
    r=requests.get(URL+'/api/v1/sources',timeout=10); r.raise_for_status(); return sorted(r.json(),key=lambda x: x["source_id"].casefold())

@contextmanager
def database(read_only=False):
    yield SOURCE.get()

def invoke(source,api_operation,*args,**kwargs):
    r=requests.post(f'{URL}/api/v3/{source}/{api_operation}',json={'args':encode(args),'kwargs':encode(kwargs)},timeout=600)
    if not r.ok: raise RuntimeError(r.json().get('detail',r.text))
    return decode(r.json())

def _operation(name):
    def call(source,*args,**kwargs): return invoke(source,name,*args,**kwargs)
    return call

for _name in 'catalog values period definitions put_condition put_formula put_indicator put_study eval_condition eval_formula run calculate_from_database persist_calculus_run list_calculus_runs capsules build list_profiles load compare save_cleansing_recipe list_cleansing_recipes persist_cleansed_series list_cleansed_runs value_search list_runs intervals_for_run capsules_for_run aligned_capsule_curves materialize_formula list_derived_runs count_capsules derived_values raw_values update_metadata'.split():
    globals()[_name]=_operation(_name)

deletion_status = _operation("deletion_status")
delete_derived = _operation("delete_derived")

trend_values = _operation("trend_values")
