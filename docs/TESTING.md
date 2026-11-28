# Release Validation — 0.2.0

Validation performed locally on HP OMEN 17-ck1xxx (board `8A1A`, Ubuntu 24.04.5 LTS, Linux `7.0.0-44-generic`, NVIDIA `595.99.02`):

## Automated Checks
- Unit test suite (`tests/test_package.py` + `tests/test_policies.py`): validates unified payload staging, hash manifest integrity, uninstall modification guard, config schema and `min_pwm` floor guard, piecewise linear curve interpolation, 47-step PWM quantization, asymmetric EMA spike damping and emergency bypass, 3 C directional temperature hysteresis, safe exit unit definitions (no `pwm1=0`), `omen_ctgp.c` board scope, and `CpuPowerManager._configure_thermald`.
- Isolated staging check (`python3 scripts/package.py stage /tmp/omen-stage`) and source hygiene check (`python3 scripts/check_release.py`).

## Live Hardware Benchmarks (2026-11-28)
1. **PWM-to-RPM Steady-State Calibration (`pwm1_enable=1`)**:
   - Verified linear synchronized dual-fan control across `pwm1 = 100..255` (`1784/1764` to `4687/4707 RPM`), matching `pwm1_enable=0` MAX speed with zero WMI errors.
   - Confirmed hardware trap on `8A1A`: writing `pwm1=0` via WMI `0x2E` stalls Fan 2 to `0 RPM` for 120 s; verified safe exit sequence (`pwm1=150 -> pwm1_enable=1 -> pwm1_enable=2`) holds both fans at ~2705/2715 RPM until EC cleanly reverts to BIOS AUTO at 120 s.
2. **4-Way Thermal Algorithm Head-to-Head (64 s DL/RL Workload from Equal Baseline)**:
   - Compared native HP BIOS AUTO (`0x30`, after 125 s clean EC handoff), ThinkPad/NBFC hysteresis steps, Apple/Steam Deck PI + power feedforward, and FanControl/CoolerControl EWMA curve.
   - Final v0.2.0 hybrid (asymmetric EMA + 3 C directional hysteresis + quieter mid-low GPU curve) verified live:
     - 3 s 16-core 85 C CPU burst damped to `62.8 C` EMA (+200 RPM only, no jet-engine ramp);
     - Fluctuating RL dip test achieved **0 RPM reversals** during dip phase;
     - Sustained 160-170 W GPU training and ~200 W combined CPU+GPU burn ran with zero GPU thermal slowdown (`0x20`) at full fan speed.
3. **Runtime Overhead & Cleanliness**:
   - In-process NVML (`libnvidia-ml.so.1`) + low-frequency `thermald` PID check reduced daemon CPU usage to ~0.5% steady-state; `nvidia-powerd.service` with `LogLevelMax=warning` produced 0 error spam under load.
