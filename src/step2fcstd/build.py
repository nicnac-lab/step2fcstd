"""Build the FreeCAD document: Dims sheet, Body, sketches and Pad/Pocket features from a Plan."""
from .fc import App, Part, V
from .geom import FRAMES, AXVEC, frame_sign, prism, fuse_all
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
        self.counters = {}

    # ---------------------------------------------------------- helpers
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
            if got is None or abs(got - d.value) > 1e-6:
                self.res.warnings.append(f"Dims formula for {d.alias} ({d.formula}) gave {got}; using value")
                d.formula = None
                from .naming import fmt_num
                self.ss.set(f"B{i}", f"={fmt_num(d.value)}{d.unit}")
                self.doc.recompute()

    def next_name(self, role):
        base = {"stock": "Pad", "boss": "Boss", "pocket": "Pocket", "hole": "Hole"}[role]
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
    def add_feature(self, f):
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
        try:
            sres = sb.build(f.profiles)
        except Exception as ex:
            self._remove(new_objs)
            return self._fail(f, name, f"sketch construction failed: {ex}")
        # length / depth dimension
        L = f.hi - f.lo
        far_expr = self.levels.find(axis, far)
        if is_pad:
            ext = AXIS_EXTENT[axis] if f.role == "stock" else "Height"
            len_alias = self.dims.add(f"{name}{ext}", L, f"{name} pad length along {axis}")
            len_expr = f"Dims.{len_alias}"
            self.levels.add(axis, far, (f"{e_expr} + " if e_expr != "0" else "") + len_expr
                            if f.entry == "lo" else f"{e_expr} - {len_expr}")
        else:
            formula = None
            if far_expr is not None and (e_expr != "0" or far_expr != "0"):
                a, b = (_strip(e_expr), _strip(far_expr)) if f.entry == "hi" else (_strip(far_expr), _strip(e_expr))
                formula = a if b == "0" else (f"-({b})" if a == "0" else f"{a} - ({b})")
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
        self.doc.recompute()
        sk.solve()
        fully = bool(sk.FullyConstrained) and sk.DoF == 0
        problems = list(sres.problems)
        if list(sk.RedundantConstraints) or list(sk.ConflictingConstraints) or list(sk.MalformedConstraints):
            problems.append("redundant/conflicting after binding")
        sk_info = {"name": sk.Name, "fully_constrained": fully, "dof": int(sk.DoF),
                   "constraints": int(sk.ConstraintCount)}
        if problems:
            sk_info["problems"] = problems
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
            return (delta != 0), delta
        tolv = max(1e-3, 0.02 * abs(exp_delta), 1e-6 * abs(shp.Volume))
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
        self.doc.recompute()
        for o in self.body.Group:
            try:
                if o is not self.body.Tip and o.isDerivedFrom("PartDesign::Feature"):
                    o.Visibility = False
            except Exception:
                pass
        tip = self.body.Tip
        self.res.shape = tip.Shape.copy() if tip is not None else None
        return self.res


def build(plan, T, dims, tol, log=None, name="Model"):
    b = Builder(dims, tol, log, name)
    for f in plan.features:
        b.add_feature(f)
    return b
