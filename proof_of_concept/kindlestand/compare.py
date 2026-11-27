import os
W = os.environ.get("WORKDIR", os.getcwd())   # folder holding KindleStand.stp and outputs
import Part
ref=Part.Shape(); ref.read(os.path.join(W, "ref.brep"))
new=Part.Shape(); new.read(os.path.join(W, "new.brep"))
a=ref.cut(new,1e-4); b=new.cut(ref,1e-4); c=ref.common(new,1e-4); print("common %.3f"%c.Volume)
print("ref %.3f new %.3f | missing(ref-new) %.3f  extra(new-ref) %.3f"%(ref.Volume,new.Volume,a.Volume,b.Volume))
for s in a.Solids:
    if s.Volume>0.05: print("  missing", round(s.Volume,3), s.BoundBox)
for s in b.Solids:
    if s.Volume>0.05: print("  extra  ", round(s.Volume,3), s.BoundBox)
print("area ref %.2f new %.2f"%(ref.Area,new.Area))
