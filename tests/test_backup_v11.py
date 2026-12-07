import hashlib,json,tempfile,unittest,os
from pathlib import Path
from unittest.mock import patch
from storage import backup

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
class BackupTests(unittest.TestCase):
    def test_identity_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'backup'; root.mkdir(); src=Path(d)/'source'; src.write_bytes(b'abc')
            (root/'backup_identity.json').write_text(json.dumps(dict(application='Industrial_Analytics',backup_id='test')))
            with patch.dict(os.environ,dict(CENTRAL_BACKUP_PATH=str(root),CENTRAL_BACKUP_ID='test',CENTRAL_BACKUP_MODE='fixed',CENTRAL_BACKUP_MIN_FREE_GB='0')):
                self.assertEqual(backup.destination(),root.resolve())
                backup.copy_verified(root.resolve(),'raw/a.parquet',src,sha(src),sha)
                backup.copy_verified(root.resolve(),'raw/a.parquet',src,sha(src),sha)
                src.write_bytes(b'different')
                with self.assertRaises(RuntimeError): backup.copy_verified(root.resolve(),'raw/a.parquet',src,sha(src),sha)
                self.assertEqual((root/'raw/a.parquet').read_bytes(),b'abc')
                with self.assertRaises(RuntimeError): backup.safe(root,'../outside')
                with patch.dict(os.environ,{'CENTRAL_BACKUP_ID':'wrong'}): self.assertIsNone(backup.destination())
