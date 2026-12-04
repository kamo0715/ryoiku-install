#!/usr/bin/env python3
"""Build v2.26 Lolipop full and v2.25->v2.26 patch using tracked source.
No child records, secrets, DB or local .env files are ever packaged.
"""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import argparse
ROOT=Path(__file__).resolve().parent.parent
OVER=ROOT/'release-sources/v2.26'
FILES=[
    "_private/app/VERSION",
    "_private/app/static/curriculum_workflow.js",
    "_private/app/static/workspace.css",
    "_private/app/static/workspace.js",
    "_private/app/storage.py",
    "_private/app/templates/base.html",
    "_private/app/templates/child.html",
    "_private/app/templates/day_flow.html",
    "_private/app/templates/generate.html",
    "_private/app/templates/handoff.html",
    "_private/app/templates/home.html",
    "_private/app/templates/plan.html",
    "_private/app/templates/support_form.html",
    "static/curriculum_workflow.js",
    "static/workspace.css",
    "static/workspace.js"
]

def build(out:Path,base_archive:Path|None=None):
    overlays={'upload_to_domain_root/'+p:(OVER/p).read_bytes() for p in FILES}
    assert overlays['upload_to_domain_root/_private/app/VERSION'].strip()==b'2.26'
    assert b'data-section-nav' in overlays['upload_to_domain_root/_private/app/templates/child.html']
    assert b'workspace.css' in overlays['upload_to_domain_root/_private/app/templates/base.html']
    out.mkdir(parents=True,exist_ok=True)
    if base_archive is None:
        from build_v225_release import build as build_previous
        with TemporaryDirectory(prefix='ryoiku-v225-') as temp:
            build_previous(Path(temp))
            return build(out,Path(temp)/'ryoiku_lolipop_v2_25_ftp_full.zip')
    full=out/'ryoiku_lolipop_v2_26_ftp_full.zip'
    patch=out/'ryoiku_v2_25_to_v2_26_ftp_patch.zip'
    with ZipFile(base_archive) as original,ZipFile(full,'w',ZIP_DEFLATED,compresslevel=7) as target:
        if original.read('upload_to_domain_root/_private/app/VERSION').strip()!=b'2.25':
            raise SystemExit('Expected v2.25 base archive')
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
    (out/'RELEASE_NOTES.md').write_text("""# v2.26 — 職員向けの操作画面を再設計

- 利用者の画面を「今日の支援」「個別支援計画」「カリキュラム」「基本情報」に分離。
- 独立した引き継ぎ、複数活動生成、日別帳票、個別支援計画の下書き・PDF転記を維持。
- 管理者メニューを分離し、活動履歴を検索可能に。
- DBスキーマ・認証・匿名化・承認・帳票出力の処理は変更しません。
- Docker LAN版は架空データで検証。事前にDBと暗号鍵をバックアップしてください。
""",encoding='utf-8')
    for f in (full,patch):print(f.name,f.stat().st_size,sha256(f.read_bytes()).hexdigest())

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--base-archive',type=Path)
    args=parser.parse_args()
    build(args.out,args.base_archive)
