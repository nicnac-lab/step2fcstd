"""Residual decomposition: cover a residual solid with axis-aligned prisms (pockets or pads).

Candidates come from (a) section regions of clean bands along each axis and (b) cylinder
hypotheses (holes), each extended band by band while it stays inside the allowed space
(void of the target for cuts, the target itself for additions). A lazy greedy set cover
picks prisms; selected prisms are then shrunk to the extent they are actually needed.
"""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple  # noqa: F401
import math

from .fc import Part, V
from .geom import (AXES, AXVEC, bbox_range, face_role, prism, section_faces, surface_kind, to_local, FRAME_UV_AXES)
from .analyze import make_bands, face_roles, merge_values


class Prism:
    __slots__ = ("axis", "lo", "hi", "face", "fc", "kind", "source", "over_lo", "over_hi",
                 "_shape", "events", "_px", "ext")

    def __init__(self, axis, lo, hi, face, fc, kind, source):
        self.axis, self.lo, self.hi, self.face, self.fc = axis, lo, hi, face, fc
        self.kind, self.source = kind, source       # kind 'cut'|'add'
        self.over_lo = self.over_hi = False
        self._shape = None
        self._px = {}
        self.events = []
        self.ext = 0

    def shape(self):
        if self._shape is None:
            self._shape = prism(self.face, self.axis, self.fc, self.lo, self.hi)
        return self._shape

    def slab(self, a, b):
        return prism(self.face, self.axis, self.fc, a, b)

    def set_range(self, lo, hi):
        self.lo, self.hi = lo, hi
        self._shape = None
        self._px = {}

    def proxy(self, d):
        """Prism grown (d>0) or shrunk (d<0) by |d| everywhere: avoids coincident-face booleans."""
        if d not in self._px:
            self._px[d] = offset_prism(self.face, self.axis, self.fc, self.lo, self.hi, d)
        return self._px[d]

    @property
    def volume(self):
        return self.face.Area * (self.hi - self.lo)

    def key(self):
        c = to_local(self.face.CenterOfMass, self.axis)
        return (self.axis, round(self.lo, 4), round(self.hi, 4), round(self.face.Area, 3),
                round(c[0], 3), round(c[1], 3))

    def __repr__(self):
        return (f"Prism({self.kind} {self.axis} [{self.lo:.4f},{self.hi:.4f}] area={self.face.Area:.3f}"
                f" src={self.source})")


class CoverResult:
    def __init__(self):
        self.prisms = []
        self.leftover = []      # list of solids not covered
        self.notes = []


from .constants import PROXY, SHRINK_FRACTION, GAIN_TIE  # noqa: E402
DEADLINE = None     # absolute time.time() after which covering stops (rest is flagged)


def _expired():
    import time
    return DEADLINE is not None and time.time() > DEADLINE


_OFFSET_CACHE = {}


def offset_face(face, d):
    """Planar face offset by d (grow > 0 / shrink < 0); returns the input face on failure.

    Single-circle faces are rebuilt analytically: OCC's makeOffset2D throws on small circles and a
    second call after that throw segfaults (review H1). Other faces call OCC at most once per
    (face, d); failures are cached and never retried."""
    try:
        if len(face.Edges) == 1 and face.Edges[0].Curve.__class__.__name__ == "Circle" and not face.Wires[1:]:
            c = face.Edges[0].Curve
            r = c.Radius + d
            if r <= 1e-9:
                return face
            return Part.Face(Part.Wire(Part.makeCircle(r, c.Center, c.Axis)))
    except Exception:
        return face
    key = (face.hashCode(), round(d, 12))
    hit = _OFFSET_CACHE.get(key)
    if hit is not None and hit[0].isSame(face):      # the stored face keeps its hash from being reused
        return face if hit[1] is None else hit[1]
    res = None
    try:
        f = face.makeOffset2D(d, 0, False, False, False)
        fs = f.Faces
        if fs:
            res = fs[0] if len(fs) == 1 else f
    except Exception:
        res = None
    _OFFSET_CACHE[key] = (face, res)
    return face if res is None else res


def offset_prism(face, axis, fc, lo, hi, d):
    f = offset_face(face, d)
    if hi - lo + 2 * d <= 0:
        return prism(face, axis, fc, lo, hi)
    return prism(f, axis, fc, lo - d, hi + d)


def _vol_tol(shape_area, tol):
    return max(1e-6, 0.25 * tol * shape_area)


class Checker:
    """Fast containment test of a prism slab against the target T (no solid booleans).

    A slab shrunk by `shrink` is allowed for a cut if no face of T reaches into it and a point of
    it lies outside T; for an addition if no face reaches into it and a point lies inside T.
    The shrink lets walls coincide and tolerates intrusions shallower than `shrink`.
    """

    def __init__(self, T, tol):
        self.T = T
        self.faces = [(f, f.BoundBox) for f in T.Faces]
        self.shrink = max(PROXY, SHRINK_FRACTION * tol)
        self.end_shrink = None      # None: same as shrink
        self.calls = 0

    def ok(self, face, axis, fc, a, b, kind):
        self.calls += 1
        d = self.shrink
        if b - a <= 2 * d:
            d = PROXY
        f2 = offset_face(face, -d)
        if f2 is face or f2.Area <= 0:
            f2 = offset_face(face, -PROXY) if d != PROXY else face
            d = PROXY
            if f2 is face:
                # no offset available: test the unshrunk slab with a distance margin instead
                return self._ok_unshrunk(face, axis, fc, a, b, kind)
        de = d if self.end_shrink is None else min(d, self.end_shrink)
        try:
            slab = prism(f2, axis, fc, a + de, b - de)
        except Exception:
            return False
        sbb = slab.BoundBox
        for f, fb in self.faces:
            if not fb.intersect(sbb):
                continue
            try:
                if slab.distToShape(f)[0] <= 1e-9:
                    return False
            except Exception:
                return False
        pt = _face_point(f2)
        if pt is None:
            return False
        pt = pt + AXVEC[axis] * (0.5 * (a + b) - fc)
        inside = self.T.isInside(pt, 1e-7, False)
        return (not inside) if kind == "cut" else inside


def _ok_unshrunk_impl(self, face, axis, fc, a, b, kind):
    d = PROXY
    try:
        slab = prism(face, axis, fc, a + d, b - d)
    except Exception:
        return False
    sbb = slab.BoundBox
    for f, fb in self.faces:
        if not fb.intersect(sbb):
            continue
        try:
            dd = slab.distToShape(f)
            # touching along the boundary is fine; reaching into the interior is not
            if dd[0] <= 1e-9 and f.common(slab).Area > 1e-6:
                return False
        except Exception:
            return False
    pt = _face_point(face)
    if pt is None:
        return False
    pt = pt + AXVEC[axis] * (0.5 * (a + b) - fc)
    inside = self.T.isInside(pt, 1e-7, False)
    return (not inside) if kind == "cut" else inside


Checker._ok_unshrunk = _ok_unshrunk_impl


def _face_point(face):
    c = face.CenterOfMass
    if face.isInside(c, 1e-7, True):
        return c
    try:
        u0, u1, v0, v1 = face.ParameterRange
        for k in range(1, 12):
            for m in range(1, 12):
                u = u0 + (u1 - u0) * k / 12.0
                v = v0 + (v1 - v0) * m / 12.0
                if face.isPartOfDomain(u, v):
                    p = face.valueAt(u, v)
                    if face.isInside(p, 1e-7, False):
                        return p
    except Exception:
        pass
    return None


def _cyl_groups(C, axis):
    groups = {}
    for f in C.Faces:
        if surface_kind(f) != "cylinder" or face_role(f, axis) != "wall":
            continue
        s = f.Surface
        c = to_local(s.Center, axis)
        key = (round(c[0] / 0.02), round(c[1] / 0.02))
        g = groups.setdefault(key, [])
        g.append(f)
    out = []
    for key, fs in groups.items():
        # split by radius (within 0.02)
        fs = sorted(fs, key=lambda f: f.Surface.Radius)
        sub = []
        for f in fs:
            if sub and abs(f.Surface.Radius - sub[-1][-1].Surface.Radius) <= 0.02:
                sub[-1].append(f)
            else:
                sub.append([f])
        for g in sub:
            span = 0.0
            for f in g:
                u0, u1, _, _ = f.ParameterRange
                span += abs(u1 - u0)
            if span < math.pi - 1e-3:
                continue
            # area-weighted centre and radius
            A = sum(f.Area for f in g)
            cx = sum(to_local(f.Surface.Center, axis)[0] * f.Area for f in g) / A
            cy = sum(to_local(f.Surface.Center, axis)[1] * f.Area for f in g) / A
            r = sum(f.Surface.Radius * f.Area for f in g) / A
            lo = min(bbox_range(f.BoundBox, axis)[0] for f in g)
            hi = max(bbox_range(f.BoundBox, axis)[1] for f in g)
            out.append(((cx, cy), r, lo, hi, g))
    return out


def _circle_face(axis, c_local, r, at):
    from .geom import to_global
    ctr = to_global(c_local, axis, at)
    circ = Part.makeCircle(r, ctr, AXVEC[axis])
    return Part.Face(Part.Wire(circ))


def generate_candidates(C, kind, checker, tol, log=None):
    cands = []
    seen = set()
    bbC = C.BoundBox
    for axis in AXES:
        roles = face_roles(C, axis)
        bands = make_bands(C, axis, roles)
        if not bands:
            continue
        edges = merge_values([b.lo for b in bands] + [b.hi for b in bands])
        cmin, cmax = bbox_range(bbC, axis)

        def extend(face, fc, lo, hi, exact_lo, exact_hi):
            """Grow [lo, hi] over band edges while the added slab stays allowed (binary search;
            validity of a slab is monotone in its length)."""
            def ok(a, b):
                return checker.ok(face, axis, fc, a, b, kind)
            i = edges.index(lo) if lo in edges else None
            j = edges.index(hi) if hi in edges else None
            if i is not None and i > 0:
                good, bad = i, None
                if ok(edges[0], lo):
                    good = 0
                else:
                    bad = 0
                    while good - bad > 1:
                        m = (good + bad) // 2
                        if ok(edges[m], lo):
                            good = m
                        else:
                            bad = m
                lo = edges[good]
            if j is not None and j < len(edges) - 1:
                good, bad = j, None
                if ok(hi, edges[-1]):
                    good = len(edges) - 1
                else:
                    bad = len(edges) - 1
                    while bad - good > 1:
                        m = (good + bad) // 2
                        if ok(hi, edges[m]):
                            good = m
                        else:
                            bad = m
                hi = edges[good]
            return lo, hi

        def add(face, fc, lo, hi, source):
            p = Prism(axis, lo, hi, face, fc, kind, source)
            p.events = edges
            k = p.key()
            if k in seen:
                return
            seen.add(k)
            cands.append(p)

        others = []
        for f, r in roles:
            if r == "other":
                from .analyze import opt_bbox
                others.append(opt_bbox(f))
        ua, va = FRAME_UV_AXES[axis]

        def region_dirty(reg, b):
            rb = reg.BoundBox
            for obb in others:
                a0, a1 = bbox_range(obb, axis)
                if not (a0 < b.hi - 1e-7 and a1 > b.lo + 1e-7):
                    continue
                hit = True
                for ax2 in (ua, va):
                    r0, r1 = bbox_range(rb, ax2)
                    o0, o1 = bbox_range(obb, ax2)
                    if o1 < r0 - 1e-6 or o0 > r1 + 1e-6:
                        hit = False
                        break
                if hit:
                    return True
            return False

        for b in bands:
            if _expired():
                break
            if not b.clean and b.hi - b.lo < 0.1:
                continue   # thin dirty slivers between freeform extents: not worth a section
            regions = section_faces(C, axis, b.mid)
            for reg in regions:
                if reg.Area < 1e-8:
                    continue
                if not b.clean and region_dirty(reg, b):
                    continue
                lo, hi = extend(reg, b.mid, b.lo, b.hi, True, True)
                add(reg, b.mid, lo, hi, "section")
        # cylinder hypotheses
        for c_loc, r, lo, hi, g in _cyl_groups(C, axis):
            lo = max(lo, cmin); hi = min(hi, cmax)
            if hi - lo < 1e-6:
                continue
            # snap to band edges
            lo = min(edges, key=lambda e: abs(e - lo)) if edges else lo
            hi = min(edges, key=lambda e: abs(e - hi)) if edges else hi
            if hi - lo < 1e-6:
                continue
            fc = 0.5 * (lo + hi)
            face = _circle_face(axis, c_loc, r, fc)
            if not checker.ok(face, axis, fc, lo, hi, kind):
                continue
            lo, hi = extend(face, fc, lo, hi, False, False)
            add(face, fc, lo, hi, "cylinder")
    if log:
        log(f"  {len(cands)} candidates")
    return cands


def _useful(p, mask):
    """Part of the prism that actually lies in the residual (prism minus the mask region)."""
    if p._px.get("useful") is None:
        try:
            q = p.shape().cut(mask) if mask is not None else p.shape()
        except Exception:
            q = p.shape()
        p._px["useful"] = q
    return p._px["useful"]


def _union(shapes):
    shapes = [s for s in shapes if s is not None]
    if not shapes:
        return None
    if len(shapes) == 1:
        return shapes[0]
    try:
        return shapes[0].fuse(shapes[1:])
    except Exception:
        u = shapes[0]
        for s in shapes[1:]:
            try:
                u = u.fuse(s)
            except Exception:
                pass
        return u


def greedy_cover(total_vol, cands, mask, vol_eps, log=None):
    """Lazy greedy set cover of the residual (volume total_vol) by candidate prisms.

    Gains are computed only from prism-vs-prism and prism-vs-mask booleans (the mask is the
    simple stock envelope or its complement), never against the freeform target itself,
    which keeps them robust when the target's own booleans are flaky.
    """
    selected = []
    sel_px = []             # grown proxies of the selected prisms
    rem = total_vol
    ub = {}
    for p in cands:
        q = _useful(p, mask)
        ub[id(p)] = q.Volume
    pool = [p for p in cands if ub[id(p)] > vol_eps]
    while pool and not _expired():   # stop on zero gain only: the running remainder is an estimate
        pool.sort(key=lambda p: -ub[id(p)])
        evals = []
        best_gain = 0.0
        for p in pool:
            if ub[id(p)] < GAIN_TIE * best_gain:
                break
            q = _useful(p, mask)
            qb = q.BoundBox
            near = [x for x in sel_px if x.BoundBox.intersect(qb)]
            if not near:
                g = q.Volume
            else:
                try:
                    g = q.cut(_union(near)).Volume
                except Exception:
                    g = 0.0
            ub[id(p)] = g
            evals.append((g, p))
            best_gain = max(best_gain, g)
        if best_gain <= vol_eps:
            break
        # among near-best gains prefer the prism with the least redundant volume
        # prefer prisms that open onto the outside (pocket entered from an exterior face, review H3c)
        near = [(-getattr(p, "ext", 0), p.volume, -g, p) for g, p in evals if g >= GAIN_TIE * best_gain]
        near.sort(key=lambda t: (t[0], t[1], t[2]))
        best = near[0][3]
        g = ub[id(best)]
        selected.append(best)
        pool.remove(best)
        sel_px.append(best.proxy(PROXY))
        rem -= g
    covered = _union(sel_px) if sel_px else None
    return selected, covered


def shrink(selected, mask, vol_eps):
    """Retract prism ends band by band while the removed slab is not needed."""
    if len(selected) < 2:
        return
    for p in selected:
        if _expired():
            return
        pb = p.shape().BoundBox
        near = [q.proxy(PROXY) for q in selected if q is not p and q.proxy(PROXY).BoundBox.intersect(pb)]
        if not near:
            continue
        others = _union(near)
        ev = [e for e in p.events if p.lo - 1e-9 <= e <= p.hi + 1e-9]
        if len(ev) < 3:
            continue

        def needed(a, b):
            try:
                s = offset_prism(p.face, p.axis, p.fc, a, b, -PROXY)
                if mask is not None:
                    s = s.cut(mask)
                return s.cut(others).Volume > vol_eps
            except Exception:
                return True
        hi = p.hi
        k = len(ev) - 1
        while k > 1 and not needed(ev[k - 1], hi):
            k -= 1
            hi = ev[k]
        lo = p.lo
        m = 0
        while m < k - 1 and not needed(lo, ev[m + 1]):
            m += 1
            lo = ev[m]
        if hi - lo > 1e-6 and (hi != p.hi or lo != p.lo):
            p.set_range(lo, hi)


def _is_line(e):
    return e.Curve.__class__.__name__ in ("Line", "LineSegment")


def absorb_hole_bulges(selected, tol=1e-6):
    """A hole that breaks into the edge of a pocket shows up in the pocket's section as an arc
    bulging out of a straight side. Drawing the pocket with that arc couples the hole to the
    pocket outline (an edit of the hole spacing makes the pocket sketch unsolvable). When a
    selected cylinder prism on the same axis explains the bulge, the pocket side is drawn
    straight across it and the hole is run through the pocket's depth instead."""
    def is_disc(p):
        es = p.face.Edges
        return len(p.face.Wires) == 1 and len(es) == 1 and es[0].Curve.__class__.__name__ == "Circle" \
            and es[0].isClosed()
    cyls = [p for p in selected if is_disc(p)]
    if not cyls:
        return 0
    n_fixed = 0
    for P in selected:
        if is_disc(P) or len(P.face.Wires) != 1:
            continue
        for H in cyls:
            if H.axis != P.axis or H.kind != P.kind:
                continue
            # the hole must reach the pocket band (touching or overlapping it)
            if H.hi < P.lo - 1e-7 or H.lo > P.hi + 1e-7:
                continue
            circ = H.face.Edges[0].Curve
            hc = to_local(circ.Center, H.axis)
            hr = circ.Radius
            edges = list(P.face.OuterWire.OrderedEdges)
            n = len(edges)
            if n < 4:
                continue
            new = None
            def on_hole(e):
                if e.Curve.__class__.__name__ != "Circle":
                    return False
                c = to_local(e.Curve.Center, P.axis)
                return abs(e.Curve.Radius - hr) <= 1e-6 * max(1.0, hr) and \
                    math.hypot(c[0] - hc[0], c[1] - hc[1]) <= 1e-6 * max(1.0, hr)
            hits = [on_hole(e) for e in edges]
            if all(hits) or not any(hits):
                continue
            for i in range(n):
                # start of a run of edges on the hole's circle (an arc may be split at its seam)
                if not hits[i] or hits[i - 1]:
                    continue
                j = i
                while hits[(j + 1) % n]:
                    j += 1
                run = [(i + t) % n for t in range(j - i + 1)]
                ia, ib = (i - 1) % n, (j + 1) % n
                if ia == ib or ia in run or ib in run:
                    continue
                a, b = edges[ia], edges[ib]
                if not (_is_line(a) and _is_line(b)):
                    continue
                arc_pts = [v.Point for k in run for v in edges[k].Vertexes]
                ends_a = [v.Point for v in a.Vertexes]
                ends_b = [v.Point for v in b.Vertexes]
                far_a = max(ends_a, key=lambda q: min((q - p).Length for p in arc_pts))
                far_b = max(ends_b, key=lambda q: min((q - p).Length for p in arc_pts))
                d = far_b - far_a
                if d.Length < 1e-9:
                    continue
                # a, the arc's chord and b must lie on one straight line
                if any(((q - far_a).cross(d)).Length / d.Length > 1e-6 for q in ends_a + ends_b):
                    continue
                arc_ends = [edges[run[0]].Vertexes[0].Point, edges[run[0]].Vertexes[-1].Point,
                            edges[run[-1]].Vertexes[0].Point, edges[run[-1]].Vertexes[-1].Point]
                if any(((q - far_a).cross(d)).Length / d.Length > 1e-6
                       for q in arc_ends if min((q - x).Length for x in ends_a + ends_b) < 1e-7):
                    continue
                drop = set(run) | {ia, ib}
                keep = [edges[k] for k in range(n) if k not in drop]
                try:
                    w = Part.Wire(Part.__sortEdges__(keep + [Part.LineSegment(far_a, far_b).toShape()]))
                    if not w.isClosed():
                        continue
                    F = Part.Face(w)
                    if not F.isValid() or F.Area < 1e-9:
                        continue
                    disc = H.face.copy()
                    disc.translate(AXVEC[P.axis] * (P.fc - H.fc))
                    # the hole, run through the pocket band, stays inside the pocket's void
                    if disc.cut(P.face).Area > tol * max(1.0, disc.Area):
                        continue
                    # and the straightened pocket plus the hole still cover the old section
                    if P.face.cut(F.fuse(disc)).Area > tol * max(1.0, P.face.Area):
                        continue
                except Exception:
                    continue
                new = F
                break
            if new is None:
                continue
            P.face = new
            P.set_range(P.lo, P.hi)
            H.set_range(min(H.lo, P.lo), max(H.hi, P.hi))
            n_fixed += 1
    return n_fixed


def set_overcuts(selected, te, overcut, tol):
    """An end may overrun by `overcut` if the slab beyond it is outside both stock and target."""
    chk = Checker(te, tol)
    chk.shrink = PROXY
    for p in selected:
        if p.kind != "cut":
            continue
        try:
            p.over_hi = chk.ok(p.face, p.axis, p.fc, p.hi, p.hi + overcut, "cut")
            p.over_lo = chk.ok(p.face, p.axis, p.fc, p.lo - overcut, p.lo, "cut")
        except Exception:
            pass


def _interior_point(solid):
    c = solid.CenterOfMass
    if solid.isInside(c, 1e-7, False):
        return c
    bb = solid.BoundBox
    import random
    rnd = random.Random(1)
    for _ in range(200):
        p = V(rnd.uniform(bb.XMin, bb.XMax), rnd.uniform(bb.YMin, bb.YMax), rnd.uniform(bb.ZMin, bb.ZMax))
        if solid.isInside(p, 1e-7, False):
            return p
    return None


def leftover_solids(comps, covered, expected_left, tol):
    """Residual not covered by the selected prisms (robust against failing booleans)."""
    if covered is None:
        return list(comps)
    out = []
    try:
        res = [c.cut(covered) for c in comps]
        vol = sum(r.Volume for r in res)
        if abs(vol - expected_left) <= max(0.02 * expected_left, 1e-3 + 1e-6 * sum(c.Volume for c in comps)):
            for r in res:
                out += list(r.Solids)
            return out
    except Exception:
        pass
    # fallback: split with generalFuse and classify pieces by an interior point
    out = []
    for c in comps:
        try:
            pieces = c.generalFuse([covered])[0].Solids
        except Exception:
            out.append(c)
            continue
        for pc in pieces:
            pt = _interior_point(pc)
            if pt is None:
                continue
            if c.isInside(pt, 1e-7, False) and not covered.isInside(pt, 1e-7, False):
                out.append(pc)
    return out


def cover(comps: list, kind: str, allowed: "Part.Shape", mask: "Part.Shape", air: "Part.Shape", tol: float,
          overcut: float = 1.0, log: Optional[Callable[[str], None]] = None, te: Optional["Part.Shape"] = None) -> "CoverResult":
    """Cover residual components with prisms.

    allowed: the target solid T (containment is tested against it directly).
    kind 'cut': comps are parts of (stock - target);
                mask = air outside stock and target.
    kind 'add': comps are parts of (target - stock); allowed = target; mask = stock.
    """
    res = CoverResult()
    total = sum(c.Volume for c in comps)
    vol_eps = max(1e-5, 1e-7 * total)
    cands = []
    checker = Checker(allowed, tol)
    for C in comps:
        cands += generate_candidates(C, kind, checker, tol, log)
    if kind == "cut" and te is not None and len(cands) > 1:
        chk = Checker(te, tol)
        chk.shrink = PROXY
        for p in cands:
            try:
                p.ext = int(chk.ok(p.face, p.axis, p.fc, p.hi, p.hi + overcut, "cut")) + \
                    int(chk.ok(p.face, p.axis, p.fc, p.lo - overcut, p.lo, "cut"))
            except Exception:
                p.ext = 0
    sel, covered = greedy_cover(total, cands, mask, vol_eps, log)
    shrink(sel, mask, vol_eps)
    nb = absorb_hole_bulges(sel)
    if nb and log:
        log(f"  straightened {nb} pocket side(s) across holes that break into them")
    if kind == "cut" and te is not None:
        set_overcuts(sel, te, overcut, tol)
    res.prisms = sel
    sel_px = _union([p.proxy(PROXY) for p in sel])
    got = 0.0
    if sel_px is not None:
        try:
            got = (sel_px.cut(mask) if mask is not None else sel_px).Volume
        except Exception:
            got = 0.0
    expected_left = max(0.0, total - got)
    left = leftover_solids(comps, sel_px, expected_left, tol) if expected_left > vol_eps or sel_px is None else []
    for s in left:
        if s.Volume <= vol_eps:
            continue
        if s.Volume <= 0.5 * tol * s.Area:
            res.notes.append(f"ignored sliver {s.Volume:.4g} mm3")
            continue
        res.leftover.append(s)
    return res


def open_side_overcut(pr, te, overcut, tol):
    """Push straight profile sides that lie on the outside boundary out by `overcut` (review H3b):
    after a Dims edit the pocket then still breaks through instead of leaving a sealed skin."""
    from .analyze import union2d
    from .geom import face_at
    face = pr.face
    if len(face.Wires) != 1:
        return False
    chk = Checker(te, tol)
    chk.shrink = PROXY
    n_ax = AXVEC[pr.axis]
    strips, ext = [], {}
    edges = [e for e in face.OuterWire.Edges]
    for k, e in enumerate(edges):
        if e.Curve.__class__.__name__ not in ("Line", "LineSegment"):
            continue
        a, b = e.valueAt(e.FirstParameter), e.valueAt(e.LastParameter)
        t = b - a
        if t.Length < 1e-6:
            continue
        nv = t.cross(n_ax)
        nv.normalize()
        m = (a + b) * 0.5
        if face.isInside(m + nv * 1e-4, 1e-7, True):
            nv = nv * -1
        q = [a, b, b + nv * overcut, a + nv * overcut]
        try:
            st = Part.Face(Part.makePolygon(q + [a]))
        except Exception:
            continue
        if chk.ok(st, pr.axis, pr.fc, pr.lo, pr.hi, "cut"):
            strips.append(st)
            ext[k] = (a, b, nv)
    if not strips:
        return False
    # fill the corners between two pushed-out sides
    for k, (a, b, nv) in ext.items():
        k2 = (k + 1) % len(edges)
        if k2 in ext:
            a2, b2, nv2 = ext[k2]
            for v in (a, b):
                if (v - a2).Length < 1e-6 or (v - b2).Length < 1e-6:
                    try:
                        strips.append(Part.Face(Part.makePolygon([v, v + nv * overcut, v + nv * overcut + nv2 * overcut,
                                                                  v + nv2 * overcut, v])))
                    except Exception:
                        pass
    z = [face_at(f, pr.axis, pr.fc, 0.0) for f in [face] + strips]
    u = union2d(z, pr.axis)
    if len(u) != 1:
        return False
    pr.face = face_at(u[0], pr.axis, 0.0, pr.fc)
    pr._shape = None
    pr._px = {}
    return True
