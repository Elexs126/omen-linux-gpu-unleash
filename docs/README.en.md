# OMEN Linux GPU Unleash — English overview

A source bundle for one verified configuration: HP OMEN 17-ck1xxx / board
**8A1A**, Intel i7-12800HX and RTX 3080 Ti Laptop GPU. This is not an official
HP controller, an overclocking BIOS, or a generic installer for all OMEN laptops.

It includes the user's complete tracked Omen Fan Control working tree (GUI,
CLI, assets, driver, local modifications), its installed DKMS configuration,
and the newly deployed CPU policy, dual-temperature fan daemon and CTGP-only
kernel module. Original notices and the upstream commit are preserved.

Runtime policy:

- CPU PL1 ceiling 75 W, PL2 115 W, balanced-performance EPP and full allowed
  frequency range. Thermald retains its ability to reduce power/frequency.
- Enable only CTGP/PPAB through HP WMI type 0x22. Preserve bytes 3/4 and the
  existing 0x30 thermal profile; no EC writes and no forced 0x31 profile.
- Maximum native fans at CPU >=78 C or GPU >=72 C. Restore firmware auto only
  after both are <=65 C for 20 seconds.
- Restore original CTGP flags above GPU 88 C; re-enable below 78 C. Restoring
  flags does not guarantee an exact 140 W GPU cap.
- Coordinated systemd services, local Secure Boot signing through DKMS, AC-only
  application, suspend/unload restoration and sensor-failure handling.

75/115 W is a user-selected configuration, not an independently verified OEM
combined-load rating. Independent CPU and GPU caps are not a measured shared
220 W system budget. The reported GPU target is 87 C; the package preserves
firmware defaults and does not guarantee a fixed temperature or sustained 175 W.

Use `python3 scripts/package.py doctor` and `stage /tmp/omen-review` first.
Installation is explicit and root-only:

```bash
sudo python3 scripts/package.py install --apply --accept-hardware-risk
sudo python3 scripts/package.py status
sudo python3 scripts/package.py uninstall
```

Read INSTALL.md and SAFETY.md. Installation does not fetch dependencies, flash
firmware, enroll/export keys, disable Secure Boot, or run a stress test. Do not
run the legacy GUI's direct hardware controls alongside the new daemon.
