# Changelog

## 0.3.0 — 2026-12-29

> **给第一次看到本 Release 的用户（为什么会有这么多模块？）**
>
> 这不是一套“私人魔改系统”，而是把游戏本（尤其是 HP OMEN 17 `8A1A` 及 Intel 大小核 + NVIDIA 混合显卡笔记本）在 Linux 下**官方没适配、系统也不会报错、却一直在暗中吃掉算力与散热的 8 个常见缺陷**逐一补齐的模块化工具箱：
> 1. 官方 OMEN Gaming Hub 无 Linux 版 → 独显默认锁功耗跑不满 175W cTGP/PPAB（`omen-ctgp` + `omen-hardware`）；
> 2. 主线 `hp-wmi` 不开放风扇调速、原厂 BIOS 长训压不住温度，且 `8A1A` 写 `pwm1=0` 会触发副风扇 0 RPM 锁死 120s（`hp-wmi-omen` + 平滑双曲线/3°C 滞回/安全退出）；
> 3. Linux `thermald`/RAPL 默认偏保守，CPU 功耗边界未协同（`omen-hardware` 统一协调 PL1/PL2/EPP）；
> 4. 混合显卡切纯核显续航麻烦，且切完后 NVIDIA 相关 systemd 服务报错（`gpu-mode` + 纯核显 drop-in）；
> 5. 图形桌面占显存，切 TTY 关桌面训练又容易触发 RTD3 休眠导致 GPU 重锁（`train-mode` / `desktop-mode` + `nvidia-persistenced` 防重锁）；
> 6. Intel 12 代+ 大小核把训练线程和中断塞给慢 77% 的 E 核（`pcore-run` + `irqbalance` 排除 E 核）；
> 7. 开 VT-d/IOMMU 后默认 DMA 模式让 PCIe 4.0 x16 带宽暴跌 ~62%（`doctor` 自动提醒 + `iommu=pt` 恢复 `24~25.9 GB/s`）；
> 8. X11 150% 小数缩放 2× 超采样拖慢 3D/仿真（`gnome-temp-scale` + 可选 `--with-isaac`）。
>
> 所有组件均模块化可自选且支持一键无损回滚：HP OMEN `8A1A` 用默认 `--profile full`，**其他品牌 Intel+NVIDIA 笔记本可直接用 `--profile toolkit`（不装任何主板专属驱动）**。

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
