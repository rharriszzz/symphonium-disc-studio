"""The archive should be usable from a clean checkout without an output tree."""
import unittest
import tempfile
from collections import Counter
from pathlib import Path

from scripts.build_listening import LIBRARY, catalog, read_clip, standalone


class ListeningTests(unittest.TestCase):
    def test_catalog_and_clips_match(self):
        pieces, durations = catalog()
        keys = []
        for piece in pieces:
            self.assertTrue(piece['tracks'], piece['title'])
            for track in piece['tracks']:
                key = track['k']
                keys.append(key)
                if track['comparison']:
                    keys.append(track.get('pianoKey', key + 'p'))
        # Some Chopin versions share a piano take. The repeat test also shares its disc.
        self.assertEqual({k: n for k, n in Counter(keys).items() if n > 1},
                         {'op10-repeats': 2, '2p': 4, '13p': 3, '17p': 2, '19p': 3,
                          **{str(n)+'p': 2 for n in [4, 6, *[23,25,27,29,31,33,37,39]]},
                          '21p': 3, 'vision5p': 2, 'vision6p': 2})
        keys = set(keys)
        self.assertCountEqual(keys, durations.keys())
        self.assertCountEqual(keys, [f.stem for f in (LIBRARY / 'clips').glob('*.js')])
        for key in keys:
            with self.subTest(key=key):
                data = read_clip(key)
                self.assertEqual(data[:4], b'fLaC')
                # FLAC STREAMINFO packs rate, channels, bit depth and sample count.
                info = int.from_bytes(data[18:26], 'big')
                samples = info % (1 << 36)
                rate = info >> 44
                self.assertAlmostEqual(samples / rate, durations[key], places=6)
                self.assertGreater(durations[key], 4)

    def test_bach_and_canon_are_in_the_main_favorites_collection(self):
        pieces, _ = catalog()
        groups = [p['group'] for p in pieces]
        self.assertNotIn('Earlier pieces', groups)
        favorites = [i for i, group in enumerate(groups) if group == 'Favorites']
        self.assertEqual(favorites, list(range(favorites[0], favorites[-1] + 1)))
        self.assertEqual([pieces[i]['tracks'][0]['k'] for i in favorites[-2:]],
                         ['rhythm-bach', 'sampler'])

    def test_sources_follow_the_arrangement(self):
        pieces, _ = catalog()
        videos = set()
        for piece in pieces:
            starts = piece.get('videoStarts', {})
            self.assertLessEqual(starts.keys() - {'default'}, {t['k'] for t in piece['tracks']})
            for track in piece['tracks']:
                links = track.get('sources', piece.get('sources', []))
                self.assertEqual(bool(links), piece['group'] != 'Factory discs', track['k'])
                for label, url in links:
                    self.assertTrue(url.startswith('https://'), url)
                    if 'youtube.com/' in url:
                        self.assertTrue(label.startswith('YouTube · ') and len(label) > 12)
                        videos.add(url)
                if track['k'] == 'sampler':
                    self.assertTrue(links[0][1].endswith('/pachelbel_sampler.json'))
        self.assertEqual(videos, {
            'https://www.youtube.com/watch?v=JQ0YZTUGCKI',
            'https://www.youtube.com/watch?v=JpQkoHrSeA8',
            'https://www.youtube.com/watch?v=fvJIkI9gh-k',
            'https://www.youtube.com/watch?v=hDtDq4GmLqU'
        })

    def test_portable_page_inputs(self):
        page = (LIBRARY / 'index.html').read_text()
        self.assertEqual(page.count('<!-- embedded clips -->'), 1)
        self.assertIn('<script src="catalog.js"></script>', page)
        self.assertNotIn('</script', (LIBRARY / 'catalog.js').read_text().lower())

    def test_portable_player_includes_audio_recovery_without_external_scripts(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'index.html'
            standalone(target, {}, False)
            html = target.read_text()
        playback = (LIBRARY / 'playback.js').read_text()
        self.assertNotIn('</script', playback.lower())
        self.assertNotIn('<script src=', html)
        self.assertIn(playback, html)
        self.assertIn('id="audioDiagnostics"', html)
