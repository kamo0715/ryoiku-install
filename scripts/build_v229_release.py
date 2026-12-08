#!/usr/bin/env python3
"""Build v2.29 Lolipop full and v2.28->v2.29 patch using tracked source.
No child records, secrets, DB or local .env files are ever packaged.
"""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import argparse
ROOT=Path(__file__).resolve().parent.parent
OVER=ROOT/'release-sources/v2.29'
FILES=["_private/app/VERSION","_private/app/app.py","_private/app/templates/child.html","_private/app/templates/demo_day_flow.html"]

def build(out:Path,base_archive:Path|None=None):
    overlays={'upload_to_domain_root/'+p:(OVER/p).read_bytes() for p in FILES}
    assert overlays['upload_to_domain_root/_private/app/VERSION'].strip()==b'2.29'
    assert b'demo_day_flow_page' in overlays['upload_to_domain_root/_private/app/app.py']
    out.mkdir(parents=True,exist_ok=True)
    if base_archive is None:
        from build_v228_release import build as build_previous
        with TemporaryDirectory(prefix='ryoiku-v228-') as temp:
            build_previous(Path(temp))
            return build(out,Path(temp)/'ryoiku_lolipop_v2_28_ftp_full.zip')
    full=out/'ryoiku_lolipop_v2_29_ftp_full.zip'
    patch=out/'ryoiku_v2_28_to_v2_29_ftp_patch.zip'
    with ZipFile(base_archive) as original,ZipFile(full,'w',ZIP_DEFLATED,compresslevel=7) as target:
        if original.read('upload_to_domain_root/_private/app/VERSION').strip()!=b'2.28':
            raise SystemExit('Expected v2.28 base archive')
        present=set()
        for info in original.infolist():
            present.add(info.filename)
            target.writestr(info,overlays.get(info.filename,original.read(info)))
        for name,value in sorted(overlays.items()):
            if name not in present:target.writestr(name,value)
    with ZipFile(patch,'w',ZIP_DEFLATED,compresslevel=9) as target:
        for name,value in sorted(overlays.items()):
            target.writestr(name.removeprefix('upload_to_domain_root/'),value)
    for path in (full,patch):
        with ZipFile(path) as z:
            if z.testzip():raise SystemExit(f'Broken ZIP: {path}')
            for name,value in overlays.items():
                target=name if path==full else name.removeprefix('upload_to_domain_root/')
                if z.read(target)!=value:raise SystemExit(f'Version source mismatch: {name}')
    (out/'SHA256SUMS.txt').write_text(''.join(
        f'{sha256(p.read_bytes()).hexdigest()}  {p.name}\n' for p in (full,patch)))
    (out/'RELEASE_NOTES.md').write_text("""# v2.29 — 架空の完成済み予定の表示
- デモ10人の活動・予定登録用スクリプトと再表示画面。
- DBスキーマ変更なし。通常の承認・匿名化・個別支援計画のみの下書きは維持。
- 外部AI送信・実施記録・関係機関用出力は行わない。
""",encoding='utf-8')
    for f in (full,patch):print(f.name,f.stat().st_size,sha256(f.read_bytes()).hexdigest())

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--base-archive',type=Path)
    args=parser.parse_args()
    build(args.out,args.base_archive)
