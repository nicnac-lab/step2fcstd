"""Approximation of freeform leftover regions: a torus segment (bent tube) cut as a PartDesign
Groove of a circle about an in-plane construction axis.

Used for bends like the KindleStand cable path, where a vertical hole turns into a horizontal
channel through a freeform bridge. The fit is accepted only if the region's deviation after the
build stays within a limit (default 0.5 mm); otherwise the region stays flagged.
"""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple  # noqa: F401
import math

import numpy as np

from .fc import App, Part, V
from .geom import AXES, AXVEC, surface_kind, face_role

WORLD = {"X": np.array([1.0, 0, 0]), "Y": np.array([0, 1.0, 0]), "Z": np.array([0, 0, 1.0])}


def _sample(faces, n_per=300):
    pts = []
    for f in faces:
        try:
            tp, _ = f.tessellate(0.05)
            p = [(q.x, q.y, q.z) for q in tp]
        except Exception:
            p = []
        if len(p) > n_per:
            step = len(p) / float(n_per)
            p = [p[int(i * step)] for i in range(n_per)]
        pts += p
    return np.array(pts, dtype=float)


def _basis(axis):
    a = WORLD[axis]
    others = [x for x in AXES if x != axis]
    return a, WORLD[others[0]], WORLD[others[1]], others


def _residuals(params, P, a, e1, e2):
    c1, c2, ca, R, r = params
    t = P @ a - ca
    x = P @ e1 - c1
    y = P @ e2 - c2
    rho = np.sqrt(x * x + y * y)
    return np.sqrt((rho - R) ** 2 + t ** 2) - r


def fit_torus(P, axis, iters=60):
    """Levenberg-Marquardt torus fit with the axis along a world axis. Returns (params, rms, max)."""
    a, e1, e2, _ = _basis(axis)
    x, y = P @ e1, P @ e2
    # Kasa circle on the projection for the initial centre / major radius
    A = np.c_[x, y, np.ones_like(x)]
    b = -(x * x + y * y)
    try:
        sol = np.linalg.lstsq(A, b, rcond=None)[0]
    except Exception:
        return None
    c1, c2 = -sol[0] / 2, -sol[1] / 2
    rho = np.sqrt((x - c1) ** 2 + (y - c2) ** 2)
    ca = float(np.mean(P @ a))
    R = float(np.mean(rho))
    r = float(max(1e-3, np.sqrt(np.mean((rho - R) ** 2 + (P @ a - ca) ** 2))))
    p = np.array([c1, c2, ca, R, r], dtype=float)
    lam = 1e-3
    f = _residuals(p, P, a, e1, e2)
    cost = float(f @ f)
    for _ in range(iters):
        J = np.empty((len(P), 5))
        for k in range(5):
            dp = np.zeros(5)
            dp[k] = 1e-6 * max(1.0, abs(p[k]))
            J[:, k] = (_residuals(p + dp, P, a, e1, e2) - f) / dp[k]
        H = J.T @ J
        g = J.T @ f
        try:
            step = -np.linalg.solve(H + lam * np.diag(np.diag(H) + 1e-12), g)
        except Exception:
            break
        pn = p + step
        fn = _residuals(pn, P, a, e1, e2)
        cn = float(fn @ fn)
        if cn < cost:
            p, f, cost = pn, fn, cn
            lam *= 0.3
            if np.linalg.norm(step) < 1e-10:
                break
        else:
            lam *= 10
    if p[4] <= 0 or p[3] <= p[4]:
        return None
    return p, float(np.sqrt(cost / len(P))), float(np.max(np.abs(f)))


def fit_trimmed(P, axis, keep=0.7, rounds=4):
    """Torus fit that repeatedly drops the worst points (freeform bridges are only partly toroidal)."""
    Q = P
    res = None
    for _ in range(rounds):
        res = fit_torus(Q, axis)
        if res is None:
            return None
        a, e1, e2, _ = _basis(axis)
        r = np.abs(_residuals(res[0], Q, a, e1, e2))
        if len(Q) < 60:
            break
        Q = Q[r <= np.percentile(r, keep * 100)]
    if res is None:
        return None
    a, e1, e2, _ = _basis(axis)
    r = np.abs(_residuals(res[0], Q, a, e1, e2))
    return res[0], float(np.sqrt(np.mean(r * r))), float(np.max(r)), Q


class TorusSpec:
    def __init__(self, axis, params, d0_axis, d0_sign, ang_pos, ang_neg, tube_r, fit_max):
        self.axis = axis
        self.c1, self.c2, self.ca, self.R, self.r = [float(v) for v in params]
        self.d0_axis, self.d0_sign = d0_axis, d0_sign     # start direction (world axis, sign)
        self.ang_pos, self.ang_neg = ang_pos, ang_neg     # degrees about +axis / -axis from d0
        self.tube_r = tube_r
        self.fit_max = fit_max
        self.name = None
        self.applied = False
        self.deviation = None

    def centre(self):
        a, e1, e2, _ = _basis(self.axis)
        c = a * self.ca + e1 * self.c1 + e2 * self.c2
        return V(*c)

    def tool(self):
        """Torus-segment solid swept by the tube circle (what the Groove removes)."""
        C = self.centre()
        a = AXVEC[self.axis]
        d0 = AXVEC[self.d0_axis] * self.d0_sign
        ctr = C + d0 * self.R
        # circle in the plane spanned by a and d0, i.e. normal = a x d0 ... the tube cross-section
        # lies in the plane containing the axis: its normal is a x d0
        n = a.cross(d0)
        circ = Part.Face(Part.Wire(Part.makeCircle(self.tube_r, ctr, n)))
        f = circ.copy()
        f.rotate(C, a, -self.ang_neg)
        return f.revolve(C, a, self.ang_pos + self.ang_neg)

    def __repr__(self):
        return (f"Torus({self.axis} c=({self.c1:.3f},{self.c2:.3f},{self.ca:.3f}) R={self.R:.4f} r={self.r:.4f} "
                f"tube={self.tube_r:.4f} from {'+' if self.d0_sign > 0 else '-'}{self.d0_axis} "
                f"+{self.ang_pos:.2f}/-{self.ang_neg:.2f} deg fitmax={self.fit_max:.3f})")


def _coaxial_hole_radius(T, ctr, d_axis, tol=0.05):
    """Radius of a T cylinder whose axis passes through ctr along world axis d_axis (if any)."""
    best = None
    for f in T.Faces:
        if surface_kind(f) != "cylinder":
            continue
        s = f.Surface
        ax = np.array([s.Axis.x, s.Axis.y, s.Axis.z])
        if abs(abs(ax @ WORLD[d_axis]) - 1) > 1e-6:
            continue
        q = np.array([ctr.x, ctr.y, ctr.z]) - np.array([s.Center.x, s.Center.y, s.Center.z])
        off = q - (q @ WORLD[d_axis]) * WORLD[d_axis]
        if np.linalg.norm(off) <= tol:
            if best is None or s.Radius < best:
                best = s.Radius
    return best


_TOUCH = {}


def _touching(T, solid, tol):
    from .freeform import faces_touching
    k = (T.hashCode(), solid.hashCode())
    hit = _TOUCH.get(k)
    if hit is not None and hit[0].isSame(T) and hit[1].isSame(solid):
        return hit[2]
    res = faces_touching(T, solid, max(tol, 1e-3))
    _TOUCH[k] = (T, solid, res)
    return res


def _cyl_candidates(T, solid, tol):
    """Axis-aligned cylinders of T touching the region: possible tube starts (hole, channel)."""
    out = []
    seen = set()
    for f in _touching(T, solid, tol):
        if surface_kind(f) != "cylinder":
            continue
        s = f.Surface
        ax = None
        for k in AXES:
            if abs(abs(s.Axis.dot(AXVEC[k])) - 1) < 1e-6:
                ax = k
        if ax is None:
            continue
        c = np.array([s.Center.x, s.Center.y, s.Center.z])
        c = c - (c @ WORLD[ax]) * WORLD[ax]
        key = (ax, tuple(np.round(c, 2)))
        if key in seen:
            continue
        seen.add(key)
        bb = f.BoundBox
        rng = {"X": (bb.XMin, bb.XMax), "Y": (bb.YMin, bb.YMax), "Z": (bb.ZMin, bb.ZMax)}[ax]
        out.append((ax, c, s.Radius, rng))
    return out


def _loss(res, cap=0.5):
    return float(np.sum(np.minimum(res * res, cap * cap)))


def torus_for_region(T, solid, tol, max_fit=0.5, lead_in=3.0, under=0.05, log=None):
    """Describe a leftover freeform region as a tube bending out of an adjacent straight hole.

    Family (like the hand-built KindleStand bend): the tube leaves a cylinder of radius r (axis h
    through H) tangentially at height t and bends towards a world direction d about the axis
    a = h x d, i.e. torus centre C = H + t h + R d, minor radius r. (t, R) are found by a grid
    search on a truncated loss over the region's freeform surface points.
    """
    faces = [f for f in _touching(T, solid, tol) if all(face_role(f, a) == "other" for a in AXES)]
    if not faces:
        return None
    faces.sort(key=lambda f: -f.Area)
    Pts = _sample(faces[:1], 1500)      # the dominant bend surface
    if len(Pts) < 20:
        return None
    best = None
    for hax, Hc, r, (h0, h1) in _cyl_candidates(T, solid, tol):
        h = WORLD[hax]
        for dax in AXES:
            if dax == hax:
                continue
            for sg in (1, -1):
                d = WORLD[dax] * sg
                a = np.cross(h, d)
                aax = [k for k in AXES if abs(abs(a @ WORLD[k]) - 1) < 1e-9][0]
                asg = float(a @ WORLD[aax])
                ts = np.linspace(h0, h1, 41)
                Rs = np.linspace(1.2 * r, 12 * r, 41)
                for it in range(3):
                    cur = None
                    for t in ts:
                        for R in Rs:
                            C = Hc + t * h + R * d
                            q = Pts - C
                            ta = q @ a
                            rho = np.sqrt(np.maximum(np.sum(q * q, axis=1) - ta * ta, 0))
                            res = np.sqrt((rho - R) ** 2 + ta ** 2) - r
                            L = _loss(res)
                            if cur is None or L < cur[0]:
                                cur = (L, t, R, res)
                    L, t, R, res = cur
                    dt = (ts[1] - ts[0]) * 2
                    dR = (Rs[1] - Rs[0]) * 2
                    ts = np.linspace(t - dt, t + dt, 21)
                    Rs = np.linspace(max(1.05 * r, R - dR), R + dR, 21)
                inl = np.abs(res) <= max_fit
                if best is None or L < best[0]:
                    best = (L, hax, Hc, r, t, R, dax, sg, aax, asg, inl, res)
    if best is None:
        return None
    L, hax, Hc, r, t, R, dax, sg, aax, asg, inl, res = best
    if inl.sum() < 0.3 * len(Pts):
        if log:
            log(f"bend fit rejected: only {inl.mean():.0%} of the freeform points within {max_fit} mm")
        return None
    h = WORLD[hax]
    d = WORLD[dax] * sg
    C = Hc + t * h + R * d
    a = WORLD[aax] * asg
    # sweep: angles of inlier points about +a, from the start direction -d (centre -> tube start)
    q = Pts[inl] - C
    u = -d
    w = np.cross(a, u)
    ang = np.degrees(np.arctan2(q @ w, q @ u))
    s_dir = 1.0 if np.median(ang) >= 0 else -1.0
    sweep = float(np.percentile(ang * s_dir, 98))
    # the spine must stay inside the region (the tube ends where the region ends)
    bb = solid.BoundBox
    lo = np.array([bb.XMin, bb.YMin, bb.ZMin]) - 0.5 * r
    hi = np.array([bb.XMax, bb.YMax, bb.ZMax]) + 0.5 * r
    lim = 0.0
    for k in range(1, int(sweep) + 1):
        th = math.radians(k) * s_dir
        sp_pt = C + R * (math.cos(th) * u + math.sin(th) * w)
        if np.any(sp_pt < lo) or np.any(sp_pt > hi):
            break
        lim = float(k)
    sweep = min(sweep, lim)
    # ...and it ends where it meets another straight cylinder of the region (e.g. the channel)
    end_best = None
    for gax, Gc, gr, _ in _cyl_candidates(T, solid, tol):
        if gax == hax and np.linalg.norm(Gc - Hc) < 1e-6:
            continue
        g = WORLD[gax]
        for k in range(1, int(sweep) + 1):
            th = math.radians(k) * s_dir
            sp_pt = C + R * (math.cos(th) * u + math.sin(th) * w)
            q2 = sp_pt - Gc
            dist = np.linalg.norm(q2 - (q2 @ g) * g)
            if dist < gr and (end_best is None or dist < end_best[0]):
                end_best = (dist, float(k))
    if end_best is not None:
        sweep = end_best[1]
    if sweep <= 1.0 or sweep > 180.0:
        return None
    # express in world-axis terms for the Groove: rotation about +world axis aax
    e_axis, e1, e2, others = _basis(aax)
    params = np.array([C @ e1, C @ e2, C @ e_axis, R, r])
    fitq = float(np.percentile(np.abs(res[inl]), 95))
    if asg * s_dir > 0:
        spec = TorusSpec(aax, params, dax, -sg, sweep, lead_in, r - under, fitq)
    else:
        spec = TorusSpec(aax, params, dax, -sg, lead_in, sweep, r - under, fitq)
    spec.inlier_frac = float(inl.mean())
    if log:
        log(f"bend fit: {spec} inliers={inl.mean():.0%}")
    return spec


# ---------------------------------------------------------------------- plan-level approximation
class Approximation:
    def __init__(self, solid):
        self.solid = solid
        self.extended = []      # (feature, old_lo, old_hi)
        self.torus = None
        self.dev_before = None
        self.dev_after = None
        self.accepted = False

    def bbox(self):
        """Region affected by the approximation: the leftover plus the extended slabs."""
        bb = App.BoundBox(self.solid.BoundBox)
        for f, lo, hi in self.extended:
            try:
                bb.add(f.shape().BoundBox)
            except Exception:
                pass
        if self.torus is not None:
            try:
                bb.add(self.torus.tool().BoundBox)
            except Exception:
                pass
        return bb

    def record(self):
        bb = self.bbox()
        parts = []
        if self.extended:
            parts.append(f"{len(self.extended)} adjacent cut(s) extended through the region")
        if self.torus is not None:
            t = self.torus
            parts.append(f"bend groove R={t.R:.4f} tube D={2 * t.tube_r:.4f} sweep {max(t.ang_pos, t.ang_neg):.1f} deg")
        return {"method": "; ".join(parts), "deviation_mm": self.dev_after, "deviation_before_mm": self.dev_before,
                "bbox": [bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax]}


def _model(plan):
    from .geom import fuse_all
    adds = [f.shape() for f in plan.features if f.ftype in ("Pad", "Revolution")]
    cuts = [f.shape() for f in plan.features if f.ftype in ("Pocket",)]
    cuts += [f.spec.tool() for f in plan.features if f.ftype == "Groove"]
    M = fuse_all(adds)
    if cuts:
        M = M.cut(fuse_all(cuts))
    return M


def region_deviation(T, M, bbox, pad=0.5, budget=250):
    """Max two-way surface distance between T and M, sampled only inside bbox (+pad)."""
    from .verify import sample_face, _Nearest
    bb = App.BoundBox(bbox)
    bb.enlarge(pad)
    big = App.BoundBox(bb)
    big.enlarge(3.0)
    worst = (0.0, None, None, None)
    for src, dst, lab in ((T, M, "ref->out"), (M, T, "out->ref")):
        near = [f for f in dst.Faces if f.BoundBox.intersect(big)]
        if not near:
            continue
        D = _Nearest(Part.makeCompound(near))
        for f in src.Faces:
            if not f.BoundBox.intersect(bb):
                continue
            for p in sample_face(f, max(30, min(budget, int(budget * f.Area / 50.0)))):
                if not bb.isInside(p):
                    continue
                d = D.dist(p)
                if d > worst[0]:
                    worst = (d, p, f.Surface.__class__.__name__, lab)
    region_deviation.worst = worst
    return worst[0]


def _extend_adjacent(plan, T, L, tol, max_dev, apx):
    from .decompose import Checker
    chk = Checker(T, tol)
    chk.shrink = 1.0 * max_dev    # relaxed: side intrusions below max_dev are accepted...
    chk.end_shrink = 0.2 * max_dev   # ...but the new end must not overshoot much
    lb = L.BoundBox
    for f in plan.features:
        if f.ftype != "Pocket" or len(f.regions) != 1:
            continue
        sb = f.shape().BoundBox
        sb2 = App.BoundBox(sb)
        sb2.enlarge(0.05)
        if not sb2.intersect(lb):
            continue
        face, fc = f.regions[0]
        a = f.axis
        l0, l1 = {"X": (lb.XMin, lb.XMax), "Y": (lb.YMin, lb.YMax), "Z": (lb.ZMin, lb.ZMax)}[a]
        new_lo, new_hi = f.lo, f.hi
        if l0 < f.lo - 1e-6:
            vals = np.linspace(l0, f.lo, 25)[:-1]
            good = None
            lo_i, hi_i = 0, len(vals) - 1
            # binary search for the lowest valid start (validity is monotone)
            while lo_i <= hi_i:
                m = (lo_i + hi_i) // 2
                if chk.ok(face, a, fc, float(vals[m]), f.lo, "cut"):
                    good = m
                    hi_i = m - 1
                else:
                    lo_i = m + 1
            if good is not None:
                new_lo = float(vals[good])
        if l1 > f.hi + 1e-6:
            vals = np.linspace(f.hi, l1, 25)[1:]
            good = None
            lo_i, hi_i = 0, len(vals) - 1
            while lo_i <= hi_i:
                m = (lo_i + hi_i) // 2
                if chk.ok(face, a, fc, f.hi, float(vals[m]), "cut"):
                    good = m
                    lo_i = m + 1
                else:
                    hi_i = m - 1
            if good is not None:
                new_hi = float(vals[good])
        if new_lo < f.lo - 1e-6 or new_hi > f.hi + 1e-6:
            apx.extended.append((f, f.lo, f.hi))
            f.lo, f.hi = new_lo, new_hi
            f.approx = True


def approximate(plan: "Plan", T: "Part.Shape", tol: float, max_dev: float = 0.5,
                log: Optional[Callable[[str], None]] = None) -> List["Approximation"]:
    """Try to approximate 'cut' leftovers of a plan. Returns a list of Approximation (accepted ones
    modify the plan; rejected ones are rolled back)."""
    from .plan import PlannedFeature
    out = []
    for sol, kind, note in list(plan.leftover):
        if kind != "cut":
            continue
        apx = Approximation(sol)
        try:
            M0 = _model(plan)
            apx.dev_before = region_deviation(T, M0, sol.BoundBox)
        except Exception:
            continue
        try:
            _extend_adjacent(plan, T, sol, tol, max_dev, apx)
        except Exception as e:
            if log:
                log(f"extension failed: {e!r}")
        try:
            spec = torus_for_region(T, sol, tol, max_fit=max_dev, log=log)
        except Exception as e:
            spec = None
            if log:
                log(f"bend fit failed: {e!r}")
        gf = None
        if spec is not None:
            gf = PlannedFeature("Groove", spec.axis, 0.0, 0.0, [], "groove")
            gf.spec = spec
            gf._solid = spec.tool()
            # the bend is cut before the pockets (and so before the coaxial hole)
            k = next((i for i, f in enumerate(plan.features) if f.ftype == "Pocket"), len(plan.features))
            plan.features.insert(k, gf)
            apx.torus = spec
        try:
            M1 = _model(plan)
            box = apx.bbox()    # leftover plus extensions and groove (review N-M8)
            apx.dev_before = region_deviation(T, M0, box)
            apx.dev_after = region_deviation(T, M1, box)
            if log:
                log(f"  with all approximations: {getattr(region_deviation, 'worst', None)}; extended "
                    f"{[(f.axis, round(lo, 3), round(hi, 3), round(f.lo, 3), round(f.hi, 3)) for f, lo, hi in apx.extended]}")
        except Exception:
            apx.dev_after = None
        ok = (apx.dev_after is not None and apx.dev_after <= max_dev + 1e-9 and
              (apx.dev_before is None or apx.dev_after < apx.dev_before))
        # keep a partial improvement only when it is a real improvement; otherwise roll back
        if not ok and gf is not None:
            plan.features.remove(gf)
            apx.torus = None
            try:
                M1 = _model(plan)
                box = apx.bbox()
                apx.dev_before = region_deviation(T, M0, box)
                d2 = region_deviation(T, M1, box)
            except Exception:
                d2 = None
            if d2 is not None and d2 <= max_dev + 1e-9 and (apx.dev_before is None or d2 < apx.dev_before):
                apx.dev_after, ok = d2, True
        if not ok:
            for f, lo, hi in apx.extended:
                f.lo, f.hi = lo, hi
                f.approx = False
            apx.extended = []
        apx.accepted = ok
        if log:
            log(f"  worst: {getattr(region_deviation, 'worst', None)}; extended: "
                f"{[(f.axis, round(lo, 3), round(hi, 3), round(f.lo, 3), round(f.hi, 3)) for f, lo, hi in apx.extended]}")
            log(f"approximation of {sol.Volume:.3f} mm3 region: before {apx.dev_before} after {apx.dev_after} "
                f"-> {'accepted' if ok else 'rejected'}")
        out.append(apx)
    return out
