# Third-party attribution

## Omen Fan Control

- Author / upstream: arfelious, https://github.com/arfelious/omen-fan-control
- Snapshot baseline: `db3193f2029e7ecb31c2a71a2e03190fa255c90e`.
- Project license: GPL-3.0-or-later; full original `LICENSE.md` retained.
- `vendor/omen-fan-control/` contains the complete tracked local working-tree
  snapshot, including GUI, CLI, fan-curve widget, assets, driver source and hooks.
- `patches/local-fan-project.patch` records the locally modified Makefile and
  fallback fan-speed calibration against that baseline.
- This package does not claim that upstream authored or endorsed the new CPU
  budget controller, dual-temperature service, or CTGP module.

## HP WMI driver

`hp-wmi.c` is derived from the Linux HP WMI driver and the above fan-control
project. Its SPDX identifier is GPL-2.0-or-later. Existing author notices for
Matthew Garrett, Anssi Hannula, Bernhard Rosenkraenzer, Dmitry Torokhov, and
other contributions remain in source. See the original fan project's README
for its additional acknowledgments (including alou-S/omen-fan).

## External runtime dependencies

NVIDIA's installed Linux driver, `nvidia-smi`, `nvidia-powerd`, Intel thermald,
Linux, DKMS, systemd, Python, click, and optional PyQt6 are dependencies. Their
binaries, NVIDIA firmware blobs, personal Secure Boot keys and credentials are
**not** redistributed in this repository. Install dependencies from your
operating system's repositories and review their respective licenses.

## Local integration

Local integration and packaging: Elexs126, 2026. New integration files are
licensed as described in the root LICENSE. Existing code is not relabeled as
original work. GPL licenses grant no warranty of hardware compatibility.
