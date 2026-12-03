import tempfile,unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from central_service.database.manager import Manager
class TestCentral(unittest.TestCase):
    def test_concurrent_replay(self):
        with tempfile.TemporaryDirectory() as d:
            m=Manager(Path(d)/"test.duckdb")
            try:
                r={"__$start_lsn":b"1234567890","__$seqval":b"1234567890","__$operation":2,"TT07":92}
                with ThreadPoolExecutor(4) as pool:
                    list(pool.map(lambda s:m.ingest(s,"capture",[r]),["PET","SIG01","PET","SIG01"]))
                self.assertEqual(m.status()["events"],2)
                m.save("PET","capture",b"1234567890")
                self.assertEqual(m.checkpoint("PET","capture"),b"1234567890")
                self.assertIsNone(m.checkpoint("SIG01","capture"))
            finally: m.close()
if __name__=="__main__": unittest.main()
