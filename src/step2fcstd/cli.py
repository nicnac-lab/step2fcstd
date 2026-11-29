"""Command line interface (contract in docs/SPEC.md).

``step2fcstd INPUT.stp -o OUTPUT.FCStd [options]``; exit codes 0 = ok, 2 = partial, 1 = failed.
By default the conversion runs in a child Python process (``sys.executable -m step2fcstd``,
portable to Windows: no fork) so that a native crash inside OpenCascade still produces a
``failed`` report and exit code 1.
"""
from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
import threading
import time
from typing import List, Optional

from . import __version__
from .constants import DEFAULT_TOL, PLAN_BUDGET_S, TIME_LIMIT_S, MAX_APPROX_DEV

log = logging.getLogger("step2fcstd")


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # exit 2 means "partial" in the CLI contract: usage errors exit 1 (review M9)
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        sys.exit(1)


def build_parser() -> argparse.ArgumentParser:
    ap = _Parser(prog="step2fcstd",
                 description="Convert a STEP solid into a FreeCAD 1.1 PartDesign model with fully constrained "
                             "sketches driven by a 'Dims' spreadsheet.",
                 epilog="Exit codes: 0 converted and verified within tolerance; 2 converted with flagged regions "
                        "or deviation above tolerance; 1 failed.")
    ap.add_argument("input", help="input STEP file (.stp/.step)")
    ap.add_argument("-o", "--output", required=True, help="output .FCStd file")
    ap.add_argument("--report", help="report JSON path (default: OUTPUT.report.json)")
    ap.add_argument("--dims-csv", metavar="CSV", help="also write the Dims table (alias, value, unit, formula, "
                                                     "description) as CSV")
    ap.add_argument("--tolerance", type=float, default=DEFAULT_TOL,
                    help=f"verification / fitting tolerance in mm (default {DEFAULT_TOL})")
    ap.add_argument("--snap", type=float, default=None, metavar="S",
                    help="snap dimensions within min(S/2, tol/4) of a round value (1, 0.5, 0.25, 0.1, ... down to S); "
                         "snapped values are listed in the report")
    ap.add_argument("--axis", choices=["X", "Y", "Z"], help="force the primary extrusion axis (no revolve plan)")
    ap.add_argument("--no-blends", action="store_true", help="do not recognise 3D fillets / chamfers")
    ap.add_argument("--no-approx", action="store_true", help="do not approximate freeform regions (leave them flagged)")
    ap.add_argument("--max-approx-dev", type=float, default=MAX_APPROX_DEV, metavar="MM",
                    help=f"largest deviation accepted for a freeform approximation (default {MAX_APPROX_DEV} mm)")
    ap.add_argument("--plan-budget", type=float, default=PLAN_BUDGET_S, metavar="S",
                    help=f"seconds allowed for trying extra axes (default {PLAN_BUDGET_S:g})")
    ap.add_argument("--time-limit", type=float, default=TIME_LIMIT_S, metavar="S",
                    help=f"overall recognition time limit; on expiry the rest is flagged (default {TIME_LIMIT_S:g})")
    ap.add_argument("--no-guard", action="store_true", help="do not run the conversion in a child process")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("-q", "--quiet", action="store_true", help="only errors")
    g.add_argument("-v", "--verbose", action="store_true", help="detailed progress (planning, features)")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return ap


def _setup_logging(args) -> None:
    level = logging.WARNING if args.quiet else (logging.DEBUG if args.verbose else logging.INFO)
    h = logging.StreamHandler(sys.stderr)
    h.setFormatter(logging.Formatter("%(message)s"))
    log.handlers[:] = [h]
    log.setLevel(level)
    log.propagate = False


def _out_path(p: str) -> str:
    return p if p.lower().endswith(".fcstd") else p + ".FCStd"


def _guarded(argv: List[str], args) -> int:
    env = dict(os.environ)
    env["STEP2FCSTD_CHILD"] = "1"
    env["STEP2FCSTD_PARENT"] = str(os.getpid())
    out = _out_path(args.output)
    rep_path = args.report or (os.path.splitext(out)[0] + ".report.json")
    if os.path.exists(rep_path):
        try:
            os.remove(rep_path)
        except OSError:
            pass
    try:
        rc = subprocess.run([sys.executable, "-m", "step2fcstd"] + list(argv), env=env).returncode
    except OSError as e:
        rc = -1
        log.error("could not start the converter process: %s", e)
    # a native crash can surface as a normal exit code (FreeCAD's signal handler exits 1),
    # so a "normal" exit only counts when the child also wrote its report (review N-M5)
    if rc in (0, 1, 2) and os.path.exists(rep_path):
        return rc
    try:
        from .report import new_report, write_report
        rep = new_report(args.input, out, "")
        rep["status"] = "failed"
        rep["warnings"].append(f"converter process exited with code {rc} without a usable report "
                               f"(native crash, or the report could not be written)")
        write_report(rep, rep_path)
    except Exception:
        pass
    log.error("step2fcstd: converter crashed or wrote no report (exit %s)", rc)
    return 1


def _exit_with_parent() -> None:
    """In the guarded child: exit as soon as the parent dies, so that a caller who kills the CLI (for
    example on a timeout) does not leave the converter running (review N-M5)."""
    pid = int(os.environ.get("STEP2FCSTD_PARENT") or 0)
    if not pid:
        return
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        handle = k32.OpenProcess(0x00100000, False, pid)      # SYNCHRONIZE
        if not handle:
            return

        def wait():
            if k32.WaitForSingleObject(handle, 0xFFFFFFFF) == 0:
                os._exit(1)
    else:
        def wait():
            while os.getppid() == pid:
                time.sleep(0.5)
            os._exit(1)
    threading.Thread(target=wait, daemon=True).start()


def write_dims_csv(rep: dict, path: str) -> None:
    """Write the Dims table of a report as CSV (alias, value, unit, formula, description)."""
    import csv
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["alias", "value", "unit", "formula", "description"])
        for row in rep.get("dims_table", []):
            w.writerow([row["alias"], row["value"], row["unit"], row.get("formula") or "", row.get("description", "")])


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = build_parser()
    args = ap.parse_args(argv)
    if not args.tolerance > 0:
        ap.error("--tolerance must be > 0")
    if args.snap is not None and not args.snap > 0:
        ap.error("--snap must be > 0")
    if not args.max_approx_dev > 0:
        ap.error("--max-approx-dev must be > 0")
    _setup_logging(args)
    if not args.no_guard and not os.environ.get("STEP2FCSTD_CHILD"):
        return _guarded(argv, args)
    if os.environ.get("STEP2FCSTD_CHILD"):
        _exit_with_parent()
    out = _out_path(args.output)
    try:
        from .fc import quiet_console
    except ImportError as e:      # FreeCADNotFound: explain, and still honour the report contract
        log.error("%s", e)
        from .report import new_report, write_report
        rep = new_report(args.input, out, "")
        rep["warnings"].append(str(e).splitlines()[0])
        write_report(rep, args.report or (os.path.splitext(out)[0] + ".report.json"))
        return 1
    quiet_console()
    from .convert import Options, convert_file

    opts = Options(tolerance=args.tolerance, snap=args.snap, quiet=args.quiet, axis=args.axis,
                   plan_budget=args.plan_budget, time_limit=args.time_limit, blends=not args.no_blends,
                   approximate=not args.no_approx, max_approx_dev=args.max_approx_dev)
    rep, code = convert_file(args.input, out, opts, args.report, log.debug)
    if args.dims_csv:
        try:
            write_dims_csv(rep, args.dims_csv)
        except OSError as e:
            log.error("cannot write %s: %s", args.dims_csv, e)
    dev = rep.get("max_deviation_mm")
    log.info("status=%s features=%d sketches_fc=%s max_dev=%s flagged=%d time=%ss", rep["status"],
             len(rep["features"]), rep["all_sketches_fully_constrained"],
             None if dev is None else round(dev, 5), len(rep["flagged"]), rep["timings_s"]["total"])
    return code


if __name__ == "__main__":
    sys.exit(main())
