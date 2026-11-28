# Changelog

## 0.2.0 — 2026-11-28

- **Unified 5-into-1 architecture**: Replaced `omen-fan-control`, `omen-power-policy`,
  `omen-ctgp`, `omen-auto-fan`, and the systemd drop-in with a single daemon
  (`omen-hardware.service`, `/usr/local/libexec/omen-hardware`, `/etc/omen-hardware.json`).
- **Smooth dual-curve fan control**: Upgraded from binary MAX/AUTO (`0`/`2`) switching to
  calibrated continuous manual PWM (`pwm1_enable=1`, `100..255` -> ~1800..4700 RPM) with
  independent CPU/GPU curves, asymmetric EMA spike filtering, 3 C directional temperature
  hysteresis, fast-up/slow-down rate limiting, and AC/DC battery awareness.
- **8A1A Fan 2 stall protection**: Enforced `min_pwm >= 95` (default `100`) and safe
  shutdown/ExecStopPost sequence (`pwm1=150 -> pwm1_enable=1 -> pwm1_enable=2`), avoiding
  the `8A1A` WMI `0x2E [0,0]` 120-second Fan 2 `0 RPM` trap.
- **In-process NVML & lower overhead**: Replaced 2 s `nvidia-smi` subprocesses and 6 s
  `systemctl`/`busctl` forks with in-process `libnvidia-ml.so.1` (`ctypes`) and `/proc` PID
  checks; pure-iGPU and D3-suspended GPU states skip cleanly without waking the dGPU.
- **CTGP thermal hold debounce & `nvidia-powerd` fix**: Added 6 s hold / 4 s resume duration
  debounce on GPU `>88 C` / `<78 C`; updated `nvidia-powerd.service` template with pure-iGPU
  guard and `LogLevelMax=warning` to silence JPAC log floods.
- **Lean repository structure**: Removed obsolete `vendor/omen-fan-control/` snapshot,
  legacy patches, and redundant split docs (preserved in v0.1.0 Git history `ca44fdc`),
  keeping only live runtime code, DKMS modules, tests, licenses, and a single self-contained
  `README.md` (53 -> 24 files; staged install payload 36 -> 9 core files).
- **Installer, tests, and docs**: Updated `scripts/package.py`, expanded unit tests for
  curve/EMA/hysteresis/safety invariants, and rewrote `README.md` with empirical 8A1A
  calibration and 4-scheme benchmark findings.

## 0.1.0 — 2026-10-27

- Bundle the full locally modified Omen Fan Control tracked source tree and its
  upstream baseline/diffs, including GUI and kernel compatibility changes.
- Include the deployed HP8A1A-only CTGP/PPAB DKMS controller and thermal hold.
- Include coordinated CPU75/115W/EPP, dual-temperature fan, and systemd policies.
- Add read-only prerequisite checks, isolated staging, explicit installation,
  hashed backups, uninstall/partial-failure recovery, and tests.
- Document observed measurements, untested boot/suspend/stress scenarios,
  component licenses and the limits of legacy GUI integration.
