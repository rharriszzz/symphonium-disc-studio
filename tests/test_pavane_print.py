"""Melody check against Hamelle plate J. 3033. H., piano solo, pages 2–3 and 5–6."""
import json
from pathlib import Path
import unittest

PRINT = {
    27: '0F#5 7G#5 8A5 15B5',
    28: '0A5 2G#5 4A5 6F#5 8G#5 15A5',
    29: '0G#5 2F#5 4G#5 6E5 8F#5 15E#5',
    30: '0C#5',
    31: '0C#6 7D6 8E6 15F#6',
    32: '0E6 2D6 4E6 6C#6 8D6 15E6',
    33: '0D6 2C#6 4D6 6B5 8C#6 14B#5',
    34: '0C#6',
    35: '0F#5 7G#5 8A5 15B5',
    36: '0A5 2G#5 4A5 6F#5 8G#5 15A5',
    37: '0G#5 2F#5 4G#5 6E5 8F#5 14E#5',
    38: '0C#5',
    39: '0A5 7B5 8C#6 15D6',
    40: '0C#6 2B5 4C#6 6A5 8B5 15C#6',
    41: '0A5 2G#5 4A5 6F#5 8F#5 12E#5',
    42: '0F#5',
    69: '0F#5 7G#5 8A5 14B5',
    70: '0A5 2G#5 4A5 6F#5 8G#5 15A5',
    71: '0G#5 2F#5 4G#5 6E5 8F#5 15E#5',
    72: '0C#5',
    # Follow the lower octave of the doubled answer, as on this disc.
    73: '0C#5 7D5 8E5 15F#5',
    74: '0E5 2D5 4E5 6C#5 8D5 15E5',
    75: '0D5 2C#5 4D5 6B4 8C#5 14B#4',
    76: '0C#5',
}


ROOT = Path(__file__).resolve().parents[1]/'arrangements/review/pavane-score'


def pitch(p):
    return 12 * int(p[-1]) + [0,2,4,5,7,9,11]['CDEFGAB'.index(p[0])] + ('#' in p)


class PrintComparison(unittest.TestCase):
    def test_documented_differences(self):
        checks = {
            27: [(29,'E#5',0,-1),(33,'B#5',0,-1)],
            35: [(37,'E#5',0,-1),(41,'E#5',0,-1)],
            69: [(71,'E#5',0,-1),(75,'B#4',0,-1)],
        }
        for first, expected in checks.items():
            disc = json.loads((ROOT/f'{first}-box.json').read_text())
            theme = [e for e in disc['events'] if e['voice']=='theme']
            notes = [(bar, int(n[:-3] if '#' in n else n[:-2]), n[-3:] if '#' in n else n[-2:])
                     for bar in range(first, first+8) for n in PRINT[bar].split()]
            self.assertEqual(len(theme), 34)
            differences = []
            for (bar, slot, note), event in zip(notes, theme, strict=True):
                timing = event['time_seconds'] * 128 / disc['revolution_seconds'] - 16*(bar-first) - slot
                delta = pitch(event['note']) - (pitch(note)+3)
                if abs(timing)>1e-6 or delta:
                    differences.append((bar, note, round(timing,6), delta))
            self.assertEqual(differences, expected)

    def test_printed_pulses_and_both_renderings(self):
        from scripts.pavane import KEYS, build, RATE
        from symphonium_disc_maker.preflight import prototype_preflight

        root = ROOT.parents[2]
        geo = json.loads((root/'geometry.json').read_text())
        for first, key in KEYS.items():
            with self.subTest(first=first):
                disc, piano = build(first, geo)
                self.assertEqual(disc, json.loads((ROOT/f'{first}-box.json').read_text()))
                self.assertEqual(piano['frames'], round(disc['revolution_seconds']*RATE))
                unit = disc['revolution_seconds'] / 128
                slots = {round(e['time_seconds']/unit) for e in disc['events']}
                self.assertLessEqual(set(range(0,128,2)), slots)
                expected = {round(e['time_seconds']*RATE) for e in disc['events']}
                self.assertEqual({row[0] for row in piano['notes']}, expected)
                for start,end,_,_ in piano['notes']:
                    self.assertTrue(0 <= start < end <= piano['frames'])
                check = prototype_preflight(disc, geo)
                self.assertGreater(check['clearances_mm']['music_to_music'], .9)
                self.assertEqual(check['music_holes'], 91 if first==69 else 98)
                if first==27:
                    self.assertEqual(check['wheel_reset']['below_factory'],0)
                schedules = root/'listening/piano.json'
                if schedules.exists():
                    self.assertEqual(json.loads(schedules.read_text())[key+'p'], piano)
