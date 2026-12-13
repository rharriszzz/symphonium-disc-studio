# Chopin · Étude in E major, Op. 10 No. 3

Can the mechanism play all five quick repeats in the shortened Étude?
The [music entry](../../../../web/public/index.html?track=op10-repeats)
and [mechanism test](../../../../web/public/index.html?collection=tests)
use the same one-turn preview. Each bar button starts 0.8 s before its pair.
The simulation assumes both strikes work. Compare with **One turn · shortened**
under the Étude to hear the previous 108-hole arrangement.

## What changed

The pickup and bars 1–5 lead directly into bar 14 and end on the first beat
of bar 21. The [new score](../restored.json) keeps all 108 attacks in the
[previous reduction](../compact.json) and restores five melody attacks.
This gives 63 melody notes and 50 accompaniment notes in 28.126 s. The box
plays in C. The existing B♯ to B adjustment in bar 15 remains before transposition.

Each repeat is one sixteenth apart, or 275.745 ms at design speed. The ten
holes in these five pairs are 0.100 in (2.540 mm) in diameter. Equal sizes
within each pair keep the same trailing-edge correction on both strikes.
The other 103 holes remain 0.116 in (2.9464 mm). There is no octave shift
or added delay for the repeats.

| Bar | Tine | First strike (s) | Second (s) | Closest edges (mm) | Solid material passing the tine track (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| 2 | E5 | 3.033 | 3.309 | 0.606 | 53.1 |
| 3 | F5 | 5.239 | 5.515 | 0.790 | 65.5 |
| 5 | E5 | 9.651 | 9.927 | 0.606 | 53.1 |
| 14 | A5 | 11.857 | 12.133 | 1.159 | 86.4 |
| 15 | C6 | 14.063 | 14.339 | 1.528 | 103.6 |

The solid interval measures travel between openings along the wheel track.
The instant the wheel can engage again is unknown. The [preflight](preflight.json)
flags 12 intervals in the whole arrangement below one or both factory minima.
The five restored pairs have the shortest attack intervals. Their differing radii give a useful
comparison at identical musical spacing. E5 occurs twice as a consistency check.

## Physical trial

1. Before cutting, follow the [stock and latch checks](../../../../docs/TEST_DISC.md).
   Confirm the supplier can hold both finished diameters and the 0.606 mm
   bridge in the selected material. The geometry assumes the original
   0.020 in (0.508 mm) sheet and 2.20 mm effective trailing-edge travel.
   Travel for smaller holes has yet to be measured.
2. The experimental [DXF](chopin-mm.dxf) uses millimetres, a 177.8 mm perimeter,
   a 5.08 mm mounting hole and 143 drive openings. Use the [SVG](preview.svg)
   and [printable guide](guide.pdf) for inspection. No order has been placed.
3. Save a fresh copy of the [results sheet](recording.csv) outside this folder.
   Record stock, measured thickness and both finished diameters for each pair.
   Record five complete turns once running steadily. Align each turn to the
   opening G4 pickup. Multiply listed times by measured turn length / 28.126.
4. Count clear attacks at each pair. Write 2, 1, 0 or ? and note which strike
   was missing or late. Mark any skips elsewhere. Compare bars 2 and 5 first.
   If first strikes also fail, investigate hole entry and stock fit before
   attributing missed second strikes to reset. Different tines and musical
   context also affect audibility. This test alone cannot set a universal limit.

## Rebuild and source

Run `PYTHONPATH=src python3 scripts/build_chopin_test.py` at the project root
with Python 3.11+, NumPy, SciPy, Matplotlib and FFmpeg. This regenerates the
score, preview audio, cutting files, checks, printable page and blank CSV.
The source for the five added attacks is the second and third sixteenth
of each listed bar, counted from the first full bar after the pickup.

Adapted from [First Editions of Fryderyk Chopin’s Music](https://github.com/pl-wnifc/humdrum-chopin-first-editions/blob/main/kern/010-1b-Sm-003.krn),
© 2017–2021 The Fryderyk Chopin Institute (nifc.pl), chopinscores.org,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The excerpt,
transposition, pitch adjustment and rewritten accompaniment are adaptations.
