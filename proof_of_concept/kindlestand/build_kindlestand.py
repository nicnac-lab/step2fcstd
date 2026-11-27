import os
W = os.environ.get("WORKDIR", os.getcwd())   # folder holding KindleStand.stp and outputs
import math, sys
import FreeCAD as App, Part, Sketcher
V = App.Vector
OUT = os.path.join(W, "KindleStand.FCStd")

doc = App.newDocument("KindleStand")

# ---------------- Spreadsheet of driving dimensions ----------------
dims = [
    # alias, value, unit, description
    ("BaseWidth", 140, "mm", "Upright block width (X)"),
    ("BaseDepth", 30, "mm", "Upright block depth (Y)"),
    ("BaseHeight", 58, "mm", "Upright block height (Z)"),
    ("FootWidth", 81.037936534, "mm", "Front foot width (X)"),
    ("FootLength", 51.38883428, "mm", "Front foot length from upright face (Y)"),
    ("FootHeight", 11.084575206, "mm", "Front foot height (Z)"),
    ("SlotWidth", 119, "mm", "Kindle slot width (X)"),
    ("SlotThickness", 14, "mm", "Kindle slot thickness (Y), centred"),
    ("SlotFloorZ", 38, "mm", "Kindle slot floor height"),
    ("SlotFilletR", 8.058689739, "mm", "Kindle slot bottom corner radius"),
    ("PlugWidth", 11.5, "mm", "Charge-plug pocket width (X)"),
    ("PlugDepth", 6.6, "mm", "Charge-plug pocket depth (Y) from slot rear wall"),
    ("PlugBottomZ", 19.8, "mm", "Charge-plug pocket bottom height"),
    ("CableAxisY", -3.7, "mm", "Cable path centre line Y (negative = toward rear)"),
    ("ReliefDia", 5.2, "mm", "Cable strain-relief bore diameter"),
    ("ReliefBottomZ", 12.7, "mm", "Strain-relief bore bottom height"),
    ("CableDia", 3.7, "mm", "Cable hole / channel diameter"),
    ("ChannelZ", 2.67018563, "mm", "Underside cable channel arc centre height"),
    ("BendRadius", 6.19, "mm", "Cable bend centre-line radius (approx. of Plasticity bridge)"),
    ("BendTopZ", 7.39, "mm", "Height where bend leaves the vertical hole"),
    ("BendAngle", 53, "deg", "Bend sweep angle"),
    ("BendDia", "CableDia - 0.1mm", "", "Bend tube dia (0.05 mm/side under cable hole, keeps booleans clean)"),
    ("BendLeadIn", 3, "deg", "Bend overlap into vertical hole (avoids tangent boolean)"),
    ("Overcut", 1, "mm", "Cutter overrun past outer faces"),
]
ss = doc.addObject("Spreadsheet::Sheet", "Dims")
ss.set("A1", "Parameter"); ss.set("B1", "Value"); ss.set("C1", "Description")
for i, (a, v, u, d) in enumerate(dims, start=2):
    ss.set(f"A{i}", a)
    ss.set(f"B{i}", f"={v}{u}" if u else f"={v}")
    ss.set(f"C{i}", d)
    ss.setAlias(f"B{i}", a)
doc.recompute()

body = doc.addObject("PartDesign::Body", "Body")
org = body.Origin
def plane(name):
    for f in org.OriginFeatures:
        if f.Role == name:
            return f
XY, XZ, YZ = plane("XY_Plane"), plane("XZ_Plane"), plane("YZ_Plane")

def new_sketch(name, support, zexpr=None):
    sk = body.newObject("Sketcher::SketchObject", name)
    sk.AttachmentSupport = [(support, "")]
    sk.MapMode = "FlatFace"
    if zexpr:
        sk.setExpression(".AttachmentOffset.Base.z", zexpr)
    return sk

def named(sk, c, name, expr=None):
    i = sk.addConstraint(c)
    sk.renameConstraint(i, name)
    if expr:
        sk.setExpression(f"Constraints.{name}", expr)
    return i

def rect(sk, x0, y0, x1, y1):
    g = [sk.addGeometry(Part.LineSegment(V(x0, y0, 0), V(x1, y0, 0))),
         sk.addGeometry(Part.LineSegment(V(x1, y0, 0), V(x1, y1, 0))),
         sk.addGeometry(Part.LineSegment(V(x1, y1, 0), V(x0, y1, 0))),
         sk.addGeometry(Part.LineSegment(V(x0, y1, 0), V(x0, y0, 0)))]
    C = Sketcher.Constraint
    for a in range(4):
        sk.addConstraint(C("Coincident", g[a], 2, g[(a + 1) % 4], 1))
    sk.addConstraint(C("Horizontal", g[0])); sk.addConstraint(C("Horizontal", g[2]))
    sk.addConstraint(C("Vertical", g[1])); sk.addConstraint(C("Vertical", g[3]))
    return g   # g[0].1 = (x0,y0) bottom-left, g[1].1 = (x1,y0), g[2].1 = (x1,y1)

C = Sketcher.Constraint
D = lambda a: getattr(ss, a)

# ---------------- 1. Upright block ----------------
sk = new_sketch("SkBase", XY)
g = rect(sk, -70, -15, 70, 15)
sk.addConstraint(C("Symmetric", g[0], 1, g[2], 1, -1, 1))          # centred on origin
named(sk, C("DistanceX", g[0], 1, g[0], 2, 140), "BaseWidth", "Dims.BaseWidth")
named(sk, C("DistanceY", g[1], 1, g[1], 2, 30), "BaseDepth", "Dims.BaseDepth")
pad = body.newObject("PartDesign::Pad", "Upright")
pad.Profile = sk; pad.setExpression("Length", "Dims.BaseHeight")

# ---------------- 2. Front foot ----------------
sk = new_sketch("SkFoot", XY)
g = rect(sk, -40.5, 15, 40.5, 66.39)
named(sk, C("DistanceX", g[0], 1, g[0], 2, 81), "FootWidth", "Dims.FootWidth")
named(sk, C("DistanceX", -1, 1, g[0], 2, 40.5), "FootHalfWidth", "Dims.FootWidth / 2")
named(sk, C("DistanceY", -1, 1, g[0], 2, 15), "FootStartY", "Dims.BaseDepth / 2")
named(sk, C("DistanceY", g[1], 1, g[1], 2, 51.4), "FootLength", "Dims.FootLength")
pad = body.newObject("PartDesign::Pad", "Foot")
pad.Profile = sk; pad.setExpression("Length", "Dims.FootHeight")

# ---------------- 3. Kindle slot (XZ profile, symmetric through Y) ----------------
sk = new_sketch("SkKindleSlot", XZ)
r = 8.058689739; hx = 59.5; fz = 38; top = 59
L0 = sk.addGeometry(Part.LineSegment(V(-hx, top, 0), V(-hx, fz + r, 0)))
A1 = sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(-hx + r, fz + r, 0), V(0, 0, 1), r), math.pi, 1.5 * math.pi))
L2 = sk.addGeometry(Part.LineSegment(V(-hx + r, fz, 0), V(hx - r, fz, 0)))
A3 = sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(hx - r, fz + r, 0), V(0, 0, 1), r), 1.5 * math.pi, 2 * math.pi))
L4 = sk.addGeometry(Part.LineSegment(V(hx, fz + r, 0), V(hx, top, 0)))
L5 = sk.addGeometry(Part.LineSegment(V(hx, top, 0), V(-hx, top, 0)))
sk.addConstraint(C("Vertical", L0)); sk.addConstraint(C("Vertical", L4))
sk.addConstraint(C("Tangent", L0, 2, A1, 1))
sk.addConstraint(C("Tangent", A1, 2, L2, 1))
sk.addConstraint(C("Tangent", L2, 2, A3, 1))
sk.addConstraint(C("Tangent", A3, 2, L4, 1))
sk.addConstraint(C("Coincident", L4, 2, L5, 1))
sk.addConstraint(C("Coincident", L5, 2, L0, 1))
sk.addConstraint(C("Horizontal", L2))
sk.addConstraint(C("Equal", A1, A3))
sk.addConstraint(C("Symmetric", L0, 1, L4, 2, -2))
named(sk, C("Radius", A1, r), "SlotFilletR", "Dims.SlotFilletR")
named(sk, C("DistanceX", L0, 1, L4, 2, 119), "SlotWidth", "Dims.SlotWidth")
named(sk, C("DistanceY", -1, 1, L2, 1, fz), "SlotFloorZ", "Dims.SlotFloorZ")
named(sk, C("DistanceY", -1, 1, L5, 1, top), "SlotCutTop", "Dims.BaseHeight + Dims.Overcut")
pk = body.newObject("PartDesign::Pocket", "KindleSlot")
pk.Profile = sk; pk.SideType = "Symmetric"; pk.setExpression("Length", "Dims.SlotThickness")

# ---------------- 4. Charge-plug pocket (XY profile at slot floor, cut down) ----------------
sk = new_sketch("SkPlugPocket", XY, "Dims.SlotFloorZ")
g = rect(sk, -5.75, -7, 5.75, -0.4)
named(sk, C("DistanceX", g[0], 1, g[0], 2, 11.5), "PlugWidth", "Dims.PlugWidth")
named(sk, C("DistanceX", -1, 1, g[0], 2, 5.75), "PlugHalfWidth", "Dims.PlugWidth / 2")
named(sk, C("DistanceY", -1, 1, g[0], 2, -7), "PlugFrontY", "-Dims.SlotThickness / 2")
named(sk, C("DistanceY", g[1], 1, g[1], 2, 6.6), "PlugDepth", "Dims.PlugDepth")
pk = body.newObject("PartDesign::Pocket", "PlugPocket")
pk.Profile = sk; pk.setExpression("Length", "Dims.SlotFloorZ - Dims.PlugBottomZ")

def axis_circle(name, zexpr, dia_alias, guess_r):
    sk = new_sketch(name, XY, zexpr)
    c = sk.addGeometry(Part.Circle(V(0, -3.7, 0), V(0, 0, 1), guess_r))
    sk.addConstraint(C("PointOnObject", c, 3, -2))
    named(sk, C("DistanceY", -1, 1, c, 3, -3.7), "CableAxisY", "Dims.CableAxisY")
    named(sk, C("Diameter", c, 2 * guess_r), dia_alias, f"Dims.{dia_alias}")
    return sk, c

# ---------------- 5. Strain-relief bore ----------------
sk, _ = axis_circle("SkReliefBore", "Dims.PlugBottomZ", "ReliefDia", 2.6)
pk = body.newObject("PartDesign::Pocket", "ReliefBore")
pk.Profile = sk; pk.setExpression("Length", "Dims.PlugBottomZ - Dims.ReliefBottomZ")

# ---------------- 8. Cable bend (groove: cable circle revolved about an X-parallel axis) ----------------
sk, c = axis_circle("SkCableBend", "Dims.BendTopZ", "BendDia", 1.8)
ax = sk.addGeometry(Part.LineSegment(V(-5, 2.49, 0), V(5, 2.49, 0)), True)
sk.addConstraint(C("Symmetric", ax, 1, ax, 2, -2))
named(sk, C("DistanceX", ax, 1, ax, 2, 10), "AxisLength", "2 * Dims.CableDia")
named(sk, C("DistanceY", c, 3, ax, 1, 6.19), "BendRadius", "Dims.BendRadius")
gr = body.newObject("PartDesign::Groove", "CableBend")
gr.Profile = sk; gr.ReferenceAxis = (sk, ["Axis0"])
gr.Type = "TwoAngles"
gr.setExpression("Angle", "Dims.BendAngle")
gr.setExpression("Angle2", "Dims.BendLeadIn")

# ---------------- 6. Vertical cable hole (to underside) ----------------
sk, _ = axis_circle("SkCableHole", "Dims.ReliefBottomZ", "CableDia", 1.85)
pk = body.newObject("PartDesign::Pocket", "CableHole")
pk.Profile = sk; pk.setExpression("Length", "Dims.ReliefBottomZ + Dims.Overcut")

# ---------------- 7. Underside cable channel (arch profile in XZ, cut along Y) ----------------
sk = new_sketch("SkChannel", XZ)
cr = 1.85; cz = 2.67018563
A = sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(0, cz, 0), V(0, 0, 1), cr), 0, math.pi))
L1 = sk.addGeometry(Part.LineSegment(V(-cr, cz, 0), V(-cr, -1, 0)))
L2 = sk.addGeometry(Part.LineSegment(V(-cr, -1, 0), V(cr, -1, 0)))
L3 = sk.addGeometry(Part.LineSegment(V(cr, -1, 0), V(cr, cz, 0)))
sk.addConstraint(C("Tangent", A, 2, L1, 1))
sk.addConstraint(C("Coincident", L1, 2, L2, 1))
sk.addConstraint(C("Coincident", L2, 2, L3, 1))
sk.addConstraint(C("Tangent", L3, 2, A, 1))
sk.addConstraint(C("Vertical", L1)); sk.addConstraint(C("Vertical", L3))
sk.addConstraint(C("Horizontal", L2))
sk.addConstraint(C("PointOnObject", A, 3, -2))
named(sk, C("Diameter", A, 2 * cr), "CableDia", "Dims.CableDia")
named(sk, C("DistanceY", -1, 1, A, 3, cz), "ChannelZ", "Dims.ChannelZ")
named(sk, C("DistanceY", -1, 1, L2, 1, -1), "ChannelOvercut", "-Dims.Overcut")
pk = body.newObject("PartDesign::Pocket", "CableChannel")
pk.Profile = sk; pk.SideType = "Two sides"; pk.Type = "Length"; pk.Type2 = "Length"
pk.setExpression("Length", "Dims.BaseDepth / 2 + Dims.FootLength + Dims.Overcut")
pk.setExpression("Length2", "-Dims.CableAxisY")

doc.recompute()
REV = {"CableChannel": False, "CableBend": False}
import os
if os.environ.get("REV"):
    for k in os.environ["REV"].split(","):
        if k: REV[k] = True
for k, v in REV.items():
    doc.getObject(k).Reversed = v
doc.recompute()

ok = True
for o in body.Group:
    if o.isDerivedFrom("Sketcher::SketchObject"):
        dof = o.solve()
        print(f"{o.Name:14s} solve={dof} fully={o.FullyConstrained} cons={o.ConstraintCount}")
        ok &= o.FullyConstrained
    elif hasattr(o, "Shape") and o.isDerivedFrom("PartDesign::Feature"):
        print(f"{o.Name:14s} valid={o.Shape.isValid()} vol={o.Shape.Volume:.3f} state={o.State}")
for o in body.Group:
    if o is not body.Tip and not o.isDerivedFrom("App::Origin"): o.Visibility = False
body.Tip.Shape.exportBrep(os.path.join(W, "new.brep"))
doc.saveAs(OUT)
print("ALL_FULLY_CONSTRAINED", ok)
