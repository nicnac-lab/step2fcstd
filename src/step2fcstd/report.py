"""Report JSON (SPEC contract)."""
import json
import math


def _clean(o):
    if isinstance(o, float):
        if math.isnan(o) or math.isinf(o):
            return None
        return o
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def new_report(inp, out, fc_version):
    return {
        "input": inp, "output": out, "freecad_version": fc_version,
        "status": "failed",
        "volume_ref": 0.0, "volume_out": 0.0, "volume_rel_error": 0.0,
        "max_deviation_mm": None,
        "all_sketches_fully_constrained": False,
        "sketches": [], "features": [], "dims": {}, "flagged": [],
        "timings_s": {"load": 0.0, "recognise": 0.0, "build": 0.0, "verify": 0.0, "total": 0.0},
        "warnings": [],
    }


def write_report(rep, path):
    import os
    import sys
    try:
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(path, "w") as fh:
            json.dump(_clean(rep), fh, indent=2)
    except OSError as e:
        print(f"step2fcstd: cannot write report {path}: {e}", file=sys.stderr)
        json.dump(_clean(rep), sys.stderr, indent=2)
