# SPDX-License-Identifier: GPL-3.0-or-later
import ast
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def isolated_function(filename, name, extra):
    tree = ast.parse((ROOT / filename).read_text())
    selected = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    namespace = dict(extra)
    exec(compile(ast.Module(body=[selected], type_ignores=[]), filename, 'exec'), namespace)
    return namespace[name]


class FanPolicyTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT / 'config/omen-dual-fan.json').read_text())
        self.mode = isolated_function('src/omen-dual-fan', 'control_mode', {'cfg': self.config})

    def test_cpu_and_gpu_independently_force_maximum(self):
        self.assertEqual(self.mode(78, 50, 2, None, 0), (0, None))
        self.assertEqual(self.mode(50, 72, 2, None, 0), (0, None))
        self.assertEqual(self.mode(50, 78, 2, None, 0), (0, None))

    def test_hysteresis_and_both_sensors(self):
        self.assertEqual(self.mode(64, 64, 0, None, 5), (0, 5))
        self.assertEqual(self.mode(64, 64, 0, 5, 24), (0, 5))
        self.assertEqual(self.mode(64, 64, 0, 5, 25), (2, None))
        self.assertEqual(self.mode(66, 64, 0, 5, 25), (0, None))
        self.assertEqual(self.mode(64, 66, 0, 5, 25), (0, None))

    def test_sensor_failure_is_maximum(self):
        self.assertEqual(self.mode(None, None, 2, None, 5, False), (0, None))

    def test_thermal_hold_expression_actual_source(self):
        tree = ast.parse((ROOT / 'src/omen-dual-fan').read_text())
        expr = next(node.value for node in ast.walk(tree)
                    if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'target_hold' for t in node.targets))
        code = compile(ast.Expression(expr), '<actual-thermal-hold>', 'eval')
        for gpu, held, expected in [(89, False, True), (88, False, False),
                                    (85, True, True), (78, True, True), (77, True, False)]:
            self.assertEqual(eval(code, {'cfg': self.config, 'valid': True, 'gpu': gpu, 'hold_state': held}), expected)
        self.assertTrue(eval(code, {'cfg': self.config, 'valid': False, 'gpu': None, 'hold_state': False}))


class CpuBudgetTests(unittest.TestCase):
    def test_controller_upper_bound_retains_downward_throttling(self):
        calls = []
        configure = isolated_function('src/omen-power-policy', 'configure_thermald',
                                      {'cfg': {'pl1_w': 75}, 'dbus': lambda *a: calls.append(a)})
        configure({'rapl_controller': {'min': 45000000, 'max': 27499998},
                   'intel_pstate': {'min': 2, 'max': 10}})
        self.assertEqual(calls[0], ('UpdateCoolingDevice', 'ssiii', 'rapl_controller', '',
                                   75000000, 27499998, -3750000))
        self.assertEqual(calls[1], ('UpdateCoolingDevice', 'ssiii', 'intel_pstate', '', 0, 10, 1))

    def test_already_correct_bounds_are_not_rewritten(self):
        calls = []
        configure = isolated_function('src/omen-power-policy', 'configure_thermald',
                                      {'cfg': {'pl1_w': 75}, 'dbus': lambda *a: calls.append(a)})
        configure({'rapl_controller': {'min': 75000000, 'max': 20000000},
                   'intel_pstate': {'min': 0, 'max': 10}})
        self.assertEqual(calls, [])


if __name__ == '__main__':
    unittest.main()
