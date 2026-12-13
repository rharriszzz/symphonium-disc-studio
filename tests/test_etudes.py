"""Check the two hands separately as well as the combined rhythm."""
from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest

from scripts.build_listening import ETUDE_SCORES, LIBRARY, ROOT, catalog, etude_comparison
from symphonium_disc_maker.geometry import load_geometry
from symphonium_disc_maker.preflight import prototype_preflight


class EtudeTests(unittest.TestCase):
    def test_voices_and_geometry(self):
        geometry = load_geometry(ROOT / 'geometry.json')
        piano = json.loads((LIBRARY / 'etude-piano.json').read_text())
        tracks = {t['k']: t for p in catalog()[0] for t in p['tracks']}
        for key, name in ETUDE_SCORES.items():
            if not key.startswith('nouvelle-'):
                continue
            with self.subTest(key=key):
                score = json.loads((ROOT / 'arrangements/review/etudes' / (name + '.json')).read_text())
                report = prototype_preflight(score, geometry)
                self.assertGreater(report['clearances_mm']['music_to_music'], .42)
                ref = tracks[key]['pianoKey']
                actual = {(round(e['time_seconds'], 6), int(e['voice'] == 'bass'))
                          for e in score['events']}
                # The piano grid was saved in microseconds, the cuts in nanoseconds.
                for lane in [0, 1]:
                    times = sorted(t for t, row in actual if row == lane)
                    expected = sorted(t for t, row in piano[ref] if row == lane)
                    self.assertEqual(len(times), len(expected))
                    for t, reference in zip(times, expected):
                        self.assertAlmostEqual(t, reference, delta=.00000101)
                counts = Counter(part for _, part in actual)
                self.assertEqual((counts[0], counts[1]),
                                 {'17p': (84, 112), '13p': (95, 64), '19p': (135, 43)}[ref])
                if ref == '13p':
                    for lane, steps, start in [(0, 96, 1), (1, 64, 0)]:
                        times = sorted(t for t, row in actual if row == lane)
                        for i, t in enumerate(times, start):
                            self.assertAlmostEqual(t, i * 28.126 / steps, delta=.000001)

    def test_comparison_and_catalog(self):
        pieces, durations = catalog()
        self.assertNotIn('13', durations)
        second = next(p for p in pieces if p['title'].startswith('Nouvelle Étude No. 2'))
        self.assertEqual([t['k'] for t in second['tracks']],
                         ['nouvelle-chord', 'nouvelle-octave', 'nouvelle-alternating', '15'])
        with tempfile.TemporaryDirectory() as directory:
            page = Path(directory) / 'etudes.html'
            etude_comparison(page, web=True)
            html = page.read_text()
            self.assertNotIn('audio/13.mp3', html)
            self.assertNotIn('Published fuller', html)
            self.assertEqual(html.count('.mp3"'), 11)
            for key in [*ETUDE_SCORES, '13p', '17p', '19p']:
                self.assertIn(f'audio/{key}.mp3', html)
