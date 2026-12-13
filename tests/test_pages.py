"""Only the selected public excerpt belongs on the project page."""
import json
from pathlib import Path
import tempfile
import unittest

from pages.build import build


class ProjectPage(unittest.TestCase):
    def test_public_demo(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            build(dest)
            self.assertEqual({p.name for p in dest.iterdir()}, {
                'index.html', 'demo.js', 'style.css', 'geometry.js', 'playback.js', 'note.svg',
                '54.mp3', '54p.mp3', 'credits.json', '.nojekyll',
            })
            geometry = json.loads((dest/'geometry.js').read_text().split(' = ')[1])
            self.assertEqual(len(geometry['holes']), 98)
            self.assertEqual(len(geometry['tracks']), 20)
            self.assertNotIn('layouts', geometry)
            credits = json.loads((dest/'credits.json').read_text())
            self.assertEqual({r['clip'] for r in credits}, {'54', '54p'})
            for row in credits:
                self.assertEqual(row['duration'], geometry['turn'])
                self.assertIn('Hamelle', row['source'])
            self.assertIn('https://symphonium-listening-room.rharriszzz.chatgpt.site/', (dest/'index.html').read_text())
            with self.assertRaises(ValueError):
                build(dest)
