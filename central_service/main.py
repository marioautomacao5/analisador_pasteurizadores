from contextlib import asynccontextmanager
from fastapi import FastAPI,HTTPException
from central_service import config
from central_service.database.manager import Manager
from central_service.workers.acquisition import Workers
from central_service.analytics_store import Processor
from central_service.analysis_api import router
from storage.api import router as storage_router
from storage.engine import Scheduler
from central_service.schema_admin import router as schema_router
from central_service import historical
from central_service.registry_api import router as registry_router
@asynccontextmanager
async def lifespan(app):
    m=Manager(config.PATH)
    w=Workers(m)
    app.state.manager=m
    app.state.workers=w
    processor=Processor(m)
    storage=Scheduler(m)
    try:
        processor.start()
        storage.start()
        historical.open_queue(m)
        if config.ENABLED: w.start()
        yield
    finally:
        historical.close()
        storage.close()
        w.close()
        processor.close()
        m.close()
app=FastAPI(title="Industrial Analytics Central",lifespan=lifespan)
app.include_router(router)
app.include_router(schema_router)
app.include_router(historical.router)
app.include_router(registry_router)
app.include_router(storage_router)
@app.get("/health")
def health():
    return {"status":"ok","acquisition_enabled":config.ENABLED}
@app.get("/api/v1/status")
def status():
    return app.state.manager.status()
@app.get("/api/v1/sources")
def sources():
    return config.SOURCES
@app.get("/api/v1/sources/{source_id}/status")
def source_status(source_id:str):
    if source_id not in {s["source_id"] for s in config.SOURCES}: raise HTTPException(404)
    data=status()
    return {"source_id":source_id,"events":next((s["events"] for s in data["sources"] if s["source_id"]==source_id),0),"checkpoints":[s for s in data["checkpoints"] if s["source_id"]==source_id]}
