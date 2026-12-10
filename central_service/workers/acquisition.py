import threading,logging
from central_service import config
from central_service.sources.sqlserver_reader import acquire
class Workers:
    def __init__(self,manager):
        self.manager=manager
        self.stop=threading.Event()
        self.threads=[]
        self.locks={s["source_id"]:threading.Lock() for s in config.SOURCES}
    def run(self,source):
        while not self.stop.is_set():
            try:
                with self.locks[source["source_id"]]: acquire(self.manager,source,config.BATCH,self.stop)
            except Exception: logging.exception("CDC %s",source["source_id"])
            self.stop.wait(config.POLL)
    def start(self):
        for s in config.SOURCES:
            if s.get("enabled"):
                t=threading.Thread(target=self.run,args=(s,),daemon=True)
                t.start()
                self.threads.append(t)
    def close(self):
        self.stop.set()
        for t in self.threads: t.join()
