# SPDX-License-Identifier: GPL-3.0-or-later
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _make_mock_hybrid_sysfs(base: Path):
    """Build a synthetic Intel 8P (0-15, HT) + 8E (16-23) sysfs tree."""
    pcore = base / 'cpu_core' / 'cpus'
    ecore = base / 'cpu_atom' / 'cpus'
    pcore.parent.mkdir(parents=True, exist_ok=True)
    ecore.parent.mkdir(parents=True, exist_ok=True)
    pcore.write_text('0-15\n')
    ecore.write_text('16-23\n')

    cpu_base = base / 'cpu'
    cpu_base.mkdir(parents=True, exist_ok=True)
    (cpu_base / 'online').write_text('0-23\n')
    for idx in range(16):
        topo = cpu_base / f'cpu{idx}' / 'topology'
        topo.mkdir(parents=True, exist_ok=True)
        (topo / 'physical_package_id').write_text('0\n')
        (topo / 'core_id').write_text(f'{idx // 2}\n')
    for idx in range(16, 24):
        topo = cpu_base / f'cpu{idx}' / 'topology'
        topo.mkdir(parents=True, exist_ok=True)
        (topo / 'physical_package_id').write_text('0\n')
        (topo / 'core_id').write_text(f'{8 + (idx - 16)}\n')
    return pcore, ecore, cpu_base


class PcoreRunTests(unittest.TestCase):
    def test_hybrid_cpu_topology_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            pcore, ecore, cpu_base = _make_mock_hybrid_sysfs(Path(tmp))
            env = {k: v for k, v in os.environ.items() if k not in ('OMEN_PCORES', 'OMEN_OMP_THREADS', 'OMP_NUM_THREADS')}
            env.update({
                'OMEN_SYS_PCORE_PATH': str(pcore),
                'OMEN_SYS_ECORE_PATH': str(ecore),
                'OMEN_SYS_CPU_BASE': str(cpu_base),
            })
            info = subprocess.check_output(['bash', str(ROOT / 'tools/pcore-run'), '--info'], env=env, text=True)
            self.assertIn('topology=hybrid', info)
            self.assertIn('p_cores=0-15', info)
            self.assertIn('e_cores=16-23', info)
            self.assertIn('physical_p_cores=8', info)
            self.assertIn('recommended_irqbalance_banned=16-23', info)

            cpus = subprocess.check_output(['bash', str(ROOT / 'tools/pcore-run'), '--print-cpus'], env=env, text=True).strip()
            threads = subprocess.check_output(['bash', str(ROOT / 'tools/pcore-run'), '--print-threads'], env=env, text=True).strip()
            self.assertEqual(cpus, '0-15')
            self.assertEqual(threads, '8')

    def test_homogeneous_cpu_fallback_and_threads_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            cpu_base = Path(tmp) / 'cpu'
            cpu_base.mkdir()
            (cpu_base / 'online').write_text('0-3\n')
            for idx in range(4):
                topo = cpu_base / f'cpu{idx}' / 'topology'
                topo.mkdir(parents=True)
                (topo / 'physical_package_id').write_text('0\n')
                (topo / 'core_id').write_text(f'{idx // 2}\n')
            env = {k: v for k, v in os.environ.items() if k not in ('OMEN_PCORES', 'OMEN_OMP_THREADS', 'OMP_NUM_THREADS')}
            env.update({
                'OMEN_SYS_PCORE_PATH': str(Path(tmp) / 'missing_pcore'),
                'OMEN_SYS_ECORE_PATH': str(Path(tmp) / 'missing_ecore'),
                'OMEN_SYS_CPU_BASE': str(cpu_base),
            })
            info = subprocess.check_output(['bash', str(ROOT / 'tools/pcore-run'), '--info'], env=env, text=True)
            self.assertIn('topology=homogeneous', info)
            self.assertIn('physical_cores=2', info)

            # Respects existing OMP_NUM_THREADS when --threads is omitted
            env_preset = dict(env, OMP_NUM_THREADS='12')
            out = subprocess.check_output(
                ['bash', str(ROOT / 'tools/pcore-run'), '--', 'bash', '-c', 'echo "$OMP_NUM_THREADS"'],
                env=env_preset,
                text=True,
            ).strip()
            self.assertEqual(out, '12')

            # Explicit --threads takes precedence over existing OMP_NUM_THREADS
            out2 = subprocess.check_output(
                ['bash', str(ROOT / 'tools/pcore-run'), '--threads', '4', '--', 'bash', '-c', 'echo "$OMP_NUM_THREADS:$MKL_NUM_THREADS"'],
                env=env_preset,
                text=True,
            ).strip()
            self.assertEqual(out2, '4:4')


class GpuModeTests(unittest.TestCase):
    def test_help_and_noop_when_already_in_target_mode(self):
        help_out = subprocess.check_output(['bash', str(ROOT / 'tools/gpu-mode'), '--help'], text=True)
        self.assertIn('gpu-mode eco', help_out)
        self.assertIn('gpu-mode work', help_out)
        self.assertIn('gpu-mode on-demand', help_out)

        with tempfile.TemporaryDirectory() as tmp:
            fake_bin = Path(tmp)
            ps = fake_bin / 'prime-select'
            ps.write_text('#!/usr/bin/env bash\nif [ "$1" = "query" ]; then echo intel; else exit 99; fi\n')
            ps.chmod(ps.stat().st_mode | stat.S_IXUSR)
            env = dict(os.environ, PATH=f'{fake_bin}:{os.environ["PATH"]}')
            out = subprocess.check_output(['bash', str(ROOT / 'tools/gpu-mode'), 'eco'], env=env, text=True)
            self.assertIn('无需切换', out)


class TrainModeTests(unittest.TestCase):
    def test_train_mode_script_is_pure_ascii_for_tty_rendering(self):
        content = (ROOT / 'tools/train-mode.sh').read_text(encoding='utf-8')
        self.assertTrue(content.isascii(), 'tools/train-mode.sh must remain pure ASCII for Linux TTY console rendering')

    def test_train_mode_blocks_inside_graphical_session(self):
        env = dict(os.environ, DISPLAY=':0')
        res = subprocess.run(
            ['bash', '-c', f'source "{ROOT / "tools/train-mode.sh"}" && train-mode'],
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn('[BLOCKED]', res.stdout)
        self.assertIn('Ctrl+Alt+F3', res.stdout)

    def test_profile_d_snippet_is_safe_in_noninteractive_dash_and_bash(self):
        for shell in ('sh', 'bash'):
            res = subprocess.run(
                [shell, '-c', f'. "{ROOT / "systemd/profile.d/omen-train-mode.sh"}"'],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f'{shell} sourcing profile.d failed: {res.stderr}')


class ExtrasAndScaleTests(unittest.TestCase):
    def test_gnome_temp_scale_help_works_headless(self):
        res = subprocess.run(['python3', str(ROOT / 'tools/gnome-temp-scale'), '--help'], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0)
        self.assertIn('status', res.stdout)
        self.assertIn('set', res.stdout)

    def test_isaac_launchers_help_exit_cleanly(self):
        for name in ('isaac-sim-fast', 'isaac-lab-fast'):
            res = subprocess.run(['bash', str(ROOT / 'extras/isaac-perf' / name), '--help'], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f'{name} --help failed: {res.stderr}')


if __name__ == '__main__':
    unittest.main()
