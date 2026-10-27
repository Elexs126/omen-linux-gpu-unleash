#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect, stage, install, and restore this board-scoped package.

No mutation without `install --apply --accept-hardware-risk` or explicit uninstall.
The staging path is useful for reviewing the exact payload without root/hardware.
"""
import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STATE = Path('/var/lib/omen-linux-gpu-unleash/install-state.json')
BACKUPS = Path('/var/backups/omen-linux-gpu-unleash')
SERVICES = ['omen-fan-control.service', 'omen-power-policy.service', 'omen-ctgp.service']
RELATED = SERVICES + ['omen-auto-fan.service', 'thermald.service', 'nvidia-powerd.service']
MODULES = [('hp-wmi-omen', '1.0', 'hp-wmi', 'kernel/hp-wmi-omen'),
           ('omen-ctgp', '1.0', 'omen_ctgp', 'kernel/omen-ctgp')]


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


def payload():
    pairs = []
    for name in ['omen-power-policy', 'omen-dual-fan', 'omen-hp-wmi-preflight', 'omen-fan-restore-auto']:
        pairs.append((REPO / 'src' / name, Path('/usr/local/libexec') / name, 0o755))
    pairs.append((REPO / 'src/omen-auto-fan', Path('/usr/local/bin/omen-auto-fan'), 0o755))
    for name in ['omen-power-policy.json', 'omen-dual-fan.json']:
        pairs.append((REPO / 'config' / name, Path('/etc') / name, 0o644))
    pairs.append((REPO / 'config/legacy-fan-config.json', Path('/etc/omen-fan-control/config.json'), 0o644))
    for name in ['omen-fan-control.service', 'omen-auto-fan.service', 'omen-power-policy.service', 'omen-ctgp.service']:
        pairs.append((REPO / 'systemd' / name, Path('/etc/systemd/system') / name, 0o644))
    pairs.append((REPO / 'systemd/dual-temperature.conf', Path('/etc/systemd/system/omen-fan-control.service.d/dual-temperature.conf'), 0o644))
    # Keep all original tracked fan-project files, including GUI, assets and history notes.
    for source in sorted((REPO / 'vendor/omen-fan-control').rglob('*')):
        if source.is_file():
            rel = source.relative_to(REPO / 'vendor/omen-fan-control')
            if '__pycache__' in rel.parts or rel.suffix == '.pyc':
                continue
            pairs.append((source, Path('/usr/local/lib/omen-fan-control') / rel, 0o755 if source.suffix == '.sh' else 0o644))
    for name, version, module, directory in MODULES:
        for filename in (['hp-wmi.c', 'Makefile', 'dkms.conf'] if name == 'hp-wmi-omen' else ['omen_ctgp.c', 'Makefile', 'dkms.conf']):
            pairs.append((REPO / directory / filename, Path('/usr/src') / f'{name}-{version}' / filename, 0o644))
    return pairs


def check_platform():
    vendor = Path('/sys/class/dmi/id/sys_vendor').read_text().strip()
    board = Path('/sys/class/dmi/id/board_name').read_text().strip()
    if vendor != 'HP' or board != '8A1A':
        raise RuntimeError(f'Unsupported hardware: {vendor} board {board}; only HP 8A1A is allowed')
    if not platform.release().startswith('7.'):
        raise RuntimeError('This snapshot is qualified for Linux 7.x only; no --force override')


def doctor():
    checks = []
    try:
        check_platform()
        checks.append(('board/kernel scope', True, 'HP 8A1A, Linux 7.x'))
    except (OSError, RuntimeError) as exc:
        checks.append(('board/kernel scope', False, str(exc)))
    for binary in ['python3', 'systemctl', 'systemd-analyze', 'busctl', 'nvidia-smi', 'nvidia-powerd', 'thermald', 'dkms', 'make', 'gcc', 'modprobe', 'depmod']:
        checks.append((binary, shutil.which(binary) is not None, shutil.which(binary)))
    checks.append(('kernel headers', (Path('/lib/modules') / platform.release() / 'build/Makefile').exists(), platform.release()))
    pstate = Path('/sys/devices/system/cpu/intel_pstate/status')
    checks.append(('active intel_pstate', pstate.exists() and pstate.read_text().strip() == 'active', 'required'))
    if shutil.which('nvidia-smi'):
        r = run(['nvidia-smi', '--query-gpu=name,power.max_limit,temperature.gpu', '--format=csv,noheader'], check=False)
        checks.append(('NVIDIA access', r.returncode == 0, r.stdout.strip() or r.stderr.strip()))
    print(json.dumps(checks, indent=2))
    print('Read-only check. Does not certify cooling, firmware compatibility, Secure Boot enrollment, or sustained 175W.')
    return all(ok for _, ok, _ in checks)


def stage(destination):
    destination = Path(destination).resolve()
    if destination == Path('/') or destination == REPO or REPO in destination.parents and destination.name == '.git':
        raise RuntimeError('Invalid staging destination')
    if destination.exists() and any(destination.iterdir()):
        raise RuntimeError('Staging destination must be empty')
    manifest = []
    for source, target, mode in payload():
        dest = destination / target.relative_to('/')
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        dest.chmod(mode)
        manifest.append({'target': str(target), 'sha256': digest(dest), 'mode': oct(mode)})
    # Driver-provided nvidia-powerd.service is preferred. This is the fallback template.
    fallback = destination / 'optional/nvidia-powerd.service'
    fallback.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REPO / 'systemd/nvidia-powerd.service', fallback)
    atomic_json(destination / 'payload-manifest.json', manifest)
    print(f'Staged {len(manifest)} files in {destination}; no system service or hardware was changed.')


def unit_state(unit):
    return {'enabled': run(['systemctl', 'is-enabled', unit], False).stdout.strip(),
            'active': run(['systemctl', 'is-active', unit], False).stdout.strip()}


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
    result['max_perf_pct'] = Path('/sys/devices/system/cpu/intel_pstate/max_perf_pct').read_text().strip()
    return result


def verify_existing_modules():
    result = []
    for name, version, module, directory in MODULES:
        state = run(['dkms', 'status', '-m', name, '-v', version], False).stdout.strip()
        existing = bool(state)
        dest = Path('/usr/src') / f'{name}-{version}'
        for source, target, mode in payload():
            if dest in target.parents and target.exists() and digest(source) != digest(target):
                raise RuntimeError(f'Existing same-version driver differs: {target}. Preserve/review it before installing.')
        result.append({'name': name, 'version': version, 'module': module, 'existing': existing, 'status': state})
    return result


def install(args):
    if not args.apply:
        print('Installation plan only. Run doctor; use stage DIR to inspect all files.')
        print('Board: HP 8A1A only. CPU75/115W + balanced-performance; dual-temperature fans; CTGP-only DKMS.')
        print('Will back up existing files/services, register two DKMS packages, then enable three coordinated units.')
        print('To install deliberately: sudo python3 scripts/package.py install --apply --accept-hardware-risk')
        return
    if not args.accept_hardware_risk:
        raise RuntimeError('Installation requires --accept-hardware-risk; read README and docs/SAFETY.md')
    if os.geteuid() != 0:
        raise RuntimeError('Live installation requires root')
    if STATE.exists():
        raise RuntimeError('An install record already exists; use status/uninstall before replacing this release')
    check_platform()
    if not doctor():
        raise RuntimeError('Prerequisite check failed')
    secure_boot_preflight()
    modules = verify_existing_modules()
    if any(unit_state(s)['enabled'] == 'masked' for s in RELATED):
        raise RuntimeError('A required or conflicting service is masked; review it manually')
    files = payload()
    vendor_powerd = run(['systemctl', 'show', 'nvidia-powerd.service', '-p', 'LoadState', '--value'], False).stdout.strip()
    if vendor_powerd == 'not-found':
        files.append((REPO / 'systemd/nvidia-powerd.service', Path('/etc/systemd/system/nvidia-powerd.service'), 0o644))
    for _, target, _ in files:
        if target.is_symlink():
            raise RuntimeError(f'Refuse to replace symlink {target}; migrate that path explicitly first')
    backup = BACKUPS / time.strftime('%Y%m%d-%H%M%S')
    backup.mkdir(parents=True, mode=0o700, exist_ok=False)
    state = {'version': (REPO / 'VERSION').read_text().strip(), 'phase': 'preparing', 'backup': str(backup),
             'services': {s: unit_state(s) for s in RELATED}, 'runtime': runtime_state(), 'modules': modules, 'files': []}
    atomic_json(STATE, state)
    try:
        run(['systemctl', 'stop', *SERVICES, 'omen-auto-fan.service'], False)
        run(['systemctl', 'disable', 'omen-auto-fan.service'], False)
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
        for mod in modules:
            if not mod['existing']:
                run(['dkms', 'add', '-m', mod['name'], '-v', mod['version']])
            if mod['existing'] and (platform.release() not in mod['status'] or ': installed' not in mod['status']):
                raise RuntimeError('Existing DKMS registration is not installed for this kernel; build it separately before installing this bundle')
            if not mod['existing']:
                run(['dkms', 'build', '-m', mod['name'], '-v', mod['version'], '-k', platform.release()])
                run(['dkms', 'install', '-m', mod['name'], '-v', mod['version'], '-k', platform.release()])
        run(['systemd-analyze', 'verify', '/etc/systemd/system/omen-fan-control.service',
             '/etc/systemd/system/omen-power-policy.service', '/etc/systemd/system/omen-ctgp.service'])
        run(['systemctl', 'daemon-reload'])
        run(['systemctl', 'enable', '--now', 'thermald.service', 'nvidia-powerd.service'])
        run(['systemctl', 'enable', '--now', 'omen-fan-control.service'])
        run(['systemctl', 'enable', '--now', 'omen-power-policy.service'])
        run(['systemctl', 'enable', '--now', 'omen-ctgp.service'])
        for unit in SERVICES:
            run(['systemctl', 'is-active', unit])
        state['phase'] = 'active'
        atomic_json(STATE, state)
        print('Installed. No reboot, stress test, BIOS flash or Secure Boot key export was performed.')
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
    if not force:
        for entry in state['files']:
            p = Path(entry['path'])
            if p.exists() and (p.is_symlink() or digest(p) != entry['sha256']):
                raise RuntimeError(f'Installed file changed; preserve and review it before rollback: {p}')
    run(['systemctl', 'disable', '--now', 'omen-ctgp.service', 'omen-power-policy.service'], False)
    run(['systemctl', 'stop', 'omen-fan-control.service'], False)
    if Path('/sys/module/omen_ctgp').exists():
        run(['modprobe', '-r', 'omen_ctgp'])
    new_hp = any(m['name'] == 'hp-wmi-omen' and not m['existing'] for m in state['modules'])
    if new_hp and Path('/sys/module/hp_wmi').exists():
        run(['modprobe', '-r', 'hp_wmi'])
    for mod in reversed(state['modules']):
        if not mod['existing']:
            registered = run(['dkms', 'status', '-m', mod['name'], '-v', mod['version']], False)
            if registered.stdout.strip():
                run(['dkms', 'remove', '-m', mod['name'], '-v', mod['version'], '--all'])
    for entry in reversed(state['files']):
        target = Path(entry['path'])
        if entry['existed']:
            shutil.copy2(backup / target.relative_to('/'), target)
            os.chown(target, entry['uid'], entry['gid'])
            target.chmod(entry['mode'])
        elif target.exists():
            target.unlink()
    for mod in state['modules']:
        if not mod['existing']:
            directory = Path('/usr/src') / f"{mod['name']}-{mod['version']}"
            try:
                directory.rmdir()
            except OSError:
                pass
    if new_hp:
        run(['depmod', '-a'])
        run(['modprobe', 'hp_wmi'])
    run(['systemctl', 'daemon-reload'])
    # Reset runtime-only thermald cdev changes; normal original daemon protection resumes.
    if state['services']['thermald.service']['active'] == 'active':
        run(['systemctl', 'restart', 'thermald.service'])
    for unit, old in state['services'].items():
        if old['enabled'] in ('enabled', 'enabled-runtime'):
            run(['systemctl', 'enable', unit], False)
        elif old['enabled'] not in ('static', 'indirect', 'alias'):
            run(['systemctl', 'disable', unit], False)
        run(['systemctl', 'start' if old['active'] == 'active' else 'stop', unit], False)
    rt = state['runtime']
    for path, values in rt['rapl'].items():
        for index, value in enumerate(values):
            p = Path(path) / f'constraint_{index}_power_limit_uw'
            if p.exists():
                p.write_text(str(value) + '\n')
    for path, values in rt['policies'].items():
        for name, value in values.items():
            p = Path(path) / name
            if p.exists():
                p.write_text(value + '\n')
    Path('/sys/devices/system/cpu/intel_pstate/max_perf_pct').write_text(rt['max_perf_pct'] + '\n')
    atomic_json(backup / 'completed-install-record.json', state)
    STATE.unlink(missing_ok=True)
    print('Restored previous files and requested service states; backup retained at', backup)
    print('Runtime values were restored once; the original daemons may adjust them afterward.')


def status():
    for path in ['/run/omen-power-policy/status.json', '/run/omen-dual-fan/status.json',
                 '/sys/module/omen_ctgp/parameters/status']:
        print('\n' + path)
        try:
            print(Path(path).read_text())
        except OSError as exc:
            print(str(exc))
    print(run(['systemctl', 'show', *SERVICES, '-p', 'Id', '-p', 'ActiveState', '-p', 'UnitFileState'], False).stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('doctor')
    sub.add_parser('status')
    staging = sub.add_parser('stage')
    staging.add_argument('directory')
    installing = sub.add_parser('install')
    installing.add_argument('--apply', action='store_true')
    installing.add_argument('--accept-hardware-risk', action='store_true')
    sub.add_parser('uninstall')
    args = parser.parse_args()
    if args.action == 'doctor':
        return 0 if doctor() else 1
    if args.action == 'status':
        status()
    elif args.action == 'stage':
        stage(args.directory)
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
