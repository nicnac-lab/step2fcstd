"""Axisymmetric (turned) parts: detect a world-aligned revolution axis, build the half-profile
and plan a PartDesign Revolution as the stock, with the usual residual cover on top."""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple  # noqa: F401
import math
import time

from .fc import Part, V
from .geom import (AXES, AXVEC, FRAME_UV_AXES, bbox_range, coord, is_parallel, section_faces, surface_kind, fuse_all)
from .profile import face_to_profile, ProfileError
from .geom import face_at
from .analyze import union2d

ANGLES = (0.0, 7.3, 16.1, 29.7)
CURVED = ("cylinder", "cone", "toroid", "sphere")


def _axis_letter(d):
    for a in AXES:
        if is_parallel(d, AXVEC[a], 1e-7):
            return a
    return None


def _surf_axis(f):
    s = f.Surface
    k = surface_kind(f)
    if k == "sphere":
        return None
    try:
        return s.Axis, s.Center
    except Exception:
        return None


def find_axis(T, min_frac=0.25):
    """Most significant world-aligned revolution axis: (axis letter, point on axis) or None."""
    groups = {}
    for f in T.Faces:
        k = surface_kind(f)
        if k not in CURVED or k == "sphere":
            continue
        ac = _surf_axis(f)
        if ac is None:
            continue
        a = _axis_letter(ac[0])
        if a is None:
            continue
        others = [x for x in AXES if x != a]
        key = (a,) + tuple(round(coord(ac[1], x) / 1e-4) for x in others)
        g = groups.setdefault(key, [0.0, 0.0, ac[1]])
        g[0] += f.Area
        u0, u1, _, _ = f.ParameterRange
        g[1] += abs(u1 - u0) * f.Area
    if not groups:
        return None
    key, (area, span_area, pt) = max(groups.items(), key=lambda kv: kv[1][0])
    if area < min_frac * T.Area:
        return None
    # needs mostly full revolutions (holes and fillets are partial / off axis)
    if span_area / area < 1.5 * math.pi:
        return None
    return key[0], pt


def _half_rect(bb, F, A, P, cF, cP, sign, margin=1.0):
    a0, a1 = bbox_range(bb, A)
    p0, p1 = bbox_range(bb, P)
    a0 -= margin; a1 += margin
    lo, hi = (cP, max(p1, cP) + margin) if sign > 0 else (min(p0, cP) - margin, cP)

    def Pt(a, p):
        d = {A: a, P: p, F: cF}
        return V(d["X"], d["Y"], d["Z"])
    w = Part.makePolygon([Pt(a0, lo), Pt(a1, lo), Pt(a1, hi), Pt(a0, hi), Pt(a0, lo)])
    return Part.Face(w)


class RevolveSpec:
    def __init__(self, axis, frame, point, cF, cP, sign, faces):
        self.axis = axis        # revolution axis letter
        self.frame = frame      # sketch frame (normal axis letter)
        self.point = point      # a point on the axis
        self.cF = cF            # sketch plane coordinate along frame normal axis
        self.cP = cP            # axis offset along the in-plane perpendicular axis
        self.sign = sign
        self.faces = faces      # half-profile faces in global coords (in the sketch plane)
        ua, va = FRAME_UV_AXES[frame]
        self.P = va if ua == axis else ua
        self.sketch_axis = "H_Axis" if ua == axis else "V_Axis"

    def solid(self):
        sols = [f.revolve(self.point, AXVEC[self.axis], 360) for f in self.faces]
        s = fuse_all(sols)
        try:
            s = s.removeSplitter()
        except Exception:
            pass
        sl = s.Solids
        return sl[0] if len(sl) == 1 else s

    def shifted_faces(self):
        """Faces translated so that the axis lies on the sketch H/V axis."""
        out = []
        for f in self.faces:
            g = f.copy()
            g.translate(AXVEC[self.P] * (-self.cP))
            out.append(g)
        return out


def candidates(T, log=None):
    fa = find_axis(T)
    if fa is None:
        return []
    A, pt = fa
    bb = T.BoundBox
    specs = []
    for F in AXES:
        if F == A:
            continue
        P = [x for x in AXES if x not in (A, F)][0]
        cF, cP = coord(pt, F), coord(pt, P)
        for sign in (1, -1):
            half = _half_rect(bb, F, A, P, cF, cP, sign)
            # union of half-sections at several angles: off-axis cuts (bolt holes, slots)
            # vanish because some angle misses them
            pieces = []
            for ang in ANGLES:
                Tr = T.copy()
                if ang:
                    Tr.rotate(pt, AXVEC[A], ang)
                for f in section_faces(Tr, F, cF):
                    try:
                        c = f.common(half)
                        pieces += [x for x in c.Faces if x.Area > 1e-8]
                    except Exception:
                        pass
            if not pieces:
                continue
            z = [face_at(f, F, cF, 0.0) for f in pieces]
            faces = [face_at(f, F, 0.0, cF) for f in union2d(z, F)]
            if faces:
                specs.append(RevolveSpec(A, F, pt, cF, cP, sign, faces))
    return specs


def plan_revolve(T: "Part.Shape", tol: float, overcut: float = 1.0,
                 log: Optional[Callable[[str], None]] = None) -> Optional["Plan"]:
    """Plan with a Revolution stock. Returns a Plan or None."""
    from .plan import Plan, PlannedFeature, residual_features
    t0 = time.time()
    specs = candidates(T, log)
    best = None
    for sp in specs:
        try:
            E = sp.solid()
            d = E.cut(T).Volume + T.cut(E).Volume
        except Exception:
            continue
        try:
            profs = [face_to_profile(f, sp.frame, 0.0, 0.5 * tol) for f in sp.shifted_faces()]
        except ProfileError:
            continue
        if best is None or d < best[0] - 1e-6:
            best = (d, sp, E, profs)
    if best is None:
        return None
    d, sp, E, profs = best
    P = Plan("R" + sp.axis)
    P.volume = T.Volume
    rf = PlannedFeature("Revolution", sp.axis, 0.0, 0.0, [(f, 0.0) for f in sp.faces], "revolution")
    rf.profiles = profs
    rf.rev = sp
    rf.entry = "lo"
    rf._solid = E
    P.features = [rf]
    residual_features(P, T, E, [rf], tol, overcut, log)
    P.time = time.time() - t0
    if log:
        log(f"revolve plan about {sp.axis} (sketch frame {sp.frame}, side {sp.sign:+d}): residual {d:.4g} mm3")
    return P
