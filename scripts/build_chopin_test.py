"""Build the one-turn Op. 10 No. 3 repeat test from the shortened arrangement.

Run from the repository root with PYTHONPATH=src. See the test-disc README for
the first-edition source, adaptation and assumptions.
"""
import base64
import csv
import json
import math
from pathlib import Path
import subprocess
import tempfile

from symphonium_disc_maker.arrangement import load_arrangement, normalize_arrangement
from symphonium_disc_maker.geometry import load_geometry, track_radius
from symphonium_disc_maker.dxf import build_dxf
from symphonium_disc_maker.svg import build_svg
from symphonium_disc_maker.preflight import prototype_preflight

ROOT = Path(__file__).resolve().parents[1]
SCORES = ROOT / 'arrangements/review/op10'
OUTPUT = SCORES / 'test-disc'
KEY = 'op10-repeats'
# In each of these bars the second and third sixteenths repeat one melody pitch.
# The pickup takes two sixteenths. The shortened form skips bars 6 through 13.
BARS = [(2, 'E5'), (3, 'F5'), (5, 'E5'), (14, 'A5'), (15, 'C6')]
TICKS = 102
DIAMETER = .100


def restore(original, geo):
    turn = original['revolution_seconds']
    tick = turn / TICKS
    events = [dict(e) for e in original['events']]
    pairs = []
    for bar, note in BARS:
        start = 2 + (bar - 1 - (8 if bar >= 14 else 0)) * 8
        first_s, second_s = (round((start + i) * tick, 9) for i in (1, 2))
        first, = [e for e in events if e['voice'] == 'theme' and e['time_seconds'] == first_s]
        if first['note'] != note or any(e['voice'] == 'theme' and e['time_seconds'] == second_s for e in events):
            raise ValueError(f'Unexpected source melody at bar {bar}')
        first.update(diameter=DIAMETER, source_bar=bar, strike=1)
        second = dict(first, time_seconds=second_s, strike=2)
        events.append(second)
        r = track_radius(geo, first['track']) * 25.4
        d = DIAMETER * 25.4
        bridge = 2*r*math.sin(math.pi/TICKS) - d
        solid = tick - turn*4*math.asin(d/(4*r))/math.tau
        pairs.append(dict(bar=bar, note=note, first_s=f'{first_s:.6f}', second_s=f'{second_s:.6f}',
                          bridge_mm=f'{bridge:.3f}', solid_ms=f'{solid*1000:.1f}'))
    score = normalize_arrangement(dict(title='Chopin · Op. 10 No. 3 · Five repeats restored',
                                       revolution_seconds=turn, events=events), geo)
    return score, pairs


def render(score, geo, key=KEY, *, peak=29000):
    import numpy as np
    from scipy.io import wavfile
    from render_physical_discs import RATE, mix_score

    bank = []
    for note in geo['note_system']['notes_inner_to_outer']:
        rate, wave = wavfile.read(ROOT/'audio/physical/tines'/(note+'.wav'))
        if rate != RATE:
            raise ValueError(f'Unexpected sample rate for {note}')
        bank.append(wave.astype(float))
    mix = mix_score(score['events'], round(score['revolution_seconds'] * RATE), bank, loop=True)
    # Same peak and RMS limits as the other Op. 10 auditions.
    pcm = np.rint(mix * min(peak / np.max(abs(mix)), 2600 / mix.std())).astype('<i2')
    return write_clip(key, pcm, RATE)


def write_clip(key, pcm, rate):
    """Store mono signed 16-bit PCM as a seekable FLAC for both players."""
    with tempfile.TemporaryDirectory() as temp:
        flac = Path(temp)/'turn.flac'
        # A seekable output gives FLAC a complete STREAMINFO sample count.
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 's16le', '-ar', str(rate), '-ac', '1',
                        '-i', 'pipe:0', '-map_metadata', '-1', str(flac)], input=pcm.tobytes(), check=True)
        encoded = base64.b64encode(flac.read_bytes()).decode('ascii')
    (ROOT/'listening/clips'/f'{key}.js').write_text(f'clips["{key}"]="{encoded}"\n')
    return len(pcm) / rate


def guide(score, geo, pairs):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Polygon
    from symphonium_disc_maker.geometry import drive_hole_vertices
    from symphonium_disc_maker.preflight import music_review

    ink, teal, red = '#163d42', '#087466', '#b64122'
    fig = plt.figure(figsize=(8.5, 11))
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 8.5), ylim=(0, 11), aspect='equal')
    ax.axis('off')

    def label(x, y, text, size=9, color=ink, bold=False, align='left'):
        ax.text(x, y, text, fontsize=size, color=color, ha=align, va='center',
                weight='bold' if bold else 'normal')

    label(.48, 10.48, 'Chopin  /  Étude in E major, Op. 10 No. 3', 16, ink, True)
    label(.48, 10.13, 'FIVE REPEAT PAIRS     /     28.126 s per turn     /     276 ms between strikes', 10, teal, True)
    label(.48, 9.82, 'Top view  ·  Red pairs have 2.54 mm holes. Start timing on the green G4 pickup. Reference only.')
    cx, cy, scale = 4.25, 6.63, .74

    def place(pt):
        return cx + pt[0]*scale, cy + pt[1]*scale

    for k in ['diameter', 'center_hole_diameter']:
        ax.add_patch(Circle((cx, cy), geo['disc'][k]*scale/2, fill=False, ec=ink, lw=.7))
    for i in range(geo['drive_ring']['hole_count']):
        ax.add_patch(Polygon([place(pt) for pt in drive_hole_vertices(geo, i)], color='#9cacab', lw=0))
    circles = music_review(score, geo)['circles']
    for e, (pt, radius) in zip(score['events'], circles, strict=True):
        color = red if 'strike' in e else teal if e['time_seconds'] == 0 else '#52686a'
        ax.add_patch(Circle(place(pt), radius*scale, color=color, lw=0))
        if 'strike' in e or e['time_seconds'] == 0:
            ax.add_patch(Circle(place(pt), (radius+.022)*scale, ec=color, lw=.8, fill=False))
        if e.get('strike') == 1 or e['time_seconds'] == 0:
            a = math.atan2(pt[1], pt[0])
            x, y = math.cos(a), math.sin(a)
            ax.plot([cx+r*x for r in (2.62, 2.71)], [cy+r*y for r in (2.62, 2.71)], color=color)
            name = f"Bar {e['source_bar']} · {e['note']}" if 'strike' in e else 'Start · G4'
            label(cx+3.23*x, cy+2.91*y, name, 9, color, True, 'center')
    label(.48, 3.31, 'Record five steady turns. Mark each pair 2, 1, 0 or ? for the number of clear strikes.', 10, ink, True)
    columns = [.73, 1.38, 2.38, 3.59, 4.58, 5.32, 6.06, 6.8, 7.54]
    for x, text in zip(columns, ['Bar', 'Tine', 'First (s)', 'Second (s)', 'Turn 1', 'Turn 2', 'Turn 3', 'Turn 4', 'Turn 5']):
        label(x, 2.94, text, 9, teal, True, 'center')
    for i, pair in enumerate(pairs):
        y = 2.59 - .32*i
        for x, text in zip(columns, [pair['bar'], pair['note'], *[f"{float(pair[k]):.3f}" for k in ('first_s','second_s')]]):
            label(x, y, text, align='center')
        ax.plot([.48, 8.02], [y-.15]*2, color='#a4b3b3', lw=.6)
    label(.48, .86, 'Stock / thickness ____________________    Date ____________    Measured turn __________ s')
    label(.48, .53, 'Notes __________________________________________________________________________')
    label(.48, .26, 'Adapted from First Editions of Fryderyk Chopin’s Music © 2017–2021 The Fryderyk Chopin Institute · CC BY 4.0', 7)
    label(.48, .12, 'nifc.pl · chopinscores.org · github.com/pl-wnifc/humdrum-chopin-first-editions · creativecommons.org/licenses/by/4.0/', 7)
    fig.savefig(OUTPUT/'guide.pdf', metadata={'CreationDate': None})
    plt.close(fig)


def build():
    geo = load_geometry(ROOT/'geometry.json')
    score, pairs = restore(load_arrangement(SCORES/'compact.json'), geo)
    report = prototype_preflight(score, geo)
    OUTPUT.mkdir(exist_ok=True)
    for path, obj in [(SCORES/'restored.json', score), (OUTPUT/'preflight.json', report)]:
        path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n')
    (OUTPUT/'chopin-mm.dxf').write_text(build_dxf(score, geo))
    (OUTPUT/'preview.svg').write_text(build_svg(score, geo))
    with (OUTPUT/'recording.csv').open('w', newline='') as f:
        fields = [*pairs[0], 'first_mm', 'second_mm', 'turn1', 'turn2', 'turn3', 'turn4', 'turn5', 'notes']
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(pairs)
    guide(score, geo, pairs)
    render(score, geo)


if __name__ == '__main__':
    build()
