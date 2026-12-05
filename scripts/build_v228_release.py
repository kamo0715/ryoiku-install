#!/usr/bin/env python3
"""Build v2.28 Lolipop full and v2.27->v2.28 patch using tracked source.
No child records, secrets, DB or local .env files are ever packaged.
"""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import argparse
ROOT=Path(__file__).resolve().parent.parent
OVER=ROOT/'release-sources/v2.28'
FILES=[
    "_private/app/VERSION",
    "_private/app/templates/base.html",
    "static/mobile-v228.css",
    "static/mobile-v228.js",
    "static/ryoiku.webmanifest",
    "static/ryoiku-icon.svg",
    "_private/app/static/mobile-v228.css",
    "_private/app/static/mobile-v228.js",
    "_private/app/static/ryoiku.webmanifest",
    "_private/app/static/ryoiku-icon.svg"
]

def build(out:Path,base_archive:Path|None=None):
    overlays={'upload_to_domain_root/'+p:(OVER/p).read_bytes() for p in FILES}
    assert overlays['upload_to_domain_root/_private/app/VERSION'].strip()==b'2.28'
    assert b'data-mobile-dock' in overlays['upload_to_domain_root/_private/app/templates/base.html']
    out.mkdir(parents=True,exist_ok=True)
    if base_archive is None:
        from build_v227_release import build as build_previous
        with TemporaryDirectory(prefix='ryoiku-v227-') as temp:
            build_previous(Path(temp))
            return build(out,Path(temp)/'ryoiku_lolipop_v2_27_ftp_full.zip')
    full=out/'ryoiku_lolipop_v2_28_ftp_full.zip'
    patch=out/'ryoiku_v2_27_to_v2_28_ftp_patch.zip'
    with ZipFile(base_archive) as original,ZipFile(full,'w',ZIP_DEFLATED,compresslevel=7) as target:
        if original.read('upload_to_domain_root/_private/app/VERSION').strip()!=b'2.27':
            raise SystemExit('Expected v2.27 base archive')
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
    (out/'RELEASE_NOTES.md').write_text("""# v2.28 — スマートフォン・タブレット操作改善

- スマートフォン下部ナビ、主要フォーム操作バー、入力手順リンク、タッチ領域拡大。
- キーボード表示・画面回転・入力エラーへの移動を考慮。
- PDF操作案内、HTTPSホーム画面追加用マニフェスト。オフライン保存なし。
- v2.27の入力復旧・匿名化・認証・データ保存・帳票を維持。
- 更新前にDBと暗号鍵をバックアップ。HTTP LAN環境は架空データのみ。
""",encoding='utf-8')
    for f in (full,patch):print(f.name,f.stat().st_size,sha256(f.read_bytes()).hexdigest())

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--base-archive',type=Path)
    args=parser.parse_args()
    build(args.out,args.base_archive)
