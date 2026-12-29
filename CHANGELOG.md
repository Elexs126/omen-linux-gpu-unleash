# Changelog

## 0.3.0 — 2026-12-29

- **Mode Switch #1 — GPU Power Mode (`tools/gpu-mode`)**:
  - Added one-click hybrid GPU mode switcher between full dedicated GPU (`work`), pure iGPU
    power-saving (`eco`), and PRIME `on-demand`, with both CLI and Zenity GUI (`--gui`) support.
  - Added smart `sudo` / `pkexec` privilege escalation for graphical `.desktop` launchers so
    non-NOPASSWD Ubuntu users get a native Polkit password prompt.
  - Added custom 512×512 `gpu-mode-eco.png` and `gpu-mode-work.png` desktop icons, sanitized
    `.desktop` launchers, and `nvidia-cdi-refresh.{service,path}.d/10-skip-when-igpu.conf`
    drop-ins so pure-iGPU mode produces zero NVIDIA Container Toolkit errors.
  - Enhanced `gpu-mode status` to report live GPU power/limit/temp/P-state/persistence mode,
    `omen_ctgp` state, and optional third-party `gpu_unlock` module presence.
- **Mode Switch #2 — Headless Pure-Compute Mode (`tools/train-mode.sh`)**:
  - Added `train-mode` / `desktop-mode` helpers (auto-loaded in interactive bash login shells
    via `/etc/profile.d/omen-train-mode.sh`) to shut down `display-manager` from TTY3, reclaim
    100% of VRAM/GPU cycles, and restore the graphical login screen afterward.
  - Added RTD3 D3cold anti-relock protection (ensures `nvidia-persistenced` is running and
    temporarily forces PCI `power/control=on`, restoring original state in `desktop-mode`),
    double `chvt` VT focus retention, dynamic P-core thread detection, and pure-ASCII TTY output.
- **CPU / GPU / PCIe System Compute Tuning**:
  - Added `tools/pcore-run`: automatic Intel hybrid P-core affinity (`taskset`) and physical
    P-core `OMP/MKL/OPENBLAS` thread launcher via `/sys/devices/cpu_core/cpus`, with graceful
    homogeneous CPU fallback and `--info` topology/irqbalance advisor.
  - Added `systemd/nvidia-persistenced.service.d/99-persistence-mode.conf` (pure-iGPU safe)
    and `tuning/99-compute-opt.conf` (`vm.swappiness=10`, `fs.inotify.max_user_watches=524288`),
    plus reference `tuning/nvidia-kms-suspend.conf`.
  - Added `tools/gnome-temp-scale` (Mutter D-Bus `method=1` temporary 100% native display scale
    switcher without modifying `monitors.xml`).
  - Documented GRUB `iommu=pt` (+62% PCIe 4.0 x16 DMA bandwidth recovery, 24.0–25.9 GB/s),
    `irqbalance` E-core exclusion, and NVIDIA `620.xx` / Kernel `7.0.0-56` empirical benchmarks.
- **Optional Robotics/Sim Compute Launchers (`extras/isaac-perf/`)**:
  - Added generalized, zero-modification `isaac-sim-fast`, `isaac-lab-fast`, and
    `isaac-sim-warmup` launchers (installable via `--with-isaac`) with automatic P-core
    detection, temporary 100% scale with multi-instance lock & crash self-heal, and shader warmup.
- **Modular Installer Profiles & Automated GitHub Releases**:
  - Upgraded `scripts/package.py` with `--profile full|core|toolkit` and `--with-isaac`, so
    other Intel + NVIDIA hybrid Linux laptops can install the board-agnostic toolkit cleanly
    while keeping `HP 8A1A + Linux 7.x` strictly enforced for `core`/`full`.
  - Upgraded `doctor` with non-blocking advisory checks (`iommu=pt`, `irqbalance` E-core ban,
    GPU persistence mode, `prime-select`/`zenity`, compute sysctl).
  - Added `.github/workflows/release.yml` for automated verified tarball + SHA256SUMS GitHub
    Releases on `v*` tags, expanded `scripts/check_release.py`, and added `tests/test_tools.py`.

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
