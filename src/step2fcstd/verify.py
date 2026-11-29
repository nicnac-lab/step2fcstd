"""Verification: volumes and bidirectional point-sampled surface deviation."""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple  # noqa: F401
import math

from .fc import Part


def sample_face(face, n_target):
    """Points on a face: an interior UV grid (always kept, so the middle of small faces is never
    lost) plus tessellation vertices (incl. the boundary) thinned to about n_target."""
    grid = []
    try:
        u0, u1, v0, v1 = face.ParameterRange
        k = max(4, int(math.sqrt(n_target)))
        for a in range(k):
            for b in range(k):
                u = u0 + (u1 - u0) * (a + 0.5) / k
                v = v0 + (v1 - v0) * (b + 0.5) / k
                if face.isPartOfDomain(u, v):
                    grid.append(face.valueAt(u, v))
    except Exception:
        pass
    tess = []
    try:
        diag = face.BoundBox.DiagonalLength
        tp, tri = face.tessellate(max(0.01, diag / 30.0))
        tess = list(tp)
        # triangle centroids reach the inside of faces whose UV grid misses (trimmed discs, slivers)
        S = face.Surface
        for t in tri[: max(0, n_target)]:
            c = (tp[t[0]] + tp[t[1]] + tp[t[2]]) * (1.0 / 3.0)
            try:
                u, v = S.parameter(c)        # back onto the surface: chord error is not deviation
                tess.append(S.value(u, v))
            except Exception:
                pass
    except Exception:
        pass
    if len(tess) > n_target:
        step = len(tess) / float(n_target)
        tess = [tess[int(i * step)] for i in range(n_target)]
    return grid + tess


class _Nearest:
    """Distance from points to the boundary of a shape, with bbox pruning over its faces
    (review M3): faces are tried nearest-bbox first, stopping when no face can be closer."""

    def __init__(self, B):
        import numpy as np
        self.np = np
        self.faces = list(B.Faces)
        bbs = [f.BoundBox for f in self.faces]
        self.lo = np.array([[b.XMin, b.YMin, b.ZMin] for b in bbs]) - 1e-7
        self.hi = np.array([[b.XMax, b.YMax, b.ZMax] for b in bbs]) + 1e-7
        self.last = 0

    def dist(self, p):
        np = self.np
        q = np.array([p.x, p.y, p.z])
        d = np.maximum(np.maximum(self.lo - q, q - self.hi), 0.0)
        bd = np.sqrt((d * d).sum(axis=1))
        v = Part.Vertex(p)
        best = float("inf")
        # the face that served the previous point first: most points lie on coincident faces
        order = [self.last] + [int(i) for i in np.argsort(bd)]
        seen = set()
        for i in order:
            if i in seen:
                continue
            seen.add(i)
            if bd[i] > best:
                if i != self.last:
                    break
                continue
            try:
                dd = self.faces[i].distToShape(v)[0]
            except Exception:
                continue
            if dd < best:
                best = dd
                self.last = i
                if dd < 1e-7:
                    break
        return best


def one_way(A, B, budget, tol=0.01, max_dense=6):
    """Per face of A: max distance of sampled points to the boundary of B. The worst faces
    (above tol/2, at most max_dense of them) are re-sampled densely so the maximum converges."""
    nb = _Nearest(B)
    total = sum(f.Area for f in A.Faces) or 1.0
    out = []
    for i, f in enumerate(A.Faces):
        n = int(max(12, min(200, budget * f.Area / total)))
        m, mp = 0.0, None
        for p in sample_face(f, n):
            d = nb.dist(p)
            if d != float("inf") and d > m:
                m, mp = d, p
        out.append({"face": i, "dev": m, "at": mp, "area": f.Area, "surface": f.Surface.__class__.__name__,
                    "bbox": f.BoundBox, "_f": f})
    bad = sorted([x for x in out if x["dev"] > 0.5 * tol], key=lambda x: -x["dev"])[:max_dense]
    for x in bad:
        f = x["_f"]
        pts = sample_face(f, 400)
        # the boundary (edges and vertices) is where the largest distance usually is
        for e in f.Edges:
            try:
                pts += e.discretize(max(16, min(200, int(e.Length / max(tol, 0.05)))))
            except Exception:
                pass
        for p in pts:
            d = nb.dist(p)
            if d != float("inf") and d > x["dev"]:
                x["dev"], x["at"] = d, p
    # report conservatively where it matters: climb from the worst point of faces over tolerance
    for x in sorted([x for x in out if x["dev"] > tol], key=lambda x: -x["dev"])[:max_dense]:
        _climb(x, nb)
    for x in out:
        x.pop("_f", None)
    return out


def _climb(x, nb, iters=24):
    """Local maximisation of the distance over the face's UV domain, starting at the worst sample
    (sampling alone underestimates a maximum; the report must never claim less than is true)."""
    f = x["_f"]
    p = x["at"]
    if p is None:
        return
    try:
        S = f.Surface
        u0, u1, v0, v1 = f.ParameterRange
        u, v = S.parameter(p)
    except Exception:
        return
    du, dv = (u1 - u0) / 16.0, (v1 - v0) / 16.0
    best = x["dev"]
    for _ in range(iters):
        moved = False
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                if a == 0 and b == 0:
                    continue
                uu = min(max(u + a * du, u0), u1)
                vv = min(max(v + b * dv, v0), v1)
                try:
                    if not f.isPartOfDomain(uu, vv):
                        continue
                    q = f.valueAt(uu, vv)
                except Exception:
                    continue
                d = nb.dist(q)
                if d != float("inf") and d > best:
                    best, u, v, p, moved = d, uu, vv, q, True
        if not moved:
            du *= 0.5
            dv *= 0.5
            if du < 1e-6 * max(1.0, abs(u1 - u0)) and dv < 1e-6 * max(1.0, abs(v1 - v0)):
                break
    x["dev"], x["at"] = best, p


def _in_boxes(p, boxes, pad):
    if p is None:
        return False
    for b in boxes:
        if (b[0] - pad <= p.x <= b[3] + pad and b[1] - pad <= p.y <= b[4] + pad and b[2] - pad <= p.z <= b[5] + pad):
            return True
    return False


def verify(ref: "Part.Shape", out: "Part.Shape", flagged_boxes: list, tol: float, budget: int = 2500) -> dict:
    """Volumes and bidirectional point-sampled surface deviation of `out` against `ref`."""
    res = {}
    vr, vo = ref.Volume, (out.Volume if out is not None else 0.0)
    res["volume_ref"] = vr
    res["volume_out"] = vo
    res["volume_rel_error"] = abs(vo - vr) / vr if vr else 0.0
    if out is None or out.isNull():
        res["max_deviation_mm"] = None
        return res
    a = one_way(ref, out, budget, tol)
    b = one_way(out, ref, budget, tol)
    res["max_deviation_mm"] = max([x["dev"] for x in a + b] or [0.0])
    pad = max(0.5, 10 * tol)
    unflag = [x for x in a + b if not _in_boxes(x["at"], flagged_boxes, pad)]
    res["max_deviation_unflagged_mm"] = max([x["dev"] for x in unflag] or [0.0])
    res["unflagged_over_tol"] = [{"dev": x["dev"], "area": x["area"],
                                  "bbox": [x["bbox"].XMin, x["bbox"].YMin, x["bbox"].ZMin,
                                           x["bbox"].XMax, x["bbox"].YMax, x["bbox"].ZMax]}
                                 for x in unflag if x["dev"] > tol]
    bad = [x for x in a if x["dev"] > tol]
    res["ref_faces_over_tol"] = len(bad)
    res["ref_faces_over_tol_area"] = sum(x["area"] for x in bad)
    worst = sorted(a + b, key=lambda x: -x["dev"])[:5]
    res["worst"] = [{"dev": round(x["dev"], 5), "surface": x["surface"],
                     "at": None if x["at"] is None else [round(x["at"].x, 3), round(x["at"].y, 3), round(x["at"].z, 3)],
                     "in_flagged_region": _in_boxes(x["at"], flagged_boxes, pad)} for x in worst]
    return res
