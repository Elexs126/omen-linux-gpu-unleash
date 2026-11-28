# SPDX-License-Identifier: GPL-3.0-or-later
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('package_tool', ROOT / 'scripts/package.py')
pkg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pkg)


class PackagingTests(unittest.TestCase):
    def test_staging_never_invokes_system_commands(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / 'stage'
            with patch.object(pkg, 'run', side_effect=AssertionError('staging must not execute a command')):
                pkg.stage(dest)
            rows = json.loads((dest / 'payload-manifest.json').read_text())
            self.assertGreater(len(rows), 20)
            targets = {r['target'] for r in rows}
            self.assertIn('/usr/local/libexec/omen-hardware', targets)
            self.assertIn('/etc/omen-hardware.json', targets)
            self.assertIn('/etc/systemd/system/omen-hardware.service', targets)
            self.assertIn('/usr/local/lib/omen-fan-control/omen_gui.py', targets)
            self.assertIn('/usr/local/lib/omen-fan-control/fan_curve_widget.py', targets)
            self.assertIn('/usr/src/omen-ctgp-1.0/omen_ctgp.c', targets)
            self.assertIn('/usr/src/hp-wmi-omen-1.0/hp-wmi.c', targets)
            for row in rows:
                file = dest / Path(row['target']).relative_to('/')
                self.assertEqual(pkg.digest(file), row['sha256'])
                self.assertFalse(file.is_symlink())

    def test_stage_rejects_nonempty_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)
            (p / 'unrelated').write_text('keep me')
            with self.assertRaises(RuntimeError):
                pkg.stage(p)
            self.assertEqual((p / 'unrelated').read_text(), 'keep me')

    def test_payload_has_unique_absolute_destinations(self):
        entries = pkg.payload()
        paths = [str(dest) for _, dest, _ in entries]
        self.assertEqual(len(paths), len(set(paths)))
        for source, dest, mode in entries:
            self.assertTrue(source.is_file())
            self.assertTrue(dest.is_absolute())
            self.assertNotIn('..', dest.parts)
            self.assertFalse(mode & 0o022)

    def test_vendor_snapshot_is_exact(self):
        snapshot = json.loads((ROOT / 'vendor/local-snapshot.json').read_text())
        for row in snapshot['files']:
            self.assertEqual(pkg.digest(ROOT / row['file']), row['sha256'])

    def test_uninstall_rejects_modified_file_before_any_system_action(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / 'installed-script'
            file.write_text('later user change')
            state = {'backup': directory, 'files': [{'path': str(file), 'sha256': 'old-digest'}]}
            with patch.object(pkg, 'run', side_effect=AssertionError('must not run commands before verification')):
                with self.assertRaises(RuntimeError):
                    pkg.restore(state)
            self.assertEqual(file.read_text(), 'later user change')

    def test_install_plan_never_runs_commands(self):
        from argparse import Namespace
        with patch.object(pkg, 'run', side_effect=AssertionError('plan must be read-only')):
            pkg.install(Namespace(apply=False, accept_hardware_risk=False))

    def test_install_requires_explicit_opt_in(self):
        from argparse import Namespace
        with patch.object(pkg, 'run', side_effect=AssertionError('must not run before opt-in')):
            with self.assertRaises(RuntimeError):
                pkg.install(Namespace(apply=True, accept_hardware_risk=False))

    def test_driver_metadata_and_safe_exit_scope(self):
        c = (ROOT / 'kernel/omen-ctgp/omen_ctgp.c').read_text()
        self.assertIn('DMI_BOARD_NAME,"8A1A"', c)
        self.assertIn('memcpy(target,gpu_now,4);target[0]=ctgp;target[1]=ppab;', c)
        self.assertNotIn('ec_write(', c)
        self.assertNotIn('hp_query(0x1a', c.lower())
        self.assertNotIn('target[3]=', c)

        unit = (ROOT / 'systemd/omen-hardware.service').read_text()
        self.assertIn('ExecStart=/usr/local/libexec/omen-hardware', unit)
        self.assertIn('printf "150\\n" > "$h/pwm1"', unit)
        self.assertNotIn('printf "0\\n" > "$h/pwm1"', unit)
        self.assertIn('modprobe -r omen_ctgp', unit)

        src = (ROOT / 'src/omen-hardware').read_text()
        self.assertIn('modprobe", "omen_ctgp", "enabled=1", "thermal_hold=1"', src)
        self.assertIn('board != "8A1A"', src)

    def test_all_python_sources_parse_without_importing_hardware_code(self):
        import ast
        paths = list((ROOT / 'vendor').rglob('*.py')) + list((ROOT / 'scripts').glob('*.py'))
        paths += [ROOT / 'src/omen-hardware']
        for path in paths:
            ast.parse(path.read_text(), filename=str(path))


if __name__ == '__main__':
    unittest.main()
