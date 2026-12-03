import requests
from services import remote as r

def main():
    response=requests.get(r.URL+'/api/v3/status',timeout=120); response.raise_for_status()
    for item in response.json():
        sid=item['source_id']; print(item)
        tags=r.catalog(sid); print('Catálogo:',len(tags),'Definições:',{k:len(v) for k,v in r.definitions(sid).items()})
        if item['valid'] and tags:
            df=r.raw_values(sid,tags[0]['tag_name'],limit=10); print(df.head(2))
        if not item['valid']: print('ATENÇÃO: sem amostras válidas')
        if item['pending']: print('ATENÇÃO: processamento pendente')
if __name__=='__main__': main()
