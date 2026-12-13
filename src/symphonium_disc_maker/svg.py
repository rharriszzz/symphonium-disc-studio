from __future__ import annotations
import math
from pathlib import Path
from .geometry import drive_hole_vertices, music_hole_angle, track_radius
from .preflight import music_review

def _circle(cx, cy, r, cls="cut"):
    return f'<circle class="{cls}" cx="{cx:.4f}" cy="{cy:.4f}" r="{r:.4f}" />'

def build_svg(
    arrangement: dict,
    geometry: dict,
    *,
    start_angle_degrees: float = 230.0,
    include_track_guides: bool = True,
    include_note_labels: bool = True,
) -> str:
    """Build a view of the printed/top face, with chronological holes clockwise."""
    disc = geometry["disc"]
    drive = geometry["drive_ring"]
    notes = geometry["note_system"]

    d = float(disc["diameter"])
    r_disc = d / 2.0
    pad = 0.35
    size = d + 2*pad
    center = size / 2.0
    rev = arrangement["revolution_seconds"]

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}in" height="{size}in" '
        f'viewBox="0 0 {size:.4f} {size:.4f}">',
        '<style>.cut{fill:none;stroke:#000;stroke-width:0.006}'
        '.guide{fill:none;stroke:#888;stroke-width:0.002;stroke-dasharray:0.025 0.025}'
        '.label{font-family:Arial,sans-serif;font-size:0.07px;text-anchor:middle;dominant-baseline:middle}'
        '</style>',
        '<g id="cut">',
        _circle(center, center, r_disc),
        _circle(center, center, float(disc["center_hole_diameter"])/2.0),
    ]

    # Reflect Cartesian y for SVG; each opening follows the radial/tangential axes.
    for i in range(int(drive["hole_count"])):
        points = " ".join(
            f"{center + x:.6f},{center - y:.6f}"
            for x, y in drive_hole_vertices(geometry, i)
        )
        lines.append(f'<polygon class="cut" points="{points}" />')

    review = music_review(arrangement, geometry, start_angle_degrees=start_angle_degrees)
    for i, ((x, y), r) in enumerate(review["circles"]):
        if i not in review["arcs"]:
            lines.append(_circle(center+x, center-y, r))
            continue
        for a, b in review["arcs"][i]:
            # SVG reflects Y, so positive CAD angles sweep counterclockwise.
            x1, y1 = center+x+r*math.cos(a), center-y-r*math.sin(a)
            x2, y2 = center+x+r*math.cos(b), center-y-r*math.sin(b)
            lines.append(f'<path class="cut" d="M{x1:.8f},{y1:.8f} '
                         f'A{r:.8f},{r:.8f} 0 {int(b-a > math.pi)} 0 {x2:.8f},{y2:.8f}" />')

    lines.append('</g>')

    if include_track_guides or include_note_labels:
        lines.append('<g id="annotation">')
        if include_track_guides:
            for track in range(1, notes["track_count"] + 1):
                lines.append(_circle(center, center, track_radius(geometry, track), "guide"))
        if include_note_labels:
            for event in arrangement["events"]:
                angle = music_hole_angle(geometry, event, rev, start_angle_degrees)
                radius = max(0.35, track_radius(geometry, event["track"]) - 0.17)
                x = center + radius * math.cos(angle)
                y = center - radius * math.sin(angle)
                lines.append(
                    f'<text class="label" x="{x:.4f}" y="{y:.4f}">{event["note"]}</text>'
                )
        lines.append('</g>')

    lines.append('</svg>')
    return "\n".join(lines) + "\n"

def write_svg(path: str | Path, arrangement: dict, geometry: dict, **kwargs) -> None:
    Path(path).write_text(build_svg(arrangement, geometry, **kwargs), encoding="utf-8")
