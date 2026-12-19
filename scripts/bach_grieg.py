"""Bach and Grieg for twenty tines. Run with PYTHONPATH=src.

Hand entry from the printed editions listed in MUSIC.md. Each cell is an
eighth note. Concatenated pitches sound together, '-' means no new pluck.
Apply each score's signature, then transpose whole staves to the disc.
Each line begins on a bar line, except the initial pickups.
"""
import json
from pathlib import Path

from symphonium_disc_maker.arrangement import normalize_arrangement
from symphonium_disc_maker.geometry import load_geometry
from symphonium_disc_maker.preflight import music_review

ROOT = Path(__file__).resolve().parents[1]

# BWV 808, Gavotte II, BGA 45/1, pp. 38–39. Let the low G ring through
# each strain. End the first strain and begin the second in the same bar.
MUSETTE = [
    ('D4 - E4 C4', 'G3B3 - A3 -'),
    ('D4 - G4 A4 B4 - A4 F4', 'B3 - C4 - D4 - C4 -'),
    ('G4 - D4 - G4 - A4 F4', 'B3 - C4 - B3 - A3 -'),
    ('G4 A4 B4 C5 D5 B4 C5 A4', 'B3 - C4 - B3 - A3 -'),
    ('B4 - - - D5 - E5 C5', 'G3 - - - G3B3 - A3 -'),
    ('D5 - C5 A4 B4 G4 A4 F4', 'B3 - E4 - D4 - C4 -'),
    ('G4 - D4 - E4 D4 G4 D4', 'B3 - A3 B3 C4 - B3 -'),
    ('E4 D4 G4 D4 E4 D4 A4 -', 'C4 - B3 - C4 - C4 A3'),
    ('F4A4 - - - A4 - B4 G4', 'C4 - - - C4 - D4 -'),
    ('C5 - B4 G4 E5 C5 D5 B4', 'E4 - D4 - C4 - B3 -'),
    ('C5 B4 A4 G4 A4 B4 C5 B4', 'A3 - B3 - C4 - D4 -'),
    ('A4 G4 F4 G4 A4 G4 F4 E4', 'C4 - E4 - D4 - C4 -'),
    ('D4 - - - D4 - E4 C4', 'B3 - C4 - B3 - A3 -'),
    ('D4 - G4 A4 B4 - A4 F4', 'B3 - C4 - D4 - C4 -'),
    ('G4 - D4 - B4 F4 G4 D4', 'B3 - - - D4 - - -'),
    ('D5 F4 G4 D4 B4 F4 G4 D4', 'B3 - - - D4 - - -'),
    # Let the drone decay and leave the fifth out of the last chord.
    ('G4 - - -', 'B3 - - -'),
]

# BWV 1012. Pickup to the first cadence, stopping before the next pickup.
GAVOTTE = [
    ('D3A3F4 - F4 -',),
    # Anticipate the last two melody notes by an eighth here and in bar 5.
    ('G2D3B3F4 - E4 D4 G3B3E4 F4 G4 -',),
    ('E3D4 C4 B3 A3 G2E3C4A4 - A4 -',),
    ('F3D4A4 - B4 A4 A3G4 F4 E4 F4',),
    ('D3A3G4 F4 E4 D4 D3A3F4 - F4 -',),
    ('G2D3B3F4 - E4 D4 E3B3E4 F4 G4 -',),
    ('E3D4 C4 B3 A3 F3D4 - D4 -',),
    ('E3D4 - D3C4 D4 E3C4 B3 E4 -',),
    ('A2E3C4 - - -',),
]

# BWV 1010. Play both sections once. Skip tied continuations.
BOURREE = [
    ('G2E3 -',),
    ('A2E3 - F3 - B2 - D3 -',),
    ('C3E3 F3 G3 - G2 - E3 -',),
    ('A2 - F3 - B2 - D3 -',),
    ('E3 - B2 - E2 - E3B3 -',),
    ('A3B3 - C4 - G3 - B3 -',),
    ('A3 G3 A3 - F3 - A3 -',),
    ('D3B3 - A3 - E3 - G3 -',),
    ('F3 E3 D3 C3 B2 A2 G2E3 -',),
    ('A2E3 - F3 - B2 - D3 -',),
    ('C3E3 F3 G3 - G2 - E3 -',),
    ('A2 - F3 - B2 - D3 -',),
    ('E2B2E3 - - - - -',),
]

# Grieg, Op. 12 No. 3, first eight bars with pickup.
WATCHMAN = [
    ('B3 -', 'B2 -'),
    ('E4 - E4 - D4 - C4 B3', 'E3 - E3 - D3 - C3 B2'),
    ('A3C4 - - - G3E4 - - -', 'A2E3 - - - C3E3 - - -'),
    ('C4F4 - C4F4 - B3F4 - B3F4 -', 'A2E3 - A2E3 - B2D3 - B2D3 -'),
    ('B3G4 - - - - - G4 -', 'E2E3 - - - - - G3 -'),
    ('C5 - C5 - B4 - A4 G4', 'C4 - C4 - B3 - A3 G3'),
    ('C4A4 - D4 - E4G4 - - -', 'A3 - F3 - C3 - - -'),
    ('C4F4 - A3F4 - A3B3F4 - - E4', 'A2E3 - F2E3 - B2E3 - D3 -'),
    ('G3B3E4 - - - - -', 'E2B2E3 - - - - -'),
]

# Grieg, Op. 54 No. 6. Omit the crushed notes before the open fifths.
BELLS = [
    (line, 'C2G2 - F2C3 -')
    for line in (
        '- - - -', '- - - -',
        '- C5G5 - G4D5', '- D4A4 - -',
        '- C5G5 - G4D5', '- D4A4 - -',
        '- G4D5 - D4A4', '- A3E4 - -',
        '- G4D5 - D4A4', '- A3E4 - -',
        '- D4A4 - A3E4', '- D4A4 - A4E5',
    )
]

# Key signature, semitones per staff, pickup flag, printed parts.
PIECES = {
    'bach-musette': ('F', (17, 5), True, MUSETTE),
    'bach-gavotte': ('FC', (22,), True, GAVOTTE),
    'grieg-watchman': ('FCGD', (20, 20), True, WATCHMAN),
    'bach-bourree': ('BEA', (33,), True, BOURREE),
    'grieg-bells': ('', (12, 24), False, BELLS),
}


def build(key, geo):
    signature, shifts, pickup, bars = PIECES[key]
    length = sum(len(parts[0].split()) for parts in bars)
    turn = geo['timing']['measured_revolution_seconds']
    notes = geo['note_system']['notes_inner_to_outer']
    pitches = {12*(int(p[1])+1) + 'C D EF G A B'.index(p[0]): p for p in notes}
    events = []
    offset = 0
    for bar, parts in enumerate(bars, start=0 if pickup else 1):
        size = len(parts[0].split())
        for hand, (line, shift) in enumerate(zip(parts, shifts, strict=True)):
            assert len(line.split()) == size
            for i, cell in enumerate(line.split()):
                if cell == '-':
                    continue
                for letter, octave in zip(cell[::2], cell[1::2], strict=True):
                    midi = 12*(int(octave)+1) + 'C D EF G A B'.index(letter)
                    if letter in signature:
                        midi += -1 if signature == 'BEA' else 1
                    events.append(dict(time_seconds=round(turn*(offset+i)/length, 5),
                                       note=pitches[midi+shift], source_bar=bar,
                                       voice='support' if hand else 'theme'))
        offset += size
    return normalize_arrangement(dict(title=key, revolution_seconds=turn, events=events), geo)


if __name__ == '__main__':
    from build_chopin_test import render

    geometry = load_geometry(ROOT/'geometry.json')
    dest = ROOT/'arrangements/review/bach-grieg'
    dest.mkdir(exist_ok=True)
    for key in PIECES:
        score = build(key, geometry)
        report = music_review(score, geometry)
        if report['contacts'] or report['path_hits']:
            raise ValueError(f'Check {key} holes')
        (dest/f'{key}.json').write_text(json.dumps(score, indent=2)+'\n')
        render(score, geometry, key, peak=28000)
        print(key, len(score['events']), 'plucks')
