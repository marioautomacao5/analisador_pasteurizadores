import uvicorn
from central_service import config
if __name__=="__main__":
    uvicorn.run("central_service.main:app",host="127.0.0.1",port=config.PORT,workers=1)
