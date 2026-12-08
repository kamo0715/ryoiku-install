#!/usr/bin/env python3
"""Build v2.31 Lolipop full and v2.30->v2.31 patch using tracked source.
No child records, secrets, DB or local .env files are ever packaged.
"""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import argparse
ROOT=Path(__file__).resolve().parent.parent
OVER=ROOT/'release-sources/v2.31'
FILES=["_private/app/VERSION","_private/app/static/clarity-v231.css","_private/app/static/clarity-v231.js","_private/app/static/curriculum_workflow.js","_private/app/templates/base.html","_private/app/templates/child.html","_private/app/templates/child_form.html","_private/app/templates/day_flow.html","_private/app/templates/generate.html","_private/app/templates/home.html","_private/app/templates/support_form.html","static/clarity-v231.css","static/clarity-v231.js","static/curriculum_workflow.js"]

def build(out:Path,base_archive:Path|None=None):
    overlays={'upload_to_domain_root/'+p:(OVER/p).read_bytes() for p in FILES}
    assert overlays['upload_to_domain_root/_private/app/VERSION'].strip()==b'2.31'
    assert b'clarity-v231.css' in overlays['upload_to_domain_root/_private/app/templates/base.html']
    out.mkdir(parents=True,exist_ok=True)
    if base_archive is None:
        from build_v230_release import build as build_previous
        with TemporaryDirectory(prefix='ryoiku-v230-') as temp:
            build_previous(Path(temp))
            return build(out,Path(temp)/'ryoiku_lolipop_v2_30_ftp_full.zip')
    full=out/'ryoiku_lolipop_v2_31_ftp_full.zip'
    patch=out/'ryoiku_v2_30_to_v2_31_ftp_patch.zip'
    with ZipFile(base_archive) as original,ZipFile(full,'w',ZIP_DEFLATED,compresslevel=7) as target:
        if original.read('upload_to_domain_root/_private/app/VERSION').strip()!=b'2.30':
            raise SystemExit('Expected v2.30 base archive')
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
    (out/'RELEASE_NOTES.md').write_text("""# v2.31 — 職員向けの操作画面改善
- 利用者の支援メニューから、1件作成・複数作成・日別予定・引き継ぎを直接選択。
- 活動の初期画面を1件作成に変更。時間の選択ボタン、手順案内、読みやすい配色。
- 端末のライト・ダーク設定に自動追従。既存の入力復帰、匿名化、権限、データ保存、帳票を維持。
""",encoding='utf-8')
    for f in (full,patch):print(f.name,f.stat().st_size,sha256(f.read_bytes()).hexdigest())

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--base-archive',type=Path)
    args=parser.parse_args()
    build(args.out,args.base_archive)
