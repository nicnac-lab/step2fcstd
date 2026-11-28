"""Derive Dims expressions for the in-plane coordinates of a finished sketch.

Every point coordinate of a fully constrained, axis-aligned sketch is reachable from the sketch
origin through the accepted constraints (coincident / tangent joins, horizontal / vertical,
symmetry, point-on-axis, DistanceX / DistanceY, tangency of arcs to H/V lines with a radius).
Propagating along those relations gives each coordinate as an expression of Dims aliases. The
builder registers them as *levels*, so later sketches can place their features relative to
the stock edges (and to earlier features) instead of with absolute constants: an edit of one
alias then moves the dependent features with it (review H3 / M5).
"""


class _UF:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def _neg(e):
    if e == "0":
        return "0"
    return f"-({e})"


def _add(e, d, sign=1):
    """e + sign*d as a string (d may be '0')."""
    if d == "0":
        return e
    if e == "0":
        return d if sign > 0 else _neg(d)
    return f"{e} + {d}" if sign > 0 else f"{e} - ({d})"


def derive(sk, expr_of, geo_kinds):
    """Return {(geoId, pos): (u_expr or None, v_expr or None)}.

    expr_of: constraint index -> expression string driving its value (e.g. 'Dims.BaseWidth').
    geo_kinds: geoId -> 'line' | 'arc' | 'circle'.
    """
    cons = list(sk.Constraints)
    uf = [_UF(), _UF()]           # equalities per coordinate (0 = u, 1 = v)
    rel = [[], []]                # (a, b, kind, data): b = a + d | b = -a | b = abs expr

    def P(g, pos):
        return (g, pos)

    def radius_expr(g):
        # radius from a Radius/Diameter constraint on g or an Equal partner
        seen = {g}
        todo = [g]
        while todo:
            x = todo.pop()
            for i, c in enumerate(cons):
                if c.Type == "Radius" and c.First == x and i in expr_of:
                    return expr_of[i]
                if c.Type == "Diameter" and c.First == x and i in expr_of:
                    return f"({expr_of[i]}) / 2"
                if c.Type == "Equal" and x in (c.First, c.Second):
                    y = c.Second if c.First == x else c.First
                    if y not in seen:
                        seen.add(y)
                        todo.append(y)
        return None

    tangents = []
    for i, c in enumerate(cons):
        t = c.Type
        if t in ("Coincident",) or (t == "Tangent" and c.FirstPos in (1, 2) and c.SecondPos in (1, 2)):
            for k in (0, 1):
                uf[k].union(P(c.First, c.FirstPos), P(c.Second, c.SecondPos))
            if t == "Tangent":
                tangents.append((c.First, c.FirstPos, c.Second, c.SecondPos))
        elif t in ("Horizontal", "Vertical"):
            k = 1 if t == "Horizontal" else 0
            if c.Second in (-2000, None) or c.FirstPos == 0 and getattr(c, "SecondPos", 0) == 0:
                uf[k].union(P(c.First, 1), P(c.First, 2))
            else:
                uf[k].union(P(c.First, c.FirstPos), P(c.Second, c.SecondPos))
        elif t == "Symmetric":
            a, b = P(c.First, c.FirstPos), P(c.Second, c.SecondPos)
            if c.Third == -2:      # about the V axis: u mirrored, v equal
                rel[0].append((a, b, "neg", None)); uf[1].union(a, b)
            elif c.Third == -1:
                rel[1].append((a, b, "neg", None)); uf[0].union(a, b)
        elif t == "PointOnObject" and c.Second in (-1, -2):
            k = 0 if c.Second == -2 else 1
            rel[k].append((None, P(c.First, c.FirstPos), "abs", "0"))
        elif t in ("DistanceX", "DistanceY") and i in expr_of:
            k = 0 if t == "DistanceX" else 1
            if c.First == -1:
                rel[k].append((None, P(c.Second, c.SecondPos), "abs", expr_of[i]))
            else:
                rel[k].append((P(c.First, c.FirstPos), P(c.Second, c.SecondPos), "add", expr_of[i]))
    # tangency of an arc endpoint with an H/V line: centre = tangent point -/+ R across the line
    geo = sk.Geometry
    for g1, p1, g2, p2 in tangents:
        for line, arc, ap in ((g1, g2, p2), (g2, g1, p1)):
            if geo_kinds.get(line) != "line" or geo_kinds.get(arc) != "arc":
                continue
            L = geo[line]
            A = geo[arc]
            dx = L.EndPoint.x - L.StartPoint.x
            dy = L.EndPoint.y - L.StartPoint.y
            R = radius_expr(arc)
            if R is None:
                continue
            tp = P(arc, ap)
            cen = P(arc, 3)
            tpv = (A.StartPoint if ap == 1 else A.EndPoint)
            if abs(dy) < 1e-9 * max(1.0, abs(dx)):        # horizontal line: same u, v offset by R
                uf[0].union(tp, cen)
                sgn = 1 if A.Center.y > tpv.y else -1
                rel[1].append((tp, cen, "add", R if sgn > 0 else _neg(R)))
            elif abs(dx) < 1e-9 * max(1.0, abs(dy)):
                uf[1].union(tp, cen)
                sgn = 1 if A.Center.x > tpv.x else -1
                rel[0].append((tp, cen, "add", R if sgn > 0 else _neg(R)))
    out = {}
    for k in (0, 1):
        val = {}
        f = uf[k].find
        changed = True
        while changed:
            changed = False
            for a, b, kind, d in rel[k]:
                rb = f(b)
                if kind == "abs":
                    if rb not in val:
                        val[rb] = d; changed = True
                    continue
                ra = f(a)
                if kind == "add":
                    if ra in val and rb not in val:
                        val[rb] = _add(val[ra], d); changed = True
                    elif rb in val and ra not in val:
                        val[ra] = _add(val[rb], d, -1); changed = True
                elif kind == "neg":
                    if ra in val and rb not in val:
                        val[rb] = _neg(val[ra]); changed = True
                    elif rb in val and ra not in val:
                        val[ra] = _neg(val[rb]); changed = True
        for gi, gg in enumerate(geo):
            for pos in (1, 2, 3):
                key = (gi, pos)
                e = val.get(f(key)) if key in uf[k].p else None
                if e is None:
                    continue
                cur = out.get(key, [None, None])
                cur[k] = e
                out[key] = cur
    return out
