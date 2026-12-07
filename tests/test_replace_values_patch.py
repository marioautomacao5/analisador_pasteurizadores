import unittest
import pandas as pd
from ui.replace_values import replace_values
class ReplaceTest(unittest.TestCase):
    def test_flow(self):
        df=pd.DataFrame({'value':[-382,0,12493,30000,65529,65535,None]})
        out=replace_values(df,[dict(operator='lt',threshold=0,replacement=0),dict(operator='gt',threshold=30000,replacement=0)])
        self.assertEqual(out.processed.iloc[:6].tolist(),[0,0,12493,30000,0,0])
        self.assertTrue(pd.isna(out.processed.iloc[6]))
        self.assertEqual(df.value.iloc[0],-382)
    def test_priority(self):
        out=replace_values(pd.DataFrame({'value':[10]}),[dict(operator='gt',threshold=0,replacement=0),dict(operator='eq',threshold=10,replacement=2)])
        self.assertEqual(out.processed.iloc[0],2)
    def test_empty(self):
        with self.assertRaises(ValueError): replace_values(pd.DataFrame({'value':[1]}),[])
if __name__=='__main__': unittest.main()
