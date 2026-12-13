import csv
import json
import unittest
from collections import Counter

from scripts import build_chopin_test as build
from scripts.build_listening import catalog


class ChopinTestDisc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.geo = build.load_geometry(build.ROOT / 'geometry.json')
        cls.original = build.load_arrangement(build.SCORES / 'compact.json')
        cls.score, cls.pairs = build.restore(cls.original, cls.geo)

    def test_melody_and_support(self):
        events = self.score['events']
        self.assertEqual(self.score, json.loads((build.SCORES / 'restored.json').read_text()))
        self.assertEqual(Counter(e['voice'] for e in events), {'theme': 63, 'support': 50})
        def attack(e):
            return (e['voice'], e['note'], e['track'], e['time_seconds'])
        self.assertCountEqual([attack(e) for e in self.original['events']],
                              [attack(e) for e in events if e.get('strike') != 2])
        small = [e for e in events if 'diameter' in e]
        self.assertEqual(len(small), 10)
        for bar, pitch, tick in [(2,'E5',11), (3,'F5',19), (5,'E5',35), (14,'A5',43), (15,'C6',51)]:
            pair = [e for e in small if e['source_bar'] == bar]
            self.assertEqual([e['strike'] for e in pair], [1, 2])
            for i, e in enumerate(pair):
                self.assertEqual((e['note'], e['diameter']), (pitch, .100))
                self.assertAlmostEqual(e['time_seconds'], (tick+i)*28.126/102, places=8)

    def test_cut_and_recording_sheet(self):
        folder = build.OUTPUT
        for filename, render in [('chopin-mm.dxf', build.build_dxf), ('preview.svg', build.build_svg)]:
            self.assertEqual((folder / filename).read_text(), render(self.score, self.geo))
        dxf = (folder / 'chopin-mm.dxf').read_text()
        self.assertEqual(dxf.count('\nCIRCLE\n'), 115)
        self.assertEqual(dxf.count('\nLINE\n'), 572)
        radii = [float(s.splitlines()[9]) for s in dxf.split('0\nCIRCLE\n')[3:]]
        self.assertEqual(Counter(radii), {1.27: 10, 1.4732: 103})
        report = build.prototype_preflight(self.score, self.geo)
        self.assertEqual(report, json.loads((folder / 'preflight.json').read_text()))
        self.assertAlmostEqual(report['clearances_mm']['music_to_music'], .606, places=3)
        self.assertEqual(report['wheel_reset']['below_factory'], 12)
        with (folder / 'recording.csv').open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 5)
        for row, pair in zip(rows, self.pairs):
            self.assertEqual({k: row[k] for k in pair}, {k: str(v) for k,v in pair.items()})

    def test_shared_recording(self):
        pieces, durations = catalog()
        entries = [(p['group'], track) for p in pieces for track in p['tracks']
                   if track['k'] == build.KEY]
        self.assertCountEqual([group for group, _ in entries], ['Tests', 'Études'])
        for _, track in entries:
            self.assertTrue(track['comparison'])
            self.assertEqual(track['pianoKey'], '2p')
        self.assertEqual(durations[build.KEY], durations['2p'])
        self.assertEqual(durations[build.KEY], self.score['revolution_seconds'])
