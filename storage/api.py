from fastapi import APIRouter,Request,HTTPException
from storage import engine
router=APIRouter(prefix='/api/storage')
def call(r,f):
    try: return r.app.state.manager.call(f)
    except Exception as e: raise HTTPException(400,str(e)) from e
@router.get('/status')
def status(request:Request): return call(request,engine.status)
@router.get('/diagnostics')
def diagnostics(request:Request):
    return call(request,lambda c:dict(raw=c.execute('PRAGMA database_size').fetchdf().astype(str).to_dict('records'),events=c.execute('SELECT source_id,capture_instance,operation,count(*) AS events FROM cdc_events GROUP BY ALL').fetchdf().to_dict('records')))
@router.post('/archive/{kind}/{source}')
def archive(kind:str,source:str,request:Request,benchmark:bool=False): 
    try: return engine.archive(request.app.state.manager,kind,source,benchmark)
    except Exception as e: raise HTTPException(400,str(e)) from e
@router.post('/purge/{key}')
def purge(key:str,request:Request): return call(request,lambda c:engine.purge(c,key))
@router.post('/restore/{key}')
def restore(key:str,request:Request): return call(request,lambda c:engine.restore_raw(c,key))