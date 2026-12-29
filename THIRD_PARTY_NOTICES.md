# Third-Party Attribution

## HP WMI Driver (`kernel/hp-wmi-omen/`)

- Derived from the Linux kernel `hp-wmi` driver and the community fork
  [arfelious/omen-fan-control](https://github.com/arfelious/omen-fan-control)
  (baseline commit `db3193f2029e7ecb31c2a71a2e03190fa255c90e`).
- Local adjustments carried in `kernel/hp-wmi-omen/`:
  1. `OMEN_MAX_RPM` fallback calibrated from `60` to `47` (matching board `8A1A` 4700 RPM hardware ceiling);
  2. `Makefile` prefers the target kernel's `platform_profile.h` headers;
  3. `dkms.conf` scoped to Linux `7.x`.
- License: `GPL-2.0-or-later`. Existing author notices (Matthew Garrett,
  Anssi Hannula, Bernhard Rosenkraenzer, Dmitry Torokhov, and community contributors)
  are preserved intact inside `kernel/hp-wmi-omen/hp-wmi.c`.
- Historical full GUI/CLI snapshot of v0.1.0 remains accessible in Git history (`ca44fdc`).

## External Runtime Dependencies & Optional Integrations

NVIDIA's proprietary/open Linux driver (`libnvidia-ml.so.1`, `nvidia-powerd`,
`nvidia-persistenced`), NVIDIA Container Toolkit (`nvidia-cdi-refresh`),
`nvidia-prime` (`prime-select`), `zenity`, `irqbalance`, Intel `thermald`,
GNOME Mutter D-Bus (`org.gnome.Mutter.DisplayConfig`), NVIDIA Isaac Sim / IsaacLab,
Linux kernel headers, DKMS, systemd, and Python 3 are external OS or user-installed
dependencies and are not redistributed in this repository.

Optional third-party kernel modules such as `gpu_unlock` are detected read-only by
`gpu-mode status` if installed by the user and are not bundled or redistributed here.
