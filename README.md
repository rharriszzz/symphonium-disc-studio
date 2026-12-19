# Symphonium Disc Studio

Design and audition interchangeable discs for the 20-note Mr. Christmas Holiday Symphonium. An independent project. All dimensions and repeat limits are experimental.

[Listen in the Symphonium Listening Room](https://symphonium-listening-room.rharriszzz.chatgpt.site/) to hear 28 pieces and three mechanism tests. Choose a version, compare the music box with a modeled piano where available, or select a disc to inspect its holes.

[Play Bach and Grieg](https://symphonium-listening-room.rharriszzz.chatgpt.site/?collection=bach-grieg) to hear five pieces in order. The Musette and Bourrée II play both strains once. The cello Gavotte, Watchman’s Song and Bell Ringing use their openings. Each takes one 28.126-second turn. The [score credits](MUSIC.md) identify the historical editions. Rebuild the five arrangements and lossless recordings with `PYTHONPATH=src python3 scripts/bach_grieg.py`. Wheel reset remains untested, especially for the Musette’s quick repetitions.

## Licensing

The [MIT license](LICENSE) permits commercial and noncommercial reuse of the software with the required notices. Music, arrangements, rendered audio and disc layouts have separate terms.

- For tracks marked [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), keep the required credit, link the license and indicate changes.
- For tracks marked [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) or [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/), also share adaptations under the corresponding license or a permitted compatible license.
- For the remaining tracks, the project reserves any rights it holds in the new contributions. No rights are claimed in underlying public-domain music.

Read [music credits and terms](MUSIC.md) before sharing. The three Fauré excerpts follow the [Hamelle piano edition](https://catalogue.bnf.fr/ark:/12148/cb42982677p). [rights.json](rights.json) identifies each clip, including comparisons.

## Try it

[Play the interactive Pavane demo](https://rharriszzz.github.io/symphonium-disc-studio/) on GitHub Pages. Switch between music box and piano while the disc turns. The page uses bars 27–34, the two published recordings and the matching hole layout.

To build that page locally, run `python3 pages/build.py` from the repository root with an empty or absent `output/pages` directory. Preview with `python3 -m http.server 8000 --bind 127.0.0.1 --directory output/pages`. The Pages workflow publishes that directory alone. If the excerpt changes, refresh the two MP3s in `pages/` from the reviewed web build and recheck the credits and layout.

Open [listening/index.html](listening/index.html) locally in Chrome. Keep its adjacent files together. Run `python3 scripts/build_listening.py` for standalone HTML in output/review. See [web](web/README.md) for the single-disc playlist with moving diagrams.

For the core CLI use Python 3.11 or later from this directory.

```sh
export PYTHONPATH=src:scripts
python3 -m symphonium_disc_maker.cli validate examples/minimal_example.json
python3 -m symphonium_disc_maker.cli svg --help
python3 -m symphonium_disc_maker.cli dxf --help
```

[Label printing](docs/LABELS.md) · [Dimensions](docs/REFERENCE_CHECK.md) · [Release timing](docs/RELEASE_TIMING.md) · [Tine model](docs/TINE_ACOUSTICS.md) · [Test disc](docs/TEST_DISC.md)

## Reproduce the builds

Reference environment here was Linux, Python 3.14.4, Node 24.24.0, FFmpeg 8.0.1 with libmp3lame and the analysis packages in requirements-reference.txt (distribution build of Matplotlib). For other environments install the analysis extra from pyproject.toml. The core geometry and SVG/DXF export use only Python’s standard library. Rendering, scans and PDF generation require extras.

```sh
export PYTHONPATH=src:scripts
python3 -m unittest discover -s tests
node tests/playback.test.cjs
python3 scripts/render_physical_discs.py --output output/rebuilt
diff -qr audio/physical output/rebuilt
```

To rebuild the three Pavane excerpts and their piano references from the hand-entered score, run `PYTHONPATH=src python3 scripts/pavane.py`. In a disposable checkout run `python3 scripts/render_piano.py` to regenerate the 28 sample-free piano clips from listening/piano.json. Then rerun the tests to compare hashes. The committed lossless clips are the starting point for the site. Some historic arrangements have no upstream transcription program here. Use their individual credits to locate the scores.

The scan studies take local inputs. The full verify_response.py experiment needs a matching reference scan with 145 notes on 19 tracks, its audio and aligned profiles. It is independent of the builds above.
