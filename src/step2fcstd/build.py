"""Build the FreeCAD document: Dims sheet, Body, sketches and Pad/Pocket features from a Plan."""
from .fc import App, Part, V
from .geom import FRAMES, FRAME_UV_AXES, AXVEC, frame_sign
from .constrain import SketchBuilder
from .naming import AXIS_EXTENT


class FeatureRecord:
    def __init__(self, name, ftype, sketch, volume_delta, expected_delta, ok, note=""):
        self.name, self.ftype, self.sketch = name, ftype, sketch
        self.volume_delta, self.expected_delta, self.ok, self.note = volume_delta, expected_delta, ok, note


class BuildResult:
    def __init__(self):
        self.doc = None
        self.body = None
        self.sketches = []      # dicts for the report
        self.features = []      # FeatureRecord
        self.flagged = []       # dicts
        self.warnings = []
        self.shape = None


def sketch_health(sk, problems=()):
    """Honest sketch status (review H2): FreeCAD 1.1 keeps FullyConstrained True for redundant,
    conflicting and failed solves, so the solver return code and all problem lists are checked."""
    problems = list(problems)
    rc = sk.solve()
    red, con = list(sk.RedundantConstraints), list(sk.ConflictingConstraints)
    pred, mal = list(sk.PartiallyRedundantConstraints), list(sk.MalformedConstraints)
    if rc != 0:
        problems.append(f"solve() returned {rc}")
    if red or con or pred or mal:
        problems.append(f"redundant={red} conflicting={con} partially_redundant={pred} malformed={mal}")
    if sk.ConstraintCount == 0 or sk.GeometryCount == 0:
        problems.append("empty sketch")
    fully = rc == 0 and bool(sk.FullyConstrained) and sk.DoF == 0 and not problems
    info = {"name": sk.Name, "fully_constrained": fully, "dof": int(sk.DoF), "constraints": int(sk.ConstraintCount)}
    if problems:
        info["problems"] = problems
    return info


class Levels:
    """Known coordinates along each axis and the expression that produces them."""

    def __init__(self):
        self.lv = {"X": [], "Y": [], "Z": []}

    def find(self, axis, c, tol=1e-7):
        if abs(c) <= tol:
            return "0"
        for v, e in self.lv[axis]:
            if abs(v - c) <= tol:
                return e
        return None

    def add(self, axis, c, expr):
        if self.find(axis, c) is None:
            self.lv[axis].append((c, expr))

    def nearest(self, axis, c):
        best = (0.0, "0")
        for v, e in self.lv[axis]:
            if abs(v - c) < abs(best[0] - c) - 1e-12:
                best = (v, e)
        return best


def _strip(expr):
    return expr.replace("Dims.", "")


def _neg(expr):
    if expr == "0":
        return "0"
    return f"-({expr})"


class Builder:
    def __init__(self, dims, tol, log=None, name="Model"):
        self.dims = dims
        self.tol = tol
        self.log = log or (lambda *a: None)
        self.res = BuildResult()
        self.doc = App.newDocument(name)
        self.res.doc = self.doc
        self.ss = self.doc.addObject("Spreadsheet::Sheet", "Dims")
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.res.body = self.body
        self.planes = {f.Role: f for f in self.body.Origin.OriginFeatures}
        self.levels = Levels()
        self.written = 0
        self.overcut_alias = None
        self.current = None        # expected body shape so far (our own booleans)
        self.prev_vol = 0.0        # volume of the last good FreeCAD feature
        self.stock_lengths = {}
        self.stock_range = {}       # axis -> (lo, hi) of the stock pads along it
        self.counters = {}

    # ---------------------------------------------------------- helpers
    def _hook(self, sb, f):
        sb.nearest = self.levels.nearest
        sb.levels_obj = self.levels
        if f.ftype == "Pocket":
            if self.overcut_alias is None:
                self.overcut_alias = self.dims.add("Overcut", 1.0, "cutter overrun past outer faces")
            sb.overcut_alias = self.overcut_alias
            sb.overcut = self.dims.value(self.overcut_alias)

    def _register_coords(self, sb, sres, readout=False):
        lv = sb.coordinate_levels(sres)
        for ax, val, expr in lv:
            self.levels.add(ax, val, expr)
        if not readout:
            return
        # derived (formula) readouts of a pocket's extreme coordinates, e.g. a slot floor height
        existing = {round(d.value, 9) for d in self.dims.items}
        for ax in (sb.ua, sb.va):
            vals = [(v, e) for a, v, e in lv if a == ax]
            if not vals:
                continue
            for tag, (v, e) in (("Min", min(vals)), ("Max", max(vals))):
                if round(v, 9) in existing or e == "0" or e.count("Dims.") < 2:
                    continue
                self.dims.add(f"{sb.prefix}{tag}{ax}", v, f"derived {tag.lower()} {ax} of {sb.prefix}",
                              formula=e.replace("Dims.", ""))
                existing.add(round(v, 9))

    def flush_dims(self):
        start = self.written
        self.written = self.dims.write_sheet(self.ss, self.written)
        self.doc.recompute()
        # safety: a formula must evaluate to the value it stands for
        for i, d in enumerate(self.dims.items[start:], start=2 + start):
            if not d.formula:
                continue
            try:
                got = self.ss.get(d.alias)
                got = float(getattr(got, "Value", got))
            except Exception:
                got = None
            lim = 1e-6
            if self.dims.snap:
                # inputs may be snapped (review M4): accept the drift of a few snapped terms
                lim = 1e-6 + (self.dims.max_change or self.dims.snap / 2) * (1 + d.formula.count("+") + d.formula.count("-"))
            if got is not None and abs(got - d.value) <= lim:
                d.value = got
                continue
            if got is None or abs(got - d.value) > lim:
                self.res.warnings.append(f"Dims formula for {d.alias} ({d.formula}) gave {got}; using value")
                d.formula = None
                from .naming import fmt_num
                self.ss.set(f"B{i}", f"={fmt_num(d.value)}{d.unit}")
                self.doc.recompute()

    def next_name(self, role):
        base = {"stock": "Pad", "boss": "Boss", "pocket": "Pocket", "hole": "Hole", "revolution": "Revolution", "groove": "Bend"}[role]
        n = self.counters.get(base, 0) + 1
        self.counters[base] = n
        if role == "stock" and n == 1:
            return "Base"
        return f"{base}{n}"

    def level_expr(self, axis, c, alias_base, desc):
        e = self.levels.find(axis, c)
        if e is not None:
            return e, False
        a = self.dims.add(alias_base, c, desc)
        e = f"Dims.{a}"
        self.levels.add(axis, c, e)
        return e, True

    def body_volume(self):
        try:
            tip = self.body.Tip
            return tip.Shape.Volume if tip is not None and not tip.Shape.isNull() else 0.0
        except Exception:
            return 0.0

    def _remove(self, objs):
        for o in objs:
            try:
                if o in self.body.Group:
                    self.body.removeObject(o)
            except Exception:
                pass
            try:
                self.doc.removeObject(o.Name)
            except Exception:
                pass
        self.doc.recompute()

    # ---------------------------------------------------------- features
    def add_revolution(self, f):
        sp = f.rev
        name = self.next_name("revolution")
        f.name = name
        F = sp.frame
        s = frame_sign(F)
        new_objs = []
        sk = self.body.newObject("Sketcher::SketchObject", "Sk" + name)
        new_objs.append(sk)
        sk.AttachmentSupport = [(self.planes[FRAMES[F][0]], "")]
        sk.MapMode = "FlatFace"
        e_expr, _ = self.level_expr(F, sp.cF, f"{name}{F}", f"{name} sketch plane ({F})")
        ua, va = FRAME_UV_AXES[F]
        off = V(0, 0, s * sp.cF)
        p_expr = self.levels.find(sp.P, sp.cP)
        if p_expr is None:
            pa = self.dims.add(f"{name}Axis{sp.P}", sp.cP, f"{name} axis position along {sp.P}")
            p_expr = f"Dims.{pa}"
        if sp.P == ua:
            off.x = sp.cP
        else:
            off.y = sp.cP
        sk.AttachmentOffset = App.Placement(off, App.Rotation())
        sb = SketchBuilder(sk, self.dims, name, F, revolve_axis=sp.sketch_axis)
        self._hook(sb, f)
        sb.local_shift = (sp.cP, 0.0) if sp.P == ua else (0.0, sp.cP)
        try:
            sres = sb.build(f.profiles)
        except Exception as ex:
            self._remove(new_objs)
            return self._fail(f, name, f"sketch construction failed: {ex}")
        self.flush_dims()
        sb.bind_expressions(sres)
        self._register_coords(sb, sres)
        if e_expr != "0":
            sk.setExpression(".AttachmentOffset.Base.z", e_expr if s > 0 else _neg(e_expr))
        if p_expr != "0":
            sk.setExpression(".AttachmentOffset.Base." + ("x" if sp.P == ua else "y"), p_expr)
        self.doc.recompute()
        sk_info = sketch_health(sk, sres.problems)
        feat = self.body.newObject("PartDesign::Revolution", name)
        new_objs.append(feat)
        feat.Profile = sk
        feat.ReferenceAxis = (sk, [sp.sketch_axis])
        feat.Angle = 360.0
        self.doc.recompute()
        tool = f.shape()
        exp_shape = tool if self.current is None else self.current.fuse(tool)
        exp_delta = exp_shape.Volume - (self.current.Volume if self.current is not None else 0.0)
        ok, delta = self._check(feat, self.prev_vol, exp_delta)
        if not ok:
            self._remove(new_objs)
            return self._fail(f, name, f"revolution volume check failed (expected {exp_delta:.4g}, got {delta})")
        self.current = exp_shape
        self.prev_vol = feat.Shape.Volume
        self.res.sketches.append(sk_info)
        self.res.features.append(FeatureRecord(name, "Revolution", sk.Name, delta, exp_delta, True))
        self.log(f"  {name}: revolution about {sp.axis} dofs={sk.DoF} cons={sk.ConstraintCount} delta={delta:.4f}")
        return True

    def add_groove(self, f):
        """Bend approximation: Groove of a circle about an in-plane construction axis.
        Its fitted values are never snapped: they are an approximation, not design values."""
        snap = self.dims.snap
        self.dims.snap = None
        try:
            return self._add_groove(f)
        finally:
            self.dims.snap = snap

    def _add_groove(self, f):
        import Sketcher
        Cn = Sketcher.Constraint
        sp = f.spec
        name = self.next_name("groove")
        f.name = name
        sp.name = name
        a = AXVEC[sp.axis]
        d0 = AXVEC[sp.d0_axis] * sp.d0_sign
        nvec = a.cross(d0)
        Fn = [k for k in ("X", "Y", "Z") if abs(abs(nvec.dot(AXVEC[k])) - 1) < 1e-9][0]
        s = frame_sign(Fn)
        C = sp.centre()
        cF = {"X": C.x, "Y": C.y, "Z": C.z}[Fn]
        from .geom import to_local
        ua, va = FRAME_UV_AXES[Fn]
        ctr = to_local(C + d0 * sp.R, Fn)
        c0 = to_local(C, Fn)
        along_u = (ua == sp.axis)
        sgn = 1.0 if (to_local(C + a, Fn)[0 if along_u else 1] - c0[0 if along_u else 1]) > 0 else -1.0
        L = 4.0 * sp.tube_r
        if along_u:
            p1 = (c0[0] - sgn * L / 2, c0[1]); p2 = (c0[0] + sgn * L / 2, c0[1])
        else:
            p1 = (c0[0], c0[1] - sgn * L / 2); p2 = (c0[0], c0[1] + sgn * L / 2)
        new_objs = []
        sk = self.body.newObject("Sketcher::SketchObject", "Sk" + name)
        new_objs.append(sk)
        sk.AttachmentSupport = [(self.planes[FRAMES[Fn][0]], "")]
        sk.MapMode = "FlatFace"
        e_expr, _ = self.level_expr(Fn, cF, f"{name}{Fn}", f"{name} sketch plane ({Fn})")
        sk.AttachmentOffset = App.Placement(V(0, 0, s * cF), App.Rotation())
        gc = sk.addGeometry(Part.Circle(V(ctr[0], ctr[1], 0), V(0, 0, 1), sp.tube_r))
        gl = sk.addGeometry(Part.LineSegment(V(p1[0], p1[1], 0), V(p2[0], p2[1], 0)), True)
        cons = []
        def dim(c, base, val, desc, unit="mm"):
            i = sk.addConstraint(c)
            al = self.dims.add(base, val, desc, unit=unit)
            sk.renameConstraint(i, al)
            cons.append((al, al))
        sk.addConstraint(Cn("Horizontal" if along_u else "Vertical", gl))
        dim(Cn("DistanceX", -1, 1, gc, 3, ctr[0]), f"{name}{ua}", ctr[0], "bend tube start centre")
        dim(Cn("DistanceY", -1, 1, gc, 3, ctr[1]), f"{name}{va}", ctr[1], "bend tube start centre")
        dim(Cn("Diameter", gc, 2 * sp.tube_r), f"{name}Dia", 2 * sp.tube_r,
            "bend tube diameter (0.05 mm per side under the hole)")
        if along_u:
            dim(Cn("DistanceY", gc, 3, gl, 1, p1[1] - ctr[1]), f"{name}Radius", p1[1] - ctr[1], "bend centre-line radius (signed)")
            dim(Cn("DistanceX", -1, 1, gl, 1, p1[0]), f"{name}Axis{ua}", p1[0], "bend axis start")
            dim(Cn("DistanceX", gl, 1, gl, 2, p2[0] - p1[0]), f"{name}AxisLen", p2[0] - p1[0], "bend axis length")
        else:
            dim(Cn("DistanceX", gc, 3, gl, 1, p1[0] - ctr[0]), f"{name}Radius", p1[0] - ctr[0], "bend centre-line radius (signed)")
            dim(Cn("DistanceY", -1, 1, gl, 1, p1[1]), f"{name}Axis{va}", p1[1], "bend axis start")
            dim(Cn("DistanceY", gl, 1, gl, 2, p2[1] - p1[1]), f"{name}AxisLen", p2[1] - p1[1], "bend axis length")
        a_al = self.dims.add(f"{name}Angle", sp.ang_pos, "bend sweep angle", unit="deg")
        b_al = self.dims.add(f"{name}LeadIn", sp.ang_neg, "bend overlap into the feature it joins", unit="deg")
        self.flush_dims()
        for nm, al in cons:
            sk.setExpression(f"Constraints.{nm}", f"Dims.{al}")
        if e_expr != "0":
            sk.setExpression(".AttachmentOffset.Base.z", e_expr if s > 0 else _neg(e_expr))
        self.doc.recompute()
        sk_info = sketch_health(sk, [])
        gr = self.body.newObject("PartDesign::Groove", name)
        new_objs.append(gr)
        gr.Profile = sk
        gr.ReferenceAxis = (sk, ["Axis0"])
        gr.Type = "TwoAngles"
        tool = f.shape()
        exp_shape = self.current.cut(tool)
        exp_delta = exp_shape.Volume - self.current.Volume
        ok = False
        for ea, eb, rev in ((a_al, b_al, False), (b_al, a_al, False), (a_al, b_al, True), (b_al, a_al, True)):
            gr.setExpression("Angle", f"Dims.{ea}")
            gr.setExpression("Angle2", f"Dims.{eb}")
            gr.Reversed = rev
            self.doc.recompute()
            ok, delta = self._check(gr, self.prev_vol, exp_delta)
            if ok:
                break
        if not ok:
            self._remove(new_objs)
            return self._fail(f, name, f"bend groove volume check failed (expected {exp_delta:.4g})")
        self.current = exp_shape
        self.prev_vol = gr.Shape.Volume
        self.res.sketches.append(sk_info)
        self.res.features.append(FeatureRecord(name, "Groove", sk.Name, delta, exp_delta, True))
        sp.applied = True
        self.log(f"  {name}: bend groove delta={delta:.4f} dofs={sk.DoF}")
        return True

    def add_feature(self, f):
        """Add one planned feature; on any exception the objects it created are removed and the
        feature is flagged (review M6)."""
        before = set(o.Name for o in self.doc.Objects)
        try:
            return self._add_feature(f)
        except Exception as e:
            new = [o for o in self.doc.Objects if o.Name not in before]
            self._remove(new)
            return self._fail(f, f.name or "feature", f"raised {e!r}")

    def _add_feature(self, f):
        if f.ftype == "Revolution":
            return self.add_revolution(f)
        if f.ftype == "Groove":
            return self.add_groove(f)
        axis = f.axis
        name = self.next_name(f.role)
        f.name = name
        s = frame_sign(axis)
        is_pad = f.ftype == "Pad"
        # sketch plane coordinate (entry end)
        e = f.lo if f.entry == "lo" else f.hi
        far = f.hi if f.entry == "lo" else f.lo
        new_objs = []
        sk = self.body.newObject("Sketcher::SketchObject", "Sk" + name)
        new_objs.append(sk)
        sk.AttachmentSupport = [(self.planes[FRAMES[axis][0]], "")]
        sk.MapMode = "FlatFace"
        e_expr, _ = self.level_expr(axis, e, f"{name}{axis}", f"{name} sketch plane ({axis})")
        sk.AttachmentOffset = App.Placement(V(0, 0, s * e), App.Rotation())
        # geometry + constraints
        sb = SketchBuilder(sk, self.dims, name, axis)
        self._hook(sb, f)
        try:
            sres = sb.build(f.profiles)
        except Exception as ex:
            self._remove(new_objs)
            return self._fail(f, name, f"sketch construction failed: {ex}")
        # length / depth dimension
        L = f.hi - f.lo
        far_expr = self.levels.find(axis, far)
        if is_pad:
            ext = AXIS_EXTENT[axis]     # review L5: by axis for bosses too
            len_alias = self.dims.add(f"{name}{ext}", L, f"{name} pad length along {axis}")
            len_expr = f"Dims.{len_alias}"
            if f.role == "stock":
                self.stock_lengths.setdefault(axis, []).append((len_alias, L))
                r = self.stock_range.get(axis)
                self.stock_range[axis] = (min(f.lo, r[0]) if r else f.lo, max(f.hi, r[1]) if r else f.hi)
            far_level = ((f"{e_expr} + " if e_expr != "0" else "") + len_expr
                         if f.entry == "lo" else f"{e_expr} - {len_expr}")
            if f.role == "stock" and e_expr != "0" and self.levels.find(axis, far) is None:
                # stacked stock: name the overall level too (e.g. total height = BaseHeight + Pad2Height)
                top = self.dims.add(f"{name}Top{axis}", far, f"{name} top level along {axis}",
                                    formula=_strip(far_level))
                far_level = f"Dims.{top}"
            self.levels.add(axis, far, far_level)
        else:
            formula = None
            if far_expr is not None and (e_expr != "0" or far_expr != "0"):
                a, b = (_strip(e_expr), _strip(far_expr)) if f.entry == "hi" else (_strip(far_expr), _strip(e_expr))
                formula = a if b == "0" else (f"-({b})" if a == "0" else f"{a} - ({b})")
            if formula is None and f.role == "pocket" and axis in self.stock_range:
                # a deep blind pocket over a thin floor (a tray compartment, a cup) is designed by
                # its floor thickness: the depth follows the stock, so an edit of the stock height
                # keeps the floor instead of breaking through it
                s_lo, s_hi = self.stock_range[axis]
                floor = (far - s_lo) if f.entry == "hi" else (s_hi - far)
                opp = self.levels.find(axis, s_lo if f.entry == "hi" else s_hi)
                if opp is not None and 1e-6 < floor < L - 1e-6:
                    fl = self.dims.add(f"{name}Floor", floor, f"{name} floor thickness under the pocket")
                    span = (f"{_strip(e_expr)} - ({_strip(opp)})" if opp != "0" else _strip(e_expr)) \
                        if f.entry == "hi" else \
                        (f"{_strip(opp)} - ({_strip(e_expr)})" if e_expr != "0" else _strip(opp))
                    formula = f"{span} - {fl}"
            len_alias = self.dims.add(f"{name}Depth", L, f"{name} depth along {axis}", formula=formula)
            len_expr = f"Dims.{len_alias}"
            self.levels.add(axis, far, f"{e_expr} - {len_expr}" if f.entry == "hi" else
                            (f"{e_expr} + " if e_expr != "0" else "") + len_expr)
        over_entry = (f.over_hi if f.entry == "hi" else f.over_lo) and not is_pad
        over_far = (f.over_lo if f.entry == "hi" else f.over_hi) and not is_pad
        if (over_entry or over_far) and self.overcut_alias is None:
            self.overcut_alias = self.dims.add("Overcut", 1.0, "cutter overrun past outer faces")
        self.flush_dims()
        sb.bind_expressions(sres)
        sk.setExpression(".AttachmentOffset.Base.z", e_expr if s > 0 else _neg(e_expr)) if e_expr != "0" else None
        self._register_coords(sb, sres, readout=not is_pad)
        self.flush_dims()
        self.doc.recompute()
        sk_info = sketch_health(sk, sres.problems)
        # feature
        ftype = "PartDesign::Pad" if is_pad else "PartDesign::Pocket"
        feat = self.body.newObject(ftype, name)
        new_objs.append(feat)
        feat.Profile = sk
        if over_entry:
            feat.SideType = "Two sides"
            feat.Type = "Length"
            feat.Type2 = "Length"
            feat.setExpression("Length", len_expr + (f" + Dims.{self.overcut_alias}" if over_far else ""))
            feat.setExpression("Length2", f"Dims.{self.overcut_alias}")
        else:
            feat.setExpression("Length", len_expr + (f" + Dims.{self.overcut_alias}" if over_far else ""))
        # direction: pad grows from entry towards far; pocket cuts from entry towards far
        towards_plus = far > e
        if is_pad:
            feat.Reversed = (towards_plus != (s > 0))
        else:
            feat.Reversed = (towards_plus == (s > 0))
        v_before = self.prev_vol
        self.doc.recompute()
        # expected result with our own booleans
        tool = f.shape()
        if self.current is None:
            exp_shape = tool
        else:
            try:
                exp_shape = self.current.fuse(tool) if is_pad else self.current.cut(tool)
            except Exception:
                exp_shape = None
        exp_delta = (exp_shape.Volume - (self.current.Volume if self.current is not None else 0.0)) \
            if exp_shape is not None else None
        ok, delta = self._check(feat, v_before, exp_delta)
        if not ok:
            feat.Reversed = not feat.Reversed
            self.doc.recompute()
            ok2, delta2 = self._check(feat, v_before, exp_delta)
            if ok2:
                ok, delta = ok2, delta2
                self.res.warnings.append(f"{name}: direction had to be flipped")
            else:
                feat.Reversed = not feat.Reversed
                self.doc.recompute()
        if not ok:
            self._remove(new_objs)
            return self._fail(f, name, f"feature volume check failed (expected delta "
                              f"{exp_delta if exp_delta is None else round(exp_delta, 4)}, got {delta if delta is None else round(delta, 4)})")
        self.current = exp_shape if exp_shape is not None else feat.Shape
        self.prev_vol = feat.Shape.Volume
        self.res.sketches.append(sk_info)
        self.res.features.append(FeatureRecord(name, "Pad" if is_pad else "Pocket", sk.Name,
                                               delta, exp_delta, True))
        self.log(f"  {name}: {f} dofs={sk.DoF} cons={sk.ConstraintCount} delta={delta:.4f}")
        return True

    def _check(self, feat, v_before, exp_delta):
        try:
            st = feat.State
            if "Invalid" in st or "Error" in st:
                return False, None
            shp = feat.Shape
            if shp.isNull() or not shp.isValid():
                return False, None
            delta = shp.Volume - v_before
        except Exception:
            return False, None
        if exp_delta is None:
            want = 1 if feat.isDerivedFrom("PartDesign::FeatureAdditive") else -1
            return (delta * want > 0), delta
        tolv = max(1e-9, 0.02 * abs(exp_delta), 1e-6 * abs(shp.Volume))     # scale-aware (review M11)
        if self.dims.snap:
            tolv = max(tolv, 0.05 * abs(exp_delta))
        if abs(exp_delta) > tolv and delta * exp_delta <= 0:
            return False, delta
        return abs(delta - exp_delta) <= tolv, delta

    def _fail(self, f, name, note):
        self.res.warnings.append(f"{name}: {note}")
        try:
            shp = f.shape()
            bb = shp.BoundBox
            self.res.flagged.append({"kind": "boolean_failure", "faces": len(shp.Faces), "area": round(shp.Area, 4),
                                     "bbox": [bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax],
                                     "note": f"{name} ({f.ftype} along {f.axis}) could not be built: {note}"})
        except Exception:
            pass
        return False

    # ---------------------------------------------------------- reference geometry
    def add_reference(self, T, leftovers, freeform_faces):
        ref = self.doc.addObject("Part::Feature", "OriginalSTEP")
        ref.Shape = T
        try:
            ref.Visibility = False
        except Exception:
            pass
        for i, (sol, kind, note, faces) in enumerate(leftovers, start=1):
            o = self.doc.addObject("Part::Feature", f"Unrecognised{i}")
            o.Shape = sol
            o.Label = f"Unrecognised{i}_{'extra' if kind == 'cut' else 'missing'}_material"
            if faces:
                o2 = self.doc.addObject("Part::Feature", f"Unrecognised{i}Faces")
                o2.Shape = Part.makeCompound(faces)
                o2.Label = f"Unrecognised{i}_original_faces"
        self.doc.recompute()

    def finish(self):
        # stacked stock: the overall size along the stacking axis as its own (derived) dimension
        for axis, lst in self.stock_lengths.items():
            if len(lst) > 1:
                self.dims.add(f"Total{AXIS_EXTENT[axis]}", sum(v for _, v in lst),
                              f"overall stock size along {axis}", formula=" + ".join(a for a, _ in lst))
        self.flush_dims()
        # full recompute, as a user (or the harness) would do after opening the file
        for o in self.doc.Objects:
            try:
                o.touch()
            except Exception:
                pass
        self.doc.recompute()
        for o in self.body.Group:
            try:
                if o is not self.body.Tip and o.isDerivedFrom("PartDesign::Feature"):
                    o.Visibility = False
            except Exception:
                pass
        tip = self.body.Tip
        shp = tip.Shape if tip is not None else self.body.Shape
        self.res.shape = shp.copy() if shp is not None and not shp.isNull() else None
        return self.res


def add_blend(builder, group, T, tol):
    """Re-apply a fillet / chamfer group as a PartDesign feature. Returns True on success."""
    from .blends import select_edges
    b = builder
    tip = b.body.Tip
    if tip is None:
        return False
    shp = tip.Shape
    idx = select_edges(shp, T, group, tol)
    kind = group.kind
    base = "Fillet" if kind == "fillet" else "Chamfer"
    n = b.counters.get(base, 0) + 1
    b.counters[base] = n
    name = f"{base}{n}"
    group.name = name
    if not idx:
        group.note = "no matching edges found on the built body"
        b.res.warnings.append(f"{name}: {group.note}")
        return False
    edges = [shp.Edges[i] for i in idx]
    try:
        exp = shp.makeFillet(group.size, edges) if kind == "fillet" else shp.makeChamfer(group.size, edges)
        exp_delta = exp.Volume - shp.Volume
    except Exception as e:
        group.note = f"OCC {kind} of {len(edges)} edges failed: {e!r}"
        b.res.warnings.append(f"{name}: {group.note}")
        return False
    alias = b.dims.add(f"{name}R" if kind == "fillet" else f"{name}Size", group.size,
                       f"{kind} {'radius' if kind == 'fillet' else 'distance'}")
    b.flush_dims()
    feat = b.body.newObject("PartDesign::Fillet" if kind == "fillet" else "PartDesign::Chamfer", name)
    feat.Base = (tip, [f"Edge{i + 1}" for i in idx])
    feat.setExpression("Radius" if kind == "fillet" else "Size", f"Dims.{alias}")
    b.doc.recompute()
    ok, delta = b._check(feat, b.prev_vol, exp_delta)
    if not ok:
        group.note = f"PartDesign {kind} failed the volume check (expected {exp_delta:.4g}, got {delta})"
        b.res.warnings.append(f"{name}: {group.note}")
        b._remove([feat])
        return False
    b.current = exp
    b.prev_vol = feat.Shape.Volume
    b.res.features.append(FeatureRecord(name, base, None, delta, exp_delta, True))
    b.log(f"  {name}: {kind} {group.size:.6g} on {len(idx)} edges delta={delta:.4f}")
    group.applied = True
    return True
