"""Residual decomposition: cover a residual solid with axis-aligned prisms (pockets or pads).

Candidates come from (a) section regions of clean bands along each axis and (b) cylinder
hypotheses (holes), each extended band by band while it stays inside the allowed space
(void of the target for cuts, the target itself for additions). A lazy greedy set cover
picks prisms; selected prisms are then shrunk to the extent they are actually needed.
"""
import math

from .fc import Part, V
from .geom import (AXES, AXVEC, bbox_range, coord, face_role, prism, section_faces,
                   surface_kind, to_local, FRAME_UV_AXES, safe_vol)
from .analyze import make_bands, face_roles, merge_values, axis_events


class Prism:
    __slots__ = ("axis", "lo", "hi", "face", "fc", "kind", "source", "over_lo", "over_hi",
                 "_shape", "events")

    def __init__(self, axis, lo, hi, face, fc, kind, source):
        self.axis, self.lo, self.hi, self.face, self.fc = axis, lo, hi, face, fc
        self.kind, self.source = kind, source       # kind 'cut'|'add'
        self.over_lo = self.over_hi = False
        self._shape = None
        self.events = []

    def shape(self):
        if self._shape is None:
            self._shape = prism(self.face, self.axis, self.fc, self.lo, self.hi)
        return self._shape

    def slab(self, a, b):
        return prism(self.face, self.axis, self.fc, a, b)

    def set_range(self, lo, hi):
        self.lo, self.hi = lo, hi
        self._shape = None

    @property
    def volume(self):
        return self.face.Area * (self.hi - self.lo)

    def key(self):
        c = self.face.CenterOfMass
        return (self.axis, round(self.lo, 4), round(self.hi, 4), round(self.face.Area, 3),
                round(c.x, 3), round(c.y, 3), round(c.z, 3))

    def __repr__(self):
        return (f"Prism({self.kind} {self.axis} [{self.lo:.4f},{self.hi:.4f}] area={self.face.Area:.3f}"
                f" src={self.source})")


class CoverResult:
    def __init__(self):
        self.prisms = []
        self.leftover = []      # list of solids not covered
        self.notes = []


def _vol_tol(shape_area, tol):
    return max(1e-6, 0.25 * tol * shape_area)


def _inside(p_shape, allowed, tol):
    """Is p_shape inside `allowed` (up to a thin sliver of thickness ~tol)?"""
    try:
        out = p_shape.cut(allowed)
        return out.Volume <= _vol_tol(p_shape.Area, tol)
    except Exception:
        return False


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


def generate_candidates(C, kind, allowed, tol, log=None):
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
            # grow downwards / upwards over band edges while the slab stays allowed
            i = edges.index(lo) if lo in edges else None
            j = edges.index(hi) if hi in edges else None
            if i is not None:
                while i > 0:
                    a = edges[i - 1]
                    if not _inside(prism(face, axis, fc, a, edges[i]), allowed, tol):
                        break
                    i -= 1
                lo = edges[i]
            if j is not None:
                while j < len(edges) - 1:
                    b = edges[j + 1]
                    if not _inside(prism(face, axis, fc, edges[j], b), allowed, tol):
                        break
                    j += 1
                hi = edges[j]
            return lo, hi

        def add(face, fc, lo, hi, source):
            p = Prism(axis, lo, hi, face, fc, kind, source)
            p.events = edges
            k = p.key()
            if k in seen:
                return
            seen.add(k)
            cands.append(p)

        for b in bands:
            if not b.clean:
                continue
            regions = section_faces(C, axis, b.mid)
            for reg in regions:
                if reg.Area < 1e-8:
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
            if not _inside(prism(face, axis, fc, lo, hi), allowed, tol):
                continue
            lo, hi = extend(face, fc, lo, hi, False, False)
            add(face, fc, lo, hi, "cylinder")
    if log:
        log(f"  {len(cands)} candidates")
    return cands


def greedy_cover(C, cands, vol_eps, log=None):
    """Lazy greedy set cover of solid C by candidate prisms. Returns (selected, remaining)."""
    remaining = C
    rem_vol = C.Volume
    selected = []
    # upper bounds
    ub = {id(p): min(p.volume, rem_vol) for p in cands}
    pool = list(cands)
    while pool and rem_vol > vol_eps:
        pool.sort(key=lambda p: -ub[id(p)])
        best, best_gain, best_rem = None, 0.0, None
        for p in pool:
            if ub[id(p)] <= best_gain + 1e-12:
                break
            try:
                r = remaining.cut(p.shape())
                g = rem_vol - r.Volume
            except Exception:
                g, r = 0.0, None
            ub[id(p)] = g
            if g > best_gain:
                best, best_gain, best_rem = p, g, r
        if best is None or best_gain <= vol_eps:
            break
        selected.append(best)
        pool.remove(best)
        remaining = best_rem
        rem_vol = remaining.Volume
    return selected, remaining


def shrink(selected, C, bigbox, vol_eps):
    """Retract prism ends band by band while the removed slab is not needed."""
    if len(selected) < 2:
        return
    try:
        notC = bigbox.cut(C)
    except Exception:
        return
    for p in selected:
        others = [q.shape() for q in selected if q is not p]
        try:
            ou = others[0].fuse(others[1:]) if len(others) > 1 else others[0]
        except Exception:
            continue
        ev = [e for e in p.events if p.lo - 1e-9 <= e <= p.hi + 1e-9]
        if len(ev) < 3:
            continue

        def needed(a, b):
            try:
                s = p.slab(a, b).cut(notC).cut(ou)
                return s.Volume > vol_eps
            except Exception:
                return True
        # top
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


def set_overcuts(selected, air, overcut, tol):
    for p in selected:
        if p.kind != "cut":
            continue
        try:
            p.over_hi = _inside(p.slab(p.hi, p.hi + overcut), air, tol * 0.1)
            p.over_lo = _inside(p.slab(p.lo - overcut, p.lo), air, tol * 0.1)
        except Exception:
            pass


def cover(C, kind, allowed, bigbox, air, tol, overcut=1.0, log=None):
    res = CoverResult()
    vol_eps = max(1e-5, 1e-7 * C.Volume)
    cands = generate_candidates(C, kind, allowed, tol, log)
    sel, rem = greedy_cover(C, cands, vol_eps, log)
    shrink(sel, C, bigbox, vol_eps)
    if air is not None:
        set_overcuts(sel, air, overcut, tol)
    res.prisms = sel
    for s in (rem.Solids if rem is not None else []):
        if s.Volume <= vol_eps:
            continue
        # ignore slivers thinner than tol
        if s.Volume <= 0.5 * tol * s.Area:
            res.notes.append(f"ignored sliver {s.Volume:.4g} mm3")
            continue
        res.leftover.append(s)
    return res
