"""Nominal CAD clearances for reviewing a prototype before requesting a quote."""
from __future__ import annotations

import math
from .geometry import drive_hole_vertices, music_diameter, music_hole_angle, track_radius


def point_segment_distance(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length_squared = dx*dx + dy*dy
    if length_squared == 0:
        return math.dist(p, a)
    t = max(0, min(1, ((p[0]-a[0])*dx + (p[1]-a[1])*dy) / length_squared))
    return math.hypot(p[0] - a[0] - t*dx, p[1] - a[1] - t*dy)


def edges(polygon):
    return list(zip(polygon, polygon[1:] + polygon[:1]))


def cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])


def inside_convex_polygon(point, polygon):
    signs = [cross(a, b, point) for a, b in edges(polygon)]
    return all(s >= 0 for s in signs) or all(s <= 0 for s in signs)


def polygon_distance(first, second):
    if any(inside_convex_polygon(p, second) for p in first):
        return 0
    if any(inside_convex_polygon(p, first) for p in second):
        return 0
    for a, b in edges(first):
        for c, d in edges(second):
            if cross(a, b, c)*cross(a, b, d) < 0 and cross(c, d, a)*cross(c, d, b) < 0:
                return 0
    return min(
        min(point_segment_distance(p, a, b) for p in first for a, b in edges(second)),
        min(point_segment_distance(p, a, b) for p in second for a, b in edges(first)),
    )


def circle_polygon_clearance(center, radius, polygon):
    if inside_convex_polygon(center, polygon):
        return -radius
    return min(point_segment_distance(center, a, b) for a, b in edges(polygon)) - radius


# Independent minima across 2,466 pairs. These are comparison points, not
# mechanical limits. See docs/TEST_DISC.md.
FACTORY_MIN_ARC_MM = 4.349
FACTORY_MIN_SOLID_MS = 278.3


def track_half_span(center_radius, hole_radius, path_radius):
    """Angular half-width of an opening along a wheel's circular path.

    None means the wheel centerline misses the opening. The half-angle
    form of the cosine rule also handles a tangent and small angles.
    """
    excess = hole_radius**2 - (center_radius - path_radius)**2
    if excess < -1e-14:
        return None
    return 2*math.asin(math.sqrt(max(0, excess)/(4*center_radius*path_radius)))


def exposed_arcs(circles, contacts):
    """CCW arcs of a merged cut. Preserve a circle if nothing obscures it."""
    covered = {}
    for contact in contacts:
        if contact["same_wheel"] or contact["clearance_mm"] >= -1e-12*25.4:
            continue
        i, j = contact["indices"]
        for a, b in ((i, j), (j, i)):
            (x, y), r = circles[a]
            (u, v), s = circles[b]
            d = math.hypot(u-x, v-y)
            if d <= abs(r-s):
                # Such a cut already reaches the other wheel's path.
                continue
            theta = math.atan2(v-y, u-x)
            half = math.acos(max(-1, min(1, (d*d+r*r-s*s)/(2*d*r))))
            start = (theta-half) % math.tau
            covered.setdefault(a, []).append((start, start+2*half))

    arcs = {}
    for index, spans in covered.items():
        spans.sort()
        # The last span may cover the first across angle zero.
        end = spans[-1][1]-math.tau
        arcs[index] = []
        for start, stop in spans:
            if start > end:
                arcs[index].append((end, start))
            end = max(end, stop)
    return arcs


def music_review(arrangement, geometry, *, start_angle_degrees=230):
    """Review compensated cuts and successive openings on each star wheel."""
    turn = arrangement["revolution_seconds"]
    circles = []
    tracks = {}
    path_hits = []
    for i, event in enumerate(arrangement["events"]):
        track = event["track"]
        r = track_radius(geometry, track)
        angle = music_hole_angle(geometry, event, turn, start_angle_degrees)
        size = music_diameter(geometry, event) / 2
        half = track_half_span(r, size, r)
        for other in (track-1, track+1):
            if 1 <= other <= geometry["note_system"]["track_count"]:
                span = track_half_span(r, size, track_radius(geometry, other))
                if span is not None:
                    path_hits.append(dict(index=i, track=track, other=other, span_degrees=math.degrees(2*span)))
        center = (r*math.cos(angle), r*math.sin(angle))
        if not all(map(math.isfinite, center)):
            raise ValueError("music-hole coordinates must be finite")
        circles.append((center, size))
        # Follow trailing edges in release order. The entire next opening
        # must pass between consecutive trailing edges, even for mixed sizes.
        tracks.setdefault(track, []).append((event["time_seconds"], 2*half))

    contacts = []
    minimum = None
    events = arrangement["events"]
    for i, (p, a) in enumerate(circles):
        for j in range(i+1, len(circles)):
            q, b = circles[j]
            gap = math.dist(p, q) - a - b
            if minimum is None or gap < minimum:
                minimum = gap
            if gap <= 1e-12:  # include nominal tangency despite roundoff
                contacts.append(dict(indices=[i, j], same_wheel=events[i]["track"] == events[j]["track"],
                                     clearance_mm=gap*25.4))

    pairs = []
    for track, openings in sorted(tracks.items()):
        if len(openings) < 2:
            continue
        openings.sort()
        first, span = openings[0]
        for (t, _), (u, width) in zip(openings, openings[1:] + [(first+turn, span)]):
            solid = (u-t)*math.tau/turn - width
            arc = solid * track_radius(geometry, track)*25.4
            ms = solid * turn * 1000/math.tau
            pairs.append(dict(track=track, first_s=t, next_s=u if u < turn else first,
                              arc_mm=arc, solid_ms=ms))
    reset = None
    if pairs:
        reset = dict(pairs=len(pairs),
                     shortest_arc=min(pairs, key=lambda p: p["arc_mm"]),
                     shortest_time=min(pairs, key=lambda p: p["solid_ms"]),
                     below_factory=sum(p["arc_mm"] < FACTORY_MIN_ARC_MM or
                                       p["solid_ms"] < FACTORY_MIN_SOLID_MS for p in pairs))
    return dict(circles=circles, minimum_in=minimum, contacts=contacts, reset=reset,
                path_hits=path_hits, arcs=exposed_arcs(circles, contacts))


def prototype_preflight(arrangement, geometry, *, start_angle_degrees=230, label_diameter_in=1.5):
    disc_radius = float(geometry["disc"]["diameter"]) / 2
    center_radius = float(geometry["disc"]["center_hole_diameter"]) / 2
    note_radius = float(geometry["note_system"]["note_hole_diameter"]) / 2
    if not all(math.isfinite(n) and n > 0 for n in (disc_radius, center_radius, note_radius, label_diameter_in)):
        raise ValueError("disk, hole and label dimensions must be positive and finite")
    count = int(geometry["drive_ring"]["hole_count"])
    if count < 2:
        raise ValueError("drive ring needs at least two openings")
    polygons = [drive_hole_vertices(geometry, i) for i in range(count)]
    if not all(math.isfinite(n) for polygon in polygons for point in polygon for n in point):
        raise ValueError("drive-hole coordinates must be finite")
    review = music_review(arrangement, geometry, start_angle_degrees=start_angle_degrees)
    music = review["circles"]
    if not music:
        raise ValueError("prototype must have at least one music hole")
    clearances = {
        "drive_to_drive": min(polygon_distance(polygons[i], polygons[(i+1) % count]) for i in range(count)),
        "drive_to_outer_edge": disc_radius - max(math.hypot(*p) for polygon in polygons for p in polygon),
        "drive_to_center_hole": min(circle_polygon_clearance((0, 0), center_radius, p) for p in polygons),
        "music_to_drive": min(circle_polygon_clearance(p, size, polygon) for p, size in music for polygon in polygons),
        "music_to_outer_edge": disc_radius - max(math.hypot(*p) + size for p, size in music),
        "music_to_center_hole": min(math.hypot(*p) - size - center_radius for p, size in music),
        "label_to_innermost_possible_music_hole": track_radius(geometry, 1) - max([note_radius]+[size for _, size in music]) - label_diameter_in/2,
    }
    problems = [name for name, value in clearances.items() if value <= 0]
    if review["minimum_in"] is not None:
        clearances["music_to_music"] = review["minimum_in"]
    contacts = review["contacts"]
    same = sum(c["same_wheel"] for c in contacts)
    if same:
        i, j = next(c["indices"] for c in contacts if c["same_wheel"])
        a, b = (arrangement["events"][index] for index in (i, j))
        problems.append(f"music_to_music ({same} same-wheel contacts, first on track {a['track']} "
                        f"at {a['time_seconds']:.3f} and {b['time_seconds']:.3f} s)")
    if review["path_hits"]:
        hit = review["path_hits"][0]
        problems.append(f"track {hit['track']} opening reaches wheel path {hit['other']} "
                        f"over {hit['span_degrees']:.3f} degrees")
    if center_radius >= disc_radius or label_diameter_in/2 <= center_radius:
        problems.append("center_hole_fit_in_disk_and_label")
    if problems:
        raise ValueError("cut geometry conflict: " + ", ".join(problems))
    center_fit = None
    if "center_post_diameter" in geometry["disc"]:
        post = float(geometry["disc"]["center_post_diameter"])
        clearance = center_radius*2 - post
        if not math.isfinite(post) or post <= 0 or clearance <= 0:
            raise ValueError("center_hole_to_post: nominal hole must clear the metal post")
        center_fit = {"post_diameter_in": post, "nominal_hole_diameter_in": center_radius*2,
                      "diametral_clearance_in": clearance, "radial_clearance_in": clearance/2,
                      "diametral_clearance_mm": clearance*25.4,
                      "status": "positive nominal clearance; finished-hole tolerance and fit unverified"}
    times = sorted(event["time_seconds"] for event in arrangement["events"])
    gaps = [b-a for a, b in zip(times, times[1:])]
    gaps.append(arrangement["revolution_seconds"] - times[-1] + times[0])
    arcs = review["arcs"]
    counts = {"CIRCLE": len(music)+2-len(arcs), "LINE": count*4}
    if arcs:
        counts["ARC"] = sum(map(len, arcs.values()))
    return {
        "status": ("adjacent openings share boundaries" if contacts else "nominal CAD has positive clearances")
                  + "; supplier process and fit unverified",
        "different_wheel_contacts": len(contacts),
        "units": "inch", "disc_diameter_in": disc_radius*2,
        "expected_dxf_counts": counts,
        "drive_openings": count, "music_holes": len(music),
        "tracks_present": sorted(set(e["track"] for e in arrangement["events"])),
        "clearances_in": clearances,
        "clearances_mm": {name: value*25.4 for name, value in clearances.items()},
        "minimum_attack_gap_seconds": min(gaps),
        "wheel_reset": review["reset"],
        "release": geometry["timing"]["release"],
        "center_fit": center_fit,
        "limits": "nominal geometry only; excludes kerf, tolerances, corner rounding, thickness, finished post fit and tine reset/decay",
    }
