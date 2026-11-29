"""Section region (planar face) -> clean 2D profile of lines / arcs / circles in sketch-local coords."""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple  # noqa: F401
import math

from .geom import to_local

from .constants import MERGE_TOL, MIN_SEG


class ProfileError(Exception):
    pass


class Seg:
    """A 2D profile segment in traversal order.

    kind: 'line' | 'arc' | 'circle'
    p0, p1: traversal start / end (tuples); for circles p0 == p1 == a point on the circle
    c, r: centre / radius for arcs and circles
    ccw: traversal direction of an arc
    """
    __slots__ = ("kind", "p0", "p1", "c", "r", "ccw", "fitted")

    def __init__(self, kind, p0=None, p1=None, c=None, r=None, ccw=True, fitted=False):
        self.kind, self.p0, self.p1, self.c, self.r, self.ccw, self.fitted = kind, p0, p1, c, r, ccw, fitted

    def length(self):
        if self.kind == "line":
            return dist(self.p0, self.p1)
        if self.kind == "circle":
            return 2 * math.pi * self.r
        return self.r * self.sweep()

    def sweep(self):
        a0 = math.atan2(self.p0[1] - self.c[1], self.p0[0] - self.c[0])
        a1 = math.atan2(self.p1[1] - self.c[1], self.p1[0] - self.c[0])
        d = (a1 - a0) if self.ccw else (a0 - a1)
        while d <= 1e-12:
            d += 2 * math.pi
        while d > 2 * math.pi + 1e-12:
            d -= 2 * math.pi
        return d

    def tangent_at(self, end):
        """Unit traversal direction at 'start' or 'end'."""
        if self.kind == "line":
            d = sub(self.p1, self.p0)
            L = norm(d)
            return (d[0] / L, d[1] / L)
        p = self.p0 if end == "start" else self.p1
        rx, ry = p[0] - self.c[0], p[1] - self.c[1]
        L = math.hypot(rx, ry)
        t = (-ry / L, rx / L)
        return t if self.ccw else (-t[0], -t[1])

    def extreme_points(self):
        """Axis-aligned extreme points of an arc lying inside its sweep."""
        out = []
        a0 = math.atan2(self.p0[1] - self.c[1], self.p0[0] - self.c[0])
        sw = self.sweep()
        for k in range(4):
            t = k * math.pi / 2
            d = (t - a0) if self.ccw else (a0 - t)
            d %= 2 * math.pi
            if d <= sw + 1e-12:
                out.append((self.c[0] + self.r * math.cos(t), self.c[1] + self.r * math.sin(t)))
        return out

    def mid(self):
        if self.kind == "line":
            return ((self.p0[0] + self.p1[0]) / 2, (self.p0[1] + self.p1[1]) / 2)
        a0 = math.atan2(self.p0[1] - self.c[1], self.p0[0] - self.c[0])
        s = self.sweep() / 2 * (1 if self.ccw else -1)
        return (self.c[0] + self.r * math.cos(a0 + s), self.c[1] + self.r * math.sin(a0 + s))

    def __repr__(self):
        if self.kind == "line":
            return f"Line({fmt(self.p0)}->{fmt(self.p1)})"
        if self.kind == "circle":
            return f"Circle(c={fmt(self.c)}, r={self.r:.6g})"
        return f"Arc(c={fmt(self.c)}, r={self.r:.6g}, {fmt(self.p0)}->{fmt(self.p1)}, {'ccw' if self.ccw else 'cw'})"


class Profile:
    def __init__(self, loops, axis, coord):
        self.loops = loops      # list of list[Seg]; loops[0] is the outer loop of the region
        self.axis = axis
        self.coord = coord      # plane coordinate along the global axis

    def segs(self):
        return [s for lp in self.loops for s in lp]

    def is_circles_only(self):
        return all(len(lp) == 1 and lp[0].kind == "circle" for lp in self.loops)

    def n_segments(self):
        return sum(len(lp) for lp in self.loops)

    def bbox(self):
        xs, ys = [], []
        for s in self.segs():
            if s.kind == "circle":
                xs += [s.c[0] - s.r, s.c[0] + s.r]; ys += [s.c[1] - s.r, s.c[1] + s.r]
            else:
                xs += [s.p0[0], s.p1[0]]; ys += [s.p0[1], s.p1[1]]
                if s.kind == "arc":
                    for x, y in s.extreme_points():
                        xs.append(x); ys.append(y)
        return min(xs), min(ys), max(xs), max(ys)

    def __repr__(self):
        return f"Profile(axis={self.axis}, at={self.coord:.6g}, loops={self.loops})"


# ---------------------------------------------------------------- small vector helpers
def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def norm(a):
    return math.hypot(a[0], a[1])


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def fmt(p):
    return f"({p[0]:.4f},{p[1]:.4f})"


# ---------------------------------------------------------------- fitting
def fit_circle(pts):
    """Algebraic (Kasa) circle fit then a few Gauss-Newton steps. Returns (c, r, maxerr)."""
    n = len(pts)
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    # solve normal equations for x^2+y^2 + D x + E y + F = 0 in centred coords
    Suu = Svv = Suv = Suuu = Svvv = Suvv = Svuu = 0.0
    for x, y in pts:
        u, v = x - mx, y - my
        Suu += u * u; Svv += v * v; Suv += u * v
        Suuu += u * u * u; Svvv += v * v * v; Suvv += u * v * v; Svuu += v * u * u
    det = Suu * Svv - Suv * Suv
    if abs(det) < 1e-18:
        return None
    b1 = 0.5 * (Suuu + Suvv)
    b2 = 0.5 * (Svvv + Svuu)
    uc = (b1 * Svv - b2 * Suv) / det
    vc = (Suu * b2 - Suv * b1) / det
    cx, cy = uc + mx, vc + my
    r = sum(math.hypot(x - cx, y - cy) for x, y in pts) / n
    err = max(abs(math.hypot(x - cx, y - cy) - r) for x, y in pts)
    return (cx, cy), r, err


def classify_points(pts, fit_tol):
    """Fit sampled 2D points with a line or an arc. Returns Seg or None."""
    a, b = pts[0], pts[-1]
    d = sub(b, a)
    L = norm(d)
    if L > 1e-9:
        dev = max(abs(cross(d, sub(p, a))) / L for p in pts)
        if dev <= fit_tol:
            return Seg("line", a, b, fitted=True)
    res = fit_circle(pts)
    if res is None:
        return None
    c, r, err = res
    if err > fit_tol or r > 1e5:
        return None
    m = pts[len(pts) // 2]
    ccw = cross(sub(m, a), sub(b, m)) > 0
    if L <= 1e-9:
        return Seg("circle", a, a, c, r, True, fitted=True)
    return Seg("arc", a, b, c, r, ccw, fitted=True)


# ---------------------------------------------------------------- edge -> Seg
def edge_to_seg(edge, start_pt, axis, fit_tol):
    """Convert a 3D edge to a local 2D Seg, traversed beginning at start_pt (3D Vector or None)."""
    fp, lp = edge.FirstParameter, edge.LastParameter
    a3, b3 = edge.valueAt(fp), edge.valueAt(lp)
    rev = False
    if start_pt is not None and (b3 - start_pt).Length < (a3 - start_pt).Length:
        rev = True
    a, b = to_local(a3, axis), to_local(b3, axis)
    m = to_local(edge.valueAt(0.5 * (fp + lp)), axis)
    cname = edge.Curve.__class__.__name__
    closed = (a3 - b3).Length < 1e-7
    if cname in ("Line", "LineSegment"):
        s = Seg("line", a, b)
    elif cname == "Circle":
        c = to_local(edge.Curve.Center, axis)
        r = edge.Curve.Radius
        if closed:
            s = Seg("circle", a, a, c, r)
        else:
            ccw = cross(sub(a, c), sub(m, c)) > 0
            s = Seg("arc", a, b, c, r, ccw)
    else:
        n = 32
        pts = [to_local(edge.valueAt(fp + (lp - fp) * i / n), axis) for i in range(n + 1)]
        s = classify_points(pts, fit_tol)
        if s is None:
            raise ProfileError(f"edge of type {cname} could not be fitted with a line or arc")
    if rev and s.kind != "circle":
        s.p0, s.p1 = s.p1, s.p0
        s.ccw = not s.ccw
    end3 = a3 if rev else b3
    return s, end3


def wire_to_loop(wire, axis, fit_tol):
    edges = list(wire.OrderedEdges) if hasattr(wire, "OrderedEdges") else list(wire.Edges)
    edges = [e for e in edges if e.Length > 1e-9]
    if not edges:
        return []
    # decide the traversal start for the first edge from the second edge
    start = None
    if len(edges) > 1:
        e0, e1 = edges[0], edges[1]
        a0, b0 = e0.valueAt(e0.FirstParameter), e0.valueAt(e0.LastParameter)
        ends1 = [e1.valueAt(e1.FirstParameter), e1.valueAt(e1.LastParameter)]
        db = min((b0 - q).Length for q in ends1)
        da = min((a0 - q).Length for q in ends1)
        start = a0 if db <= da else b0
    segs = []
    cur = start
    for e in edges:
        s, cur = edge_to_seg(e, cur, axis, fit_tol)
        segs.append(s)
    return clean_loop(segs, fit_tol=fit_tol)


def _collinear(s, t, tol):
    if s.kind != "line" or t.kind != "line":
        return False
    d = sub(t.p1, s.p0)
    L = norm(d)
    if L < 1e-12:
        return False
    # shared point distance from the combined chord, and same direction
    dev = abs(cross(d, sub(s.p1, s.p0))) / L
    if dev > tol:
        return False
    return (s.p1[0] - s.p0[0]) * (t.p1[0] - t.p0[0]) + (s.p1[1] - s.p0[1]) * (t.p1[1] - t.p0[1]) > 0


def _cocircular(s, t, tol):
    if s.kind != "arc" or t.kind != "arc":
        return False
    return dist(s.c, t.c) <= tol and abs(s.r - t.r) <= tol and s.ccw == t.ccw


def clean_loop(segs, merge_tol=MERGE_TOL, fit_tol=0.005):
    if len(segs) == 1 and segs[0].kind == "circle":
        return segs
    # make endpoints exactly shared
    n = len(segs)
    for i in range(n):
        s, t = segs[i], segs[(i + 1) % n]
        if dist(s.p1, t.p0) > 1e-4:
            raise ProfileError(f"open loop: gap {dist(s.p1, t.p0):.3g} mm")
        p = ((s.p1[0] + t.p0[0]) / 2, (s.p1[1] + t.p0[1]) / 2)
        s.p1 = p
        t.p0 = p
    changed = True
    while changed and len(segs) > 1:
        changed = False
        n = len(segs)
        # collapse tiny segments
        for i in range(n):
            s = segs[i]
            if s.kind != "circle" and s.length() < MIN_SEG and n > 2:
                prv, nxt = segs[i - 1], segs[(i + 1) % n]
                m = ((s.p0[0] + s.p1[0]) / 2, (s.p0[1] + s.p1[1]) / 2)
                prv.p1 = m
                nxt.p0 = m
                del segs[i]
                changed = True
                break
        if changed:
            continue
        n = len(segs)
        for i in range(n):
            s, t = segs[i], segs[(i + 1) % n]
            tol = max(merge_tol, 0.0)
            if s.fitted or t.fitted:
                tol = max(tol, 2e-3)
            if _collinear(s, t, tol):
                segs[i] = Seg("line", s.p0, t.p1, fitted=s.fitted or t.fitted)
            elif _cocircular(s, t, tol):
                c = ((s.c[0] + t.c[0]) / 2, (s.c[1] + t.c[1]) / 2)
                segs[i] = Seg("arc", s.p0, t.p1, c, (s.r + t.r) / 2, s.ccw, fitted=s.fitted or t.fitted)
            else:
                continue
            del segs[(i + 1) % n]
            changed = True
            break
    segs = _merge_split_arcs(segs, 2 * fit_tol)
    if len(segs) == 1:
        s = segs[0]
        if s.kind == "arc" and dist(s.p0, s.p1) < 1e-6:
            return [Seg("circle", s.p0, s.p0, s.c, s.r)]
        raise ProfileError("degenerate single-segment loop")
    if len(segs) == 2 and all(s.kind == "line" for s in segs):
        raise ProfileError("degenerate two-line loop")
    # arc endpoints must lie on their circle; re-project the centre for exactness is not needed,
    # but radius consistency is: use the mean of the two endpoint distances
    for s in segs:
        if s.kind == "arc":
            r0, r1 = dist(s.p0, s.c), dist(s.p1, s.c)
            if abs(r0 - r1) > 1e-3 or abs(r0 - s.r) > 1e-3:
                raise ProfileError("inconsistent arc after merge")
            s.r = 0.5 * (r0 + r1)
    return segs


def _merge_split_arcs(segs, lim):
    """arc - tiny line - arc with nearly the same circle -> one arc (review N-M9: Plasticity
    exports holes as two half-cylinders of slightly different radius joined by 0.01 mm faces;
    as separate sketch elements they make the sketch fragile under edits)."""
    changed = True
    while changed and len(segs) >= 3:
        changed = False
        n = len(segs)
        for i in range(n):
            a, l, b = segs[i], segs[(i + 1) % n], segs[(i + 2) % n]
            if a.kind == "arc" and b.kind == "arc" and l.kind == "line" and l.length() <= lim \
                    and abs(a.r - b.r) <= lim and dist(a.c, b.c) <= lim and a.ccw == b.ccw:
                c = ((a.c[0] + b.c[0]) / 2, (a.c[1] + b.c[1]) / 2)
                r = 0.5 * (a.r + b.r)
                # endpoints re-projected onto the merged circle
                def proj(p):
                    d = dist(p, c)
                    return (c[0] + (p[0] - c[0]) * r / d, c[1] + (p[1] - c[1]) * r / d)
                p0, p1 = proj(a.p0), proj(b.p1)
                m = Seg("arc", p0, p1, c, r, a.ccw, fitted=True)
                idx = sorted([i, (i + 1) % n, (i + 2) % n])
                keep = [s for k, s in enumerate(segs) if k not in idx]
                # neighbours must meet the moved end points
                prv = segs[(i - 1) % n]
                nxt = segs[(i + 3) % n]
                if prv in keep:
                    prv.p1 = p0
                if nxt in keep:
                    nxt.p0 = p1
                pos = min(idx) if idx == [i, i + 1, i + 2] else 0
                keep.insert(pos if pos <= len(keep) else len(keep), m)
                if len(keep) == 1 and dist(p0, p1) < 1e-6:
                    keep = [Seg("circle", p0, p0, c, r, fitted=True)]
                segs = keep
                changed = True
                break
    return segs


def face_to_profile(face: "Part.Face", axis: str, coord: float, fit_tol: float = 0.005) -> "Profile":
    """Planar region -> Profile of clean lines / arcs / circles in the sketch frame of `axis`."""
    loops = []
    wires = [face.OuterWire] + [w for w in face.Wires if not w.isSame(face.OuterWire)]
    for w in wires:
        lp = wire_to_loop(w, axis, fit_tol)
        if lp:
            loops.append(lp)
    if not loops:
        raise ProfileError("empty profile")
    return Profile(loops, axis, coord)


