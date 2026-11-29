"""End-to-end conversion pipeline."""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple  # noqa: F401
import os
import time
import traceback

from .fc import App, Part, version_string
from .load import load_step, LoadError
from .plan import plan_axis, axis_order
from .naming import Dims
from .build import Builder, add_blend, FeatureRecord
from .blends import find_groups, defeature
from .freeform import flag_record, unsupported_faces
from .verify import verify
from .report import new_report, write_report


class Options:
    def __init__(self, tolerance=0.01, snap=None, quiet=False, axis=None, plan_budget=25.0,
                 overcut=1.0, verify_budget=2000, blends=True, approximate=True, max_approx_dev=0.5,
                 time_limit=150.0):
        self.tolerance = tolerance
        self.snap = snap
        self.quiet = quiet
        self.axis = axis
        self.plan_budget = plan_budget
        self.overcut = overcut
        self.verify_budget = verify_budget
        self.blends = blends
        self.approximate = approximate
        self.time_limit = time_limit
        self.max_approx_dev = max_approx_dev


def _plan(T, opts, log):
    axes = [opts.axis] if opts.axis else axis_order(T)
    t0 = time.time()
    plans = []
    rp = None
    if not opts.axis:
        try:
            from .revolve import plan_revolve
            rp = plan_revolve(T, opts.tolerance, opts.overcut, log)
            if rp is not None:
                log(f"plan {rp.axis}: ok={rp.ok} features={len(rp.features)} leftover={len(rp.leftover)} "
                    f"score={rp.score()} ({rp.time:.1f}s)")
                plans.append(rp)
        except Exception as e:
            log(f"revolve planning failed: {e!r}")
            log(traceback.format_exc())
    if rp is not None and rp.ok and not rp.leftover and len(rp.features) <= 2:
        axes = []   # a clean turned part with at most one secondary feature: prisms cannot do better
    from .analyze import incompatible_area
    inc = {a: incompatible_area(T, a) for a in axes}
    for i, a in enumerate(axes):
        clean = [p for p in plans if p.ok and not p.leftover and p.axis in inc]
        if clean and inc[a] > min(inc[p.axis] for p in clean) + 1e-6:
            log(f"skipping axis {a}: a clean plan exists on a more extrusion-compatible axis")
            continue
        if plans and time.time() - t0 > opts.plan_budget:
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


def convert_shape(T: "Part.Shape", out_path: str, opts: "Options", rep: Optional[dict] = None,
                  log: Optional[Callable[[str], None]] = None, input_label: str = "<shape>") -> Tuple[dict, int]:
    """Convert a prepared solid. Returns (report, exit_code)."""
    log = log or (lambda *a: None)
    t_start = time.time()
    rep = rep or new_report(input_label, out_path, version_string())
    tol = opts.tolerance
    from .geom import clear_caches
    clear_caches()
    extras = []
    full_ref = None     # per conversion: never stored on opts, which callers may reuse (review N-M6)
    if len(T.Solids) > 1:
        # review M10: one Body = one solid. Build the largest, keep the others as flagged references
        full_ref = T
        sols = sorted(T.Solids, key=lambda x: -x.Volume)
        T, extras = sols[0], sols[1:]
        rep["warnings"].append(f"{len(extras)} further disjoint solid(s) not built; kept as reference and flagged")
    frame_pl = None
    try:
        from .frame import detect_frame, to_frame, describe
        frame_pl = detect_frame(T)
        if frame_pl is not None:
            T = to_frame(T, frame_pl)
            extras = [to_frame(x, frame_pl) for x in extras]
            if full_ref is not None:
                full_ref = to_frame(full_ref, frame_pl)
            rep["frame"] = describe(frame_pl)
            log(f"part frame rotated from world: {rep['frame']}")
    except Exception as e:
        rep["warnings"].append(f"frame detection failed: {e!r}")
        frame_pl = None
    t0 = time.time()
    from . import decompose as _dc
    _dc.DEADLINE = t_start + 0.6 * opts.time_limit if opts.time_limit else None
    groups, target = [], T
    if opts.blends:
        try:
            groups = find_groups(T)
        except Exception as e:
            rep["warnings"].append(f"blend recognition failed: {e!r}")
            groups = []
        if groups:
            D = defeature(T, groups, rep["warnings"])
            if D is not None:
                target = D
                log(f"blends: {groups} -> defeatured target {T.Volume:.3f} -> {D.Volume:.3f}")
            else:
                groups = []
    best, plans = _plan(target, opts, log)
    rep["timings_s"]["recognise"] = round(time.time() - t0, 3)
    approx = []
    t1 = time.time()
    if opts.approximate and best.ok and any(k == "cut" for _, k, _ in best.leftover):
        from .approx import approximate
        tried = 0

        def adjacency(p):
            # plans whose leftover touches single-region pockets can extend them: try those first
            n = 0
            for sol, k, _ in p.leftover:
                lb = sol.BoundBox
                for f in p.features:
                    if f.ftype == "Pocket" and len(f.regions) == 1:
                        try:
                            fb = f.shape().BoundBox
                            fb.enlarge(0.05)
                            n += fb.intersect(lb)
                        except Exception:
                            pass
            return n
        cand_plans = sorted(plans, key=lambda p: (p.score()[:2], -adjacency(p), p.score()[2:]))
        for p in cand_plans:
            if not p.ok or not any(k == "cut" for _, k, _ in p.leftover) or tried >= 2:
                continue
            if p.score()[:2] != best.score()[:2]:
                continue
            tried += 1
            try:
                ap = approximate(p, target, opts.tolerance, opts.max_approx_dev, log)
            except Exception as e:
                log(f"approximation failed: {e!r}")
                log(traceback.format_exc())
                ap = []
            if any(a.accepted for a in ap):
                best, approx = p, ap
                break
        rep["timings_s"]["approximate"] = round(time.time() - t1, 3)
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
    out = _build_verify(T, target, groups, best, opts, opts.snap, out_path, log, approx, extras, full_ref)
    if opts.snap and out["dims"].snapped and out.get("dev_unflagged", out["dev"]) > tol:
        log(f"snapped model deviates {out['dev']:.4g} mm; rebuilding without snapping")
        _close(out["res"])
        out2 = _build_verify(T, target, groups, best, opts, None, out_path, log, approx, extras, full_ref)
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
    if frame_pl is not None:
        _place_in_world(res, rep, frame_pl)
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


def _place_in_world(res, rep, pl):
    """The model was built square in the part frame: put the Body (and the reference objects)
    back where the part is, and report flagged regions in world coordinates."""
    from .frame import bbox_to_world
    doc = res.doc
    res.body.Placement = pl
    in_body = set(o.Name for o in res.body.OutList) | set(o.Name for o in res.body.Group)
    for o in doc.Objects:
        if o.TypeId == "Part::Feature" and o.Name not in in_body and o is not res.body:
            o.Placement = pl.multiply(o.Placement)
    doc.recompute()
    for f in rep.get("flagged", []):
        if f.get("bbox") and len(f["bbox"]) == 6:
            f["bbox"] = [round(v, 6) for v in bbox_to_world(f["bbox"], pl)]
        ap = f.get("approximation")
        if isinstance(ap, dict) and ap.get("bbox") and len(ap["bbox"]) == 6:
            ap["bbox"] = [round(v, 6) for v in bbox_to_world(ap["bbox"], pl)]
    for w in (rep.get("verification") or {}).get("worst", []) or []:
        at = w.get("at")
        if isinstance(at, (list, tuple)) and len(at) == 3:
            p = pl.multVec(App.Vector(*at))
            w["at"] = [p.x, p.y, p.z]


def deviation_records(faces, tol):
    """Flag records (kind ``deviation``) for faces over tolerance that no other flag covers: nearby
    faces are merged into one record (review N-M4: nothing unrecognised may go unreported)."""
    groups = []
    pad = max(0.5, 10 * tol)
    for x in faces:
        g = {"bbox": list(x["bbox"]), "faces": 1, "area": x["area"], "dev": x["dev"]}
        merged = True
        while merged:
            merged = False
            for h in groups:
                a, b = g["bbox"], h["bbox"]
                if all(a[i] <= b[i + 3] + pad and b[i] <= a[i + 3] + pad for i in range(3)):
                    g = {"bbox": [min(a[i], b[i]) for i in range(3)] + [max(a[i], b[i]) for i in range(3, 6)],
                         "faces": g["faces"] + h["faces"], "area": g["area"] + h["area"],
                         "dev": max(g["dev"], h["dev"])}
                    groups.remove(h)
                    merged = True
                    break
        groups.append(g)
    return [{"kind": "deviation", "faces": g["faces"], "area": round(g["area"], 4),
             "bbox": [round(v, 6) for v in g["bbox"]],
             "note": f"surfaces differ by up to {g['dev']:.4g} mm (tolerance {tol} mm) and no other record "
                     f"covers them"} for g in groups]


def _close(res):
    try:
        App.closeDocument(res.doc.Name)
    except Exception:
        pass


def _build_verify(T, target, groups, best, opts, snap, out_path, log, approx=(), extras=(), full_ref=None):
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
    if not b.res.features:
        # review N-H2: never end without output - fall back to the input solid as the Body's
        # BaseFeature (flagged), so the user still gets a valid single-solid Body to work on
        try:
            bf = b.doc.addObject("Part::Feature", "BaseSolid")
            bf.Shape = target
            b.body.BaseFeature = bf
            b.doc.recompute()
            bb = target.BoundBox
            b.res.flagged.append({"kind": "boolean_failure", "faces": len(target.Faces), "area": round(target.Area, 4),
                                  "bbox": [bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax],
                                  "note": "no feature could be built: the input solid is used as the Body's "
                                          "BaseFeature (not parametric)"})
            b.res.features.append(FeatureRecord("BaseSolid", "BaseFeature", None, target.Volume, target.Volume, True))
            b.prev_vol = target.Volume
        except Exception as e:
            log(f"BaseFeature fallback failed: {e!r}")
    # holes on axes no sketch plane is square to (drilled at an angle): sketched on an origin plane
    # with an angled attachment, cut through all
    leftover = []
    for sol, kind, note in best.leftover:
        done = False
        if kind == "cut":
            try:
                done = b.add_angled_hole(sol, target)
            except Exception as e:
                b.res.warnings.append(f"angled hole raised {e!r}")
                log(traceback.format_exc())
        if not done:
            leftover.append((sol, kind, note))
    for g in groups:
        g.applied = False
        try:
            add_blend(b, g, T, tol)
        except Exception as e:
            g.note = f"raised {e!r}"
            log(traceback.format_exc())
    lefts = []
    flagged = list(b.res.flagged)
    for g in groups:
        if not g.applied:
            bb = Part.makeCompound(g.faces).BoundBox
            flagged.append({"kind": "unsupported", "faces": len(g.faces),
                            "area": round(sum(f.Area for f in g.faces), 4),
                            "bbox": [bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax],
                            "note": f"{g.kind} {g.size:.6g} could not be re-applied: {g.note}"})
    for sol, kind, note in leftover:
        rec, faces = flag_record(target, sol, kind, note, tol)
        for a in approx:
            if a.solid is sol and a.accepted:
                rec["approximated"] = True
                bx = a.bbox()
                rec["bbox"] = [bx.XMin, bx.YMin, bx.ZMin, bx.XMax, bx.YMax, bx.ZMax]
                rec["approximation"] = a.record()
                rec["note"] = rec["note"].replace("extra material left in model",
                                                  f"approximated within {a.dev_after:.3f} mm")
        flagged.append(rec)
        lefts.append((sol, kind, note, faces))
    for i, x in enumerate(extras, start=1):
        bb = x.BoundBox
        flagged.append({"kind": "unsupported", "faces": len(x.Faces), "area": round(x.Area, 4),
                        "bbox": [bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax], "volume": round(x.Volume, 4),
                        "note": "separate solid (disjoint or touching only along an edge/vertex): not part of the Body, "
                                f"kept as reference object ExtraSolid{i}"})
        try:
            o = b.doc.addObject("Part::Feature", f"ExtraSolid{i}")
            o.Shape = x
        except Exception:
            pass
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
        "dims_table": [{"alias": d.alias, "value": d.value, "unit": d.unit, "formula": d.formula,
                        "description": d.desc} for d in dims.items],
        "blends": [{"kind": g.kind, "size": g.size, "faces": len(g.faces), "feature": g.name,
                    "applied": g.applied} for g in groups],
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
        v = verify(full_ref or T, shp, [f["bbox"] for f in flagged], tol, opts.verify_budget)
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
        out["dev_unflagged"] = v.get("max_deviation_unflagged_mm", dev)
        # appends to fields["flagged"], so these also keep the status from being "ok"
        flagged += deviation_records(fields["verification"].pop("unflagged_over_tol", []), tol)
        try:
            bs = res.body.Shape      # review N-H3: the Body's own shape, even when every state is clean
            body_valid = (shp.isValid() and not bs.isNull() and bs.isValid() and len(bs.Solids) == 1
                          and all("Invalid" not in o.State and "Error" not in o.State
                                  for o in res.body.Group if hasattr(o, "State")))
        except Exception:
            body_valid = False
        fields["body_valid"] = body_valid
        out["good"] = body_valid and (dev <= tol and not flagged and fields["all_sketches_fully_constrained"]
                       and v["volume_rel_error"] <= max(1e-5, 0.5 * tol * T.Area / T.Volume) and nsol == 1)
    fields["warnings"] = warnings
    out["t_verify"] = time.time() - t0
    return out


def convert_file(inp: str, out_path: str, opts: "Options", report_path: Optional[str] = None,
                 log: Optional[Callable[[str], None]] = None) -> Tuple[dict, int]:
    """Convert a STEP file; always writes the report. Returns (report, exit code 0/1/2)."""
    log = log or (lambda *a: None)
    if not out_path.lower().endswith(".fcstd"):
        out_path = out_path + ".FCStd"      # review L6: FreeCAD saves with this suffix anyway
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
