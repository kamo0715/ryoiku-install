#!/usr/bin/env python3
"""Build v2.32 Lolipop full and v2.31->v2.32 patch using tracked source.
No child records, secrets, DB or local .env files are ever packaged.
"""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import argparse
ROOT=Path(__file__).resolve().parent.parent
OVER=ROOT/'release-sources/v2.32'
FILES=["_private/app/VERSION","_private/app/static/guided-v232.css","_private/app/static/guided-v232.js","_private/app/templates/base.html","_private/app/templates/child.html","_private/app/templates/day_flow.html","_private/app/templates/generate.html","_private/app/templates/home.html","static/guided-v232.css","static/guided-v232.js"]

def build(out:Path,base_archive:Path|None=None):
    overlays={'upload_to_domain_root/'+p:(OVER/p).read_bytes() for p in FILES}
    assert overlays['upload_to_domain_root/_private/app/VERSION'].strip()==b'2.32'
    assert b'guided-v232.js' in overlays['upload_to_domain_root/_private/app/templates/base.html']
    out.mkdir(parents=True,exist_ok=True)
    if base_archive is None:
        from build_v231_release import build as build_previous
        with TemporaryDirectory(prefix='ryoiku-v231-') as temp:
            build_previous(Path(temp))
            return build(out,Path(temp)/'ryoiku_lolipop_v2_31_ftp_full.zip')
    full=out/'ryoiku_lolipop_v2_32_ftp_full.zip'
    patch=out/'ryoiku_v2_31_to_v2_32_ftp_patch.zip'
    with ZipFile(base_archive) as original,ZipFile(full,'w',ZIP_DEFLATED,compresslevel=7) as target:
        if original.read('upload_to_domain_root/_private/app/VERSION').strip()!=b'2.31':
            raise SystemExit('Expected v2.31 base archive')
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
    (out/'RELEASE_NOTES.md').write_text("""# v2.32 — 初めて使う職員向けの順番入力
- 活動1件の作成と1日の流れを3手順に分割。次へ・前の手順へ、確認内容の表示、全項目表示を追加。
- エラー時は入力を保持し全項目を表示。既存の匿名化・確認・保存・権限・帳票・テーマを維持。
- 利用者検索のクリアと、支援計画・活動履歴への直接リンク。
""",encoding='utf-8')
    for f in (full,patch):print(f.name,f.stat().st_size,sha256(f.read_bytes()).hexdigest())

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--base-archive',type=Path)
    args=parser.parse_args()
    build(args.out,args.base_archive)
