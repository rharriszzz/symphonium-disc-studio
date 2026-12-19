"""Compile only public assets. Member data must never enter the Worker bundle."""
import base64
import hashlib
import json
from pathlib import Path
import shutil
import sys

TYPES = {'html':'text/html; charset=utf-8','js':'text/javascript; charset=utf-8',
         'css':'text/css; charset=utf-8','svg':'image/svg+xml','pdf':'application/pdf',
         'dxf':'application/dxf','csv':'text/csv','md':'text/plain; charset=utf-8','txt':'text/plain; charset=utf-8','json':'application/json'}
SHARED = ['MUSIC.md','rights.json','LICENSE.txt','piano-keys.json','index.html','catalog.js','discs.js','disc-notes.md','note.svg','player.js','room.css',
          'drawing.js','playback.js','shared.js','Chopin-Etude-Rhythms.html','chopin/chopin-mm.dxf',
          'chopin/recording.csv','chopin/guide.pdf',
          'sources/minimal_example.json','sources/tine-sequence.txt']


# These public recordings postdate the last storage snapshot. Keep them
# available by digest for existing links until the MP3 is provisioned in R2.
# Map new takes to their previous default. New standalone pieces use the
# existing Bach entry to identify the full collection in older snapshots.
NEW_PIECES = ('bach-musette', 'bach-gavotte', 'grieg-watchman', 'bach-bourree', 'grieg-bells')
SUPPLEMENTS = {'prelude17-clear': 'rhythm-prelude17', **dict.fromkeys(NEW_PIECES, 'rhythm-bach')}


def public_files():
    root = Path('public')
    clips = set(json.loads(Path('clips.json').read_text()))
    durations = json.loads((root/'catalog.js').read_text().split('\nconst durations = ')[1])
    if clips != durations.keys():
        raise ValueError('Review the public clip list')
    files = set(SHARED) | {'audio/'+key+'.mp3' for key in clips}
    if {str(p.relative_to(root)) for p in root.rglob('*') if p.is_file()} != files:
        raise ValueError('Missing or unexpected public files')
    approved = json.loads(Path('assets.json').read_text())
    if set(approved) != files:
        raise ValueError('Unexpected release inventory')
    manifest = {}
    for name in sorted(files):
        path = root / name
        if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError('Invalid asset path')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=approved[name]:
            raise ValueError('Unreviewed bytes in '+name)
        if path.suffix == '.mp3':
            manifest['/'+name] = ['audio/mpeg',hashlib.sha256(path.read_bytes()).hexdigest()]
        else:
            body = base64.b64encode(path.read_bytes()).decode() if name.endswith('.pdf') else path.read_text()
            manifest['/'+name] = [TYPES[path.suffix[1:]],body]
    return manifest


def main():
    if len(sys.argv) != 1 or Path('library').exists():
        raise SystemExit('Build from a public-only directory with no library or arguments')
    edition = public_files()
    supplements = {}
    for key, previous in SUPPLEMENTS.items():
        name = 'audio/'+key+'.mp3'
        audio = (Path('public') / name).read_bytes()
        digest = edition['/'+name][1]
        assert hashlib.sha256(audio).hexdigest() == digest
        supplements[key] = dict(anchor=previous, standalone=key in NEW_PIECES, digest=digest,
                                audio=base64.b64encode(audio).decode())
    worker = 'const supplements='+json.dumps(supplements)+'\n'+Path('worker.js').read_text()
    dest = Path('dist')
    (dest/'server').mkdir(parents=True,exist_ok=True)
    (dest/'.openai').mkdir(exist_ok=True)
    shutil.copyfile('.openai/hosting.json',dest/'.openai/hosting.json')
    out = dest/'server/index.js'
    out.write_text('const edition='+json.dumps(edition,ensure_ascii=False)+'\n'+worker)
    if {p for p in dest.rglob('*') if p.is_file()} != {out,dest/'.openai/hosting.json'}:
        raise ValueError('Unexpected files in output')
    print('Worker bytes',out.stat().st_size,'public routes',len(edition))


if __name__ == '__main__':
    main()
