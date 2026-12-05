#!/usr/bin/env python3
"""Build v2.27 Lolipop full and v2.26->v2.27 patch using tracked source.
No child records, secrets, DB or local .env files are ever packaged.
"""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import argparse
ROOT=Path(__file__).resolve().parent.parent
OVER=ROOT/'release-sources/v2.27'
FILES=[
    "_private/app/VERSION",
    "_private/app/app.py",
    "_private/app/static/curriculum_recovery.css",
    "_private/app/static/curriculum_recovery.js",
    "_private/app/static/curriculum_workflow.js",
    "_private/app/static/generate_batch.js",
    "_private/app/templates/ai_privacy_preview.html",
    "_private/app/templates/batch_privacy_preview.html",
    "_private/app/templates/generate.html",
    "static/curriculum_recovery.css",
    "static/curriculum_recovery.js",
    "static/curriculum_workflow.js",
    "static/generate_batch.js"
]

def build(out:Path,base_archive:Path|None=None):
    overlays={'upload_to_domain_root/'+p:(OVER/p).read_bytes() for p in FILES}
    assert overlays['upload_to_domain_root/_private/app/VERSION'].strip()==b'2.27'
    assert b'curriculum-recovery' in overlays['upload_to_domain_root/_private/app/templates/generate.html']
    assert b'CurriculumInputError' in overlays['upload_to_domain_root/_private/app/app.py']
    out.mkdir(parents=True,exist_ok=True)
    if base_archive is None:
        from build_v226_release import build as build_previous
        with TemporaryDirectory(prefix='ryoiku-v226-') as temp:
            build_previous(Path(temp))
            return build(out,Path(temp)/'ryoiku_lolipop_v2_26_ftp_full.zip')
    full=out/'ryoiku_lolipop_v2_27_ftp_full.zip'
    patch=out/'ryoiku_v2_26_to_v2_27_ftp_patch.zip'
    with ZipFile(base_archive) as original,ZipFile(full,'w',ZIP_DEFLATED,compresslevel=7) as target:
        if original.read('upload_to_domain_root/_private/app/VERSION').strip()!=b'2.26':
            raise SystemExit('Expected v2.26 base archive')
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
    (out/'RELEASE_NOTES.md').write_text("""# v2.27 — カリキュラム作成時の入力保持とエラー表示

- 単独・複数生成の入力エラーやAI生成失敗時に入力値を復元。
- 問題のある入力欄を赤枠とエラー文で表示。
- 外部AI送信前の確認画面から入力を保持して戻る。
- DBの下書き追加なし。既存データ・権限・匿名化確認は維持。
""",encoding='utf-8')
    for f in (full,patch):print(f.name,f.stat().st_size,sha256(f.read_bytes()).hexdigest())

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--base-archive',type=Path)
    args=parser.parse_args()
    build(args.out,args.base_archive)
