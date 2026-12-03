"""Testes sintéticos do cálculo discreto; não acessam nem gravam no DuckDB."""
import unittest
import numpy as np
import pandas as pd
from services.calculus import calculate_discrete


def frame(seconds, values):
    return pd.DataFrame({"sample_timestamp": pd.Timestamp("2026-01-01") + pd.to_timedelta(seconds, unit="s"), "value": values})


class DiscreteCalculusTests(unittest.TestCase):
    def test_integral_constant_flow(self):
        # 2 m³/h durante 2 horas -> 4 m³
        df=frame([0,3600,7200],[2,2,2])
        out=calculate_discrete(df,"integral",time_unit="hours",max_gap_seconds=3601)
        self.assertAlmostEqual(out.value.iloc[-1],4.0)

    def test_integral_trapezoid(self):
        # Rampa 0 -> 2 em 60 s; área = 1 unidade*minuto
        df=frame([0,60],[0,2])
        out=calculate_discrete(df,"integral",time_unit="minutes",max_gap_seconds=61)
        self.assertAlmostEqual(out.value.iloc[-1],1.0)

    def test_derivative_linear_irregular_sampling(self):
        # y=3*t(min)+7; derivada = 3 unidades/min
        seconds=[0,20,95,180,300]
        df=frame(seconds,[3*(s/60)+7 for s in seconds])
        out=calculate_discrete(df,"derivative",time_unit="minutes",max_gap_seconds=301)
        np.testing.assert_allclose(out.value.to_numpy(),3.0,rtol=1e-10,atol=1e-10)

    def test_second_derivative_quadratic(self):
        seconds=np.array([0,30,60,90,120],dtype=float)
        t=seconds/60
        df=frame(seconds,2*t*t+4*t+1)
        out=calculate_discrete(df,"derivative",order=2,time_unit="minutes",max_gap_seconds=31)
        np.testing.assert_allclose(out.value.to_numpy(),4.0,rtol=1e-10,atol=1e-10)

    def test_gap_resets_integral(self):
        df=frame([0,60,3600,3660],[1,1,1,1])
        out=calculate_discrete(df,"integral",time_unit="minutes",max_gap_seconds=120,initial_value=5)
        self.assertEqual(out.value.iloc[0],5)
        self.assertEqual(out.value.iloc[1],6)
        self.assertEqual(out.value.iloc[2],5)
        self.assertEqual(out.value.iloc[3],6)

    def test_condition_mask_resets_integral(self):
        df=frame([0,60,120,180,240],[1,1,1,1,1])
        out=calculate_discrete(df,"integral",time_unit="minutes",max_gap_seconds=300,initial_value=2,active_mask=[False,True,True,False,True])
        self.assertTrue(np.isnan(out.value.iloc[0]))
        self.assertEqual(out.value.iloc[1],2)
        self.assertEqual(out.value.iloc[2],3)
        self.assertTrue(np.isnan(out.value.iloc[3]))
        self.assertEqual(out.value.iloc[4],2)

    def test_nan_breaks_segment(self):
        df=frame([0,60,120,180],[1,np.nan,1,1])
        out=calculate_discrete(df,"integral",time_unit="minutes",max_gap_seconds=300)
        self.assertTrue(np.isnan(out.value.iloc[1]))
        self.assertEqual(out.value.iloc[2],0)
        self.assertEqual(out.value.iloc[3],1)

    def test_duplicate_timestamp_does_not_divide_by_zero(self):
        df=frame([0,60,60,120],[0,1,2,3])
        out=calculate_discrete(df,"derivative",time_unit="minutes",max_gap_seconds=300)
        self.assertTrue(np.isfinite(out.value.iloc[0]))
        self.assertTrue(np.isfinite(out.value.iloc[1]))
        self.assertTrue(np.isfinite(out.value.iloc[2]))
        self.assertTrue(np.isfinite(out.value.iloc[3]))


if __name__=="__main__": unittest.main(verbosity=2)
