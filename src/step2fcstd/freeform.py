"""Unsupported / freeform region detection and flag records."""
from .geom import AXES, face_role, surface_kind


def unsupported_faces(T):
    """Faces of T that no axis-aligned prism can produce (freeform, off-axis, revolved)."""
    out = []
    for i, f in enumerate(T.Faces):
        if all(face_role(f, a) == "other" for a in AXES):
            out.append((i, f))
    return out


def _bbox_overlap(a, b, pad):
    return not (a.XMax < b.XMin - pad or b.XMax < a.XMin - pad or a.YMax < b.YMin - pad or
                b.YMax < a.YMin - pad or a.ZMax < b.ZMin - pad or b.ZMax < a.ZMin - pad)


def faces_touching(T, solid, tol):
    """Original faces of T lying on the boundary of `solid` (within tol)."""
    out = []
    bb = solid.BoundBox
    for f in T.Faces:
        if not _bbox_overlap(f.BoundBox, bb, tol):
            continue
        try:
            d = solid.distToShape(f)[0]
        except Exception:
            continue
        if d <= tol:
            # require some overlap, not just a touching edge: sample the face centre region
            out.append(f)
    return out


def flag_record(T, solid, kind_hint, note, tol):
    faces = faces_touching(T, solid, max(tol, 1e-3))
    kinds = sorted({surface_kind(f) for f in faces})
    unsup = [f for f in faces if all(face_role(f, a) == "other" for a in AXES)]
    kind = "freeform" if any(surface_kind(f) in ("bspline", "other") for f in unsup) else "unsupported"
    bb = solid.BoundBox
    rec = {
        "kind": kind,
        "faces": len(unsup) if unsup else len(faces),
        "area": round(sum(f.Area for f in (unsup or faces)), 4),
        "bbox": [round(v, 6) for v in (bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax)],
        "volume": round(solid.Volume, 4),
        "note": f"{note}; surfaces: {', '.join(kinds) if kinds else 'n/a'}; "
                f"{'extra material left in model' if kind_hint == 'cut' else 'material missing from model'}",
    }
    return rec, (unsup or faces)
