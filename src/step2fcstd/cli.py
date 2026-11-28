"""Command line interface (contract in docs/SPEC.md)."""
import argparse
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(prog="step2fcstd",
                                 description="Convert a STEP solid into a fully constrained FreeCAD PartDesign model.")
    ap.add_argument("input", help="input STEP file")
    ap.add_argument("-o", "--output", required=True, help="output .FCStd")
    ap.add_argument("--report", help="report JSON path (default OUTPUT.report.json)")
    ap.add_argument("--snap", type=float, default=None,
                    help="snap dimensions within SNAP/2 of a round value (1, 0.5, 0.25, 0.1, ... down to SNAP)")
    ap.add_argument("--tolerance", type=float, default=0.01, help="verification / fitting tolerance in mm")
    ap.add_argument("--quiet", action="store_true", help="no progress output")
    ap.add_argument("--axis", choices=["X", "Y", "Z"], help="force the primary extrusion axis")
    ap.add_argument("--plan-budget", type=float, default=25.0, help="seconds allowed for trying extra axes")
    args = ap.parse_args(argv)

    from .fc import quiet_console
    quiet_console()
    from .convert import Options, convert_file

    def log(*a):
        if not args.quiet:
            print(*a, file=sys.stderr, flush=True)

    opts = Options(tolerance=args.tolerance, snap=args.snap, quiet=args.quiet, axis=args.axis,
                   plan_budget=args.plan_budget)
    rep, code = convert_file(args.input, args.output, opts, args.report, log)
    if not args.quiet:
        dev = rep.get("max_deviation_mm")
        print(f"status={rep['status']} features={len(rep['features'])} sketches_fc={rep['all_sketches_fully_constrained']} "
              f"max_dev={dev if dev is None else round(dev, 5)} flagged={len(rep['flagged'])} "
              f"time={rep['timings_s']['total']}s", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
