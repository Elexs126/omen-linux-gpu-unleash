# Release validation — 0.1.0

Validation performed locally on 2026-10-27:

- 15 Python unittest cases: source parsing, exact vendored snapshot hashes,
  isolated staging, unique destinations, nonempty staging rejection, no-op plan,
  explicit installation opt-in, refusal to overwrite later user changes on
  uninstall, fan hysteresis/sensor-failure and actual thermal-hold expression,
  thermald controller bounds, GPU module's board scope and preserved bytes.
- Both kernel modules compiled against Linux 7.0.0-31-generic headers.
- A 36-file installation payload staged into an isolated directory and hashed.
- Shell syntax and systemd unit syntax checked.
- Release source scan passed: no private keys/tokens, personal home paths,
  GPU UUIDs, raw diagnostics, build artifacts or unexpected binaries.
- Full tracked fan snapshot matched its stored source hashes.

Compiler output noted matching GCC version strings but a compiler-name warning;
BTF was skipped because no vmlinux was available. These do not establish any
additional kernel/firmware compatibility.

The new generic installer/uninstaller has **not** been executed against the live
host. Staging/logic tests do not certify full recovery from DKMS failure, system
crashes or missing dependencies. The package's runtime components are snapshots
of the existing deployment; publishing did not replace/restart them.

GitHub Actions is configured for source tests and staging. No claim is made
about a remote CI result until GitHub actually runs it. Hardware validation is
limited to the cases described in README.md and SAFETY.md.
