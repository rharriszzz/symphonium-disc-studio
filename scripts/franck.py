"""Bauer's solo piano Prélude, Op. 18, bars 1–5 (PDF p. 3).

Both renderings start from these three voices. Time is in sixteenths of a bar
of 9/8 (18 ticks). A dot is a rest, a dash continues the previous note.
"""
from collections import Counter

from symphonium_disc_maker.arrangement import normalize_arrangement

SCORE = 'https://partition-piano.org/musique/franck.pdf#page=3'
PITCHES = 'C C# D D# E F F# G G# A A# B'.split()
OPENING = 'D5 C#5 D5  B4 - C#5  D5 E5 F#5'
ANSWER = '. F#4 B4  . D4 F#4  B4 C#5 D5'
# The first two lanes have one cell per eighth, except the final melody
# (sixteenths). The bass lane names the lower member of each octave.
BARS = (
    (OPENING, ANSWER, 'B2'),
    (OPENING, ANSWER, 'A2'),
    ('B5 G5 E5  C#5 - D5  G5 E5 C#5', '. E4 B4  . F#4 B4  . C#4 G4', 'G2 F#2 E2'),
    ('A#4 - B4  E5 C#5 A#4  D5 B4 G#4', '. D4 F#4  . E4 F#4  . D4 F#4', 'D2 C#2 B1'),
    ('B4 A#4 G#4 B4 A#4 -  C#5 B4 A#4 C#5 B4 -  D5 C#5 B4 D5 C#5 E5',
     '. C#4 F#4  . D4 F#4  . E4 G4', 'F#1'),
)


def midi(note):
    return 12 * (int(note[-1]) + 1) + PITCHES.index(note[:-1])


def pitch(number):
    return PITCHES[number % 12] + str(number // 12 - 1)


def score_notes(bars):
    """Yield bar, tick, duration, voice and concert pitch. Honor bass ties."""
    for bar, (melody, inner, bass) in enumerate(BARS[:bars], 1):
        for voice, line in [('theme', melody), ('inner', inner)]:
            cells = line.split()
            step = 18 // len(cells)
            for i, note in enumerate(cells):
                if note in ('.', '-'):
                    continue
                held = i + 1 < len(cells) and cells[i + 1] == '-'
                yield bar, i * step, step * (2 if held else 1), voice, midi(note)
        octaves = bass.split()
        # Single octaves tie across the entire bar. Moving octaves each
        # occupy a quarter note followed by an eighth rest.
        for i, note in enumerate(octaves):
            for offset in (0, 12):
                yield bar, 6 * i, 18 if len(octaves) == 1 else 4, 'bass', midi(note) + offset


def missing(bars, shift):
    return Counter(pitch(n + shift)[:-1] for *_, n in score_notes(bars)
                   if '#' in pitch(n + shift))


def arrangement(title, bars, geo):
    turn = geo['timing']['measured_revolution_seconds']
    repeats = {5: 1, 3: 2}[bars]
    # Move the upper lines up ten semitones (B minor to A minor). Raise
    # the bass by octaves as a pair, including the low C# in bar 4.
    events = []
    for repeat in range(repeats):
        for bar, tick, length, voice, n in score_notes(bars):
            pos = ((repeat * bars + bar - 1) * 18 + tick)
            target = n + 10
            if voice == 'bass':
                target += 12 if (bar, tick) < (4, 6) else 24
            intended = pitch(target)
            note = {'G#5': 'G5', 'F#5': 'F5'}.get(intended, intended)
            events.append(dict(time_seconds=pos * turn / (18 * bars * repeats),
                               note=note, voice=voice, target=intended, piano=pitch(n),
                               source_bar=bar, sixteenth=tick + 1, duration_ticks=length))
    return normalize_arrangement(dict(title=title, revolution_seconds=turn,
                                      source=SCORE, bars=bars, repeats=repeats,
                                      events=events), geo)
