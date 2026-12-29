# SPDX-License-Identifier: GPL-3.0-or-later
import ast
import importlib.util
import json
import subprocess
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('package_tool', ROOT / 'scripts/package.py')
pkg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pkg)

CORE_TARGETS = {
    '/usr/local/libexec/omen-hardware',
    '/etc/omen-hardware.json',
    '/etc/systemd/system/omen-hardware.service',
    '/usr/src/hp-wmi-omen-1.0/hp-wmi.c',
    '/usr/src/hp-wmi-omen-1.0/Makefile',
    '/usr/src/hp-wmi-omen-1.0/dkms.conf',
    '/usr/src/omen-ctgp-1.0/omen_ctgp.c',
    '/usr/src/omen-ctgp-1.0/Makefile',
    '/usr/src/omen-ctgp-1.0/dkms.conf',
}

TOOLKIT_TARGETS = {
    '/usr/local/bin/gpu-mode',
    '/usr/local/bin/pcore-run',
    '/usr/local/bin/gnome-temp-scale',
    '/usr/local/share/omen-linux-gpu-unleash/train-mode.sh',
    '/etc/profile.d/omen-train-mode.sh',
    '/usr/local/share/applications/gpu-mode-eco.desktop',
    '/usr/local/share/applications/gpu-mode-work.desktop',
    '/usr/local/share/icons/omen-linux-gpu-unleash/gpu-mode-eco.png',
    '/usr/local/share/icons/omen-linux-gpu-unleash/gpu-mode-work.png',
    '/etc/systemd/system/nvidia-persistenced.service.d/99-persistence-mode.conf',
    '/etc/systemd/system/nvidia-cdi-refresh.service.d/10-skip-when-igpu.conf',
    '/etc/systemd/system/nvidia-cdi-refresh.path.d/10-skip-when-igpu.conf',
    '/etc/sysctl.d/99-compute-opt.conf',
}

ISAAC_TARGETS = {
    '/usr/local/bin/isaac-sim-fast',
    '/usr/local/bin/isaac-lab-fast',
    '/usr/local/bin/isaac-sim-warmup',
}


class PackagingTests(unittest.TestCase):
    def test_staging_full_profile_never_invokes_system_commands(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / 'stage'
            with patch.object(pkg, 'run', side_effect=AssertionError('staging must not execute a command')):
                pkg.stage(dest, profile='full', with_isaac=False)
            rows = json.loads((dest / 'payload-manifest.json').read_text())
            self.assertEqual(len(rows), 22)
            targets = {r['target'] for r in rows}
            self.assertEqual(targets, CORE_TARGETS | TOOLKIT_TARGETS)
            for row in rows:
                file = dest / Path(row['target']).relative_to('/')
                self.assertEqual(pkg.digest(file), row['sha256'])
                self.assertFalse(file.is_symlink())
            self.assertTrue((dest / 'optional/nvidia-powerd.service').is_file())
            self.assertTrue((dest / 'optional/nvidia-kms-suspend.conf').is_file())

    def test_staging_core_profile_matches_minimal_9_files(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / 'stage-core'
            with patch.object(pkg, 'run', side_effect=AssertionError('staging must not execute a command')):
                pkg.stage(dest, profile='core', with_isaac=False)
            rows = json.loads((dest / 'payload-manifest.json').read_text())
            self.assertEqual(len(rows), 9)
            self.assertEqual({r['target'] for r in rows}, CORE_TARGETS)

    def test_staging_toolkit_with_isaac_excludes_board_specific_core(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / 'stage-toolkit'
            with patch.object(pkg, 'run', side_effect=AssertionError('staging must not execute a command')):
                pkg.stage(dest, profile='toolkit', with_isaac=True)
            rows = json.loads((dest / 'payload-manifest.json').read_text())
            self.assertEqual(len(rows), 16)
            self.assertEqual({r['target'] for r in rows}, TOOLKIT_TARGETS | ISAAC_TARGETS)
            self.assertFalse((dest / 'optional/nvidia-powerd.service').exists())
            self.assertTrue((dest / 'optional/nvidia-kms-suspend.conf').is_file())

    def test_stage_rejects_nonempty_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)
            (p / 'unrelated').write_text('keep me')
            with self.assertRaises(RuntimeError):
                pkg.stage(p)
            self.assertEqual((p / 'unrelated').read_text(), 'keep me')

    def test_payload_has_unique_absolute_destinations_for_all_profiles(self):
        for profile in pkg.PROFILES:
            for with_isaac in (False, True):
                entries = pkg.payload(profile=profile, with_isaac=with_isaac)
                paths = [str(dest) for _, dest, _ in entries]
                self.assertEqual(len(paths), len(set(paths)))
                for source, dest, mode in entries:
                    self.assertTrue(source.is_file(), f'Missing source file: {source}')
                    self.assertTrue(dest.is_absolute())
                    self.assertNotIn('..', dest.parts)
                    self.assertFalse(mode & 0o022)

    def test_uninstall_rejects_modified_file_before_any_system_action(self):
        for profile in ('core', 'full', 'toolkit'):
            with tempfile.TemporaryDirectory() as directory:
                file = Path(directory) / 'installed-script'
                file.write_text('later user change')
                state = {'profile': profile, 'backup': directory, 'files': [{'path': str(file), 'sha256': 'old-digest'}]}
                with patch.object(pkg, 'run', side_effect=AssertionError('must not run commands before verification')):
                    with self.assertRaises(RuntimeError):
                        pkg.restore(state)
                self.assertEqual(file.read_text(), 'later user change')

    def test_install_plan_never_runs_commands(self):
        for profile in pkg.PROFILES:
            with patch.object(pkg, 'run', side_effect=AssertionError('plan must be read-only')):
                pkg.install(Namespace(apply=False, accept_hardware_risk=False, profile=profile, with_isaac=False))

    def test_install_requires_explicit_opt_in_for_core_and_full(self):
        for profile in ('full', 'core'):
            with patch.object(pkg, 'run', side_effect=AssertionError('must not run before opt-in')):
                with self.assertRaises(RuntimeError):
                    pkg.install(Namespace(apply=True, accept_hardware_risk=False, profile=profile, with_isaac=False))

    def test_desktop_entries_reference_staged_icons_and_binary(self):
        for name in ('gpu-mode-eco', 'gpu-mode-work'):
            text = (ROOT / 'desktop' / f'{name}.desktop').read_text()
            self.assertIn(f'Icon=/usr/local/share/icons/omen-linux-gpu-unleash/{name}.png', text)
            self.assertIn('Exec=/usr/local/bin/gpu-mode ', text)
            self.assertNotIn('/home/', text)
            self.assertIn(f'/usr/local/share/icons/omen-linux-gpu-unleash/{name}.png', TOOLKIT_TARGETS)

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
        paths = (
            list((ROOT / 'scripts').glob('*.py'))
            + list((ROOT / 'tests').glob('*.py'))
            + [ROOT / 'src/omen-hardware', ROOT / 'tools/gnome-temp-scale']
        )
        for path in paths:
            ast.parse(path.read_text(), filename=str(path))

    def test_all_shell_scripts_pass_syntax_check(self):
        bash_scripts = [
            ROOT / 'tools/gpu-mode',
            ROOT / 'tools/pcore-run',
            ROOT / 'tools/train-mode.sh',
            ROOT / 'systemd/profile.d/omen-train-mode.sh',
            ROOT / 'extras/isaac-perf/isaac-sim-fast',
            ROOT / 'extras/isaac-perf/isaac-lab-fast',
            ROOT / 'extras/isaac-perf/isaac-sim-warmup',
        ]
        for script in bash_scripts:
            res = subprocess.run(['bash', '-n', str(script)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f'bash -n failed on {script}: {res.stderr}')

        # /etc/profile.d snippet must also be POSIX sh compatible
        res = subprocess.run(['sh', '-n', str(ROOT / 'systemd/profile.d/omen-train-mode.sh')], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f'sh -n failed on profile.d snippet: {res.stderr}')


if __name__ == '__main__':
    unittest.main()
