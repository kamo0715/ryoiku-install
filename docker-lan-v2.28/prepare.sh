#!/usr/bin/env bash
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ -f upload_to_domain_root/_private/app/VERSION && -d upload_to_domain_root/_private/vendor ]] && [[ "$(tr -d '\r\n' < upload_to_domain_root/_private/app/VERSION)" == 2.28 ]]; then
  echo 'Prepared v2.28 source already exists.'
  exit 0
fi
root="$(cd .. && pwd)"
python3 "$root/tools/assemble-v2.20.py"
python3 "$root/scripts/build_v228_release.py" --out "$root/dist/v2.28"
SOURCE="$root/dist/v2.28/ryoiku_lolipop_v2_28_ftp_full.zip" python3 - <<'PY'
from pathlib import Path
import os,zipfile
with zipfile.ZipFile(os.environ['SOURCE']) as z:
    members=[m for m in z.infolist() if m.filename.startswith('upload_to_domain_root/')]
    for m in members:
        p=Path(m.filename)
        if p.is_absolute() or '..' in p.parts or ((m.external_attr>>16)&0o170000)==0o120000:
            raise SystemExit('Unsafe archive entry')
    z.extractall('.',members)
assert Path('upload_to_domain_root/_private/app/VERSION').read_text().strip()=='2.28'
PY
