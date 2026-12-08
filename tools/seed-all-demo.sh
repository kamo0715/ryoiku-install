#!/usr/bin/env bash
# On existing LAN Docker only, run both seeds without copying files into the read-only image.
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
for file in seed-demo-students.py seed-demo-activities.py; do
  wget --https-only -O "$file.tmp" "https://raw.githubusercontent.com/kamo0715/ryoiku-install/main/tools/$file"
  test -s "$file.tmp"
  mv "$file.tmp" "$file"
done
# Pass scripts over stdin as one program: the fixture source is executed in its own namespace.
# No file write inside the app container, no secret output.
python3 - "$@" <<'PY' | sudo docker exec -i ryoiku-lan-test python3 -
import sys
from pathlib import Path
import argparse
p=argparse.ArgumentParser()
p.add_argument('--apply',action='store_true')
p.add_argument('--author')
a=p.parse_args()
f=Path('seed-demo-students.py').read_text()
g=Path('seed-demo-activities.py').read_text()
print("fixture_ns={'__name__':'fixture_module'}; exec("+repr(f)+",fixture_ns)")
print("activity_ns={'__name__':'activity_module'}; exec("+repr(g)+",activity_ns)")
print("fixture_ns['configure_lan']()")
print("fixture_ns['seed']("+repr(a.apply)+","+repr(a.author)+")")
print("activity_ns['seed'](fixture_ns['FIXTURES'],"+repr(a.apply)+","+repr(a.author)+")")
PY
