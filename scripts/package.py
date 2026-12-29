#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect, stage, install, and restore OMEN Linux GPU Unleash.

Profiles:
- full (default): HP OMEN 8A1A hardware controller + DKMS + mode switches & compute toolkit
- core:           HP OMEN 8A1A hardware controller + DKMS only (minimal 9-file payload)
- toolkit:        Board-agnostic Linux hybrid GPU/CPU mode switches & compute tuning (any laptop)

Optional add-on:
- --with-isaac:   Install Isaac Sim / IsaacLab P-core fast launchers & shader warmup

No mutation occurs without `install --apply` (plus `--accept-hardware-risk` for full/core) or `uninstall`.
"""
import argparse
import ctypes
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STATE = Path('/var/lib/omen-linux-gpu-unleash/install-state.json')
BACKUPS = Path('/var/backups/omen-linux-gpu-unleash')
PROFILES = ('full', 'core', 'toolkit')
SERVICES = ['omen-hardware.service']
LEGACY_SERVICES = [
    'omen-fan-control.service',
    'omen-power-policy.service',
    'omen-ctgp.service',
    'omen-auto-fan.service',
]
RELATED = SERVICES + LEGACY_SERVICES + [
    'thermald.service',
    'nvidia-powerd.service',
    'nvidia-persistenced.service',
]
MODULES = [
    ('hp-wmi-omen', '1.0', 'hp-wmi', 'kernel/hp-wmi-omen'),
    ('omen-ctgp', '1.0', 'omen_ctgp', 'kernel/omen-ctgp'),
]
CLEANUP_DIRS = [
    Path('/usr/local/share/omen-linux-gpu-unleash'),
    Path('/usr/local/share/icons/omen-linux-gpu-unleash'),
]


def run(args, check=True):
    result = subprocess.run([str(x) for x in args], text=True, capture_output=True)
    if check and result.returncode:
        raise RuntimeError(f"Command failed: {' '.join(map(str, args))}\n{result.stderr or result.stdout}")
    return result


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, indent=2) + '\n')
    temp.replace(path)


def core_payload():
    pairs = [
        (REPO / 'src/omen-hardware', Path('/usr/local/libexec/omen-hardware'), 0o755),
        (REPO / 'config/omen-hardware.json', Path('/etc/omen-hardware.json'), 0o644),
        (REPO / 'systemd/omen-hardware.service', Path('/etc/systemd/system/omen-hardware.service'), 0o644),
    ]
    for name, version, _module, directory in MODULES:
        filenames = ['hp-wmi.c', 'Makefile', 'dkms.conf'] if name == 'hp-wmi-omen' else ['omen_ctgp.c', 'Makefile', 'dkms.conf']
        for filename in filenames:
            pairs.append((REPO / directory / filename, Path('/usr/src') / f'{name}-{version}' / filename, 0o644))
    return pairs


def toolkit_payload():
    return [
        (REPO / 'tools/gpu-mode', Path('/usr/local/bin/gpu-mode'), 0o755),
        (REPO / 'tools/pcore-run', Path('/usr/local/bin/pcore-run'), 0o755),
        (REPO / 'tools/gnome-temp-scale', Path('/usr/local/bin/gnome-temp-scale'), 0o755),
        (REPO / 'tools/train-mode.sh', Path('/usr/local/share/omen-linux-gpu-unleash/train-mode.sh'), 0o644),
        (REPO / 'systemd/profile.d/omen-train-mode.sh', Path('/etc/profile.d/omen-train-mode.sh'), 0o644),
        (REPO / 'desktop/gpu-mode-eco.desktop', Path('/usr/local/share/applications/gpu-mode-eco.desktop'), 0o644),
        (REPO / 'desktop/gpu-mode-work.desktop', Path('/usr/local/share/applications/gpu-mode-work.desktop'), 0o644),
        (REPO / 'assets/icons/gpu-mode-eco.png', Path('/usr/local/share/icons/omen-linux-gpu-unleash/gpu-mode-eco.png'), 0o644),
        (REPO / 'assets/icons/gpu-mode-work.png', Path('/usr/local/share/icons/omen-linux-gpu-unleash/gpu-mode-work.png'), 0o644),
        (
            REPO / 'systemd/nvidia-persistenced.service.d/99-persistence-mode.conf',
            Path('/etc/systemd/system/nvidia-persistenced.service.d/99-persistence-mode.conf'),
            0o644,
        ),
        (
            REPO / 'systemd/nvidia-cdi-refresh.service.d/10-skip-when-igpu.conf',
            Path('/etc/systemd/system/nvidia-cdi-refresh.service.d/10-skip-when-igpu.conf'),
            0o644,
        ),
        (
            REPO / 'systemd/nvidia-cdi-refresh.path.d/10-skip-when-igpu.conf',
            Path('/etc/systemd/system/nvidia-cdi-refresh.path.d/10-skip-when-igpu.conf'),
            0o644,
        ),
        (REPO / 'tuning/99-compute-opt.conf', Path('/etc/sysctl.d/99-compute-opt.conf'), 0o644),
    ]


def isaac_payload():
    return [
        (REPO / 'extras/isaac-perf/isaac-sim-fast', Path('/usr/local/bin/isaac-sim-fast'), 0o755),
        (REPO / 'extras/isaac-perf/isaac-lab-fast', Path('/usr/local/bin/isaac-lab-fast'), 0o755),
        (REPO / 'extras/isaac-perf/isaac-sim-warmup', Path('/usr/local/bin/isaac-sim-warmup'), 0o755),
    ]


def payload(profile='full', with_isaac=False):
    if profile not in PROFILES:
        raise ValueError(f'Unknown profile: {profile!r} (expected one of {PROFILES})')
    pairs = []
    if profile in ('full', 'core'):
        pairs.extend(core_payload())
    if profile in ('full', 'toolkit'):
        pairs.extend(toolkit_payload())
    if with_isaac:
        pairs.extend(isaac_payload())
    return pairs


def check_platform():
    vendor = Path('/sys/class/dmi/id/sys_vendor').read_text().strip()
    board = Path('/sys/class/dmi/id/board_name').read_text().strip()
    if vendor != 'HP' or board != '8A1A':
        raise RuntimeError(f'Unsupported hardware: {vendor} board {board}; only HP 8A1A is allowed for core/full profile (use --profile toolkit on other machines)')
    if not platform.release().startswith('7.'):
        raise RuntimeError('Core DKMS snapshot is qualified for Linux 7.x only; no --force override (use --profile toolkit for board-agnostic tools)')


def check_nvml():
    if Path('/lib/modprobe.d/blacklist-nvidia.conf').exists():
        return True, 'pure-iGPU mode (NVIDIA blacklisted; skipped cleanly)'
    try:
        ctypes.CDLL('libnvidia-ml.so.1')
        return True, 'libnvidia-ml.so.1 loadable'
    except OSError as exc:
        return False, str(exc)


def advisory_checks():
    notes = []
    # 1. GRUB iommu=pt (PCIe 4.0 x16 DMA passthrough)
    try:
        cmdline = Path('/proc/cmdline').read_text()
        has_iommu_pt = bool(re.search(r'(?:^|\s)iommu=pt(?:\s|$)', cmdline))
        notes.append((
            'GRUB iommu=pt',
            has_iommu_pt,
            'active (full PCIe DMA bandwidth)' if has_iommu_pt else 'not set (VT-d DMA-FQ can reduce PCIe H2D/D2H bandwidth by ~62%; see README)',
        ))
    except OSError as exc:
        notes.append(('GRUB iommu=pt', False, str(exc)))

    # 2. Hybrid CPU topology & irqbalance E-core ban
    pcore_path = Path('/sys/devices/cpu_core/cpus')
    ecore_path = Path('/sys/devices/cpu_atom/cpus')
    if pcore_path.exists() and ecore_path.exists():
        pcores = pcore_path.read_text().strip()
        ecores = ecore_path.read_text().strip()
        notes.append(('hybrid CPU topology', True, f'P-cores={pcores}, E-cores={ecores}'))
        irq_default = Path('/etc/default/irqbalance')
        banned = None
        if irq_default.exists():
            m = re.search(r'^\s*IRQBALANCE_BANNED_CPULIST=["\']?([^"\'#\n]+)', irq_default.read_text(), re.M)
            if m:
                banned = m.group(1).strip()
        irq_ok = shutil.which('irqbalance') is not None and banned == ecores
        notes.append((
            'irqbalance E-core exclusion',
            irq_ok,
            f'IRQBALANCE_BANNED_CPULIST={banned}' if irq_ok else f'recommended: install irqbalance and set IRQBALANCE_BANNED_CPULIST="{ecores}"',
        ))
    else:
        notes.append(('hybrid CPU topology', True, 'homogeneous CPU (E-core pinning not required)'))

    # 3. GPU Persistence Mode (prevents RTD3 D3cold re-lock in headless train-mode)
    if Path('/lib/modprobe.d/blacklist-nvidia.conf').exists():
        notes.append(('GPU persistence mode', True, 'pure-iGPU eco mode (skipped)'))
    elif shutil.which('nvidia-smi'):
        r = run(['nvidia-smi', '--query-gpu=persistence_mode', '--format=csv,noheader'], check=False)
        pm = r.stdout.strip().splitlines()[0].strip() if r.returncode == 0 and r.stdout.strip() else 'unknown'
        notes.append((
            'GPU persistence mode',
            pm == 'Enabled',
            'Enabled' if pm == 'Enabled' else f'{pm} (enable nvidia-persistenced drop-in to prevent RTD3 re-lock)',
        ))

    # 4. gpu-mode helpers
    notes.append(('prime-select (for gpu-mode)', shutil.which('prime-select') is not None, shutil.which('prime-select') or 'install nvidia-prime'))
    notes.append(('zenity (for gpu-mode --gui)', shutil.which('zenity') is not None, shutil.which('zenity') or 'optional: sudo apt install zenity'))

    # 5. Compute sysctl baseline
    try:
        swap = int(Path('/proc/sys/vm/swappiness').read_text().strip())
        watches = int(Path('/proc/sys/fs/inotify/max_user_watches').read_text().strip())
        notes.append(('compute sysctl', swap <= 10 and watches >= 524288, f'vm.swappiness={swap}, max_user_watches={watches}'))
    except OSError:
        pass
    return notes


def doctor(profile='full'):
    if profile not in PROFILES:
        raise ValueError(f'Unknown profile: {profile!r}')
    checks = []
    if profile in ('full', 'core'):
        try:
            check_platform()
            checks.append(('board/kernel scope', True, 'HP 8A1A, Linux 7.x'))
        except (OSError, RuntimeError) as exc:
            checks.append(('board/kernel scope', False, str(exc)))
        for binary in ['python3', 'systemctl', 'systemd-analyze', 'busctl', 'thermald', 'dkms', 'make', 'gcc', 'modprobe', 'depmod']:
            checks.append((binary, shutil.which(binary) is not None, shutil.which(binary)))
        checks.append(('kernel headers', (Path('/lib/modules') / platform.release() / 'build/Makefile').exists(), platform.release()))
        pstate = Path('/sys/devices/system/cpu/intel_pstate/status')
        checks.append(('active intel_pstate', pstate.exists() and pstate.read_text().strip() == 'active', 'required'))
        nvml_ok, nvml_msg = check_nvml()
        checks.append(('NVML / iGPU mode', nvml_ok, nvml_msg))
    else:
        checks.append(('profile scope', True, 'toolkit (board-agnostic Linux laptop mode switches & compute tuning)'))
        for binary in ['python3', 'systemctl', 'sysctl']:
            checks.append((binary, shutil.which(binary) is not None, shutil.which(binary)))
        nvml_ok, nvml_msg = check_nvml()
        checks.append(('NVML / iGPU mode', nvml_ok, nvml_msg))

    if not Path('/lib/modprobe.d/blacklist-nvidia.conf').exists() and shutil.which('nvidia-smi'):
        r = run(['nvidia-smi', '--query-gpu=name,power.max_limit,temperature.gpu', '--format=csv,noheader'], check=False)
        checks.append(('NVIDIA access', r.returncode == 0, r.stdout.strip() or r.stderr.strip()))

    report = {
        'profile': profile,
        'required': checks,
        'advisory_tuning': advisory_checks(),
    }
    print(json.dumps(report, indent=2))
    print('Read-only check. Advisory tuning items never block installation; core/full does not certify cooling, firmware compatibility, Secure Boot enrollment, or sustained 175W.')
    return all(ok for _, ok, _ in checks)


def stage(destination, profile='full', with_isaac=False):
    destination = Path(destination).resolve()
    if destination == Path('/') or destination == REPO or (REPO in destination.parents and destination.name == '.git'):
        raise RuntimeError('Invalid staging destination')
    if destination.exists() and any(destination.iterdir()):
        raise RuntimeError('Staging destination must be empty')
    manifest = []
    for source, target, mode in payload(profile=profile, with_isaac=with_isaac):
        dest = destination / target.relative_to('/')
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        dest.chmod(mode)
        manifest.append({'target': str(target), 'sha256': digest(dest), 'mode': oct(mode)})
    optional_dir = destination / 'optional'
    optional_dir.mkdir(parents=True, exist_ok=True)
    if profile in ('full', 'core'):
        shutil.copyfile(REPO / 'systemd/nvidia-powerd.service', optional_dir / 'nvidia-powerd.service')
    if profile in ('full', 'toolkit'):
        shutil.copyfile(REPO / 'tuning/nvidia-kms-suspend.conf', optional_dir / 'nvidia-kms-suspend.conf')
    atomic_json(destination / 'payload-manifest.json', manifest)
    print(f'Staged {len(manifest)} files (profile={profile}, with_isaac={with_isaac}) in {destination}; no system service or hardware was changed.')


def unit_state(unit):
    return {
        'enabled': run(['systemctl', 'is-enabled', unit], False).stdout.strip(),
        'active': run(['systemctl', 'is-active', unit], False).stdout.strip(),
    }


def secure_boot_preflight():
    if not shutil.which('mokutil'):
        print('Secure Boot state could not be queried; confirm module signing before installing.')
        return
    result = run(['mokutil', '--sb-state'], False)
    if 'enabled' not in result.stdout.lower():
        return
    cert = Path('/var/lib/shim-signed/mok/MOK.der')
    key = Path('/var/lib/shim-signed/mok/MOK.priv')
    if not cert.exists() or not key.exists() or run(['mokutil', '--test-key', cert], False).returncode:
        raise RuntimeError('Secure Boot is enabled: provision/enroll a local DKMS MOK first. This package does not enroll keys or disable Secure Boot.')


def runtime_state():
    result = {'policies': {}, 'rapl': {}, 'max_perf_pct': None, 'thermal_bounds': {}}
    for p in Path('/sys/devices/system/cpu/cpufreq').glob('policy*'):
        result['policies'][str(p)] = {name: (p / name).read_text().strip() for name in ['scaling_max_freq', 'energy_performance_preference']}
    for p in [Path('/sys/class/powercap/intel-rapl:0'), Path('/sys/class/powercap/intel-rapl-mmio:0')]:
        if p.exists():
            result['rapl'][str(p)] = [int((p / f'constraint_{i}_power_limit_uw').read_text()) for i in (0, 1)]
    max_perf = Path('/sys/devices/system/cpu/intel_pstate/max_perf_pct')
    result['max_perf_pct'] = max_perf.read_text().strip() if max_perf.exists() else None
    return result


def verify_existing_modules():
    result = []
    core_files = core_payload()
    for name, version, module, _directory in MODULES:
        state = run(['dkms', 'status', '-m', name, '-v', version], False).stdout.strip()
        existing = bool(state)
        dest = Path('/usr/src') / f'{name}-{version}'
        for source, target, _mode in core_files:
            if dest in target.parents and target.exists() and digest(source) != digest(target):
                raise RuntimeError(f'Existing same-version driver differs: {target}. Preserve/review it before installing.')
        result.append({'name': name, 'version': version, 'module': module, 'existing': existing, 'status': state})
    return result


def install(args):
    profile = getattr(args, 'profile', 'full')
    with_isaac = getattr(args, 'with_isaac', False)
    if profile not in PROFILES:
        raise RuntimeError(f'Unknown profile: {profile}')
    needs_core = profile in ('full', 'core')
    needs_toolkit = profile in ('full', 'toolkit')

    if not args.apply:
        print(f'Installation plan only (profile={profile}, with_isaac={with_isaac}). Run doctor; use stage DIR to inspect all files.')
        if needs_core:
            print('Core (HP 8A1A only): omen-hardware (smooth dual-curve fan + 3C hysteresis + NVML, 175W CTGP hold, CPU 75/115W policy) + 2 DKMS modules.')
        if needs_toolkit:
            print('Toolkit (board-agnostic): gpu-mode + custom icons/launchers + nvidia-cdi-refresh iGPU guards + train-mode/desktop-mode + pcore-run + gnome-temp-scale + nvidia-persistenced persistence drop-in + compute sysctl.')
        if with_isaac:
            print('Extras (--with-isaac): isaac-sim-fast, isaac-lab-fast, isaac-sim-warmup.')
        risk_flag = ' --accept-hardware-risk' if needs_core else ''
        isaac_flag = ' --with-isaac' if with_isaac else ''
        prof_flag = f' --profile {profile}' if profile != 'full' else ''
        print(f'To install deliberately: sudo python3 scripts/package.py install --apply{risk_flag}{prof_flag}{isaac_flag}')
        return

    if needs_core and not args.accept_hardware_risk:
        raise RuntimeError('Core/full installation requires --accept-hardware-risk; read README.md first')
    if os.geteuid() != 0:
        raise RuntimeError('Live installation requires root')
    if STATE.exists():
        raise RuntimeError('An install record already exists; use status/uninstall before replacing this release')

    if needs_core:
        check_platform()
    if not doctor(profile=profile):
        raise RuntimeError('Prerequisite check failed')
    if needs_core:
        secure_boot_preflight()
        modules = verify_existing_modules()
        if any(unit_state(s)['enabled'] == 'masked' for s in SERVICES + ['thermald.service']):
            raise RuntimeError('A required service is masked; review it manually')
    else:
        modules = []

    files = payload(profile=profile, with_isaac=with_isaac)
    if needs_core:
        vendor_powerd = run(['systemctl', 'show', 'nvidia-powerd.service', '-p', 'LoadState', '--value'], False).stdout.strip()
        if vendor_powerd == 'not-found' and shutil.which('nvidia-powerd'):
            files.append((REPO / 'systemd/nvidia-powerd.service', Path('/etc/systemd/system/nvidia-powerd.service'), 0o644))

    for _, target, _ in files:
        if target.is_symlink():
            raise RuntimeError(f'Refuse to replace symlink {target}; migrate that path explicitly first')

    backup = BACKUPS / time.strftime('%Y%m%d-%H%M%S')
    backup.mkdir(parents=True, mode=0o700, exist_ok=False)
    tracked_services = RELATED if needs_core else ['nvidia-persistenced.service']
    state = {
        'version': (REPO / 'VERSION').read_text().strip(),
        'profile': profile,
        'with_isaac': with_isaac,
        'phase': 'preparing',
        'backup': str(backup),
        'services': {s: unit_state(s) for s in tracked_services},
        'runtime': runtime_state() if needs_core else {},
        'modules': modules,
        'files': [],
    }
    atomic_json(STATE, state)
    try:
        if needs_core:
            run(['systemctl', 'stop', *SERVICES, *LEGACY_SERVICES], False)
            run(['systemctl', 'disable', *LEGACY_SERVICES], False)
        for source, target, mode in files:
            item = {'path': str(target), 'existed': target.exists(), 'sha256': digest(source)}
            if target.exists():
                metadata = target.stat()
                item['uid'], item['gid'], item['mode'] = metadata.st_uid, metadata.st_gid, metadata.st_mode & 0o7777
                original = backup / target.relative_to('/')
                original.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, original)
            state['files'].append(item)
            atomic_json(STATE, state)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            target.chmod(mode)
            os.chown(target, 0, 0)
        state['phase'] = 'files-installed'
        atomic_json(STATE, state)

        if needs_core:
            for mod in modules:
                if not mod['existing']:
                    run(['dkms', 'add', '-m', mod['name'], '-v', mod['version']])
                if mod['existing'] and (platform.release() not in mod['status'] or ': installed' not in mod['status']):
                    raise RuntimeError('Existing DKMS registration is not installed for this kernel; build it separately before installing this bundle')
                if not mod['existing']:
                    run(['dkms', 'build', '-m', mod['name'], '-v', mod['version'], '-k', platform.release()])
                    run(['dkms', 'install', '-m', mod['name'], '-v', mod['version'], '-k', platform.release()])
            run(['systemd-analyze', 'verify', '/etc/systemd/system/omen-hardware.service'])

        run(['systemctl', 'daemon-reload'])

        if needs_toolkit:
            run(['sysctl', '--system'], False)
            if not Path('/lib/modprobe.d/blacklist-nvidia.conf').exists():
                persist_load = run(['systemctl', 'show', 'nvidia-persistenced.service', '-p', 'LoadState', '--value'], False).stdout.strip()
                if persist_load == 'loaded':
                    run(['systemctl', 'enable', '--now', 'nvidia-persistenced.service'], False)
                    run(['systemctl', 'restart', 'nvidia-persistenced.service'], False)
            if shutil.which('update-desktop-database'):
                run(['update-desktop-database', '/usr/local/share/applications'], False)

        if needs_core:
            run(['systemctl', 'enable', '--now', 'thermald.service'])
            if not Path('/lib/modprobe.d/blacklist-nvidia.conf').exists() and shutil.which('nvidia-powerd'):
                run(['systemctl', 'enable', '--now', 'nvidia-powerd.service'], False)
            run(['systemctl', 'enable', '--now', 'omen-hardware.service'])
            for unit in SERVICES:
                run(['systemctl', 'is-active', unit])

        state['phase'] = 'active'
        atomic_json(STATE, state)
        print(f'Installed (profile={profile}, with_isaac={with_isaac}). No reboot, stress test, GRUB edit, BIOS flash, or Secure Boot key export was performed.')
        print('Backup:', backup)
    except Exception:
        print('Installation failed. Restoring files, service states and newly added DKMS packages.', file=sys.stderr)
        try:
            restore(state, force=True)
        except Exception as exc:
            state['phase'] = 'rollback-needs-review'
            atomic_json(STATE, state)
            print('Rollback needs review: ' + str(exc), file=sys.stderr)
        raise


def restore(state, force=False):
    backup = Path(state['backup'])
    profile = state.get('profile', 'core')
    had_core = profile in ('full', 'core')
    had_toolkit = profile in ('full', 'toolkit')

    if not force:
        for entry in state['files']:
            p = Path(entry['path'])
            if p.exists() and (p.is_symlink() or digest(p) != entry['sha256']):
                raise RuntimeError(f'Installed file changed; preserve and review it before rollback: {p}')

    if had_core:
        run(['systemctl', 'disable', '--now', *SERVICES], False)
        if Path('/sys/module/omen_ctgp').exists():
            run(['modprobe', '-r', 'omen_ctgp'])
        new_hp = any(m['name'] == 'hp-wmi-omen' and not m['existing'] for m in state.get('modules', []))
        if new_hp and Path('/sys/module/hp_wmi').exists():
            run(['modprobe', '-r', 'hp_wmi'])
        for mod in reversed(state.get('modules', [])):
            if not mod['existing']:
                registered = run(['dkms', 'status', '-m', mod['name'], '-v', mod['version']], False)
                if registered.stdout.strip():
                    run(['dkms', 'remove', '-m', mod['name'], '-v', mod['version'], '--all'])
    else:
        new_hp = False

    for entry in reversed(state['files']):
        target = Path(entry['path'])
        if entry['existed']:
            shutil.copy2(backup / target.relative_to('/'), target)
            os.chown(target, entry['uid'], entry['gid'])
            target.chmod(entry['mode'])
        elif target.exists():
            target.unlink()

    if had_core:
        for mod in state.get('modules', []):
            if not mod['existing']:
                directory = Path('/usr/src') / f"{mod['name']}-{mod['version']}"
                try:
                    directory.rmdir()
                except OSError:
                    pass
        if new_hp:
            run(['depmod', '-a'])
            run(['modprobe', 'hp_wmi'])

    for d in CLEANUP_DIRS:
        try:
            d.rmdir()
        except OSError:
            pass

    run(['systemctl', 'daemon-reload'])
    if had_toolkit:
        run(['sysctl', '--system'], False)
        if shutil.which('update-desktop-database'):
            run(['update-desktop-database', '/usr/local/share/applications'], False)

    services = state.get('services', {})
    if had_core and services.get('thermald.service', {}).get('active') == 'active':
        run(['systemctl', 'restart', 'thermald.service'])
    for unit, old in services.items():
        if old['enabled'] in ('enabled', 'enabled-runtime'):
            run(['systemctl', 'enable', unit], False)
        elif old['enabled'] not in ('static', 'indirect', 'alias', ''):
            run(['systemctl', 'disable', unit], False)
        if old['active'] == 'active':
            run(['systemctl', 'restart' if unit == 'nvidia-persistenced.service' else 'start', unit], False)
        elif old['active'] in ('inactive', 'failed'):
            run(['systemctl', 'stop', unit], False)

    rt = state.get('runtime', {})
    if had_core and rt:
        for path, values in rt.get('rapl', {}).items():
            for index, value in enumerate(values):
                p = Path(path) / f'constraint_{index}_power_limit_uw'
                if p.exists():
                    p.write_text(str(value) + '\n')
        for path, values in rt.get('policies', {}).items():
            for name, value in values.items():
                p = Path(path) / name
                if p.exists():
                    p.write_text(value + '\n')
        if rt.get('max_perf_pct') is not None:
            max_perf = Path('/sys/devices/system/cpu/intel_pstate/max_perf_pct')
            if max_perf.exists():
                max_perf.write_text(rt['max_perf_pct'] + '\n')

    atomic_json(backup / 'completed-install-record.json', state)
    STATE.unlink(missing_ok=True)
    print('Restored previous files and requested service states; backup retained at', backup)
    if had_core:
        print('Runtime values were restored once; the original daemons may adjust them afterward.')


def status():
    for path in ['/run/omen-hardware/status.json', '/sys/module/omen_ctgp/parameters/status']:
        print('\n' + path)
        try:
            print(Path(path).read_text())
        except OSError as exc:
            print(str(exc))
    gpu_mode_bin = shutil.which('gpu-mode') or str(REPO / 'tools/gpu-mode')
    if Path(gpu_mode_bin).exists():
        print('\ngpu-mode status')
        print(run([gpu_mode_bin, 'status'], False).stdout.strip())
    pcore_bin = shutil.which('pcore-run') or str(REPO / 'tools/pcore-run')
    if Path(pcore_bin).exists():
        print('\npcore-run --info')
        print(run([pcore_bin, '--info'], False).stdout.strip())
    print('\nsystemd units')
    print(run([
        'systemctl', 'show', *SERVICES, 'nvidia-powerd.service', 'nvidia-persistenced.service', 'irqbalance.service',
        '-p', 'Id', '-p', 'ActiveState', '-p', 'UnitFileState',
    ], False).stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)

    p_doc = sub.add_parser('doctor')
    p_doc.add_argument('--profile', choices=PROFILES, default='full')

    sub.add_parser('status')

    staging = sub.add_parser('stage')
    staging.add_argument('directory')
    staging.add_argument('--profile', choices=PROFILES, default='full')
    staging.add_argument('--with-isaac', action='store_true')

    installing = sub.add_parser('install')
    installing.add_argument('--apply', action='store_true')
    installing.add_argument('--accept-hardware-risk', action='store_true')
    installing.add_argument('--profile', choices=PROFILES, default='full')
    installing.add_argument('--with-isaac', action='store_true')

    sub.add_parser('uninstall')

    args = parser.parse_args()
    if args.action == 'doctor':
        return 0 if doctor(profile=args.profile) else 1
    if args.action == 'status':
        status()
    elif args.action == 'stage':
        stage(args.directory, profile=args.profile, with_isaac=args.with_isaac)
    elif args.action == 'install':
        install(args)
    elif args.action == 'uninstall':
        if os.geteuid() != 0:
            raise RuntimeError('Uninstall requires root')
        restore(json.loads(STATE.read_text()))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        print('ERROR:', error, file=sys.stderr)
        sys.exit(1)
