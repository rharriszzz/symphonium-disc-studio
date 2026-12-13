"""Fauré, Pavane Op. 50. Hand entry of Hamelle J. 3033. H., Paris [1889].

https://catalogue.bnf.fr/ark:/12148/cb42982677p
Pages 2–3 and 5–6. Run PYTHONPATH=src python3 scripts/pavane.py.
Each excerpt takes one revolution. Positions and lengths are in sixteenths.
"""
import json
from pathlib import Path

from symphonium_disc_maker.arrangement import normalize_arrangement
from symphonium_disc_maker.preflight import prototype_preflight

ROOT = Path(__file__).resolve().parents[1]
KEYS = {27:'54', 35:'56', 69:'58'}
RATE = 48000
# One token per new melody attack. '+' gives the simultaneous inner notes.
# Written ties are combined. The third column gives the release tick of the last chord.
A = (0,7,8,15)
B = (0,2,4,6,8,15)
C = (0,2,4,6,8,14)
OPENING = [
    (A, 'F#5+F#4 G#5+G#4 A5+A4 B5+B4', 16),
    (B, 'A5+A4 G#5+G#4 A5+A4 F#5+F#4 G#5+G#4 A5+A4', 16),
    (B, 'G#5+G#4 F#5+F#4 G#5+G#4 E5+E4 F#5+F#4 E#5+E#4', 16),
    ((0,), 'C#5+C#4', 16),
]
ANSWER = [
    (A, 'C#6+A5+C#5 D6+B5+D5 E6+C#6+E5 F#6+D6+F#5', 16),
    (B, 'E6+C#6+E5 D6+B5+D5 E6+C#6+E5 C#6+A5+C#5 D6+B5+D5 E6+C#6+E5', 16),
    (C, 'D6+B5+D5 C#6+A5+C#5 D6+B5+D5 B5+G5+B4 C#6+C#5 B#5+B#4', 16),
]
RIGHT = {
    27: OPENING + ANSWER + [((0,), 'C#6+G#5+C#5', 12)],
    35: [OPENING[0], OPENING[1], (C, OPENING[2][1],16), OPENING[3],
         (A, 'A5+F#5+A4 B5+G5+B4 C#6+A5+C#5 D6+B5+D5', 16),
         (B, 'C#6+A5+C#5 B5+G5+B4 C#6+A5+C#5 A5+F#5+A4 B5+G5+B4 C#6+A5+C#5', 16),
         ((0,2,4,6,8,12), 'A5+F#5+A4 G#5+E#5+G#4 A5+F#5+A4 F#5+A4+F#4 F#5+A4+F#4 E#5+G#4+E#4', 16),
         ((0,), 'F#5+A4+F#4', 12)],
    69: [((0,7,8,14), 'F#5 G#5 A5 B5', 16),
         (B, 'A5 G#5 A5 F#5 G#5 A5', 16),
         (B, 'G#5 F#5 G#5 E5 F#5 E#5', 16),
         ((0,), 'C#5+G#4', 12)] + ANSWER + [((0,), 'C#6+G#5+C#5', 2)],
}

# Eighth-note motion across both staves. A slash overrides length for held
# counterpoint. The first pitch in a cell is the proposed supporting tine.
PICKUP = [
    'F#2+F#3 A3 C#4 A3 F#4/8 D3 A3 C#4',
    'B3/8 E2 B2 E3 E4/8 C#3 G#3 B3',
    'A3/8 D2 A2 D3 D4/8 B2 F#3 A3',
    'E#3/8 C#2 G#3 E#3 B2 G#3 E#4 G#3',
]
MOVEMENT = {
    27: PICKUP + [
        'A2 F#3 A3 C#4 A4/16 F#3 A3 C#4',
        'B2 A3 F#4 A3 G4/16 E3 G3 B3',
        'A2 G3 E4 G3 F#4/8 D3 G#3 D3',
        'E#4/8 C#3 C#4 D4 B3 C#4 A3 G#3'],
    35: PICKUP + [
        'A2 C#4 A3 C#4 G2+G3 E4 A3 E4',
        'F#2+F#3 E4 A3 D4 E2+E3 D4 G3 C#4',
        'D2+D3 C#4 F#3 B#3 C#2+C#3 B3 C#4 B3',
        'F#2+F#3 A3 B3 G#3 A3 F#3 G#3 E3'],
    69: [
        'F#3/4+A3 G#3 A3 B3 D3/4+C#4 B#3 C#4 F#4',
        'E2 E3 F#4 D4 C#3/4+B3 A3 B3 E4',
        'D2 D3 E4 C#4 B2/4+A3 G#3 A3 D4',
        'E#3+C#3/4 C#3 D3 F#3 B2/4+E#3 G#3 C#4 E#4',
        'A3/4+F#4 A4 E4 D4 F#3/4+C#4 E4 A4 E4',
        'B2 F#4/4 A3 G#4 E3/4+B3 D4 G4 B4',
        'A2 E4/4 A3 G4 D3/4+A3 C#4 F#4 G#4',
        'C#3+G#3+E#4 G#5 E#5 C#5 G#4 E#4 C#4 B3'],
}
# Extra sustained parts and middle voices (onset, duration, written pitch).
INNER = {
    33: [(8,4,'A5'),(12,4,'G#5')],
    69: [(0,8,'F#4'),(8,8,'F#5')],
    70: [(0,8,'B4'),(8,8,'E5')],
    71: [(0,8,'A4'),(8,8,'D5')],
    75: [(8,4,'A5'),(12,4,'G#5')],
}
# Accompaniment register by eighth. Keep a single line underneath the tune.
# Positions occupied by a melody note can carry the pulse alone (dash).
REGISTER = {
    27: ['45555455','55545445','55545455','44454454','45555455','45455445','44545445','44555554'],
    35: ['45555455','55545445','55545455','44454454','45554555','45554545','45554555','45545545'],
    69: ['44554555','4-554555','4-554455','44544555','45444454','4--44445','4--4444-','45554444'],
}
LEVELS = {27:[62,63,65,70,68,73,69,61],35:[62,63,64,68,71,77,71,61],69:[66,67,64,61,67,74,68,63]}


def midi(p):
    return (int(p[-1])+1)*12 + [0,2,4,5,7,9,11]['CDEFGAB'.index(p[0])] + ('#' in p)


def tine(p, register=None):
    """F-sharp minor up to A minor. Lower raised scale degrees to white keys."""
    letter = 'CDEFGAB'[('CDEFGAB'.index(p[0])+2)%7]
    return letter + (register or str(int(p[-1])+(p[0] in 'AB')))


def build(first, geo):
    turn = geo['timing']['measured_revolution_seconds']
    frames = round(turn*RATE)
    events, notes = [], []

    def time_at(slot):
        return round(slot*turn/128, 9)

    def pluck(slot, name, voice):
        events.append(dict(time_seconds=time_at(slot), note=name, voice=voice))

    def piano(slot, duration, pitch, strength, gate=.97):
        notes.append([round(time_at(slot)*RATE), round((slot+duration*gate)*frames/128), midi(pitch), strength])

    rows = zip(RIGHT[first], MOVEMENT[first], REGISTER[first], LEVELS[first], strict=True)
    for i, ((slots, chords, end), line, registers, level) in enumerate(rows):
        bar = first+i
        base = i*16
        for t, nxt, chord in zip(slots, (*slots[1:],end), chords.split(), strict=True):
            pitches = chord.split('+')
            # Hamelle doubles the answer in octaves. Take its lower line on the return.
            pluck(base+t, tine(pitches[-1 if bar>=73 else 0]), 'theme')
            for part, p in enumerate(pitches):
                piano(base+t, nxt-t, p, level+7 if part==0 else level-13)
        for t, duration, p in INNER.get(bar, []):
            piano(base+t, duration, p, level-19)
        for k, (cell, register) in enumerate(zip(line.split(), registers, strict=True)):
            pos = base+2*k
            for part, value in enumerate(cell.split('+')):
                p, _, length = value.partition('/')
                legato = bar>=69 or length
                piano(pos, int(length or 2), p, level-(12 if k%4==0 else 19), .96 if legato else .66)
                if not part and register!='-':
                    pluck(pos, tine(p, register), 'support')

    # Release before restriking a key also shared between voices.
    previous = {}
    for row in sorted(notes):
        start, end, key, velocity = row
        if key in previous:
            prior = previous[key]
            if prior[0]==start:
                raise ValueError(f'Doubled piano key {key} at frame {start}')
            prior[1] = min(prior[1],start)
        previous[key] = row
    disc = normalize_arrangement(dict(title=f'Fauré · Pavane, op. 50 · mm. {first}–{first+7}',
                                     revolution_seconds=turn, events=events), geo)
    return disc, dict(frames=frames, notes=sorted(notes))


def generate(piano_renderer):
    from build_chopin_test import render, write_clip
    geo = json.loads((ROOT/'geometry.json').read_text())
    path = ROOT/'listening/piano.json'
    schedules = json.loads(path.read_text()) if path.exists() else {}
    for first,key in KEYS.items():
        disc, score = build(first, geo)
        report = prototype_preflight(disc,geo)
        print(first,report['music_holes'],report['clearances_mm']['music_to_music'],report['wheel_reset'])
        if report['clearances_mm']['music_to_music']<=0:
            raise ValueError('Check music hole clearances')
        dest = ROOT/f'arrangements/review/pavane-score/{first}-box.json'
        dest.write_text(json.dumps(disc,ensure_ascii=False,indent=2)+'\n')
        render(disc, geo, key)
        melody = [e for e in disc['events'] if e['voice']=='theme']
        render(dict(disc,events=melody), geo, f'pav{first}')
        schedules[key+'p'] = score
        write_clip(key+'p',piano_renderer(score),RATE)
    if path.exists():
        path.write_text(json.dumps(schedules,indent=1)+'\n')


if __name__=='__main__':
    from render_piano import synthesize
    generate(synthesize)
