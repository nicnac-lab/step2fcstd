"""Command line interface (contract in docs/SPEC.md)."""
import argparse
import sys


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # exit 2 means "partial" in the CLI contract: usage errors exit 1 (review M9)
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        sys.exit(1)


def _guarded(argv, args):
    """Run the conversion in a child process so that a native crash (segfault inside OCC) still
    leaves a 'failed' report and exit code 1 (review H1 defence in depth)."""
    import json
    import os
    import subprocess
    env = dict(os.environ)
    env["STEP2FCSTD_CHILD"] = "1"
    rep_path = args.report or (os.path.splitext(args.output)[0] + ".report.json")
    if os.path.exists(rep_path):
        try:
            os.remove(rep_path)
        except OSError:
            pass
    p = subprocess.run([sys.executable, "-m", "step2fcstd"] + list(argv), env=env)
    if p.returncode in (0, 1, 2):
        return p.returncode
    try:
        from .report import new_report, write_report
        rep = new_report(args.input, args.output, "")
        rep["status"] = "failed"
        rep["warnings"].append(f"converter process died with exit code {p.returncode} (native crash)")
        write_report(rep, rep_path)
    except Exception:
        pass
    print(f"step2fcstd: converter crashed (exit {p.returncode})", file=sys.stderr)
    return 1


def main(argv=None):
    import os
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = _Parser(prog="step2fcstd",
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
    ap.add_argument("--time-limit", type=float, default=150.0,
                    help="overall recognition time limit in seconds; on expiry the rest is flagged")
    ap.add_argument("--no-guard", action="store_true", help="do not run the conversion in a child process")
    args = ap.parse_args(argv)
    if not args.tolerance > 0:
        ap.error("--tolerance must be > 0")
    if args.snap is not None and not args.snap > 0:
        ap.error("--snap must be > 0")
    if not args.no_guard and not os.environ.get("STEP2FCSTD_CHILD"):
        return _guarded(argv, args)

    from .fc import quiet_console
    quiet_console()
    from .convert import Options, convert_file

    def log(*a):
        if not args.quiet:
            print(*a, file=sys.stderr, flush=True)

    opts = Options(tolerance=args.tolerance, snap=args.snap, quiet=args.quiet, axis=args.axis,
                   plan_budget=args.plan_budget, time_limit=args.time_limit)
    rep, code = convert_file(args.input, args.output, opts, args.report, log)
    if not args.quiet:
        dev = rep.get("max_deviation_mm")
        print(f"status={rep['status']} features={len(rep['features'])} sketches_fc={rep['all_sketches_fully_constrained']} "
              f"max_dev={dev if dev is None else round(dev, 5)} flagged={len(rep['flagged'])} "
              f"time={rep['timings_s']['total']}s", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
