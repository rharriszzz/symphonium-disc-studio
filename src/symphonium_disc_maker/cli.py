from __future__ import annotations
import argparse
import math
from pathlib import Path
from .geometry import load_geometry
from .arrangement import load_arrangement, normalize_arrangement, validate_minimum_same_track_gap
from .svg import write_svg
from .dxf import write_dxf
from .preflight import prototype_preflight
from .labels import write_label_sheet_svg, write_label_sheet_pdf

def _common(parser):
    parser.add_argument("arrangement", help="Arrangement JSON file")
    parser.add_argument("--geometry", default="geometry.json", help="Geometry JSON file")
    parser.add_argument("--start-angle", type=float, default=230.0,
                        help="Arbitrary time-zero layout angle in degrees; positive is counterclockwise from +X on the top face")

def main(argv=None):
    p = argparse.ArgumentParser(prog="symphonium-disc")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_svg = sub.add_parser("svg", help="Generate exact disc SVG")
    _common(p_svg)
    p_svg.add_argument("-o", "--output", required=True)

    p_dxf = sub.add_parser("dxf", help="Generate manufacturing DXF")
    _common(p_dxf)
    p_dxf.add_argument("-o", "--output", required=True)
    p_dxf.add_argument("--inches", action="store_true", help="Write DXF in inches instead of mm")

    p_val = sub.add_parser("validate", help="Validate arrangement")
    _common(p_val)
    p_val.add_argument("--same-track-gap", type=float, default=0.0)

    p_label = sub.add_parser("labels", help="Generate a label sheet SVG or printable PDF")
    p_label.add_argument("--title", required=True)
    p_label.add_argument("--subtitle", default="")
    p_label.add_argument("-o", "--output", required=True)
    p_label.add_argument("--diameter", type=float, default=1.50)
    p_label.add_argument("--geometry", default="geometry.json")
    p_label.add_argument("--center-hole", type=float, help="Label center hole diameter in inches; defaults to geometry")
    p_label.add_argument("--columns", type=int, default=4)
    p_label.add_argument("--rows", type=int, default=5)
    p_label.add_argument("--mode", choices=("combined", "print", "cut"), default="combined")
    p_label.add_argument("--calibration", action="store_true", help="Add a one-inch ruler to a paper-test PDF")

    args = p.parse_args(argv)

    if args.cmd == "labels":
        g = load_geometry(args.geometry)
        ns = g["note_system"]
        maximum = 2 * (ns["inner_track_center_radius"] - ns["note_hole_diameter"] / 2)
        if not math.isfinite(args.diameter) or args.diameter >= maximum:
            p.error(f"label diameter must be smaller than {maximum:.5f} in to stay clear of note holes")
        pdf = Path(args.output).suffix.lower() == ".pdf"
        if args.calibration and not pdf:
            p.error("--calibration is available for PDF output")
        try:
            writer = write_label_sheet_pdf if pdf else write_label_sheet_svg
            writer(
                args.output,
                args.title,
                args.subtitle,
                label_diameter_in=args.diameter,
                center_hole_diameter_in=(args.center_hole if args.center_hole is not None
                                         else g["disc"]["center_hole_diameter"]),
                columns=args.columns,
                rows=args.rows,
                mode=args.mode,
                **({"calibration": args.calibration} if pdf else {}),
            )
        except ValueError as exc:
            p.error(str(exc))
        return 0

    g = load_geometry(args.geometry)
    try:
        a = normalize_arrangement(load_arrangement(args.arrangement), g)
        if args.cmd in ("validate", "dxf"):
            report = prototype_preflight(a, g, start_angle_degrees=args.start_angle)
            if report["different_wheel_contacts"]:
                print(f"{report['different_wheel_contacts']} different-wheel contacts. "
                      "Overlapping cuts are merged and the wheel centerlines remain separate.")
            reset = report["wheel_reset"]
            if reset:
                arc, time = reset["shortest_arc"], reset["shortest_time"]
                print(f"Shortest same-wheel bridge {arc['arc_mm']:.3f} mm on track {arc['track']}. "
                      f"Shortest solid interval {time['solid_ms']:.1f} ms on track {time['track']}.")
                if reset["below_factory"]:
                    print(f"ADVISORY: {reset['below_factory']} pairs tighter than the 16 factory discs "
                          "in distance or transit time. Wheel reset unverified.")
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 2

    if args.cmd == "svg":
        write_svg(args.output, a, g, start_angle_degrees=args.start_angle)
    elif args.cmd == "dxf":
        write_dxf(
            args.output, a, g,
            start_angle_degrees=args.start_angle,
            millimeters=not args.inches
        )
    elif args.cmd == "validate":
        warnings = validate_minimum_same_track_gap(a, args.same_track_gap)
        print(f"{len(a['events'])} events; {a['revolution_seconds']:.3f} s/revolution")
        if warnings:
            for warning in warnings:
                print("WARNING:", warning)
            return 2
        print("Nominal wheel paths and cut geometry OK")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
