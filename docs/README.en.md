# OMEN Linux GPU Unleash — English Overview

A unified, board-scoped Linux thermal and power controller for **HP OMEN 17-ck1xxx (board `8A1A`)** with Intel i7-12800HX and RTX 3080 Ti Laptop GPU. This is not an official HP utility, an overclocking VBIOS, or a generic installer for all OMEN models.

## What Changed in v0.2.0

- **5-into-1 Unified Service**: Replaced the v0.1.0 multi-service chain (`omen-fan-control`, `omen-power-policy`, `omen-ctgp`, `omen-auto-fan`, plus drop-in) with a single daemon (`omen-hardware.service` + `/usr/local/libexec/omen-hardware` + `/etc/omen-hardware.json`).
- **True Smooth Dual-Curve Fan Control**: Calibrated hardware `pwm1_enable=1` + `pwm1` (`100..255` -> ~1800..4700 RPM on both fans) with independent CPU/GPU piecewise curves (`max(pwm_cpu, pwm_gpu)`), asymmetric EMA spike damping, 3 C directional temperature hysteresis (FanControl/ThinkPad style), fast ramp-up / gentle ramp-down rate limiting, and AC/DC battery offset.
- **8A1A Hardware Safety Fix**: Never writes `pwm1=0` (which stalls Fan 2 to 0 RPM for 120 seconds on board `8A1A` via WMI `0x2E [0,0]`). Both `finally` and `ExecStopPost` apply a safe mid-RPM fallback (`pwm1=150`, ~2700 RPM) before setting `pwm1_enable=2` so the EC hands back smoothly to firmware AUTO.
- **Zero-Subprocess NVML Polling & Pure-iGPU Support**: Reads GPU temperature in-process via `libnvidia-ml.so.1` (`ctypes`) only when the PCI runtime state is `active`, avoiding `nvidia-smi` fork storms, never waking a suspended dGPU, and skipping cleanly when NVIDIA is blacklisted. Includes an updated `nvidia-powerd.service` template (`LogLevelMax=warning`, skipped on pure iGPU).
- **CTGP Thermal Hold Debounce**: Preserves HP WMI `0x22` CTGP/PPAB unlocking under `profile=0x30` (150 W base + up to 25 W Dynamic Boost = 175 W max), with sustained `>88 C` (6 s) hold and `<78 C` (4 s) resume.
- **CPU Power Policy**: Maintains `PL1=75 W / PL2=115 W`, `balance_performance` EPP, and `thermald` upper-bound alignment while polling `/proc/<pid>` to avoid frequent `systemctl`/`busctl` forks.

## Quick Start

```bash
python3 scripts/package.py doctor
python3 scripts/package.py stage /tmp/omen-review
sudo python3 scripts/package.py install --apply --accept-hardware-risk
sudo python3 scripts/package.py status
sudo python3 scripts/package.py uninstall
```

Read [docs/INSTALL.md](INSTALL.md), [docs/ARCHITECTURE.md](ARCHITECTURE.md), and [docs/SAFETY.md](SAFETY.md) before installing. Do not run legacy GUI hardware overrides concurrently with `omen-hardware.service`.
