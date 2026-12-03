import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from central_service.database.manager import Manager
from central_service import analytics_store as store
from services import catalog,analytics_service,calculus
from services.wire import encode,decode
import duckdb

class Final(unittest.TestCase):
    def test_sources_and_replay(self):
        with tempfile.TemporaryDirectory() as d, patch.object(store,'ROOT',Path(d)/'analytics'):
            m=Manager(Path(d)/'raw.duckdb')
            try:
                for sid,v in [('PET',90),('SIG01',91),('SIG02',92),('SIG03',93)]:
                    rows=[{'__$start_lsn':i.to_bytes(10,'big'),'__$seqval':b'1234567890','__$operation':2,'E3TimeStamp':f'2026-12-03 10:00:0{i}','TT07':v+i,'State':1,'TT07_Quality':192} for i in range(1,5)]
                    m.ingest(sid,'capture',rows); m.ingest(sid,'capture',rows)
                    self.assertEqual(m.call(lambda c:store.sync_batch(c,sid)),4)
                    self.assertEqual(m.call(lambda c:store.sync_batch(c,sid)),0)
                    with duckdb.connect(str(store.source_path(sid))) as c:
                        self.assertEqual(catalog.period(c)[2],4)
                        self.assertEqual(catalog.values(c,'TT07').value.iloc[0],v+1)
                        analytics_service.put_condition(c,'C','Condition',{'operator':'greater_than','signal':'TT07','value':v})
                        self.assertEqual(analytics_service.eval_condition(c,'C')['matching_samples'],4)
                        analytics_service.put_formula(c,'F','Formula',{'operator':'add','left':{'signal':'TT07'},'right':{'value':1}})
                        self.assertEqual(analytics_service.eval_formula(c,'F')['calculated_samples'],4)
                        self.assertEqual(len(calculus.calculate_from_database(c,'TT07','integral',order=2)),4)
            finally: m.close()
    def test_wire(self):
        df=pd.DataFrame({'sample_timestamp':pd.date_range('2026-01-01',periods=3),'value':[1.,float('nan'),3.]})
        pd.testing.assert_frame_equal(df,decode(encode(df)))
if __name__=='__main__': unittest.main()
