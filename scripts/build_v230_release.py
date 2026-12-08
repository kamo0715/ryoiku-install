#!/usr/bin/env python3
"""Build v2.30 Lolipop full and v2.29->v2.30 patch using tracked source.
No child records, secrets, DB or local .env files are ever packaged.
"""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import argparse
ROOT=Path(__file__).resolve().parent.parent
OVER=ROOT/'release-sources/v2.30'
FILES=["_private/app/VERSION","_private/app/app.py","_private/app/static/day_flow_multi.js","_private/app/templates/day_flow.html","_private/app/templates/message.html","_private/app/templates/plan_edit.html","static/day_flow_multi.js","static/day_flow_multi.css","_private/app/static/day_flow_multi.css"]

def build(out:Path,base_archive:Path|None=None):
    overlays={'upload_to_domain_root/'+p:(OVER/p).read_bytes() for p in FILES}
    assert overlays['upload_to_domain_root/_private/app/VERSION'].strip()==b'2.30'
    assert b'recovery_values' in overlays['upload_to_domain_root/_private/app/templates/day_flow.html']
    out.mkdir(parents=True,exist_ok=True)
    if base_archive is None:
        from build_v229_release import build as build_previous
        with TemporaryDirectory(prefix='ryoiku-v229-') as temp:
            build_previous(Path(temp))
            return build(out,Path(temp)/'ryoiku_lolipop_v2_29_ftp_full.zip')
    full=out/'ryoiku_lolipop_v2_30_ftp_full.zip'
    patch=out/'ryoiku_v2_29_to_v2_30_ftp_patch.zip'
    with ZipFile(base_archive) as original,ZipFile(full,'w',ZIP_DEFLATED,compresslevel=7) as target:
        if original.read('upload_to_domain_root/_private/app/VERSION').strip()!=b'2.29':
            raise SystemExit('Expected v2.29 base archive')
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
    (out/'RELEASE_NOTES.md').write_text("""# v2.30 — エラー時の入力画面復帰
- 日別帳票出力時のエラーで、元の編集画面と入力内容を再表示。
- 支援計画の原文確認・活動編集・利用者情報編集の復帰改善。
- DBスキーマ・認証・匿名化・承認制限は維持。
""",encoding='utf-8')
    for f in (full,patch):print(f.name,f.stat().st_size,sha256(f.read_bytes()).hexdigest())

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--base-archive',type=Path)
    args=parser.parse_args()
    build(args.out,args.base_archive)
