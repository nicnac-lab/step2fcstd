"""End-to-end conversion pipeline."""
import os
import time
import traceback

from .fc import App, Part, version_string
from .load import load_step, prepare_shape, LoadError
from .plan import best_plan, plan_axis, axis_order
from .naming import Dims
from .build import Builder
from .freeform import flag_record, unsupported_faces
from .verify import verify
from .report import new_report, write_report


class Options:
    def __init__(self, tolerance=0.01, snap=None, quiet=False, axis=None, plan_budget=25.0,
                 overcut=1.0, verify_budget=2500):
        self.tolerance = tolerance
        self.snap = snap
        self.quiet = quiet
        self.axis = axis
        self.plan_budget = plan_budget
        self.overcut = overcut
        self.verify_budget = verify_budget


def _plan(T, opts, log):
    axes = [opts.axis] if opts.axis else axis_order(T)
    t0 = time.time()
    plans = []
    for i, a in enumerate(axes):
        if i > 0 and time.time() - t0 > opts.plan_budget:
            log(f"planning budget exhausted; skipping axis {a}")
            break
        try:
            p = plan_axis(T, a, opts.tolerance, opts.overcut, log)
        except Exception as e:
            from .plan import Plan
            p = Plan(a)
            p.ok = False
            p.notes.append(f"planning along {a} failed: {e!r}")
            log(traceback.format_exc())
        log(f"plan {a}: ok={p.ok} features={len(p.features)} leftover={len(p.leftover)} "
            f"score={p.score()} ({p.time:.1f}s)")
        plans.append(p)
        if p.ok and not p.leftover and len(p.features) == 1:
            break   # a single clean feature cannot be beaten
        # estimate: another axis costs about as long as this one
        if p.ok and time.time() - t0 + p.time > opts.plan_budget:
            log("skipping remaining axes (planning budget)")
            break
    plans.sort(key=lambda p: p.score())
    return plans[0], plans


def convert_shape(T, out_path, opts, rep=None, log=None, input_label="<shape>"):
    """Convert a prepared solid. Returns (report, exit_code)."""
    log = log or (lambda *a: None)
    t_start = time.time()
    rep = rep or new_report(input_label, out_path, version_string())
    tol = opts.tolerance
    t0 = time.time()
    best, plans = _plan(T, opts, log)
    rep["timings_s"]["recognise"] = round(time.time() - t0, 3)
    for p in plans:
        for n in p.notes:
            if p is best:
                rep["warnings"].append(n)
    if not best.ok or not best.features:
        rep["status"] = "failed"
        rep["warnings"].append("no usable feature plan")
        return rep, 1
    rep["primary_axis"] = best.axis
    t0 = time.time()
    out = _build_verify(T, best, opts, opts.snap, out_path, log)
    if opts.snap and out["dims"].snapped and out["dev"] > tol:
        log(f"snapped model deviates {out['dev']:.4g} mm; rebuilding without snapping")
        _close(out["res"])
        out2 = _build_verify(T, best, opts, None, out_path, log)
        out2["fields"]["warnings"] = [f"snapping moved geometry by {out['dev']:.4g} mm (> tolerance); "
                                      f"dims left unsnapped"] + out2["fields"]["warnings"]
        out = out2
    rep["timings_s"]["build"] = round(out["t_build"], 3)
    rep["timings_s"]["verify"] = round(out["t_verify"], 3)
    f = out["fields"]
    rep["warnings"] += f.pop("warnings")
    rep.update(f)
    res = out["res"]
    if out["failed"]:
        rep["status"] = "failed"
        _close(res)
        rep["timings_s"]["total"] = round(time.time() - t_start, 3)
        return rep, 1
    try:
        if os.path.exists(out_path):
            os.remove(out_path)
        res.doc.saveAs(out_path)
    except Exception as e:
        rep["status"] = "failed"
        rep["warnings"].append(f"save failed: {e!r}")
        _close(res)
        return rep, 1
    good = out["good"]
    rep["status"] = "ok" if good else "partial"
    if out["dev"] > tol and not rep["flagged"]:
        rep["warnings"].append(f"max deviation {out['dev']:.4g} mm exceeds tolerance {tol} mm")
    if not rep["all_sketches_fully_constrained"]:
        rep["warnings"].append("not all sketches are fully constrained")
    _close(res)
    rep["timings_s"]["total"] = round(time.time() - t_start, 3)
    return rep, (0 if good else 2)


def _close(res):
    try:
        App.closeDocument(res.doc.Name)
    except Exception:
        pass


def _build_verify(T, best, opts, snap, out_path, log):
    tol = opts.tolerance
    t0 = time.time()
    dims = Dims(snap=snap, max_change=min(snap / 2, tol / 4) if snap else None)
    name = os.path.splitext(os.path.basename(out_path))[0] or "Model"
    name = "".join(ch if ch.isalnum() else "_" for ch in name) or "Model"
    b = Builder(dims, tol, log, name)
    for f in best.features:
        try:
            b.add_feature(f)
        except Exception as e:
            b.res.warnings.append(f"feature {f} raised {e!r}")
            log(traceback.format_exc())
    lefts = []
    flagged = list(b.res.flagged)
    for sol, kind, note in best.leftover:
        rec, faces = flag_record(T, sol, kind, note, tol)
        flagged.append(rec)
        lefts.append((sol, kind, note, faces))
    warnings = []
    try:
        b.add_reference(T, lefts, None)
    except Exception as e:
        warnings.append(f"could not add reference geometry: {e!r}")
    res = b.finish()
    warnings += res.warnings
    fields = {
        "sketches": res.sketches,
        "features": [{"name": r.name, "type": r.ftype, "sketch": r.sketch,
                      "volume_delta": round(r.volume_delta, 6) if r.volume_delta is not None else None,
                      "expected_volume_delta": round(r.expected_delta, 6) if r.expected_delta is not None else None}
                     for r in res.features],
        "dims": dims.as_dict(),
        "flagged": flagged,
        "all_sketches_fully_constrained": bool(res.sketches) and all(s["fully_constrained"] for s in res.sketches),
        "unsupported_input_faces": len(unsupported_faces(T)),
    }
    if dims.snapped:
        fields["snapped"] = dims.snapped
    t_build = time.time() - t0
    t0 = time.time()
    shp = res.shape
    out = {"res": res, "dims": dims, "fields": fields, "t_build": t_build, "failed": False,
           "good": False, "dev": float("inf")}
    if shp is None or shp.isNull() or not res.features:
        warnings.append("body has no shape")
        out["failed"] = True
    else:
        v = verify(T, shp, [f["bbox"] for f in flagged], tol, opts.verify_budget)
        fields.update({k: v[k] for k in ("volume_ref", "volume_out", "volume_rel_error", "max_deviation_mm")})
        fields["verification"] = {k: v[k] for k in v if k not in ("volume_ref", "volume_out", "volume_rel_error",
                                                                  "max_deviation_mm")}
        dev = v["max_deviation_mm"] if v["max_deviation_mm"] is not None else float("inf")
        try:
            nsol = len(shp.Solids)
        except Exception:
            nsol = 0
        if nsol != 1:
            warnings.append(f"body has {nsol} solids")
        out["dev"] = dev
        out["good"] = (dev <= tol and not flagged and fields["all_sketches_fully_constrained"]
                       and v["volume_rel_error"] <= max(1e-5, 0.5 * tol * T.Area / T.Volume) and nsol == 1)
    fields["warnings"] = warnings
    out["t_verify"] = time.time() - t0
    return out


def convert_file(inp, out_path, opts, report_path=None, log=None):
    log = log or (lambda *a: None)
    t_start = time.time()
    rep = new_report(inp, out_path, version_string())
    code = 1
    try:
        t0 = time.time()
        try:
            T = load_step(inp, rep["warnings"])
        except LoadError as e:
            rep["warnings"].append(str(e))
            rep["status"] = "failed"
            raise _Done()
        rep["timings_s"]["load"] = round(time.time() - t0, 3)
        rep, code = convert_shape(T, out_path, opts, rep, log, inp)
    except _Done:
        code = 1
    except Exception as e:
        rep["status"] = "failed"
        rep["warnings"].append(f"internal error: {e!r}")
        log(traceback.format_exc())
        code = 1
    rep["timings_s"]["total"] = round(time.time() - t_start, 3)
    write_report(rep, report_path or (os.path.splitext(out_path)[0] + ".report.json"))
    return rep, code


class _Done(Exception):
    pass
