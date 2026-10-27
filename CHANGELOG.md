# Changelog

## 0.1.0 — 2026-10-27

- Bundle the full locally modified Omen Fan Control tracked source tree and its
  upstream baseline/diffs, including GUI and kernel compatibility changes.
- Include the deployed HP8A1A-only CTGP/PPAB DKMS controller and thermal hold.
- Include coordinated CPU75/115W/EPP, dual-temperature fan, and systemd policies.
- Add read-only prerequisite checks, isolated staging, explicit installation,
  hashed backups, uninstall/partial-failure recovery, and tests.
- Document observed measurements, untested boot/suspend/stress scenarios,
  component licenses and the limits of legacy GUI integration.
