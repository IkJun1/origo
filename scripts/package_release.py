#!/usr/bin/env python3
"""Deterministic release ZIP with SHA256 file manifest. No vendor binaries."""
from pathlib import Path
import hashlib,json,zipfile
ROOT=Path(__file__).resolve().parents[1]
ZIP=ROOT.parent/'SystemA_Implementation_v0.2.zip'
EXCLUDE={'.git','.venv','.pytest_cache','__pycache__','.tox','.mypy_cache'}
files=[]
for p in sorted(ROOT.rglob('*')):
    if not p.is_file() or any(part in EXCLUDE for part in p.relative_to(ROOT).parts):continue
    if p.suffix=='.pyc' or p.name=='MANIFEST_SHA256.json':continue
    files.append(p)
manifest={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
(ROOT/'MANIFEST_SHA256.json').write_text(json.dumps({'schema':1,'files':manifest},indent=2)+'\n',encoding='utf-8')
files.append(ROOT/'MANIFEST_SHA256.json')
with zipfile.ZipFile(ZIP,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as zf:
    for p in sorted(files):
        info=zipfile.ZipInfo('system-a/'+str(p.relative_to(ROOT)),date_time=(2026,11,8,0,0,0))
        info.compress_type=zipfile.ZIP_DEFLATED
        info.external_attr=(0o644 << 16)
        zf.writestr(info,p.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
print(ZIP)
print('files:',len(files))
print('bytes:',ZIP.stat().st_size)
