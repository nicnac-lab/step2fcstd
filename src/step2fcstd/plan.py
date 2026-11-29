"""Feature planning: stock envelope along a primary axis + residual prism cover."""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple  # noqa: F401
import math
import time


from .geom import AXES, big_box, fuse_all, bbox_range
from .analyze import envelope, incompatible_area
from .decompose import cover
from .profile import face_to_profile, ProfileError


class PlannedFeature:
    """One PartDesign feature: a Pad or a Pocket from one sketch with one or more regions."""

    def __init__(self, ftype, axis, lo, hi, regions, role):
        self.ftype = ftype          # 'Pad' | 'Pocket'
        self.axis = axis
        self.lo, self.hi = lo, hi
        self.regions = regions      # list of (face, coord_of_face)
        self.role = role            # 'stock' | 'boss' | 'pocket' | 'hole'
        self.profiles = []
        self.over_lo = self.over_hi = False
        self.entry = "lo"
        self.name = None
        self.rev = None
        self._solid = None

    def shape(self):
        from .geom import prism
        if self._solid is not None:
            return self._solid
        return fuse_all([prism(f, self.axis, c, self.lo, self.hi) for f, c in self.regions])

    def __repr__(self):
        return (f"{self.ftype}({self.role} {self.axis} [{self.lo:.4f},{self.hi:.4f}] regions={len(self.regions)}"
                f" over={self.over_lo},{self.over_hi} entry={self.entry})")


class Plan:
    def __init__(self, axis):
        self.axis = axis
        self.features = []
        self.leftover = []          # (solid, 'cut'|'add', note)
        self.notes = []
        self.ok = True
        self.time = 0.0
        self.volume = 0.0

    def score(self):
        lv = sum(s.Volume for s, _, _ in self.leftover)
        nseg = sum(sum(p.n_segments() for p in f.profiles) for f in self.features)
        # leftover in buckets of 0.1 % of the part volume (any leftover >= 1 bucket): small
        # differences in unrecognised volume must not outweigh a much simpler feature tree
        rel = lv / self.volume if self.volume else lv
        lv = 0 if lv <= 1e-3 else max(1, int(math.ceil(rel * 1000 - 1e-9)))
        return (0 if self.ok else 1, lv, len(self.features), nseg)


def _profiles_for(regions, axis, fit_tol):
    profs = []
    for f, c in regions:
        profs.append(face_to_profile(f, axis, c, fit_tol))
    return profs


def _heal_pinch(face, g, axis, d=0.05):
    """A section whose boundary touches itself (e.g. a slot tangent to the stock edge, review N-H2)
    gives an invalid prism. Use its morphological closing (grow then shrink by d) as the stock:
    the pinch is filled and the residual cover then cuts the slot back exactly."""
    from .geom import prism
    try:
        if prism(face, axis, 0.0, g.lo, g.hi).isValid():
            return face
        grown = face.makeOffset2D(d, 0, False, False, False)
        closed = grown.makeOffset2D(-d, 0, False, False, False)
        fs = closed.Faces
        if len(fs) == 1 and prism(fs[0], axis, 0.0, g.lo, g.hi).isValid() and abs(fs[0].Area - face.Area) > 1e-6:
            return fs[0]
    except Exception:
        pass
    # last resort: the bounding rectangle of the section; the residual cover cuts the rest
    try:
        from .geom import plane_face_covering
        return plane_face_covering(face.BoundBox, axis, 0.0, 0.0)
    except Exception:
        return face


def plan_axis(T: "Part.Shape", axis: str, tol: float, overcut: float = 1.0,
              log: Optional[Callable[[str], None]] = None) -> "Plan":
    """Stock envelope along `axis` plus residual pockets/bosses (see module docstring)."""
    t0 = time.time()
    P = Plan(axis)
    P.volume = T.Volume
    fit_tol = 0.5 * tol
    groups = envelope(T, axis, log)
    if not groups:
        P.ok = False
        P.notes.append("no envelope")
        return P
    pads = []
    for g in groups:
        g.faces = [_heal_pinch(f, g, axis) for f in g.faces]
        regions = [(f, 0.0) for f in g.faces]
        pf = PlannedFeature("Pad", axis, g.lo, g.hi, regions, "stock")
        try:
            pf.profiles = _profiles_for(regions, axis, fit_tol)
        except ProfileError as e:
            # leave this band out of the stock: its material ends up in the 'add' residual,
            # where it is either covered by prisms or flagged
            P.notes.append(f"stock profile {axis}[{g.lo:.3f},{g.hi:.3f}] not representable ({e}); band left out")
            continue
        pads.append(pf)
    if not pads:
        P.ok = False
        P.notes.append("no representable stock profile")
        return P
    try:
        E = fuse_all([pf.shape() for pf in pads])
        if len(pads) > 1:
            E = E.removeSplitter()
    except Exception as e:
        P.ok = False
        P.notes.append(f"envelope fuse failed: {e}")
        return P
    residual_features(P, T, E, pads, tol, overcut, log)
    P.time = time.time() - t0
    return P


def residual_features(P: "Plan", T: "Part.Shape", E: "Part.Shape", base_feats: list, tol: float,
                      overcut: float = 1.0, log: Optional[Callable[[str], None]] = None) -> None:
    """Cover (stock - target) with pockets and (target - stock) with bosses; fills P.features."""
    fit_tol = 0.5 * tol
    pads = base_feats
    bb = T.BoundBox
    bb.add(E.BoundBox)
    margin = max(5.0, 2 * overcut)
    bigbox = big_box(bb, margin)
    try:
        te = T.fuse(E)
        air = bigbox.cut(te)
    except Exception:
        te, air = None, None
    minus = E.cut(T)
    plus = T.cut(E)
    vol_eps = max(1e-5, 1e-7 * T.Volume)
    adds, cuts = [], []
    pcomps = [c for c in plus.Solids if c.Volume > vol_eps]
    if pcomps:
        r = cover(pcomps, "add", T, E, None, tol, overcut, log)
        adds += r.prisms
        P.notes += r.notes
        P.leftover += [(s, "add", "material not reproduced") for s in r.leftover]
    mcomps = [c for c in minus.Solids if c.Volume > vol_eps]
    if mcomps:
        r = cover(mcomps, "cut", T, air if air is not None else bigbox.cut(E), air, tol, overcut, log, te=te)
        cuts += r.prisms
        P.notes += r.notes
        P.leftover += [(s, "cut", "material not removed") for s in r.leftover]
    feats = list(pads)
    for pr in adds:
        f = PlannedFeature("Pad", pr.axis, pr.lo, pr.hi, [(pr.face, pr.fc)], "boss")
        feats.append(f)
    # group circle-only cut prisms with identical axis/range/overcut into one hole feature
    cut_feats = []
    holes = {}
    te = None
    for pr in sorted(cuts, key=lambda p: -p.volume):
        if te is None:
            try:
                te = T.fuse(E)
            except Exception:
                te = False
        if te is not False and len(pr.face.Edges) > 1:
            try:
                from .decompose import open_side_overcut
                open_side_overcut(pr, te, overcut, tol)
            except Exception:
                pass
        f = PlannedFeature("Pocket", pr.axis, pr.lo, pr.hi, [(pr.face, pr.fc)], "pocket")
        f.over_lo, f.over_hi = pr.over_lo, pr.over_hi
        try:
            f.profiles = _profiles_for(f.regions, pr.axis, fit_tol)
        except ProfileError as e:
            P.leftover.append((pr.shape(), "cut", f"pocket profile not representable: {e}"))
            continue
        if f.profiles[0].is_circles_only():
            f.role = "hole"
            k = (pr.axis, round(pr.lo, 6), round(pr.hi, 6), pr.over_lo, pr.over_hi)
            if k in holes:
                h = holes[k]
                h.regions += f.regions
                h.profiles += f.profiles
                continue
            holes[k] = f
        cut_feats.append(f)
    for f in feats:
        if not f.profiles:
            try:
                f.profiles = _profiles_for(f.regions, f.axis, fit_tol)
            except ProfileError as e:
                P.leftover.append((f.shape(), "add", f"boss profile not representable: {e}"))
                f.profiles = None
    feats = [f for f in feats if f.profiles is not None]
    feats += cut_feats
    for f in feats:
        if f.ftype == "Pocket":
            # entry: an exterior (overcut) end, else the top end
            if f.over_hi or not f.over_lo:
                f.entry = "hi"
            else:
                f.entry = "lo"
        else:
            f.entry = "lo"
    P.features = feats


def axis_order(T):
    """Axes ordered by how much of the surface is compatible with extrusion along them."""
    sc = []
    for a in AXES:
        inc = incompatible_area(T, a)
        lo, hi = bbox_range(T.BoundBox, a)
        sc.append((round(inc, 3), a != "Z", hi - lo, a))
    sc.sort()
    return [s[-1] for s in sc]


