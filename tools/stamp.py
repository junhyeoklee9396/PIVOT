"""Run after changing any file under static/, before uploading:  python tools/stamp.py

Browsers keep files for a while, so a returning visitor could get the new page with an old
stylesheet or script. This adds a version, taken from the file contents, to their addresses.
"""
import hashlib, json, re
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
files = sorted(p for d in ('css', 'js', 'models') for p in (SITE / 'static' / d).iterdir())
v = hashlib.sha256(b''.join(p.read_bytes().replace(b'\r\n', b'\n') for p in files)).hexdigest()[:8]
page = SITE / 'index.html'
s = page.read_text(encoding='utf-8')
s = re.sub(r'(static/(?:css/style\.css|js/(?:asset|explorer)\.js))(?:\?v=\w+)?"', rf'\1?v={v}"', s)
imports = {'three': './static/js/three.module.min.js', './static/js/objects.js': f'./static/js/objects.js?v={v}'}
s, n = re.subn(r'<script type="importmap">.*?</script>', f'<script type="importmap">{json.dumps({"imports": imports})}</script>', s)
assert n == 1 and s.count(f'?v={v}') == 4
page.write_text(s, encoding='utf-8', newline='\n')
print('version', v)
