# SPDX-License-Identifier: GPL-3.0-or-later
import importlib.machinery
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_omen_hardware():
    path = str(ROOT / 'src/omen-hardware')
    loader = importlib.machinery.SourceFileLoader('omen_hardware_mod', path)
    spec = importlib.util.spec_from_loader('omen_hardware_mod', loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


HW = load_omen_hardware()


class ConfigAndCurveTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads((ROOT / 'config/omen-hardware.json').read_text())
        self.cfg = HW.validate_cfg(self.raw)

    def test_default_config_validates_cleanly(self):
        self.assertGreaterEqual(self.cfg['fan']['min_pwm'], 95)
        self.assertEqual(self.cfg['fan']['cpu_hysteresis_c'], 3.0)
        self.assertEqual(self.cfg['fan']['gpu_hysteresis_c'], 3.0)
        self.assertEqual(self.cfg['gpu_ctgp']['hold_above_c'], 88)
        self.assertEqual(self.cfg['gpu_ctgp']['resume_below_c'], 78)
        self.assertEqual(self.cfg['cpu_power']['pl1_w'], 75)
        self.assertEqual(self.cfg['cpu_power']['pl2_w'], 115)

    def test_min_pwm_rejects_zero_fan2_stall_trap(self):
        bad = json.loads(json.dumps(self.raw))
        bad['fan']['min_pwm'] = 0
        with self.assertRaises(ValueError):
            HW.validate_cfg(bad)

    def test_piecewise_linear_interpolation(self):
        curve = self.cfg['fan']['gpu_curve']
        self.assertEqual(HW.interpolate_curve(40.0, curve), 100.0)
        self.assertEqual(HW.interpolate_curve(52.0, curve), 100.0)
        self.assertAlmostEqual(HW.interpolate_curve(57.0, curve), 112.5)
        self.assertEqual(HW.interpolate_curve(70.0, curve), 165.0)
        self.assertEqual(HW.interpolate_curve(83.0, curve), 255.0)
        self.assertEqual(HW.interpolate_curve(95.0, curve), 255.0)

    def test_pwm_rpm_bucket_matches_omen_47_steps(self):
        self.assertEqual(HW.pwm_rpm_bucket(100), 18)
        self.assertEqual(HW.pwm_rpm_bucket(255), 47)


class FilterAndHysteresisTests(unittest.TestCase):
    def test_asymmetric_ema_damps_short_cpu_spike_and_bypasses_emergency(self):
        ema = HW.update_asymmetric_ema(55.0, 85.0, 0.35, 0.12, 95.0)
        self.assertAlmostEqual(ema, 65.5)
        # Cooling decays slowly
        ema2 = HW.update_asymmetric_ema(ema, 55.0, 0.35, 0.12, 95.0)
        self.assertAlmostEqual(ema2, 65.5 + 0.12 * (55.0 - 65.5))
        # Emergency temperature bypasses slow EMA immediately
        ema_em = HW.update_asymmetric_ema(65.0, 96.0, 0.35, 0.12, 95.0)
        self.assertEqual(ema_em, 96.0)

    def test_directional_hysteresis_holds_small_dips_and_releases_at_bottom(self):
        # Heat-up tracks immediately
        eff = HW.update_hysteresis_temp(65.0, 72.0, 72.0, 3.0, 52.0, 85.0)
        self.assertEqual(eff, 72.0)
        # Small 2.5C dip stays locked at anchor (anti-hunting)
        eff = HW.update_hysteresis_temp(72.0, 69.5, 68.0, 3.0, 52.0, 85.0)
        self.assertEqual(eff, 72.0)
        # Drop > 3C shifts anchor smoothly downward
        eff = HW.update_hysteresis_temp(72.0, 67.0, 66.0, 3.0, 52.0, 85.0)
        self.assertEqual(eff, 70.0)
        # Reaching curve minimum snaps to idle without hanging +3C above floor
        eff = HW.update_hysteresis_temp(56.0, 51.0, 51.0, 3.0, 52.0, 85.0)
        self.assertEqual(eff, 51.0)
        # Emergency bypasses hysteresis immediately
        eff = HW.update_hysteresis_temp(70.0, 80.0, 86.0, 3.0, 52.0, 85.0)
        self.assertEqual(eff, 86.0)


class CpuBudgetTests(unittest.TestCase):
    def test_controller_upper_bound_retains_downward_throttling(self):
        calls = []
        mgr = HW.CpuPowerManager({'pl1_w': 75, 'pl2_w': 115, 'epp': 'balance_performance', 'sync_interval_s': 6, 'thermald_audit_s': 60})
        mgr._dbus = lambda *a: calls.append(a)
        mgr._configure_thermald({
            'rapl_controller': {'min': 45000000, 'max': 27499998},
            'intel_pstate': {'min': 2, 'max': 10},
        })
        self.assertEqual(calls[0], ('UpdateCoolingDevice', 'ssiii', 'rapl_controller', '', 75000000, 27499998, -3750000))
        self.assertEqual(calls[1], ('UpdateCoolingDevice', 'ssiii', 'intel_pstate', '', 0, 10, 1))

    def test_already_correct_bounds_are_not_rewritten(self):
        calls = []
        mgr = HW.CpuPowerManager({'pl1_w': 75, 'pl2_w': 115, 'epp': 'balance_performance', 'sync_interval_s': 6, 'thermald_audit_s': 60})
        mgr._dbus = lambda *a: calls.append(a)
        mgr._configure_thermald({
            'rapl_controller': {'min': 75000000, 'max': 20000000},
            'intel_pstate': {'min': 0, 'max': 10},
        })
        self.assertEqual(calls, [])


if __name__ == '__main__':
    unittest.main()
