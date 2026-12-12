"""Profile -> Sketcher geometry + constraints, greedy dimensioning until DoF == 0.

Every dimensional constraint is named after a Dims alias and bound to it by expression.
Redundancy is avoided by adding each candidate constraint, solving, and rolling it back if the
solver reports redundant/conflicting constraints or the DoF did not drop.
"""
import math

import Sketcher

from .fc import Part, V
from .geom import FRAME_UV_AXES
from .naming import AXIS_EXTENT

C = Sketcher.Constraint
H_AXIS, V_AXIS, ROOT = -1, -2, -1


def fmt_shift(v):
    from .naming import fmt_num
    return f"{fmt_num(v)}mm"


class SketchResult:
    def __init__(self):
        self.dims = []          # (constraint name, alias)
        self.n_constraints = 0
        self.dof = None
        self.fully = False
        self.problems = []


class SketchBuilder:
    def __init__(self, sk, dims, prefix, axis, tol_ang=1e-7, revolve_axis=None):
        self.revolve_axis = revolve_axis   # 'H_Axis' / 'V_Axis' for turned half-profiles
        self.nearest = None                # callable(global_axis, value) -> (coord, expr) | None
        self.overcut_alias = None
        self.overcut = 0.0
        self.local_shift = (0.0, 0.0)      # global = local + shift (in-plane attachment offset)
        self.sym_axes = set()
        self.readouts = []      # (named index, base, absolute value, level formula) for derived positions
        self.sk, self.dims, self.prefix, self.axis = sk, dims, prefix, axis
        self.ua, self.va = FRAME_UV_AXES[axis]
        self.geo = []           # (seg, gid, start_pos, end_pos)
        self.points = []        # (gid, pos, (x, y), kind)  unique points
        self.named = []         # (constraint index, base name, value, unit, desc)
        self.tol_ang = tol_ang
        self.dof = None
        self.n_line = 0
        self.n_ang = 0

    # ---------------------------------------------------------- solver helpers
    def _state(self):
        sk = self.sk
        return (list(sk.RedundantConstraints), list(sk.ConflictingConstraints),
                list(sk.PartiallyRedundantConstraints), list(sk.MalformedConstraints))

    def try_add(self, c):
        sk = self.sk
        before = self.dof
        try:
            idx = sk.addConstraint(c)
        except Exception:
            return None
        rc = sk.solve()
        red, con, pred, mal = self._state()
        dof = sk.DoF
        if rc != 0 or red or con or pred or mal or (before is not None and dof >= before):
            sk.delConstraint(idx)
            sk.solve()
            self.dof = sk.DoF
            return None
        self.dof = dof
        return idx

    def add_dim(self, c, base, value, desc, unit="mm", tmpl=None):
        """tmpl: None -> 'Dims.<alias>'; a string containing '{alias}'; or a fixed expression
        (no '{alias}': no alias is created)."""
        idx = self.try_add(c)
        if idx is not None:
            self.named.append((idx, base, value, unit, desc, tmpl))
        return idx

    # ---------------------------------------------------------- geometry
    def add_profiles(self, profiles):
        sk = self.sk
        for prof in profiles:
            for loop in prof.loops:
                ids = []
                for s in loop:
                    if s.kind == "line":
                        g = sk.addGeometry(Part.LineSegment(V(s.p0[0], s.p0[1], 0), V(s.p1[0], s.p1[1], 0)))
                        ids.append((s, g, 1, 2))
                    elif s.kind == "circle":
                        g = sk.addGeometry(Part.Circle(V(s.c[0], s.c[1], 0), V(0, 0, 1), s.r))
                        ids.append((s, g, 3, 3))
                    else:
                        a_s = math.atan2(s.p0[1] - s.c[1], s.p0[0] - s.c[0])
                        a_e = math.atan2(s.p1[1] - s.c[1], s.p1[0] - s.c[0])
                        if s.ccw:
                            a0, a1, sp, ep = a_s, a_e, 1, 2
                        else:
                            a0, a1, sp, ep = a_e, a_s, 2, 1
                        while a1 <= a0:
                            a1 += 2 * math.pi
                        g = sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(s.c[0], s.c[1], 0), V(0, 0, 1), s.r), a0, a1))
                        ids.append((s, g, sp, ep))
                self.geo.append(ids)
        sk.solve()
        self.dof = sk.DoF

    def _junctions(self):
        for ids in self.geo:
            n = len(ids)
            if n == 1:
                s, g, _, _ = ids[0]
                self.points.append((g, 3, s.c, "center"))
                continue
            for i in range(n):
                s, g, sp, ep = ids[i]
                t, h, tsp, tep = ids[(i + 1) % n]
                self.points.append((g, ep, s.p1, "vertex"))
                if s.kind == "arc":
                    self.points.append((g, 3, s.c, "center"))
                tan = False
                if s.kind == "arc" or t.kind == "arc":
                    d1 = s.tangent_at("end")
                    d2 = t.tangent_at("start")
                    cr = abs(d1[0] * d2[1] - d1[1] * d2[0])
                    dt = d1[0] * d2[0] + d1[1] * d2[1]
                    lim = 1e-3 if (s.fitted or t.fitted) else 1e-6
                    tan = dt > 0 and cr < lim
                if tan:
                    ok = self.try_add(C("Tangent", g, ep, h, tsp))
                    if ok is None:
                        ok = self.try_add(C("Coincident", g, ep, h, tsp))
                else:
                    ok = self.try_add(C("Coincident", g, ep, h, tsp))
                if ok is None:
                    raise RuntimeError("could not join profile segments")

    def _symmetry(self):
        pts = self.points
        tol = 1e-6
        used = set()
        for axis_id, mirror in ((V_AXIS, lambda p: (-p[0], p[1])), (H_AXIS, lambda p: (p[0], -p[1]))):
            for i, (g1, p1, x1, k1) in enumerate(pts):
                if (axis_id, i) in used:
                    continue
                m = mirror(x1)
                if math.hypot(m[0] - x1[0], m[1] - x1[1]) < 1e-4:
                    continue   # on the axis
                for j in range(i + 1, len(pts)):
                    g2, p2, x2, k2 = pts[j]
                    if k1 != k2 or (axis_id, j) in used:
                        continue
                    if math.hypot(m[0] - x2[0], m[1] - x2[1]) < tol:
                        if self.try_add(C("Symmetric", g1, p1, g2, p2, axis_id)) is not None:
                            used.add((axis_id, i)); used.add((axis_id, j))
                            self.sym_axes.add("V" if axis_id == V_AXIS else "H")
                        break

    def _orientation(self):
        for ids in self.geo:
            for s, g, sp, ep in ids:
                if s.kind != "line":
                    continue
                dx, dy = s.p1[0] - s.p0[0], s.p1[1] - s.p0[1]
                L = math.hypot(dx, dy)
                lim = 1e-4 if s.fitted else self.tol_ang
                if abs(dy) <= lim * L:
                    self.try_add(C("Horizontal", g))
                elif abs(dx) <= lim * L:
                    self.try_add(C("Vertical", g))

    def _perp_parallel(self):
        lines = []
        for ids in self.geo:
            n = len(ids)
            for i, (s, g, sp, ep) in enumerate(ids):
                if s.kind == "line":
                    d = (s.p1[0] - s.p0[0], s.p1[1] - s.p0[1])
                    L = math.hypot(*d)
                    lines.append((g, (d[0] / L, d[1] / L), s.fitted))
            # adjacent perpendicular lines
            for i in range(n):
                s, g, _, _ = ids[i]
                t, h, _, _ = ids[(i + 1) % n]
                if s.kind == "line" and t.kind == "line" and g != h:
                    d1 = (s.p1[0] - s.p0[0], s.p1[1] - s.p0[1])
                    d2 = (t.p1[0] - t.p0[0], t.p1[1] - t.p0[1])
                    c = abs(d1[0] * d2[0] + d1[1] * d2[1]) / (math.hypot(*d1) * math.hypot(*d2))
                    if c < (1e-4 if (s.fitted or t.fitted) else 1e-7):
                        self.try_add(C("Perpendicular", g, h))
        # parallel lines (any loop)
        for i in range(len(lines)):
            for j in range(i + 1, len(lines)):
                g, d, f1 = lines[i]
                h, e, f2 = lines[j]
                if (abs(d[0]) < 1e-9 or abs(d[1]) < 1e-9) and (abs(e[0]) < 1e-9 or abs(e[1]) < 1e-9):
                    continue    # both already horizontal / vertical
                cr = abs(d[0] * e[1] - d[1] * e[0])
                if cr < (1e-4 if (f1 or f2) else 1e-7):
                    self.try_add(C("Parallel", g, h))

    def _equal(self):
        rs = []
        for ids in self.geo:
            for s, g, sp, ep in ids:
                if s.kind in ("arc", "circle"):
                    rs.append((s.r, g, s.kind))
        rs.sort()
        groups = []
        for r, g, k in rs:
            if groups and abs(r - groups[-1][0][0]) <= 1e-6 * max(1.0, r) and groups[-1][0][2] == k:
                groups[-1].append((r, g, k))
            else:
                groups.append([(r, g, k)])
        for grp in groups:
            for r, g, k in grp[1:]:
                self.try_add(C("Equal", grp[0][1], g))
        return groups

    # ---------------------------------------------------------- dimensioning
    def _on_level(self, i, val):
        """Is local coordinate `val` (0 = u, 1 = v) exactly on a known level of an earlier sketch?"""
        if self.nearest is None:
            return False
        ax = self.ua if i == 0 else self.va
        c, e = self.nearest(ax, val + self.local_shift[i])
        if abs(c - val - self.local_shift[i]) >= 1e-9:
            return False
        # the origin level counts only when the sketch has earlier levels on this axis at all
        return e != "0" or any(True for _ in self._levels_on(ax))

    def _levels_on(self, ax):
        lv = getattr(self, "levels_obj", None)
        return lv.lv[ax] if lv is not None else []

    def _polar(self, groups):
        """Holes on a pitch circle: construction PCD circle (diameter alias), holes on it, one start
        angle and one shared pitch angle - the pattern stays a pattern under edits."""
        from .profile import fit_circle
        sk = self.sk
        p = self.prefix
        for grp in groups:
            if len(grp) < 3 or grp[0][2] != "circle":
                continue
            gs_all = [g for _, g, _ in grp]
            cs_all = [(sk.Geometry[g].Center.x, sk.Geometry[g].Center.y) for g in gs_all]
            # largest co-circular subset (several hole patterns can share one sketch)
            best = None
            n = len(cs_all)
            import itertools
            for i, j, k in itertools.combinations(range(min(n, 16)), 3):
                res = fit_circle([cs_all[i], cs_all[j], cs_all[k]])
                if res is None:
                    continue
                (cx, cy), R, err = res
                if R < 1e-6 or R > 1e5:
                    continue
                inl = [m for m in range(n) if abs(math.hypot(cs_all[m][0] - cx, cs_all[m][1] - cy) - R) < 1e-6 * max(1.0, R)]
                if len(inl) >= 3 and (best is None or len(inl) > len(best)):
                    best = inl
            if best is None:
                continue
            gs = [gs_all[m] for m in best]
            cs = [cs_all[m] for m in best]
            (cx, cy), R, err = fit_circle(cs)
            ang = lambda i: math.atan2(cs[i][1] - cy, cs[i][0] - cx) % (2 * math.pi)
            order = sorted(range(len(gs)), key=ang)
            angs = [ang(i) for i in order]
            steps = [(angs[(i + 1) % len(angs)] - angs[i]) % (2 * math.pi) for i in range(len(angs))]
            # start after the largest step, so that a gap (missing holes) is the wrap-around step
            # wherever it lies on the circle (review N-M2)
            big = max(range(len(steps)), key=lambda i: steps[i])
            if steps[big] > min(steps) + 1e-6:
                r = (big + 1) % len(order)
                order, angs, steps = order[r:] + order[:r], angs[r:] + angs[:r], steps[r:] + steps[:r]
            pitch = steps[0]
            gap = steps[-1] / pitch
            uniform = all(abs(st - pitch) < 1e-6 for st in steps[:-1]) and abs(gap - round(gap)) < 1e-5
            if not uniform:
                continue    # any 3 points (or a rectangle of holes) are co-circular: only equal pitch is a pattern
            pc = sk.addGeometry(Part.Circle(V(cx, cy, 0), V(0, 0, 1), R), True)
            self.points.append((pc, 3, (cx, cy), "center"))
            sk.solve()
            self.dof = sk.DoF
            for g in gs:
                self.try_add(C("PointOnObject", g, 3, pc))
            self.add_dim(C("Diameter", pc, 2 * R), f"{p}PCD", 2 * R, "pitch circle diameter")
            lines = []
            for i in order:
                ln = sk.addGeometry(Part.LineSegment(V(cx, cy, 0), V(cs[i][0], cs[i][1], 0)), True)
                sk.solve()
                self.dof = sk.DoF
                self.try_add(C("Coincident", ln, 1, pc, 3))
                self.try_add(C("Coincident", ln, 2, gs[i], 3))
                lines.append(ln)
            a0 = angs[0]
            self.add_dim(C("Angle", lines[0], a0), f"{p}PCDStart", math.degrees(a0), "angle of the first hole",
                         unit="deg")
            pitch_alias_tmpl = None
            for k in range(1, len(lines)):
                da = (angs[k] - angs[k - 1]) % (2 * math.pi)
                c = C("Angle", lines[k - 1], 1, lines[k], 1, da)
                if uniform and pitch_alias_tmpl is not None:
                    self.add_dim(c, f"{p}PCDPitch", math.degrees(da), "pitch angle", unit="deg", tmpl=pitch_alias_tmpl)
                else:
                    idx = self.add_dim(c, f"{p}PCDPitch", math.degrees(da), "pitch angle", unit="deg")
                    if uniform and idx is not None:
                        pitch_alias_tmpl = ("PITCH", len(self.named) - 1)
            self.pitch_links = getattr(self, "pitch_links", []) + ([pitch_alias_tmpl] if pitch_alias_tmpl else [])

    def _dims(self, groups):
        p = self.prefix
        # radii / diameters
        nr = 0
        for grp in groups:
            r, g, k = grp[0]
            if self.dof == 0:
                return
            nr += 1
            suf = "" if len(groups) == 1 else str(nr)
            if k == "circle":
                self.add_dim(C("Diameter", g, 2 * r), f"{p}Dia{suf}", 2 * r, "diameter")
            else:
                self.add_dim(C("Radius", g, r), f"{p}R{suf}", r, "corner/arc radius")
        self._polar(groups)
        for grp in groups:
            for r, g, k in grp[1:]:
                if self.dof == 0:
                    return
                self.add_dim(C("Radius" if k == "arc" else "Diameter", g, r if k == "arc" else 2 * r),
                             f"{p}R", r if k == "arc" else 2 * r, "radius")
        if self.revolve_axis:
            self._turned_dims()
            if self.dof == 0:
                return
        verts = [q for q in self.points if q[3] == "vertex"]
        bb = self.bbox
        # overall extents (not for turned profiles: radii and shoulders already fix them)
        if len(verts) >= 2 and not self.revolve_axis:
            for dim_i, (cname, ax) in enumerate((("DistanceX", self.ua), ("DistanceY", self.va))):
                if self.dof == 0:
                    return
                a = min(verts, key=lambda q: q[2][dim_i])
                b = max(verts, key=lambda q: q[2][dim_i])
                val = b[2][dim_i] - a[2][dim_i]
                lo_b, hi_b = (bb[0], bb[2]) if dim_i == 0 else (bb[1], bb[3])
                extreme = abs(a[2][dim_i] - lo_b) < 1e-6 and abs(b[2][dim_i] - hi_b) < 1e-6
                tied = self._on_level(dim_i, a[2][dim_i]) and self._on_level(dim_i, b[2][dim_i])
                if val > 1e-6 and extreme and not tied:
                    self.add_dim(C(cname, a[0], a[1], b[0], b[1], val), f"{p}{AXIS_EXTENT[ax]}", val,
                                 f"overall {AXIS_EXTENT[ax].lower()} ({ax})")
        # distances between arc / circle centres (e.g. link centres)
        cents = []
        seen = set()
        for g, pos, xy, kind in self.points:
            if kind == "center" and (g, pos) not in seen:
                seen.add((g, pos))
                cents.append((g, pos, xy))
        nc = 0
        # only neighbouring centres (sorted along each sketch axis) - not all O(n^2) pairs
        pairs = set()
        for k in (0, 1):
            order = sorted(range(len(cents)), key=lambda i: (cents[i][2][k], cents[i][2][1 - k]))
            for a_, b_ in zip(order[:-1], order[1:]):
                pairs.add((min(a_, b_), max(a_, b_)))
        for i in range(len(cents)):
            for j in range(i + 1, len(cents)):
                if (i, j) not in pairs:
                    continue
                if self.dof == 0:
                    return
                g1, p1, a = cents[i]
                g2, p2, b = cents[j]
                dx, dy = b[0] - a[0], b[1] - a[1]
                if math.hypot(dx, dy) < 1e-6:
                    continue
                if abs(dy) < 1e-7:
                    self.try_add(C("Horizontal", g1, p1, g2, p2))
                    nc += 1
                    if dx < 0:
                        g1, p1, g2, p2, dx = g2, p2, g1, p1, -dx
                    self.add_dim(C("DistanceX", g1, p1, g2, p2, dx), f"{p}CentreDist{nc}", dx, "centre distance")
                elif abs(dx) < 1e-7:
                    self.try_add(C("Vertical", g1, p1, g2, p2))
                    nc += 1
                    if dy < 0:
                        g1, p1, g2, p2, dy = g2, p2, g1, p1, -dy
                    self.add_dim(C("DistanceY", g1, p1, g2, p2, dy), f"{p}CentreDist{nc}", dy, "centre distance")
        # line lengths (shortest first: thicknesses are what designers dimension)
        def spans_axis(s):
            # an edge bisected by a symmetry axis of the sketch is a natural width / height
            if not self.sym_axes:
                return False
            if "V" in self.sym_axes and s.p0[0] * s.p1[0] < 0 and abs(s.p0[0] + s.p1[0]) < 1e-6:
                return True
            if "H" in self.sym_axes and s.p0[1] * s.p1[1] < 0 and abs(s.p0[1] + s.p1[1]) < 1e-6:
                return True
            return False
        lines = sorted([(s.length(), s, g) for ids in self.geo for s, g, sp, ep in ids if s.kind == "line"],
                       key=lambda t: (0 if spans_axis(t[1]) else 1, t[0]))
        arc_ends = set()
        for ids in self.geo:
            n = len(ids)
            for i in range(n):
                s_, g_, sp_, ep_ = ids[i]
                t_, h_, tsp_, tep_ = ids[(i + 1) % n]
                if s_.kind == "arc" or t_.kind == "arc":
                    arc_ends.add((g_, ep_)); arc_ends.add((h_, tsp_))
        line_pos = {g: (sp, ep) for ids in self.geo for s, g, sp, ep in ids if s.kind == "line"}
        # slanted edges joining two perpendicular lines are widths (e.g. a notch at an angle)
        width_edges = set()
        for ids in self.geo:
            n = len(ids)
            for i in range(n):
                s0 = ids[i - 1][0]
                s1, g1 = ids[i][0], ids[i][1]
                s2 = ids[(i + 1) % n][0]
                if s1.kind == s0.kind == s2.kind == "line" and n >= 4:
                    d1 = (s1.p1[0] - s1.p0[0], s1.p1[1] - s1.p0[1])
                    ok = True
                    for t in (s0, s2):
                        dt = (t.p1[0] - t.p0[0], t.p1[1] - t.p0[1])
                        c = abs(d1[0] * dt[0] + d1[1] * dt[1]) / (math.hypot(*d1) * math.hypot(*dt))
                        ok = ok and c < 1e-7
                    if ok:
                        width_edges.add(g1)
        for _, s, g in lines:
            if self.dof == 0:
                return
            dx, dy = s.p1[0] - s.p0[0], s.p1[1] - s.p0[1]
            L = math.hypot(dx, dy)
            sp_, ep_ = line_pos[g]
            if (g, sp_) in arc_ends or (g, ep_) in arc_ends:
                continue    # its length is implied by the arcs: no chained totals (review M5)
            if abs(dy) > 1e-4 * L and abs(dx) > 1e-4 * L and g not in width_edges:
                continue    # slanted: its end points get positions instead
            i_ax = 0 if abs(dy) <= 1e-4 * L else 1
            if abs(dy) <= 1e-4 * L or abs(dx) <= 1e-4 * L:
                if self._on_level(i_ax, s.p0[i_ax]) and self._on_level(i_ax, s.p1[i_ax]):
                    continue    # both ends sit on earlier edges: positions tie them instead
            name = f"{p}Edge{self.n_line + 1}"
            if abs(dy) <= 1e-4 * L:
                a, b = (1, 2) if s.p1[0] >= s.p0[0] else (2, 1)
                ok = self.add_dim(C("DistanceX", g, a, g, b, abs(dx)), name, abs(dx), f"edge length ({self.ua})")
            elif abs(dx) <= 1e-4 * L:
                a, b = (1, 2) if s.p1[1] >= s.p0[1] else (2, 1)
                ok = self.add_dim(C("DistanceY", g, a, g, b, abs(dy)), name, abs(dy), f"edge length ({self.va})")
            else:
                ok = self.add_dim(C("Distance", g, L), name, L, "edge length")
            if ok is not None:
                self.n_line += 1
        # positions: centres first, then vertices nearest the origin
        cand = sorted(self.points, key=lambda q: (0 if q[3] == "center" else 1, abs(q[2][0]) + abs(q[2][1])))
        self._positions(cand)
        if self.dof and self.dof > 0:
            self._fallback()

    def _turned_dims(self):
        """Half-profile of a turned part: radius of every axis-parallel line, then the step lengths."""
        p = self.prefix
        k = 1 if self.revolve_axis == "H_Axis" else 0      # coordinate measuring the radius
        lines = [(s, g) for ids in self.geo for s, g, sp, ep in ids if s.kind == "line"]
        par = [(s, g) for s, g in lines if abs(s.p1[k] - s.p0[k]) <= 1e-7 * max(1.0, s.length())]
        par.sort(key=lambda t: -abs(t[0].p0[k]))
        n = 0
        for s, g in par:
            if self.dof == 0:
                return
            r = s.p0[k]
            if abs(r) < 1e-9:
                # the profile edge on the revolution axis stays on it under every edit
                ax_id = H_AXIS if self.revolve_axis == "H_Axis" else V_AXIS
                self.try_add(C("PointOnObject", g, 1, ax_id))
                self.try_add(C("PointOnObject", g, 2, ax_id))
                continue
            n += 1
            cname = "DistanceY" if k == 1 else "DistanceX"
            # turned parts are drawn and measured by diameter: the Dims cell holds the diameter
            # and the half-profile constraint takes half of it
            self.add_dim(C(cname, ROOT, 1, g, 1, r), f"{p}Dia{n}", 2 * abs(r),
                         "turned diameter (twice the distance from the axis)",
                         tmpl="Dims.{alias} / 2" if r > 0 else "-Dims.{alias} / 2")
        # axial positions of the shoulders (lines perpendicular to the axis)
        perp = [(s, g) for s, g in lines if abs(s.p1[1 - k] - s.p0[1 - k]) <= 1e-7 * max(1.0, s.length())]
        perp.sort(key=lambda t: t[0].p0[1 - k])
        n = 0
        cname = "DistanceX" if k == 1 else "DistanceY"
        axis_id = V_AXIS if k == 1 else H_AXIS
        def rad_between(x0, x1, need_lo=True, need_hi=True):
            for s2, g2 in par:
                lo = min(s2.p0[1 - k], s2.p1[1 - k]); hi = max(s2.p0[1 - k], s2.p1[1 - k])
                if (not need_lo or abs(lo - x0) < 1e-7) and (not need_hi or abs(hi - x1) < 1e-7) \
                        and lo >= x0 - 1e-7 and hi <= x1 + 1e-7:
                    return abs(s2.p0[k])
            return None
        xs = [t[0].p0[1 - k] for t in perp]
        prev = None     # (geo, x) of the last shoulder whose axial position is fixed
        last = None     # (geo, x, named index, prev before it) of the last section dimension
        ng = 0
        for idx, (s, g) in enumerate(perp):
            if self.dof == 0:
                return
            x = s.p0[1 - k]
            if 0 < idx < len(perp) - 1 and idx >= 2:
                r_in = rad_between(xs[idx - 1], x)
                r_l = rad_between(xs[idx - 2], xs[idx - 1], need_lo=False)
                r_r = rad_between(x, xs[idx + 1], need_hi=False)
                if r_in is not None and r_l is not None and r_r is not None and r_in < r_l and r_in < r_r:
                    # groove: its width relative to the previous shoulder
                    s0, g0 = perp[idx - 1]
                    w = x - xs[idx - 1]
                    if self.add_dim(C(cname, g0, 1, g, 1, w), f"{p}GrooveWidth", w, "groove width") is not None:
                        if last is not None and last[0] == g0 and last[3] is not None:
                            # the groove's near wall was sized as a section from the shoulder
                            # before it: it is the groove's offset in that section, and the
                            # section itself runs on past the groove to the next shoulder
                            nk, before = last[2], last[3]
                            i0, _, v0, u0, _, t0 = self.named[nk]
                            ng += 1
                            self.named[nk] = (i0, f"{p}Groove{'' if ng == 1 else ng}Offset", v0, u0,
                                              "groove position from the shoulder before it", t0)
                            n -= 1
                            prev = before
                        last = None
                        continue
            if abs(x) < 1e-9:
                if self.try_add(C("PointOnObject", g, 1, axis_id)) is not None:
                    prev = (g, x)
                last = None
                continue
            n += 1
            if prev is None:
                ok = self.add_dim(C(cname, ROOT, 1, g, 1, x), f"{p}Shoulder{n}", x,
                                  "axial position of the first shoulder")
            else:
                # each section is sized by its own length, the way a turned part is drawn: an
                # edit of one section moves the later ones instead of changing their lengths
                ok = self.add_dim(C(cname, prev[0], 1, g, 1, x - prev[1]), f"{p}Section{n}", x - prev[1],
                                  "axial length of a section (shoulder to shoulder)")
            if ok is None:
                n -= 1
                last = None
            else:
                last = (g, x, len(self.named) - 1, prev)
                prev = (g, x)
        # chamfers / tapers: their axial leg
        n = 0
        for s, g in lines:
            if self.dof == 0:
                return
            da = abs(s.p1[1 - k] - s.p0[1 - k])
            dr = abs(s.p1[k] - s.p0[k])
            if da > 1e-7 and dr > 1e-7:
                a, b = (1, 2) if s.p1[1 - k] >= s.p0[1 - k] else (2, 1)
                n += 1
                nm = f"{p}Chamfer{n}" if abs(da - dr) < 1e-7 else f"{p}Taper{n}"
                if self.add_dim(C(cname, g, a, g, b, da), nm, da, "axial length of a chamfer / taper") is None:
                    n -= 1
                    continue
                k_ax = len(self.named) - 1
                rname = "DistanceY" if cname == "DistanceX" else "DistanceX"
                ra, rb = (1, 2) if s.p1[k] >= s.p0[k] else (2, 1)
                tm = ("PITCH", k_ax) if abs(da - dr) < 1e-7 else None
                self.add_dim(C(rname, g, ra, g, rb, dr), f"{p}{'Chamfer' if tm else 'Taper'}{n}Radial", dr,
                             "radial length of a chamfer / taper", tmpl=tm)

    def _positions(self, cand):
        p = self.prefix
        for i, (cname, ax, axis_id) in enumerate((("DistanceX", self.ua, V_AXIS), ("DistanceY", self.va, H_AXIS))):
            shift = self.local_shift[i]

            def lv(q):
                if self.nearest is None:
                    return None
                return self.nearest(ax, q[2][i] + shift)
            # prefer the point that sits closest to a known level (stock edge, earlier feature)
            def dist(q):
                r = lv(q)
                if not r:
                    return 1e9
                d = abs(q[2][i] + shift - r[0])
                return 0.0 if (self.overcut_alias and abs(d - self.overcut) < 1e-9) else d
            order = sorted(cand, key=lambda q: (dist(q),
                                                0 if q[3] == "center" else 1, abs(q[2][i])))
            for q in order:
                if self.dof == 0:
                    return
                g, pos, xy, kind = q
                val = xy[i]
                ref = lv(q)
                if abs(val) < 1e-9 and (ref is None or abs(ref[0] - shift) < 1e-9):
                    self.try_add(C("PointOnObject", g, pos, axis_id))
                    continue
                if ref is not None and ref[1] != "0":
                    c, e = ref
                    e_loc = e if abs(shift) < 1e-12 else f"{e} - ({fmt_shift(shift)})"
                    off = val + shift - c
                    if abs(off) < 1e-9:
                        self.add_dim(C(cname, ROOT, 1, g, pos, val), f"{p}{ax}", val,
                                     f"position along {ax} (on a known level)", tmpl=e_loc)
                    elif self.overcut_alias and abs(abs(off) - self.overcut) < 1e-9:
                        sg = "+" if off > 0 else "-"
                        self.add_dim(C(cname, ROOT, 1, g, pos, val), f"{p}{ax}", val,
                                     "open side past the stock boundary", tmpl=f"{e_loc} {sg} Dims.{self.overcut_alias}")
                    else:
                        if self.add_dim(C(cname, ROOT, 1, g, pos, val), f"{p}Off{ax}", off,
                                        f"offset along {ax} from a related edge", tmpl=e_loc + " + Dims.{alias}") is not None:
                            self.readouts.append((len(self.named) - 1, f"{p}{ax}", val + shift, e.replace("Dims.", "")))
                else:
                    self.add_dim(C(cname, ROOT, 1, g, pos, val), f"{p}{ax}", val, f"position along {ax}")

    def _fallback(self):
        sk = self.sk
        for _ in range(3):
            if self.dof == 0:
                return
            try:
                dep = sk.getGeometryWithDependentParameters()
            except Exception:
                dep = []
            pts = []
            for g, pos in dep:
                if pos in (1, 2, 3):
                    try:
                        pt = sk.getPoint(g, pos)
                    except Exception:
                        continue
                    pts.append((g, pos, (pt.x, pt.y), "vertex"))
                elif pos == 0:
                    geo = sk.Geometry[g]
                    if hasattr(geo, "Radius"):
                        self.add_dim(C("Radius", g, geo.Radius), f"{self.prefix}R", geo.Radius, "radius")
            self._positions(pts)

    # ---------------------------------------------------------- main
    def build(self, profiles):
        res = SketchResult()
        bbs = [p.bbox() for p in profiles]
        self.bbox = (min(b[0] for b in bbs), min(b[1] for b in bbs), max(b[2] for b in bbs), max(b[3] for b in bbs))
        self.add_profiles(profiles)
        self._junctions()
        self._symmetry()
        self._orientation()
        self._perp_parallel()
        groups = self._equal()
        self._dims(groups)
        sk = self.sk
        # name constraints and bind them to Dims
        nref = 0
        named_alias = {}
        for k, (idx, base, value, unit, desc, tmpl) in enumerate(self.named):
            if isinstance(tmpl, tuple) and tmpl[0] == "PITCH":
                tmpl = f"Dims.{named_alias[tmpl[1]]}"
            if tmpl is not None and "{alias}" not in tmpl:
                nref += 1
                name = f"{self.prefix}Ref{nref}"
                expr = tmpl
            else:
                alias = self.dims.add(base, value, desc, unit=unit)
                named_alias[k] = alias
                name = alias
                expr = f"Dims.{alias}" if tmpl is None else tmpl.replace("{alias}", alias)
            try:
                sk.renameConstraint(idx, name)
            except Exception:
                pass
            res.dims.append((name, expr, idx))
        for k, base, val, lvl in self.readouts:
            if k in named_alias:
                f = f"{lvl} + {named_alias[k]}" if lvl != "0" else named_alias[k]
                self.dims.add(base, val, "absolute position (derived)", formula=f)
        sk.solve()
        res.dof = sk.DoF
        res.n_constraints = sk.ConstraintCount
        res.fully = bool(sk.FullyConstrained) and res.dof == 0
        red, con, pred, mal = self._state()
        if red or con or pred or mal:
            res.problems.append(f"redundant={red} conflicting={con} partial={pred} malformed={mal}")
        return res

    def bind_expressions(self, res):
        for name, expr, idx in res.dims:
            self.sk.setExpression(f"Constraints.{name}", expr)

    def coordinate_levels(self, res):
        """[(global axis, value, expression)] for every derivable point coordinate."""
        from .coords import derive
        kinds = {}
        for ids in self.geo:
            for s, g, sp, ep in ids:
                kinds[g] = s.kind
        expr_of = {idx: expr for name, expr, idx in res.dims}
        try:
            d = derive(self.sk, expr_of, kinds)
        except Exception:
            return []
        out = []
        for (g, pos), (eu, ev) in d.items():
            try:
                pt = self.sk.getPoint(g, pos)
            except Exception:
                continue
            for i, (e, ax, val) in enumerate(((eu, self.ua, pt.x), (ev, self.va, pt.y))):
                if e is None:
                    continue
                sh = self.local_shift[i]
                if abs(sh) > 1e-12:
                    e = f"{e} + {fmt_shift(sh)}"
                out.append((ax, val + sh, e))
        return out
