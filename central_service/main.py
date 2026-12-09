from contextlib import asynccontextmanager
import asyncio
import threading
import logging
from fastapi import FastAPI,HTTPException,Request
from fastapi.responses import JSONResponse
from central_service import config
from central_service.database.manager import Manager
from central_service.workers.acquisition import Workers
from central_service.analytics_store import Processor
from central_service.analysis_api import router
from storage.api import router as storage_router
from storage.engine import Scheduler

@asynccontextmanager
async def lifespan(app):
    stop=threading.Event()
    lock=threading.Lock()
    state={'status':'maintenance','phase':'opening','percent':None,'eta_seconds':None}
    app.state.startup_state=state
    app.state.startup_lock=lock
    def progress(**kw):
        with lock: state.update(kw)
    def boot():
        m=None; started=[]
        try:
            m=Manager(config.PATH,progress,stop)
            if stop.is_set(): return
            app.state.manager=m
            for worker in [Processor(m),Scheduler(m)]+([Workers(m)] if config.ENABLED else []):
                worker.start(); started.append(worker)
            progress(status='ok',phase='ready',percent=100,eta_seconds=0)
            stop.wait()
        except Exception as exc:
            logging.exception('Inicialização RC2.1')
            progress(status='error',phase='failed',error=str(exc))
        finally:
            for worker in reversed(started):
                try: worker.close()
                except Exception: logging.exception('Encerramento worker')
            if m is not None: m.close()
    task=asyncio.create_task(asyncio.to_thread(boot))
    try: yield
    finally:
        progress(status='maintenance',phase='stopping')
        stop.set()
        await task

app=FastAPI(title='Pasteurização Central',lifespan=lifespan)
app.include_router(router)
app.include_router(storage_router)

def snapshot():
    with app.state.startup_lock: return dict(app.state.startup_state)

@app.middleware('http')
async def maintenance(request:Request,call_next):
    state=snapshot()
    if state['status']!='ok' and request.url.path not in ('/health','/api/v1/startup'):
        return JSONResponse(status_code=503,content={'detail':'Serviço em inicialização ou manutenção','startup':state},headers={'Retry-After':'10'})
    return await call_next(request)

@app.get('/health')
def health():
    state=snapshot()
    return dict(state,acquisition_enabled=config.ENABLED,acquisition_ready=config.ENABLED and state['status']=='ok')

@app.get('/api/v1/startup')
def startup(): return snapshot()

@app.get('/api/v1/status')
def status(): return app.state.manager.status()

@app.get('/api/v1/sources')
def sources(): return config.SOURCES

@app.get('/api/v1/sources/{source_id}/status')
def source_status(source_id:str):
    if source_id not in {s['source_id'] for s in config.SOURCES}: raise HTTPException(404)
    data=status()
    return {'source_id':source_id,'events':next((s['events'] for s in data['sources'] if s['source_id']==source_id),0),'checkpoints':[s for s in data['checkpoints'] if s['source_id']==source_id]}
