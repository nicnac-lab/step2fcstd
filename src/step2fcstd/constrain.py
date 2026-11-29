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

    def _centre_on_lines(self):
        """An arc whose centre lies on the line it joins (a semicircular groove or notch in a wall)
        keeps its centre on that line: the groove stays centred on the wall under edits."""
        for ids in self.geo:
            n = len(ids)
            for i, (s, g, sp, ep) in enumerate(ids):
                if s.kind != "arc" or n < 2:
                    continue
                for t, h, _, _ in (ids[i - 1], ids[(i + 1) % n]):
                    if t.kind != "line" or h == g:
                        continue
                    d = (t.p1[0] - t.p0[0], t.p1[1] - t.p0[1])
                    L = math.hypot(*d)
                    if L < 1e-9:
                        continue
                    off = abs((s.c[0] - t.p0[0]) * d[1] - (s.c[1] - t.p0[1]) * d[0]) / L
                    if off < 1e-7 * max(1.0, s.r):
                        self.try_add(C("PointOnObject", g, 3, h))
                        break

    def _linear_patterns(self):
        """Rows of identical features at equal spacing (ribs, teeth, slots, holes): equal sizes and
        one shared pitch alias (``<F>Pitch``), so the row stays a row under edits."""
        p = self.prefix
        items = []      # (kind key, geo, ref point pos, ref point xy)
        for ids in self.geo:
            for s, g, sp, ep in ids:
                if s.kind == "line":
                    dx, dy = s.p1[0] - s.p0[0], s.p1[1] - s.p0[1]
                    L = math.hypot(dx, dy)
                    if L < 1e-9:
                        continue
                    key = ("line", round(dx / L, 6) + 0.0, round(dy / L, 6) + 0.0, round(L, 6))
                    items.append((key, g, sp, s.p0))
                elif s.kind == "circle":
                    items.append((("circle", round(s.r, 6)), g, 3, s.c))
        by = {}
        for it in items:
            by.setdefault(it[0], []).append(it)
        self.pitch_named = getattr(self, "pitch_named", {})
        self.pattern_geos = set()
        for key, grp in by.items():
            if len(grp) < 3:
                continue
            for i in (0, 1):            # pattern along local u (i = 0) or v (i = 1)
                rows = {}
                for it in grp:
                    rows.setdefault(round(it[3][1 - i], 6), []).append(it)
                for row in rows.values():
                    if len(row) < 3:
                        continue
                    row.sort(key=lambda t: t[3][i])
                    d = [row[k + 1][3][i] - row[k][3][i] for k in range(len(row) - 1)]
                    if min(d) < 1e-6 or max(d) - min(d) > 1e-6 * max(1.0, max(d)):
                        continue
                    pitch = sum(d) / len(d)
                    self.pattern_geos.update(it[1] for it in row)
                    for it in row[1:]:
                        if key[0] == "line":
                            self.try_add(C("Equal", row[0][1], it[1]))
                        else:
                            self.try_add(C("Horizontal" if i == 0 else "Vertical", row[0][1], 3, it[1], 3))
                    pk = (i, round(pitch, 6))
                    cname = "DistanceX" if i == 0 else "DistanceY"
                    for a, b in zip(row[:-1], row[1:]):
                        c = C(cname, a[1], a[2], b[1], b[2], pitch)
                        ax = self.ua if i == 0 else self.va
                        if pk in self.pitch_named:
                            self.add_dim(c, f"{p}Pitch{ax}", pitch, f"pattern pitch along {ax}",
                                         tmpl=("PITCH", self.pitch_named[pk]))
                        elif self.add_dim(c, f"{p}Pitch{ax}", pitch, f"pattern pitch along {ax}") is not None:
                            self.pitch_named[pk] = len(self.named) - 1

    def _staircase_levels(self):
        """A profile whose top runs up (or down) in three or more terraces: each terrace height
        from the base line, the way a stepped part is drawn (not the rise of every step)."""
        if not self.geo:
            return
        p = self.prefix
        ids = self.geo[0]
        hl = [(s, g, sp) for s, g, sp, ep in ids if s.kind == "line" and abs(s.p1[1] - s.p0[1]) < 1e-9
              and abs(s.p1[0] - s.p0[0]) > 1e-9]
        if len(hl) < 4:
            return
        y0 = min(s.p0[1] for s, g, sp in hl)
        base = [t for t in hl if abs(t[0].p0[1] - y0) < 1e-9]
        treads = sorted([t for t in hl if abs(t[0].p0[1] - y0) >= 1e-9], key=lambda t: t[0].mid()[0])
        lv = [t[0].p0[1] for t in treads]
        if len(set(round(v, 9) for v in lv)) < 3 or len(set(round(v, 9) for v in lv)) != len(lv):
            return
        inc = all(b > a for a, b in zip(lv, lv[1:]))
        dec = all(b < a for a, b in zip(lv, lv[1:]))
        if not (inc or dec):
            return
        bs, bg, bsp = base[0]
        for n, (s, g, sp) in enumerate(treads, start=1):
            if self.dof == 0:
                return
            h = s.p0[1] - y0
            self.add_dim(C("DistanceY", bg, bsp, g, sp, h), f"{p}Step{n}Height", h, "terrace height from the base")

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

    def _tangent_ends(self, g):
        for ids in self.geo:
            n = len(ids)
            for i, (s, gg, sp, ep) in enumerate(ids):
                if gg != g:
                    continue
                prev, nxt = ids[i - 1][0], ids[(i + 1) % n][0]
                ok = True
                for a, b in ((prev.tangent_at("end"), s.tangent_at("start")),
                             (s.tangent_at("end"), nxt.tangent_at("start"))):
                    ok = ok and abs(a[0] * b[1] - a[1] * b[0]) < 1e-6 and a[0] * b[0] + a[1] * b[1] > 0
                return ok
        return False

    def _half_or_more(self, grp):
        """Do the arcs of this equal-radius group cover at least half of one circle (arcs that
        share a centre count together: a ring split by the part it is fused to)?"""
        segs = {g: s for ids in self.geo for s, g, sp, ep in ids}
        by_c = []
        for r, g, k in grp:
            if k != "arc":
                continue
            sg = segs[g]
            for e in by_c:
                if math.hypot(e[0][0] - sg.c[0], e[0][1] - sg.c[1]) < 1e-6 * max(1.0, sg.r):
                    e[1] += sg.sweep()
                    break
            else:
                by_c.append([sg.c, sg.sweep()])
        if any(sw > math.pi + 1e-6 for c, sw in by_c):
            return True
        # exactly half a circle: a diameter only for a rounded end (tangent at both ends, so the
        # diameter is the slot / stadium width); a half-annulus hook keeps its radius
        for r, g, k in grp:
            if k == "arc" and abs(segs[g].sweep() - math.pi) <= 1e-6 and self._tangent_ends(g):
                return True
        # concentric with a diameter-sized arc or circle: the other wall of a ring / tube
        return any(math.hypot(c[0] - d[0], c[1] - d[1]) < 1e-6 * max(1.0, abs(c[0]) + abs(c[1]))
                   for c, sw in by_c for d in getattr(self, "dia_centres", ()))

    def _dims(self, groups):
        p = self.prefix
        # radii / diameters
        nr = 0
        self.rad_named = {}     # geo id -> (named index, 'dia' | 'r') of the constraint sizing it
        segs = {g: s for ids in self.geo for s, g, sp, ep in ids}
        self.dia_centres = []
        for grp in groups:
            if grp[0][2] == "circle" or self._half_or_more(grp):
                self.dia_centres += [segs[g].c for r, g, k in grp]
        for grp in groups:
            r, g, k = grp[0]
            if self.dof == 0:
                return
            nr += 1
            suf = "" if len(groups) == 1 else str(nr)
            if k == "circle" or self._half_or_more(grp):
                # full circles and arcs of 180 deg or more (bores with a flat or keyway, rings,
                # knuckles, stadium ends): designers size these by their diameter
                nm = f"{p}ArcDia{suf}" if (self.revolve_axis and k == "arc") else f"{p}Dia{suf}"
                if self.add_dim(C("Diameter", g, 2 * r), nm, 2 * r, "diameter") is not None:
                    for _, g2, _ in grp:
                        self.rad_named[g2] = (len(self.named) - 1, "dia")
            else:
                if self.add_dim(C("Radius", g, r), f"{p}R{suf}", r, "corner/arc radius") is not None:
                    for _, g2, _ in grp:
                        self.rad_named[g2] = (len(self.named) - 1, "r")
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
                # an extreme reached only by a patterned row (rib tops, teeth): the designer sizes
                # the repeated feature, the overall size is the sum
                pat = getattr(self, "pattern_geos", set())
                for ext in (lo_b, hi_b):
                    at = [q for q in verts if abs(q[2][dim_i] - ext) < 1e-6]
                    if at and all(q[0] in pat for q in at):
                        tied = True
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
                    if not self._overall_by_arcs(0, g1, g2, dx, C("DistanceX", g1, p1, g2, p2, dx)):
                        self.add_dim(C("DistanceX", g1, p1, g2, p2, dx), f"{p}CentreDist{nc}", dx, "centre distance")
                elif abs(dx) < 1e-7:
                    self.try_add(C("Vertical", g1, p1, g2, p2))
                    nc += 1
                    if dy < 0:
                        g1, p1, g2, p2, dy = g2, p2, g1, p1, -dy
                    if not self._overall_by_arcs(1, g1, g2, dy, C("DistanceY", g1, p1, g2, p2, dy)):
                        self.add_dim(C("DistanceY", g1, p1, g2, p2, dy), f"{p}CentreDist{nc}", dy, "centre distance")
        if not self.revolve_axis:
            self._staircase_levels()
            if self.dof == 0:
                return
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

    def _overall_by_arcs(self, i, g1, g2, d, c):
        """Centres of the two arcs that bound the profile along local axis i (stadium / obround
        ends, rounded-end links): the designer's dimension is the overall length, so the centre
        distance is driven as ``Length - (r1 + r2)``."""
        segs = {g: s for ids in self.geo for s, g, sp, ep in ids}
        a, b = segs.get(g1), segs.get(g2)
        if a is None or b is None or a.kind != "arc" or b.kind != "arc":
            return False
        if g1 not in self.rad_named or g2 not in self.rad_named:
            return False
        bb = self.bbox
        lo, hi = (bb[0], bb[2]) if i == 0 else (bb[1], bb[3])
        if abs(a.c[i] - a.r - lo) > 1e-6 or abs(b.c[i] + b.r - hi) > 1e-6:
            return False
        # the arcs must actually reach the extremes (arc sweeps through the extreme direction)
        if not any(abs(q[i] - lo) < 1e-6 for q in a.extreme_points()) or \
                not any(abs(q[i] - hi) < 1e-6 for q in b.extreme_points()):
            return False
        if d < 0.5 * (a.r + b.r):
            return False     # very short: Length - radii could invert under an edit
        terms, refs = [], []
        for g in (g1, g2):
            k, kind = self.rad_named[g]
            if k not in refs:
                refs.append(k)
            terms.append((refs.index(k), kind))
        if terms[0] == terms[1]:
            j, kind = terms[0]
            sub = f"Dims.{{{j}}}" if kind == "dia" else f"2 * Dims.{{{j}}}"
        else:
            sub = " + ".join(f"Dims.{{{j}}}" + (" / 2" if kind == "dia" else "") for j, kind in terms)
        ax = self.ua if i == 0 else self.va
        L = d + a.r + b.r
        return self.add_dim(c, f"{self.prefix}{AXIS_EXTENT[ax]}", L, f"overall {AXIS_EXTENT[ax].lower()} ({ax}) over the rounded ends",
                            tmpl=("EXPR", "Dims.{alias} - (" + sub + ")", refs)) is not None

    def _turned_dims(self):
        """Half-profile of a turned part: the diameter of every axis-parallel line, then the step
        lengths shoulder to shoulder, chamfer legs and the centres of spherical caps / grooves.

        Designers size turned parts by diameters and step lengths, so the radius constraints are
        driven by a diameter alias (``Dia / 2``) and every shoulder after the first is placed
        relative to the previous one: a +-10 % edit of one length can never move a shoulder past
        its neighbour (which absolute positions can)."""
        p = self.prefix
        k = 1 if self.revolve_axis == "H_Axis" else 0      # coordinate measuring the radius
        ax_id = H_AXIS if self.revolve_axis == "H_Axis" else V_AXIS
        lines = [(s, g) for ids in self.geo for s, g, sp, ep in ids if s.kind == "line"]
        par = [(s, g) for s, g in lines if abs(s.p1[k] - s.p0[k]) <= 1e-7 * max(1.0, s.length())]
        par.sort(key=lambda t: -abs(t[0].p0[k]))
        same_r = "Vertical" if k == 0 else "Horizontal"     # point alignment: equal radius coordinate
        same_a = "Horizontal" if k == 0 else "Vertical"     # point alignment: equal axial coordinate
        n = 0
        done_r = []
        for s, g in par:
            if self.dof == 0:
                return
            r = s.p0[k]
            if abs(r) < 1e-9:
                # the profile edge on the revolution axis stays on it under every edit
                self.try_add(C("PointOnObject", g, 1, ax_id))
                self.try_add(C("PointOnObject", g, 2, ax_id))
                continue
            twin = next((g0 for r0, g0 in done_r if abs(r0 - r) < 1e-9), None)
            if twin is not None:
                # one cylinder split by a groove / cross hole: one diameter, not two that can disagree
                if self.try_add(C(same_r, twin, 1, g, 1)) is not None:
                    continue
            cname = "DistanceY" if k == 1 else "DistanceX"
            n += 1
            tm = "Dims.{alias} / 2" if r > 0 else "-Dims.{alias} / 2"
            if self.add_dim(C(cname, ROOT, 1, g, 1, r), f"{p}Dia{n}", 2 * abs(r), "turned diameter", tmpl=tm) is None:
                n -= 1
            done_r.append((r, g))
        # axial steps: lines perpendicular to the axis, sorted along it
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
        prev = None
        for idx, (s, g) in enumerate(perp):
            if self.dof == 0:
                return
            x = s.p0[1 - k]
            if prev is not None and abs(x - prev[0]) < 1e-9:
                self.try_add(C(same_a, prev[1], 1, g, 1))
                continue
            if 0 < idx < len(perp) - 1 and idx >= 2:
                r_in = rad_between(xs[idx - 1], x)
                r_l = rad_between(xs[idx - 2], xs[idx - 1], need_lo=False)
                r_r = rad_between(x, xs[idx + 1], need_hi=False)
                if r_in is not None and r_l is not None and r_r is not None and r_in < r_l and r_in < r_r:
                    # groove: its width relative to the previous shoulder
                    s0, g0 = perp[idx - 1]
                    w = x - xs[idx - 1]
                    if self.add_dim(C(cname, g0, 1, g, 1, w), f"{p}GrooveWidth", w, "groove width") is not None:
                        prev = (x, g)
                        continue
            if abs(x) < 1e-9:
                self.try_add(C("PointOnObject", g, 1, axis_id))
            elif prev is None:
                n += 1
                if self.add_dim(C(cname, ROOT, 1, g, 1, x), f"{p}Shoulder{n}", x,
                                "axial position of the first shoulder") is None:
                    n -= 1
            else:
                n += 1
                if self.add_dim(C(cname, prev[1], 1, g, 1, x - prev[0]), f"{p}Length{n}", x - prev[0],
                                "axial length of a step (shoulder to shoulder)") is None:
                    n -= 1
            prev = (x, g)     # placed (or already fixed by earlier constraints)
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
        # spherical caps (arc centred on the axis) by their centre; grooves / beads by their centre
        n_s = n_g = 0
        for ids in self.geo:
            for s, g, sp, ep in ids:
                if s.kind != "arc" or self.dof == 0:
                    continue
                c = s.c
                if abs(c[k]) < 1e-9:
                    self.try_add(C("PointOnObject", g, 3, ax_id))
                    if abs(c[1 - k]) < 1e-9:
                        self.try_add(C("PointOnObject", g, 3, axis_id))
                        continue
                    n_s += 1
                    if self.add_dim(C(cname, ROOT, 1, g, 3, c[1 - k]), f"{p}SphereCentre{n_s}", c[1 - k],
                                    "axial position of the sphere centre") is None:
                        n_s -= 1
                    continue
                below = [(x, g2) for x, (s2, g2) in zip(xs, perp) if x <= c[1 - k] + 1e-9]
                n_g += 1
                if below:
                    x0, g0 = below[-1]
                    ok = self.add_dim(C(cname, g0, 1, g, 3, c[1 - k] - x0), f"{p}ArcPos{n_g}", c[1 - k] - x0,
                                      "axial position of a groove / bead centre from the shoulder below")
                else:
                    ok = self.add_dim(C(cname, ROOT, 1, g, 3, c[1 - k]), f"{p}ArcPos{n_g}", c[1 - k],
                                      "axial position of a groove / bead centre")
                if ok is None:
                    n_g -= 1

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
        self._centre_on_lines()
        groups = self._equal()
        if not self.revolve_axis:
            self._linear_patterns()
        self._dims(groups)
        sk = self.sk
        # name constraints and bind them to Dims
        nref = 0
        named_alias = {}
        for k, (idx, base, value, unit, desc, tmpl) in enumerate(self.named):
            if isinstance(tmpl, tuple) and tmpl[0] == "PITCH":
                tmpl = f"Dims.{named_alias[tmpl[1]]}"
            elif isinstance(tmpl, tuple) and tmpl[0] == "EXPR":
                t = tmpl[1]
                for j, ref in enumerate(tmpl[2]):
                    t = t.replace("{%d}" % j, named_alias[ref])
                tmpl = t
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
