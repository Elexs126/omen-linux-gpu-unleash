# Contributing

Keep hardware-enabling changes narrow and auditable. Do not add board IDs only
because a model name looks similar. Document firmware replies and preserve
rollback paths and temperature bytes. Never include private keys or binary
firmware in a change.

Run Python tests and staging validation, then build the affected kernel module
against supported headers. Unit tests cannot establish firmware safety; report
which hardware operations were actually performed and which were not.

Retain original notices and update provenance when changing vendored files.
Keep `vendor/omen-fan-control/` as a traceable local snapshot; integration code
and later changes belong in clearly documented commits/patches.
