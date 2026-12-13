"""Build the standalone pages. The phone archive is suspended pending rights review."""
import argparse
import base64
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / 'listening'
OUTPUT = ROOT / 'output' / 'review'
CATALOG = LIBRARY / 'catalog.js'


def catalog():
    pieces, durations = CATALOG.read_text().removeprefix('const pieces = ').split('\nconst durations = ')
    return json.loads(pieces), json.loads(durations)


def read_clip(key):
    # Plain scripts can load adjacent data even when Chrome opens a file:// URL.
    text = (LIBRARY / 'clips' / (key + '.js')).read_text()
    prefix = f'clips["{key}"]="'
    if not text.startswith(prefix) or not text.endswith('"\n'):
        raise ValueError(f'Malformed clip {key}')
    return base64.b64decode(text[len(prefix):-2], validate=True)


# Player keys and score filenames for the rhythm comparison, in listening order.
ETUDE_SCORES = {
    'nouvelle-first': 'first', '17': '1',
    'nouvelle-chord': 'chord', 'nouvelle-octave': 'octave',
    'nouvelle-alternating': 'alternating',
    'nouvelle-flow': 'flow', 'nouvelle-third': 'third', '19': '3',
}
ETUDE_PAGE = 'Chopin-Etude-Rhythms.html'


def etude_comparison(target, *, web=False):
    """Share the room's MP3s online and embed the lossless recordings offline."""
    pieces, durations = catalog()
    tracks = {t['k']: t for p in pieces for t in p['tracks']}
    piano = json.loads((LIBRARY / 'etude-piano.json').read_text())
    groups, names, descriptions, marks, audio = [], [], [], [], []
    references = {
        '17p': 'The written descent continues to the end of bar 37 in both passes.',
        '13p': 'The piano plays the same 16 bars at the same speed in A♭. The box plays in C.',
        '19p': 'Listen for the short bass note near the end of bar 27 and the moving inner notes under longer melody notes.',
    }
    for reference, description in references.items():
        start = len(audio)
        for key, filename in ETUDE_SCORES.items():
            track = tracks[key]
            if track.get('pianoKey', key + 'p') != reference:
                continue
            score = json.loads((ROOT / 'arrangements/review/etudes' / (filename + '.json')).read_text())
            if score['revolution_seconds'] != durations[key] or durations[key] != durations[reference]:
                raise ValueError(f'Inconsistent turn length for {key}')
            points = {(round(e['time_seconds'], 6), int(e['voice'] in ('support', 'bass')))
                      for e in score['events']}
            if key == '17':
                # The opening E4 of bar 37 carries both voices on each pass.
                points.update((round(q * durations[key] / 56, 6), 1) for q in (24, 52))
            marks.append(sorted(points))
            names.append(track['title'] if key.startswith('nouvelle-') else 'Earlier version')
            descriptions.append(track['body'])
            audio.append(key)
        marks.append(piano[reference])
        names.append('Piano')
        descriptions.append(description)
        audio.append(reference)
        groups.append(list(range(start, len(audio))))
    html = (LIBRARY / 'etudes.template.html').read_text()
    scores = {t['k']: p['sources'][0] for p in pieces if p['group'] == 'Études'
              for t in p['tracks'] if t['k'] in ETUDE_SCORES}
    for token, values in [('STUDY_SCORES', [scores[k] for k in ('nouvelle-first', 'nouvelle-chord', 'nouvelle-third')]),
                          ('STUDY_GROUPS', groups), ('STUDY_NAMES', names),
                          ('STUDY_TEXTS', descriptions), ('MARK_DATA', marks)]:
        html = html.replace(token, json.dumps(values, ensure_ascii=False))
    sources = [f'audio/{k}.mp3' if web else
               'data:audio/flac;base64,' + base64.b64encode(read_clip(k)).decode('ascii')
               for k in audio]
    target.write_text(html.replace('AUDIO_DATA', json.dumps(sources)))


def standalone(target, durations, companion_links):
    html = (LIBRARY / 'index.html').read_text()
    html = html.replace('<script src="catalog.js"></script>', '<script>\n' + CATALOG.read_text() + '</script>')
    html = html.replace('<script src="playback.js"></script>', '<script>\n' + (LIBRARY / 'playback.js').read_text() + '</script>')
    if companion_links:
        html = html.replace('const companions=false', 'const companions=true')
    head, tail = html.split('<!-- embedded clips -->')
    with target.open('w') as out:
        out.write(head)
        for key in durations:
            out.write('<script>')
            out.write((LIBRARY / 'clips' / (key + '.js')).read_text())
            out.write('</script>\n')
        out.write(tail)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--companions', action='store_true',
                        help='Show extra links when installed next to the original Windows pages.')
    parser.add_argument('--page-only', action='store_true', help='Build standalone HTML only (the default).')
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    pieces, durations = catalog()
    standalone(OUTPUT / 'Index.html', durations, args.companions)
    etude_comparison(OUTPUT / ETUDE_PAGE)
    print(OUTPUT)
