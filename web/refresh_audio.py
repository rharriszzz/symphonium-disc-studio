"""Encode the public recordings and verify the exact approved set."""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


DISC_CHANGES = {'0','8','10','63','65'}
ARCHIVED_COMPARISONS = set()
NOTES = {
    '12': 'The opening in E major at the printed tempo of 100 eighth notes per minute. The Piano button on each music-box version follows that arrangement’s tempo.',
    'sampler_3_turns': 'The same sampler disc turns three times. Each tine sounds once per revolution.',
    'all_20_tines': 'One strike per tine, from C4 to A6, spaced 1.4 seconds apart. After one turn the diagram stops while the last note rings out. The top tine plays at 1,793.25 Hz, the median measured on three original discs.',
}

def listening_catalog(pieces, durations):
    visible = []
    keys = set()
    for piece in pieces:
        tracks = []
        for track in piece['tracks']:
            key = track['k']
            if key in DISC_CHANGES or key in ARCHIVED_COMPARISONS:
                continue
            if key in NOTES:
                track = dict(track, body=NOTES[key])
            tracks.append(track)
            keys.add(key)
            if track['comparison']:
                keys.add(track.get('pianoKey', key + 'p'))
        if tracks:
            links = [pair for pair in piece['links'] if pair[1].startswith('https://')
                     or pair[1].startswith('Chopin-Etude-Rhythms.html?study=')]
            visible.append(dict(piece, tracks=tracks, links=links))
    if keys - durations.keys():
        raise ValueError(f'Missing audio durations for {keys - durations.keys()}')
    return visible, {k: v for k, v in durations.items() if k in keys}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, default=Path('..'))
    parser.add_argument('--catalog-only', action='store_true', help='Reuse existing audio files.')
    args = parser.parse_args()
    dest = Path('public')
    (dest/'audio').mkdir(exist_ok=True,parents=True)
    sys.path.insert(0,str((args.project/'scripts').resolve()))
    from build_listening import catalog, read_clip, ETUDE_PAGE, etude_comparison

    pieces,durations = listening_catalog(*catalog())
    if set(durations)!=set(json.loads(Path('clips.json').read_text())):
        raise ValueError('Review public clip list')
    shutil.copyfile(args.project/'listening/playback.js',dest/'playback.js')
    def encode(key, data, options=()):
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', *options, '-i', 'pipe:0',
                        '-map_metadata', '-1', '-c:a', 'libmp3lame', '-q:a', '3',
                        str((dest/'audio') / (key + '.mp3'))], input=data, check=True)

    for key in durations:
        path = (dest/'audio') / (key + '.mp3')
        if args.catalog_only:
            if not path.is_file():
                raise FileNotFoundError(path)
            continue
        encode(key,read_clip(key))
    etude_comparison(dest / ETUDE_PAGE, web=True)
    downloads = dest/'chopin'
    downloads.mkdir(exist_ok=True)
    for name in ['guide.pdf', 'recording.csv', 'chopin-mm.dxf']:
        shutil.copyfile(args.project/'arrangements/review/op10/test-disc'/name, downloads/name)
    (dest/'catalog.js').write_text(
        'const pieces = ' + json.dumps(pieces, ensure_ascii=False, indent=2) +
        '\nconst durations = ' + json.dumps(durations, indent=2) + '\n')
    subprocess.run([sys.executable, 'build_discs.py', '--project', str(args.project)], check=True)
    print(len(pieces), 'entries,', sum(len(p['tracks']) for p in pieces), 'versions,', len(durations), 'clips')


if __name__ == '__main__':
    main()
