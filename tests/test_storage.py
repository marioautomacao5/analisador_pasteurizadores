import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import duckdb
from storage import engine
class StorageTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d, duckdb.connect() as c:
            p=Path(d)/'sample.parquet'; c.execute("CREATE TABLE sample AS SELECT 'a' AS event_key, 42 AS value")
            c.execute('COPY sample TO '+engine.lit(p)+' (FORMAT PARQUET, COMPRESSION ZSTD)')
            self.assertEqual(engine.verify(c,p,'sample'),1)
            c.execute('UPDATE sample SET value=43')
            with self.assertRaises(RuntimeError): engine.verify(c,p,'sample')
    def test_purge_disabled(self):
        with duckdb.connect() as c, patch.object(engine,'guard'),patch.object(engine,'PURGE',False):
            with self.assertRaises(RuntimeError): engine.purge(c,'unknown')
    def test_pending_protected(self):
        with duckdb.connect() as c:
            c.execute('CREATE TABLE cdc_events(event_key VARCHAR,source_id VARCHAR,capture_instance VARCHAR,start_lsn BLOB,received_at TIMESTAMP,operation INTEGER)')
            c.execute('CREATE TABLE acquisition_checkpoint(source_id VARCHAR,capture_instance VARCHAR,last_lsn BLOB)')
            c.execute('CREATE TABLE analytics_processed(event_key VARCHAR)')
            c.execute("INSERT INTO acquisition_checkpoint VALUES ('PET','v1','z'::BLOB)")
            c.execute("INSERT INTO cdc_events VALUES ('pending','PET','v1','a'::BLOB,'2020-01-01',2),('done','PET','v1','b'::BLOB,'2020-01-01',2)")
            c.execute("INSERT INTO analytics_processed VALUES ('done')")
            self.assertEqual(c.execute('SELECT event_key FROM ('+engine.eligible()+')',['PET',engine.cutoff('raw')]).fetchall(),[('done',)])

