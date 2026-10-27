#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Source-tree release hygiene: no personal machine paths, secrets or build output."""
import re
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
files = subprocess.check_output(['git', '-C', str(root), 'ls-files', '--cached', '--others', '--exclude-standard', '-z']).decode().split('\0')
issues = []
patterns = [re.compile(r'/home/[A-Za-z0-9_.-]+/'),
            re.compile(r'gh[pousr]_[A-Za-z0-9]{20,}'),
            re.compile(r'github_pat_[A-Za-z0-9_]{20,}'),
            re.compile(r'AKIA[0-9A-Z]{16}'),
            re.compile('-' * 5 + r'BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY'),
            re.compile(r'GPU-[0-9a-f]{8}-[0-9a-f-]{20,}')]
for rel in filter(None, files):
    path = root / rel
    if path.is_symlink():
        issues.append(rel + ': unexpected symlink')
        continue
    if path.suffix.lower() in {'.priv', '.key', '.pem', '.der', '.ko', '.o', '.pyc'}:
        issues.append(rel + ': forbidden key/build extension')
    data = path.read_bytes()
    if b'\0' in data:
        if rel != 'vendor/omen-fan-control/assets/logo.png':
            issues.append(rel + ': unexpected binary')
        continue
    text = data.decode('utf-8', errors='replace')
    for pattern in patterns:
        if pattern.search(text):
            issues.append(rel + ': possible sensitive content (' + pattern.pattern + ')')
if issues:
    raise SystemExit('\n'.join(issues))
print('Release hygiene passed:', len([f for f in files if f]), 'source files examined.')
