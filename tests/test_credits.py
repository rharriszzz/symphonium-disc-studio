import hashlib
import html
import json
from pathlib import Path
import unittest

from scripts.build_listening import catalog

ROOT = Path(__file__).resolve().parents[1]


class CreditsTests(unittest.TestCase):
    def test_all_versions_and_encodings(self):
        _, times = catalog()
        rows = json.loads((ROOT/'rights.json').read_text())
        self.assertCountEqual([row['clip'] for row in rows], times.keys())
        for row in rows:
            key = row['clip']
            with self.subTest(key=key):
                for field in ('composer','work','version','source','changes','terms','links'):
                    self.assertTrue(row[field], field)
                self.assertEqual(row['duration'], times[key])
                clip = ROOT/'listening/clips'/(key + '.js')
                self.assertEqual(hashlib.sha256(clip.read_bytes()).hexdigest(), row['flac_wrapper_sha256'])
        ids = set(json.loads((ROOT/'web/clips.json').read_text()))
        self.assertLessEqual(ids, times.keys())
        assets = json.loads((ROOT/'web/assets.json').read_text())
        self.assertEqual({f'audio/{k}.mp3' for k in ids}, {k for k in assets if k.endswith('.mp3')})
        public = json.loads((ROOT/'web/public/rights.json').read_text())
        self.assertEqual([r for r in rows if r['clip'] in ids], public)
        for path, keys in [(ROOT, times), (ROOT/'web/public', ids)]:
            credits = (path/'MUSIC.md').read_text()
            for key in keys:
                self.assertIn(f'({key})', credits, key)

    def test_pavane_melody_credits_follow_the_printed_score(self):
        for folder in ('listening', 'web/public'):
            data = (ROOT/folder/'catalog.js').read_text()
            pieces = json.loads(data.split('const pieces = ')[1].split('const durations = ')[0])
            tracks = {t['k']: t for p in pieces for t in p['tracks']}
            for key in ('pav27', 'pav35', 'pav69'):
                self.assertEqual(tracks[key]['spec'], '34 melody plucks · Hamelle piano score (1889)')
        self.assertIn((ROOT/'MUSIC.md').read_text().strip(), html.unescape((ROOT/'listening/index.html').read_text()))
