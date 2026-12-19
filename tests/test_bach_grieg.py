import json
import unittest
from pathlib import Path

from scripts.bach_grieg import PIECES, build
from scripts.build_listening import catalog
from symphonium_disc_maker.geometry import load_geometry
from symphonium_disc_maker.preflight import music_review

ROOT = Path(__file__).resolve().parents[1]


class BachGriegTests(unittest.TestCase):
    def test_approved_turns(self):
        geo = load_geometry(ROOT/'geometry.json')
        pieces, durations = catalog()
        group = [p for p in pieces if p['group'] == 'Bach & Grieg']
        self.assertEqual([p['tracks'][0]['k'] for p in group], list(PIECES))
        for key, count in zip(PIECES, (160, 76, 81, 63, 80), strict=True):
            with self.subTest(key=key):
                score = build(key, geo)
                source = ROOT / f'arrangements/review/bach-grieg/{key}.json'
                self.assertEqual(score, json.loads(source.read_text()))
                self.assertEqual(len(score['events']), count)
                self.assertEqual(score['revolution_seconds'], durations[key])
                report = music_review(score, geo)
                self.assertFalse(report['path_hits'])
                self.assertFalse(report['contacts'])
