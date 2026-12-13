"""Build a self-contained project introduction from the approved public Pavane."""
from pathlib import Path
import hashlib
import json
import shutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PUBLIC = ROOT / 'web/public'
DEST = ROOT / 'output/pages'


def build(dest=DEST):
    # Copy only the public demo files into the Pages artifact.
    if dest.exists() and (dest.is_symlink() or any(dest.iterdir())):
        raise ValueError('Build into an empty directory')
    dest.mkdir(exist_ok=True, parents=True)
    reviewed = json.loads((ROOT / 'web/assets.json').read_text())

    def read(name):
        data = (PUBLIC / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != reviewed[name]:
            raise ValueError('Unreviewed asset ' + name)
        return data

    raw = read('discs.js').decode().removeprefix('const discs = ')
    d = json.loads(raw)
    layout = d['layouts']['54']
    assert len(layout['holes']) == 98 and d['turn'] == 28.126
    for name in ('playback.js', 'note.svg'):
        (dest / name).write_bytes(read(name))
    for name in ('index.html', 'style.css', 'demo.js'):
        shutil.copyfile(HERE / name, dest / name)
    # Reuse the two reviewed encodings without a build-time encoder dependency.
    for name in ('54', '54p'):
        data = (HERE / (name + '.mp3')).read_bytes()
        if hashlib.sha256(data).hexdigest() != reviewed['audio/' + name + '.mp3']:
            raise ValueError('Unreviewed audio')
        (dest / (name + '.mp3')).write_bytes(data)
    geometry = {k: d[k] for k in ('diameter', 'center', 'drive', 'tracks', 'start', 'travel', 'turn')}
    geometry['holes'] = layout['holes']
    (dest / 'geometry.js').write_text('const disc = ' + json.dumps(geometry, separators=(',', ':')) + '\n')
    credits = [r for r in json.loads(read('rights.json')) if r['clip'] in ('54', '54p')]
    assert len(credits) == 2
    (dest / 'credits.json').write_text(json.dumps(credits, ensure_ascii=False, indent=2) + '\n')
    (dest / '.nojekyll').touch()


if __name__ == '__main__':
    build()
